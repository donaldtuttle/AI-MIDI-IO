"""Input-only MX-1 capture in a short-lived process. Only metrics leave this process."""
from array import array
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from ears import DURATION, RATE_SET, measure, validate_metrics
from rocket import Blocked


@dataclass(frozen=True)
class Source:
    index: int
    label: str
    api: str
    count: int
    slot: int       # zero-based index in this endpoint
    physical: int   # one-based jack on MX-1
    rate: int

    @property
    def title(self):
        return f"IN {self.physical}   /   {self.api}   /   {self.rate} Hz   /   {self.label} [{self.index}]"


def discover(sd):
    routes = []
    for index, device in enumerate(sd.query_devices()):
        name = device["name"]
        if not re.search(r"\bMX[- ]?1\b", name, re.I):
            continue
        if re.search(r"\b(?:mix|loopback|monitor|digital|microphone|mic|master)\b", name, re.I):
            continue
        count = device["max_input_channels"]
        if count not in (2, 18):
            continue
        api = sd.query_hostapis(device["hostapi"])["name"]
        if api not in ("ASIO", "Windows WASAPI", "MME", "Windows DirectSound"):
            continue
        rate = int(round(device["default_samplerate"]))
        if rate not in RATE_SET:
            continue
        if count == 18:
            channels = range(1, 7)
        else:
            if re.search(r"\b(?:usb\s*\d|pc\b|return\b|out\b|speaker\w*)", name, re.I):
                continue
            pairs = re.findall(r"(?<!\d)([135])\s*[-/&+]\s*([246])(?!\d)", name)
            if len(pairs) != 1 or int(pairs[0][1]) != int(pairs[0][0])+1:
                continue
            channels = list(map(int, pairs[0]))
        for slot, physical in enumerate(channels):
            routes.append(Source(index, name, api, count, slot, physical, rate))
    return sorted(routes, key=lambda s: (s.api != "ASIO", s.api != "Windows WASAPI",
                                         s.index, s.physical))


def take(sd, source):
    if source not in discover(sd):
        raise Blocked("MX-1 port or sample rate changed. Select the input again.")
    channels, slot = source.count, source.slot
    kwargs = {}
    if source.api == "ASIO":
        kwargs["extra_settings"] = sd.AsioSettings(channel_selectors=[slot])
        channels, slot = 1, 0
    args = dict(device=source.index, samplerate=source.rate, channels=channels,
                dtype="float32", **kwargs)
    sd.check_input_settings(**args)
    mono = array("f")
    remaining = source.rate * DURATION
    with sd.RawInputStream(**args, latency="high") as stream:
        if abs(stream.samplerate-source.rate) > .5 or stream.channels != channels:
            raise Blocked("Unexpected audio format. Check the MX-1 driver.")
        while remaining:
            n = min(4096, remaining)
            raw, dropped = stream.read(n)
            if dropped or len(raw) != 4*channels*n:
                raise Blocked("Audio interrupted. Close other audio apps and recapture.")
            block = array("f")
            block.frombytes(raw)
            mono.extend(block[slot::channels])
            remaining -= n
    return measure(mono, source.rate)


def _backend():
    # Only this child imports the audio driver. Prefer the bundled Windows ASIO DLL.
    if os.getenv("ROCKET_NO_ASIO") == "1":
        os.environ.pop("SD_ENABLE_ASIO", None)
    elif sys.platform == "win32":
        os.environ["SD_ENABLE_ASIO"] = "1"
    try:
        import sounddevice as sd
    except (ImportError, OSError) as exc:
        raise Blocked("Run Setup-MX1.cmd once and restart with Start-Live.cmd.") from exc
    return sd


def _child(args):
    sd = _backend()
    if args == ["scan"]:
        return [asdict(item) for item in discover(sd)]
    if len(args) == 2 and args[0] == "take":
        return take(sd, Source(**json.loads(args[1])))
    raise Blocked("Expected a scan or an explicitly selected MX-1 jack.")


def query(cancel, source=None):
    """Keep audio SDK and potential driver stalls outside Tk and MIDI input."""
    task = ["scan"] if source is None else ["take", json.dumps(asdict(source))]
    command = [sys.executable, "-B", str(Path(__file__).resolve()), *task]
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, creationflags=getattr(
                              subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        deadline = time.monotonic() + 18
        while True:
            if cancel.is_set() or time.monotonic() > deadline:
                proc.kill()
                proc.communicate()
                raise Blocked("Audio capture cancelled or timed out. Check the MX-1 driver.")
            try:
                raw, _ = proc.communicate(timeout=.1)
                break
            except subprocess.TimeoutExpired:
                continue
    try:
        result = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise Blocked("Audio driver failed. Check the MX-1 driver or try ROCKET_NO_ASIO=1.") from exc
    if proc.returncode or "error" in result:
        raise Blocked(result.get("error", "MX-1 helper failed."))
    if source is None:
        items = [Source(**item) for item in result["data"]]
        if not items:
            raise Blocked("No isolated MX-1 inputs. Check the Roland driver and USB connection.")
        return items
    validate_metrics(result["data"])
    return result["data"]


if __name__ == "__main__":
    try:
        print(json.dumps({"data": _child(sys.argv[1:])}, allow_nan=False))
    except Exception as exc:
        print(json.dumps({"error": str(exc)[:190]}))
        sys.exit(1)
