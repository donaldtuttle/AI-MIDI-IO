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

    def test_check_model_command(self):
        result = subprocess.run([sys.executable, "-B", str(Path(live.__file__)), "--check-model"],
                                capture_output=True, text=True, timeout=8)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS:", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
