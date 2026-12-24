"""Silent numerical checks, fake capture drivers and an imitation local model."""
from array import array
import json
import os
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import ears
import live
import mx1
from rocket import Blocked, DEMO, KEYS
from studio import DEFAULT_MODEL, Studio, check_review
from test_live import FakeLM


def review(label="baseline", action="refine", **offsets):
    return {"verdict": label, "assessment": "Test response.", "action": action,
            "changes": dict.fromkeys(KEYS, 0) | offsets}


class Numerical(unittest.TestCase):
    def test_impulse_power(self):
        # A single unit impulse has a flat spectrum apart from mean subtraction.
        for n in (1024, 2048):
            frame = [0.] * n
            frame[n//2] = 1.
            powers = ears._power(frame)
            self.assertEqual(len(powers), n//2)
            for v in powers[20:]:
                self.assertAlmostEqual(v, 1., places=4)

    def test_levels_and_band_selection(self):
        # Short runs of signed values, in memory only. No audio I/O or files.
        for rate in ears.RATE_SET:
            n = 2048 if rate == 96000 else 1024
            index = n//1024
            for width, high in [(4*index, True), (32*index, False)]:
                with self.subTest(rate=rate, width=width):
                    vector = [0.]*(rate*3)
                    vector[4*n:24*n] = ([.25]*width+[-.25]*width)*(10*n//width)
                    result = ears.measure(vector, rate)
                    ears.validate_metrics(result)
                    self.assertEqual(result["peak_dbfs"], -12.0)
                    self.assertTrue(-22 < result["rms_dbfs"] < -19)
                    self.assertEqual(result["drop12_ms"], round(20000*n/rate))
                    self.assertEqual(result["high_pct"] > 90, high)
                    self.assertEqual(result["center_hz"] > 3000, high)

    def test_dont_guess_decay(self):
        for levels in ([-10]*20, [-10]*2+[-50]*5, [-50]*2+[-10]*5,
                       [-50]*2+[-10]*2+[-50]*5+[-11]*2):
            self.assertIsNone(ears._decay(levels, .02))

    def test_bad_captures(self):
        for value in (0., 1., -.995, .1, float("nan"), float("inf")):
            with self.subTest(x=value), self.assertRaises(Blocked):
                ears.measure([value]*144000, 48000)
        for rate, length in ((44100, 300), (22050, 66150), (96000, 287999)):
            with self.assertRaises(Blocked):
                ears.measure([0.]*length, rate)
        with self.assertRaises(Blocked):
            ears.measure([.3]+[0.]*143999, 48000)

    def test_history_keeps_first_and_previous(self):
        c = ears.Comparison()
        for i in range(4):
            p = DEMO | {"cutoff": 80-i}
            c.add("virtual", p, ears.simulate(p))
        data = c.evidence(p)
        self.assertEqual(data["take"], 4)
        self.assertEqual([data[x]["controls"]["cutoff"]
                          for x in ("baseline","previous","current")], [80,78,77])
        self.assertLess(data["current"]["measurements"]["high_pct"],
                        data["baseline"]["measurements"]["high_pct"])
        with self.assertRaises(Blocked):
            c.add("new input", p, ears.simulate(p))
        with self.assertRaises(Blocked):
            c.evidence(DEMO)
        c.fresh = False
        with self.assertRaises(Blocked):
            c.evidence(p)

    def test_invalid_metrics(self):
        for bad in ({"rms_dbfs": -3}, {"center_hz": float("nan")}, {"samples": [0.]},
                    {"swing_db": True}, {"high_pct": 120}, {"drop12_ms": 0}):
            with self.assertRaises(Blocked):
                ears.validate_metrics(ears.simulate(DEMO) | bad)


def device(name, count=2, host=0, rate=48000):
    return dict(name=name, max_input_channels=count, hostapi=host, default_samplerate=rate)


class Driver:
    def __init__(self):
        self.devices = [device("Microphone"), device("IN 3-4 (MX-1)"),
                        device("MX-1", 18, 1), device("MIX (MX-1)"),
                        device("MX-1"), device("IN 1-4 (MX-1)"),
                        device("MX-1 5/6", rate=32000), device("IN 1-2 (MX-10)"),
                        device("MX-1 loopback 1-2"), device("MX-1", 0),
                        device("MX-1 mix 1-2"), device("MX-1 17-18"),
                        device("USB 1-2 (MX-1)"), device("PC 3-4 (MX-1)")]
        self.dropped = self.short = False
        self.reads = 0

    def query_devices(self):
        return self.devices

    def query_hostapis(self, host):
        return {"name": ["Windows WASAPI", "ASIO"][host]}

    def AsioSettings(self, channel_selectors):
        return tuple(channel_selectors)

    def check_input_settings(self, **kwargs):
        self.checked = kwargs

    def RawInputStream(self, **kwargs):
        assert kwargs == self.checked | {"latency": "high"}
        self.samplerate = kwargs["samplerate"]
        self.channels = kwargs["channels"]
        self.params = kwargs
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def read(self, n):
        self.reads += n
        frame = array("f", [.125, -.25][:self.channels])
        return (frame*(n-int(self.short))).tobytes(), self.dropped


class Capture(unittest.TestCase):
    def setUp(self):
        self.sd = Driver()
        self.routes = mx1.discover(self.sd)

    def test_no_default_or_mix(self):
        self.assertEqual([(r.index, r.physical) for r in self.routes],
                         [(2, n) for n in range(1,7)] + [(1,3), (1,4)])

    def test_wasapi_second_channel_only(self):
        with patch("mx1.measure") as measure:
            mx1.take(self.sd, self.routes[-1])
        samples, rate = measure.call_args.args
        self.assertEqual(set(samples), {-.25})
        self.assertEqual(len(samples), 3*rate)
        self.assertEqual(self.sd.params["device"], 1)

    def test_asio_sixth_input(self):
        with patch("mx1.measure"):
            mx1.take(self.sd, self.routes[5])
        self.assertEqual(self.sd.params["extra_settings"], (5,))
        self.assertEqual(self.sd.params["channels"], 1)
        self.assertEqual(self.sd.reads, 144000)

    def test_incomplete_and_overflow(self):
        for attr in ("short", "dropped"):
            setattr(self.sd, attr, True)
            with self.assertRaisesRegex(Blocked, "interrupted"):
                mx1.take(self.sd, self.routes[0])
            setattr(self.sd, attr, False)

    def test_no_fallback_on_device_changes(self):
        for new in [device("MX-1", 18, 1, 44100), device("Microphone", 18, 1)]:
            self.sd.devices[2] = new
            with self.assertRaisesRegex(Blocked, "changed"):
                mx1.take(self.sd, self.routes[0])
        self.assertEqual(self.sd.reads, 0)

    def test_cancel_stops_driver_helper(self):
        event = threading.Event()
        event.set()
        with patch("mx1.subprocess.Popen") as spawn:
            with self.assertRaisesRegex(Blocked, "cancelled"):
                mx1.query(event, self.routes[1])
            spawn.return_value.__enter__.return_value.kill.assert_called_once()


class Feedback(unittest.TestCase):
    def test_refuse_invalid_instructions(self):
        for item in (review(cutoff=7), review(cutoff=1, decay=1, resonance=1),
                     review(cutoff=1.1), review(cutoff=True), review(pitch=2),
                     review(), review("closer", "keep"), review("baseline", "retake", cutoff=1),
                     review("baseline","keep",cutoff=1), review("baseline","other"),
                     review(cutoff=-2) | {"send":True}, review(cutoff=-2) | {"assessment":"x\nx"}):
            with self.subTest(data=item), self.assertRaises(Blocked):
                check_review(item, 1)
        for action in ("keep", "retake"):
            check_review(review("uncertain", action), 2)

    def test_http_only_sends_measurements(self):
        http = ThreadingHTTPServer(("127.0.0.1",0), FakeLM)
        self.addCleanup(http.server_close)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.shutdown)
        http.ids, http.reason, http.code = [DEFAULT_MODEL], "stop", 200
        http.content = json.dumps(review(cutoff=-4))
        c = ears.Comparison()
        c.add("private device label", DEMO, ears.simulate(DEMO))
        with patch.dict(os.environ, {"LM_STUDIO_API_TOKEN": "", "ROCKET_MODEL_ID": ""}):
            model, result = Studio(http.server_port).evaluate("Darker", c.evidence(DEMO))
        self.assertEqual(model, DEFAULT_MODEL)
        self.assertEqual(result, review(cutoff=-4))
        sent = json.loads(http.last["messages"][-1]["content"])
        self.assertEqual(sent, dict(goal="Darker", take=1, source="MX-1 measurements",
                          current=dict(controls=DEMO, measurements=ears.simulate(DEMO))))
        self.assertTrue(http.last["response_format"]["json_schema"]["strict"])

    def test_local_check_two_takes(self):
        replies = [(DEFAULT_MODEL, review(cutoff=-4)), (DEFAULT_MODEL, review("closer","keep"))]
        with patch("live.Studio.evaluate", side_effect=replies) as ask, patch("builtins.print"):
            live.check_listening()
        self.assertEqual(ask.call_count, 2)
        second = ask.call_args.args[1]
        self.assertEqual(second["previous"]["controls"]["cutoff"], 82)
        self.assertEqual(second["current"]["controls"]["cutoff"], 78)
        self.assertEqual(second["source"], "virtual estimates")

    def test_bad_model_fails_local_check(self):
        with patch("live.Studio.evaluate", return_value=(DEFAULT_MODEL, review(cutoff=4))), \
                patch("builtins.print"), self.assertRaises(Blocked):
            live.check_listening()


if __name__ == "__main__":
    unittest.main(verbosity=2)
