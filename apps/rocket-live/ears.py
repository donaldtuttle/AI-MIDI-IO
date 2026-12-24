"""Local measurements and take history. This module never plays or stores audio."""
import math
import statistics
from dataclasses import dataclass
from functools import lru_cache

from rocket import Blocked, check_patch

RATE_SET = (44100, 48000, 96000)
DURATION = 3
FIELDS = ("rms_dbfs", "peak_dbfs", "center_hz", "high_pct", "swing_db", "drop12_ms")


@lru_cache(maxsize=2)
def _plan(n):
    # Precompute a Hann window and a radix-2 FFT plan for the two frame sizes.
    window = [0.5 - 0.5 * math.cos(math.tau*i/(n-1)) for i in range(n)]
    order = [int(f"{i:0{n.bit_length()-1}b}"[::-1], 2) for i in range(n)]
    stages = []
    half = 1
    while half < n:
        stages.append([complex(math.cos(-math.pi*j/half), math.sin(-math.pi*j/half))
                       for j in range(half)])
        half *= 2
    return window, order, stages


def _power(frame):
    n = len(frame)
    window, order, stages = _plan(n)
    dc = sum(frame)/n
    a = [(frame[i]-dc)*window[i] for i in order]
    for phase in stages:
        half = len(phase)
        for base in range(0, n, half*2):
            for i, w in enumerate(phase, base):
                u, v = a[i], a[i+half]*w
                a[i], a[i+half] = u+v, u-v
    return [abs(v)**2 for v in a[:n//2]]


def _db(amp):
    return 20*math.log10(max(amp, 1e-8))


def _decay(levels, step):
    """Time from strongest frame to sustained 12 dB drop. Reject multiple onsets."""
    high = max(levels)
    onset = levels.index(high)
    if onset < 2 or min(levels[:onset]) > high-15:
        return None
    for i in range(onset+1, len(levels)-2):
        if max(levels[i:i+3]) <= high-12:
            if max(levels[i:]) > high-7:
                return None
            return round((i-onset)*step*1000)
    return None


def measure(samples, rate):
    """Three-second mono input. Equal weighting of active frames for spectral metrics."""
    if rate not in RATE_SET or len(samples) != rate*DURATION:
        raise Blocked("Incomplete take or unsupported rate. Capture again.")
    if not all(math.isfinite(x) for x in samples):
        raise Blocked("Invalid samples. Check the driver.")
    peak = max(map(abs, samples))
    if peak >= .995:
        raise Blocked("Near digital clipping. Lower the MX-1 input gain and retake.")
    dc = sum(samples)/len(samples)
    if abs(dc) > .05:
        raise Blocked("High DC offset. Check the input.")
    n = 2048 if rate == 96000 else 1024
    starts = range(0, len(samples)-n+1, n)
    energies = [sum((x-dc)**2 for x in samples[i:i+n])/n for i in starts]
    levels = [_db(math.sqrt(power)) for power in energies]
    gate = max(-54, max(levels)-30)
    active = [i for i, level in enumerate(levels) if level >= gate]
    if max(levels) < -48 or len(active)*n/rate < .20:
        raise Blocked("Too little signal. Check the selected input and play for longer.")
    hz = rate/n
    lo, cut, end = math.ceil(40/hz), math.ceil(2000/hz), int(12000/hz)+1
    centers, highs = [], []
    for i in active:
        spectrum = _power(samples[i*n:(i+1)*n])
        total = sum(spectrum[lo:end])
        if total < 1e-7:
            continue
        centers.append(sum(j*spectrum[j] for j in range(lo, end))*hz/total)
        highs.append(100*sum(spectrum[cut:end])/total)
    if len(centers) < len(active)*.75:
        raise Blocked("Insufficient in-band signal. Verify the Rocket input.")
    ordered = sorted(levels[i] for i in active)
    swing = ordered[int(.9*(len(ordered)-1))]-ordered[int(.1*(len(ordered)-1))]
    return dict(rms_dbfs=round(_db(math.sqrt(sum(energies)/len(energies))), 1),
                peak_dbfs=round(_db(peak), 1),
                center_hz=round(statistics.median(centers)),
                high_pct=round(statistics.median(highs), 2),
                swing_db=round(swing, 1), drop12_ms=_decay(levels, n/rate))


def simulate(patch):
    """An illustrative numeric fixture only. No sound is synthesized."""
    check_patch(patch)
    return dict(rms_dbfs=-22.0, peak_dbfs=-10.0,
                center_hz=round(180 + patch["cutoff"]*13 + patch["env_mod"]*2),
                high_pct=round(patch["cutoff"]**2/410, 2),
                swing_db=round(patch["lfo_depth"]/9, 1),
                drop12_ms=round(65 + 5*patch["decay"]))


def validate_metrics(metrics):
    bounds = ((-110, 0), (-100, 0), (40, 12000), (0, 100), (0, 100), (1, 3000))
    if type(metrics) is not dict or set(metrics) != set(FIELDS):
        raise Blocked("Incomplete measurements.")
    for key, (low, high) in zip(FIELDS, bounds):
        value = metrics[key]
        if key == "drop12_ms" and value is None:
            continue
        if type(value) not in (int, float) or not low <= value <= high:
            raise Blocked("Invalid measurement.")
    if metrics["rms_dbfs"] > metrics["peak_dbfs"] or metrics["peak_dbfs"] >= 0:
        raise Blocked("Bad signal level. Capture again.")


@dataclass(frozen=True)
class Take:
    patch: dict
    metrics: dict

    def data(self):
        return {"controls": self.patch.copy(), "measurements": self.metrics.copy()}


class Comparison:
    """Holds only measurements for the original, preceding and current takes."""
    def __init__(self):
        self.baseline = self.previous = self.current = None
        self.source = None
        self.count = 0
        self.fresh = False

    def add(self, source, patch, metrics):
        check_patch(patch)
        validate_metrics(metrics)
        if self.source is not None and self.source != source:
            raise Blocked("Audio source changed. Start a new comparison.")
        self.source = source
        self.previous, self.current = self.current, Take(patch.copy(), metrics.copy())
        self.count += 1
        if self.baseline is None:
            self.baseline = self.current
        self.fresh = True

    def evidence(self, patch):
        if not self.current or not self.fresh or self.current.patch != patch:
            raise Blocked("Capture the current settings before evaluating.")
        data = {"source": "virtual estimates" if self.source == "virtual" else "MX-1 measurements",
                "take": self.count, "current": self.current.data()}
        if self.previous:
            data["previous"] = self.previous.data()
            if self.count > 2:
                data["baseline"] = self.baseline.data()
        return data
