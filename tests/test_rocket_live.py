"""Run Live's stand-alone offline tests, without loading any desktop libraries."""
from pathlib import Path
import subprocess
import sys
import unittest


class RocketLive(unittest.TestCase):
    def test_virtual_rig(self):
        app = Path(__file__).resolve().parents[1] / "apps" / "rocket-live"
        result = subprocess.run([sys.executable, "-B", "-m", "unittest", "test_live", "test_ears"], cwd=app,
                                text=True, capture_output=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_snapshot_roundtrip_with_existing_engine(self):
        """Control values only at one tick. No notes, playback or MIDI ports."""
        import importlib.util
        import tempfile
        import mido
        from ai_midi_io.composition import scheduled_track
        from ai_midi_io.validation import validate_midi

        path = Path(__file__).resolve().parents[1] / "apps" / "rocket-live" / "rocket.py"
        spec = importlib.util.spec_from_file_location("test_rocket_profile", path)
        rocket = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rocket)
        with tempfile.TemporaryDirectory() as folder:
            saved = Path(folder) / "cc-check.mid"
            for mapping in (0, 1):
                device = rocket.VirtualRocket(rocket.Profile(3, mapping))
                snapshot = device.dump()
                file = mido.MidiFile(type=0, ticks_per_beat=480)
                file.tracks.append(scheduled_track(
                    [(0, mido.Message.from_bytes(packet)) for packet in snapshot], 0))
                file.save(saved)
                report = validate_midi(saved, expected_musical_tracks=0, expected_end_tick=0)
                self.assertEqual(report["total_notes"], 0)
                replay = [bytes(msg.bytes()) for msg in mido.MidiFile(saved).tracks[0]
                          if not msg.is_meta]
                self.assertEqual(replay, snapshot)
                self.assertEqual(rocket.capture(replay), (device.profile, device.values))
