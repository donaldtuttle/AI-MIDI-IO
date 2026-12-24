"""Optional desktop integration checks, using a test window and mock devices."""
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import live
import ears
import mx1
from test_ears import review
from test_live import FakeLM, FakeWinMM, DELTA, fixture
from studio import DEFAULT_MODEL


class Window(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.desk = live.Desk(self.root)
        self.addCleanup(self.desk.quit)
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.root.update()
        self.mm = FakeWinMM()
        mm_patch = patch("ports.winmm", return_value=self.mm)
        self.mock_mm = mm_patch.start()
        self.addCleanup(mm_patch.stop)
        ok = patch.object(self.desk.box, "askokcancel", return_value=True)
        ok.start()
        self.addCleanup(ok.stop)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeLM)
        self.server.ids = [DEFAULT_MODEL]
        self.server.code, self.server.reason, self.server.content = 200, "stop", json.dumps(DELTA)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        env = patch.dict(os.environ, {"LM_STUDIO_PORT": str(self.server.server_port),
                                      "LM_STUDIO_API_TOKEN":"", "ROCKET_MODEL_ID":""})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def wait(self, condition):
        until = time.monotonic() + 3
        while not condition() and time.monotonic() < until:
            self.root.update()
            time.sleep(.01)
        self.assertTrue(condition(), self.desk.status["text"])

    def done(self):
        self.wait(lambda: self.desk.job is None)

    def attach(self):
        d = self.desk
        d.link.invoke()
        for data in fixture(1, 6):
            d.usb.callback(None, live.ports.MIM_DATA, 0, int.from_bytes(data, "little"), 0)
        self.wait(lambda: d.session is not None)
        route = mx1.Source(4, "MX-1", "ASIO", 18, 2, 3, 48000)
        with patch("mx1.query", return_value=[route]):
            d.listen.select.invoke()
            self.done()
            dialog, = [w for w in self.root.winfo_children() if isinstance(w, d.tk.Toplevel)]
            widgets = dialog.winfo_children()
            box, = [w for w in widgets if isinstance(w, d.tk.Listbox)]
            choose, = [w for w in widgets if isinstance(w, d.tk.Button)]
            self.assertFalse(box.curselection())
            box.selection_set(0)
            choose.invoke()
        self.assertEqual(d.listen.source, route)

    def test_evaluate_apply_compare_keep(self):
        d = self.desk
        with patch("mx1.query", side_effect=AssertionError("virtual opened audio")) as capture:
            d.listen.capture.invoke()
            self.done()
            self.server.content = json.dumps(review(cutoff=-5, decay=-4))
            d.ask.invoke()
            self.done()
            self.assertEqual(d.session.pending["cutoff"], 77)
            self.assertEqual(d.sim.sent, [])
            d.send.invoke()
            self.assertEqual(len(d.sim.sent), 2)
            self.assertEqual(str(d.ask["state"]), "disabled")
            d.listen.capture.invoke()
            self.done()
            self.server.content = json.dumps(review("closer", "keep"))
            d.ask.invoke()
            self.done()
            self.assertIsNone(d.session.pending)
            self.assertIn("Closer", d.listen.review)
            self.assertLess(d.listen.samples.current.metrics["center_hz"],
                            d.listen.samples.baseline.metrics["center_hz"])
            self.assertEqual(json.loads(self.server.last["messages"][1]["content"])["take"], 2)
            self.assertEqual(len(d.sim.sent), 2)
            d.listen.clear.invoke()
            self.assertIsNone(d.listen.samples.current)
            self.assertEqual(d.session.values["cutoff"], 77)
            capture.assert_not_called()
            self.mock_mm.assert_not_called()

    def test_mock_mx1_keeps_control_with_user(self):
        d = self.desk
        self.attach()
        with patch("mx1.query", return_value=ears.simulate(d.session.values)) as capture:
            d.listen.capture.invoke()
            self.done()
            self.assertEqual(capture.call_args.args[1].physical, 3)
            self.server.content = json.dumps(review(cutoff=-4))
            d.ask.invoke()
            self.done()
            self.assertEqual(self.mm.frames, [])
            with patch.object(d.box, "askokcancel", return_value=False):
                d.send.invoke()
                self.assertEqual(self.mm.frames, [])
            d.send.invoke()
            self.assertEqual(self.mm.frames, [bytes([181,69,26])])
            d.listen.capture.invoke()
            self.done()
            self.server.content = json.dumps(review("uncertain","retake"))
            d.ask.invoke()
            self.done()
            self.assertIn("another measurement", d.status["text"])
            self.assertIsNone(d.session.pending)
            self.assertEqual(len(self.mm.frames), 1)
        d.link.invoke()
        self.assertIsNone(d.listen.samples.current)
        self.assertIsNone(d.listen.source)

    def test_manual_edit_supersedes_audio_review(self):
        d = self.desk
        self.attach()
        with patch("mx1.query", return_value=ears.simulate(d.session.values)):
            d.listen.capture.invoke()
            self.done()
        resume = threading.Event()
        def slow(*args):
            resume.wait(2)
            return DEFAULT_MODEL, review(cutoff=-4)
        with patch("listen_panel.Studio.evaluate", side_effect=slow):
            d.ask.invoke()
            d.usb.callback(None, live.ports.MIM_DATA, 0, 0x1445B5, 0)
            self.done()
            resume.set()
            time.sleep(.1)
            self.root.update()
        self.assertFalse(d.listen.samples.fresh)
        self.assertIsNone(d.session.pending)
        self.assertEqual(self.mm.frames, [])

    def test_capture_error_discards_pending_edit(self):
        d = self.desk
        self.attach()
        with patch("mx1.query", return_value=ears.simulate(d.session.values)):
            d.listen.capture.invoke()
            self.done()
        self.server.content = json.dumps(review(cutoff=-3))
        d.ask.invoke()
        self.done()
        self.assertIsNotNone(d.session.pending)
        with patch("mx1.query", side_effect=live.Blocked("Audio interrupted")):
            d.listen.capture.invoke()
            self.done()
        self.assertIn("interrupted", d.status["text"])
        self.assertFalse(d.listen.samples.fresh)
        self.assertIsNone(d.session.pending)
        self.assertEqual(self.mm.frames, [])

    def test_desktop_virtual_loop(self):
        d = self.desk
        d.example.invoke()
        d.send.invoke()
        self.assertEqual(d.sim.values["cutoff"], 72)
        d.undo.invoke()
        d.send.invoke()
        self.assertEqual(d.sim.values, live.DEMO)
        d.ask.invoke()
        self.wait(lambda: d.job is None)
        self.assertEqual(d.session.pending["cutoff"], 74)
        d.send.invoke()
        self.assertEqual(d.sim.values["cutoff"], 74)
        d.reset.invoke()
        d.send.invoke()
        self.assertEqual(d.sim.values, live.DEMO)
        self.mock_mm.assert_not_called()

    def test_mock_usb_flow(self):
        d = self.desk
        d.link.invoke()
        self.assertIsNone(d.session)
        self.assertEqual(self.mm.calls, [("in", 1)])
        for data in fixture(1, 6):
            d.usb.callback(None, live.ports.MIM_DATA, 0, int.from_bytes(data, "little"), 0)
        self.wait(lambda: d.session is not None)
        d.ask.invoke()
        self.wait(lambda: d.job is None)
        self.assertEqual(self.mm.frames, [])
        d.send.invoke()
        self.assertEqual(self.mm.frames, [bytes([181,69,22]), bytes([181,102,29])])
        d.undo.invoke()
        d.usb.callback(None, live.ports.MIM_DATA, 0, 0x1445B5, 0)
        d.send.invoke()
        self.assertEqual(len(self.mm.frames), 2)
        self.assertIsNone(d.session.pending)
        d.link.invoke()
        self.assertIsNone(d.usb)

    def test_stop_discards_reply(self):
        d = self.desk
        d.ask.invoke()
        d.stop_btn.invoke()
        time.sleep(.12)
        self.root.update()
        self.assertIsNone(d.session.pending)
        self.assertFalse(d.sim.sent)

    def test_check_listening_command(self):
        original = FakeLM.do_POST
        def post(handler):
            n = getattr(self.server, "index", 0)
            self.server.content = json.dumps([review(cutoff=-4), review("closer","keep")][n])
            self.server.index = n+1
            original(handler)
        with patch.object(FakeLM, "do_POST", post):
            result = subprocess.run([sys.executable, "-B", str(Path(live.__file__)),
                                     "--check-listening"], capture_output=True, text=True, timeout=8)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.server.index, 2)
        self.assertIn("PASS: two simulated takes", result.stdout)

    def test_check_model_command(self):
        result = subprocess.run([sys.executable, "-B", str(Path(live.__file__)), "--check-model"],
                                capture_output=True, text=True, timeout=8)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS:", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
