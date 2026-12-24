"""Simulation only. No real ports, model, audio output or dependencies."""
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import live
import ports
import rocket
from rocket import Blocked, DEMO, KEYS, Profile, Session, VirtualRocket, adjusted, capture
from studio import DEFAULT_MODEL, Studio

# Independent fixtures transcribed from the two columns in Waldorf's manual.
STANDARD = [70,79,31,74,71,73,83,76,77,78,80,18,75,103,72,5,14,12,13]
ALTERNATE = [33,29,31,69,70,73,72,16,50,15,18,80,102,103,106,5,14,12,13]
EDIT_CCS = ((74,71,73,75,76,77), (69,70,73,102,16,50))
DELTA = dict.fromkeys(KEYS, 0) | {"cutoff": -8, "decay": -4}


def fixture(mapping=0, channel=2):
    return [bytes((175+channel, n, i+30)) for i, n in enumerate(EDIT_CCS[mapping])]


class Rig(unittest.TestCase):
    def setUp(self):
        self.device = VirtualRocket(Profile(2, 0))
        self.s = Session(*capture(self.device.dump()), self.device.send)

    def test_published_tables(self):
        self.assertEqual([v[0] for v in rocket.MAP.values()], STANDARD)
        self.assertEqual([v[1] for v in rocket.MAP.values()], ALTERNATE)
        for m in range(2):
            self.assertEqual(tuple(Profile(1, m).ccs.values()), EDIT_CCS[m])

    def test_all_channels_and_maps(self):
        live.preflight()
        for m in range(2):
            for ch in range(1, 17):
                p, data = capture(fixture(m, ch))
                self.assertEqual((p.mapping, p.channel), (m, ch))
                self.assertEqual(list(data.values()), list(range(30, 36)))
                for k, frame in zip(KEYS, fixture(m, ch)):
                    self.assertEqual(p.packet(k, data[k]), frame)

    def test_full_dumps(self):
        for m, table in enumerate((STANDARD, ALTERNATE)):
            p, vals = capture([bytes([0xB4, n, 0]) for n in table])
            self.assertEqual(p, Profile(5, m))
            self.assertEqual(vals, dict.fromkeys(KEYS, 0))

    def test_incomplete_or_ambiguous_dump(self):
        for frames in ([], fixture()[:-1], fixture()+fixture(1), fixture()+fixture(0, 3),
                       fixture()+[bytes((177, 74, 0))], fixture()+[bytes((177, 74, 180))]):
            with self.assertRaises(Blocked):
                capture(frames)

    def test_all_statuses_and_controls(self):
        for m in range(2):
            profile = Profile(12, m)
            for status in range(256):
                for n in range(128):
                    packet = bytes([status, n, 32])
                    if status == 0xBB and n in EDIT_CCS[m]:
                        profile.decode(packet)
                    else:
                        with self.assertRaises(Blocked):
                            profile.decode(packet)

    def test_bad_bytes_channels_maps(self):
        for args in [(0, 0), (17, 0), (1, 2), (True, 1), (2, False)]:
            with self.assertRaises(Blocked):
                Profile(*args)
        for pkt in (bytes([177, 74, 255]), b'', bytes([177, 74]), bytes([248])):
            with self.assertRaises(Blocked):
                self.device.send(pkt)
        self.assertEqual(self.device.sent, [])

    def test_preview_apply_undo(self):
        s = self.s
        s.preview(DELTA, s.revision)
        self.assertEqual(self.device.sent, [])
        self.assertEqual(s.apply(), [bytes([177,74,74]), bytes([177,75,61])])
        self.assertEqual(self.device.values, s.values)
        with self.assertRaises(Blocked):
            s.apply()
        s.recall()
        self.assertNotEqual(self.device.values, DEMO)
        s.apply()
        self.assertEqual(self.device.values, DEMO)

    def test_baseline(self):
        for _ in range(2):
            self.s.preview(DELTA, self.s.revision)
            self.s.apply()
        self.s.recall(original=True)
        self.s.apply()
        self.assertEqual(self.device.values, DEMO)

    def test_manual_override_and_late_reply(self):
        s = self.s
        s.preview(DELTA, 0)
        rev = s.revision
        self.assertTrue(s.observe(bytes([177,74,32])))
        self.assertEqual(s.values["cutoff"], 32)
        with self.assertRaises(Blocked):
            s.preview(DELTA, rev)
        with self.assertRaises(Blocked):
            s.apply()
        self.assertFalse(self.device.sent)

    def test_cancel_and_channel_change(self):
        self.s.preview(DELTA, 0)
        self.s.cancel()
        self.assertFalse(self.s.packets())
        with self.assertRaises(Blocked):
            self.s.observe(bytes([176,74,32]))
        self.assertFalse(self.s.active)

    def test_no_thru_or_resets(self):
        for status in (0x81,0x91,0xC1,0xE1,0xF0,0xF8,0xFA,0xFB,0xFC,0xFE):
            self.s.observe(bytes([status,64,100]))
        self.s.close()
        self.assertFalse(self.device.sent)

    def test_partial_write_requires_new_capture(self):
        sent = []
        def broken(data):
            if sent:
                raise OSError("device removed")
            sent.append(data)
        s = Session(self.device.profile, DEMO, broken)
        s.preview(DELTA, 0)
        with self.assertRaises(Blocked):
            s.apply()
        self.assertFalse(s.active)
        self.assertEqual(len(sent), 1)
        with self.assertRaises(Blocked):
            s.apply()

    def test_reject_bad_changes(self):
        for d in [[], None, {}, DELTA | {"tempo": 60}, DELTA | {"sysex": [1]},
                  DELTA | {"cutoff": True}, DELTA | {"decay": 2.0}, DELTA | {"cutoff": -13},
                  DELTA | {"cutoff": "2"}, dict.fromkeys(KEYS, 1), dict.fromkeys(KEYS, 0)]:
            with self.assertRaises(Blocked):
                adjusted(DEMO, d)

    def test_clamps(self):
        vals = DEMO | {"resonance": 92, "decay": 2}
        self.assertEqual(adjusted(vals, DELTA | {"resonance": 12})["resonance"], 96)
        self.assertEqual(adjusted(vals, DELTA)["decay"], 0)
        self.assertEqual(adjusted(vals | {"resonance": 107},
                                  DELTA | {"resonance": 1})["resonance"], 107)


class FakeWinMM:
    """Port IDs deliberately differ between input and output."""
    inputs = ["Circuit", "Waldorf Rocket", "MX-1"]
    outputs = ["MX-1", "Circuit", "Rocket"]

    def __init__(self):
        self.calls, self.frames = [], []

    def midiInGetNumDevs(self):
        return len(self.inputs)

    def midiOutGetNumDevs(self):
        return len(self.outputs)

    def midiInGetDevCapsW(self, index, dest, size):
        dest._obj.name = self.inputs[index]
        return 0

    def midiOutGetDevCapsW(self, index, dest, size):
        dest._obj.name = self.outputs[index]
        return 0

    def midiInOpen(self, handle, index, ptr, unused, flags):
        handle._obj.value = 42
        self.calls.append(("in", index))
        return 0

    def midiOutOpen(self, handle, index, *args):
        handle._obj.value = 76
        self.calls.append(("out", index))
        return 0

    def midiInGetID(self, handle, dest):
        dest._obj.value = 1
        return 0

    def midiOutGetID(self, handle, dest):
        dest._obj.value = 2
        return 0

    def midiInStart(self, handle):
        return 0

    midiInStop = midiInClose = midiOutClose = midiInStart

    def midiOutShortMsg(self, handle, word):
        assert handle.value == 76
        self.frames.append(word.to_bytes(3, "little"))
        return 0


class USB(unittest.TestCase):
    def setUp(self):
        self.mm = FakeWinMM()
        self.usb = ports.RocketUSB(self.mm, ports.discover(self.mm))
        self.usb.start()
        self.addCleanup(self.usb.close)

    def test_ambiguous_or_wrong_ports(self):
        for names in (["Rocket", "Rocket 2"], ["MX-1"], ["Rocket Circuit"], ["MIDI OUT"],
                      ["Rocket MX-1"], ["Rocket Launchpad"]):
            self.mm.outputs = names
            with self.assertRaises(Blocked):
                ports.discover(self.mm)

    def test_input_capture_and_one_approved_apply(self):
        u = self.usb
        for data in [bytes([248]), bytes([250]), bytes([252]), bytes([145,61,100]), *fixture(1, 9)]:
            u.callback(None, ports.MIM_DATA, 0, int.from_bytes(data, "little"), 0)
        frames = [data for _, data in u.read()]
        self.assertEqual(frames, fixture(1, 9))
        s = Session(*u.arm_profile(frames), u.send)
        s.preview(DELTA, 0)
        self.assertEqual(self.mm.calls, [("in", 1)])
        s.apply()
        self.assertEqual(self.mm.calls, [("in", 1), ("out", 2)])
        self.assertEqual(self.mm.frames, [bytes([184,69,22]), bytes([184,102,29])])
        u.close()
        self.assertEqual(len(self.mm.frames), 2)

    def test_injection_after_capture(self):
        self.usb.arm_profile(fixture())
        for data in (bytes([250]), bytes([177,123,0]), bytes([176,74,20]), bytes([177,19,3])):
            with self.assertRaises(Blocked):
                self.usb.send(data)
        self.assertEqual(self.mm.calls, [("in", 1)])

    def test_unplug_or_renumber(self):
        with self.assertRaises(Blocked):
            self.usb.send(fixture()[0])
        self.usb.arm_profile(fixture())
        self.mm.outputs = ["Rocket", "MX-1", "Circuit"]
        with self.assertRaises(Blocked):
            self.usb.send(fixture()[0])
        self.assertFalse(self.mm.frames)

    def test_queued_knob_event_blocks_output(self):
        self.usb.arm_profile(fixture())
        self.usb.callback(None, ports.MIM_DATA, 0, 0x034ab1, 0)
        with self.assertRaises(Blocked):
            self.usb.send(fixture()[0])
        self.assertFalse(self.mm.frames)

    def test_driver_error(self):
        self.usb.callback(None, ports.MIM_ERROR, 0, 0, 0)
        with self.assertRaises(Blocked):
            self.usb.read()
        self.assertFalse(self.mm.frames)


class FakeLM(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def emit(self, data, code=200):
        payload = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        assert self.path == "/v1/models"
        self.emit({"data": [{"id": m} for m in self.server.ids]})

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        self.server.last = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.emit({"choices": [{"finish_reason": self.server.reason,
                                "message": {"content": self.server.content}}]}, self.server.code)


class Adapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), FakeLM)
        cls.addClassCleanup(cls.http.server_close)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.http.shutdown)
        cls.client = Studio(cls.http.server_port, timeout=3)

    def setUp(self):
        env = patch.dict(os.environ, {"LM_STUDIO_API_TOKEN": "", "ROCKET_MODEL_ID": ""})
        env.start()
        self.addCleanup(env.stop)
        self.http.content = json.dumps(DELTA)
        self.http.ids = ["unrelated", DEFAULT_MODEL]
        self.http.code = 200
        self.http.reason = "stop"
        self.http.last = None

    def test_loopback_through_virtual_apply(self):
        device = VirtualRocket()
        session = Session(*capture(device.dump()), device.send)
        name, plan = self.client.propose(live.EXAMPLE, session.values)
        self.assertEqual(name, DEFAULT_MODEL)
        body = self.http.last
        self.assertEqual(body["model"], DEFAULT_MODEL)
        self.assertTrue(body["response_format"]["json_schema"]["strict"])
        self.assertFalse(body["stream"])
        self.assertEqual(json.loads(body["messages"][1]["content"]),
                         {"request": live.EXAMPLE, "current": DEMO})
        session.preview(plan, 0)
        self.assertFalse(device.sent)
        session.apply()
        self.assertEqual(device.values, adjusted(DEMO, DELTA))

    def test_missing_and_ambiguous_models(self):
        for ids in (["gpt-oss-120b"], ["gpt-oss-20b:1", "gpt-oss-20b:2"]):
            self.http.ids = ids
            with self.assertRaises(Blocked):
                self.client.propose("test", DEMO)
            self.assertIsNone(self.http.last)

    def test_explicit_model(self):
        os.environ["ROCKET_MODEL_ID"] = "gpt-oss-20b:1"
        self.http.ids.append("gpt-oss-20b:1")
        self.assertEqual(self.client.identify(), "gpt-oss-20b:1")

    def test_invalid_responses(self):
        for value in ("", "not json", '{"tempo":120}', '["cc",74,1]',
                      '{"decay":6,' + json.dumps(DELTA)[1:], json.dumps(DELTA | {"cutoff": 99})):
            self.http.content = value
            with self.assertRaises(Blocked):
                self.client.propose("test", DEMO)

    def test_redirect_unauthorized_and_failure(self):
        for code in (302, 401, 500):
            self.http.code = code
            with self.assertRaises(Blocked):
                self.client.propose("test", DEMO)

    def test_incomplete_answer(self):
        self.http.reason = "length"
        with self.assertRaises(Blocked):
            self.client.propose("test", DEMO)


if __name__ == "__main__":
    unittest.main(verbosity=2)
