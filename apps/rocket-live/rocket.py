"""Waldorf Rocket patch controls. No note path, transport, Thru, or MIDI files."""
from dataclasses import dataclass
from typing import Callable

# Waldorf Rocket User's Manual, MIDI Controller Numbers, standard / alternative.
# This is documentation, not a list of things the AI may change.
MAP = {
    "wave": (70, 33), "tune": (79, 29), "shape": (31, 31),
    "cutoff": (74, 69), "resonance": (71, 70), "env_mod": (73, 73),
    "keytrack": (83, 72), "lfo_speed": (76, 16), "lfo_depth": (77, 50),
    "lfo_shape": (78, 15), "vibrato_lfo": (80, 18), "lfo_target": (18, 80),
    "decay": (75, 102), "sustain": (103, 103), "release": (72, 106),
    "glide": (5, 5), "arp_tempo": (14, 14), "arp_range": (12, 12),
    "arp_direction": (13, 13),
}
LABELS = {"cutoff": "Cutoff", "resonance": "Resonance", "env_mod": "Env mod",
          "decay": "Decay", "lfo_speed": "LFO speed", "lfo_depth": "LFO depth"}
KEYS = tuple(LABELS)
NAMES = ("Standard", "Alternate")
DEMO = dict(zip(KEYS, (82, 32, 58, 65, 39, 24)))
MAX_STEP = 12
MAX_RESONANCE = 96


class Blocked(ValueError):
    """An operation could not be verified. No message should be guessed."""


def exact_int(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def controls(mapping):
    if not exact_int(mapping, 0, 1):
        raise Blocked("Unknown CC map.")
    return {key: MAP[key][mapping] for key in KEYS}


def check_patch(values):
    if (type(values) is not dict or set(values) != set(KEYS)
            or not all(exact_int(v, 0, 127) for v in values.values())):
        raise Blocked("Expected all six controls as integers from 0 to 127.")


def validate_deltas(changes):
    if (type(changes) is not dict or set(changes) != set(KEYS)
            or not all(exact_int(v, -MAX_STEP, MAX_STEP) for v in changes.values())):
        raise Blocked("Invalid model change. Expected exactly six integer offsets in ±12.")
    if sum(bool(v) for v in changes.values()) > 3:
        raise Blocked("Too many changes. Request up to three controls at once.")
    return changes


def adjusted(values, changes):
    check_patch(values)
    validate_deltas(changes)
    out = values.copy()
    for key in KEYS:
        upper = max(values[key], MAX_RESONANCE) if key == "resonance" else 127
        out[key] = min(upper, max(0, values[key] + changes[key]))
    if out == values:
        raise Blocked("No change within the limits. Try a different request.")
    return out


@dataclass(frozen=True)
class Profile:
    channel: int  # human numbering
    mapping: int

    def __post_init__(self):
        if not exact_int(self.channel, 1, 16):
            raise Blocked("Invalid channel.")
        controls(self.mapping)

    @property
    def ccs(self):
        return controls(self.mapping)

    @property
    def status(self):
        return 0xB0 + self.channel - 1

    def packet(self, key, value):
        if key not in KEYS or not exact_int(value, 0, 127):
            raise Blocked("Disallowed parameter or value.")
        return bytes((self.status, self.ccs[key], value))

    def decode(self, packet):
        if (type(packet) is not bytes or len(packet) != 3 or packet[0] != self.status
                or packet[2] > 127):
            raise Blocked("Only CC messages on the captured channel are permitted.")
        for key, cc in self.ccs.items():
            if cc == packet[1]:
                return key, packet[2]
        raise Blocked("Controller outside Rocket allowlist.")


def capture(packets):
    """Classify a single short Launch burst, never merge channels or dumps."""
    values = {}
    channel = None
    for data in packets:
        if type(data) is not bytes or len(data) != 3 or data[0] & 0xF0 != 0xB0:
            continue  # start/stop, active sensing, notes, clock etc. are never routed
        status, number, value = data
        if number > 127 or value > 127:
            raise Blocked("Bad CC data. Capture again.")
        if channel is None:
            channel = 1 + (status & 15)
        if channel != 1 + (status & 15):
            raise Blocked("More than one MIDI channel. Isolate the Rocket USB input.")
        if number in values and values[number] != value:
            raise Blocked("Settings moved during capture. Hold Launch again.")
        values[number] = value
    matches = [m for m in (0, 1) if set(controls(m).values()) <= values.keys()]
    if len(matches) != 1:
        raise Blocked("No unique Rocket map. Hold Launch for one second and release.")
    profile = Profile(channel, matches[0])
    # Both sets have non-overlapping signature CCs. Reject a mixed or partial second map.
    foreign = {pair[1-profile.mapping] for pair in MAP.values()} - {
        pair[profile.mapping] for pair in MAP.values()}
    if foreign & values.keys():
        raise Blocked("Mixed Rocket maps. Capture one isolated settings dump.")
    return profile, {key: values[cc] for key, cc in profile.ccs.items()}


class VirtualRocket:
    def __init__(self, profile=Profile(1, 0)):
        self.profile = profile
        self.values = DEMO.copy()
        self.sent = []

    def dump(self):
        return [self.profile.packet(k, v) for k, v in self.values.items()]

    def send(self, data):
        key, value = self.profile.decode(data)
        self.values[key] = value
        self.sent.append(data)


class Session:
    """A preview is valid only until the next edit. No automatic retries."""
    def __init__(self, profile: Profile, values: dict, output: Callable[[bytes], None]):
        check_patch(values)
        self.profile = profile
        self.values = values.copy()
        self.baseline = values.copy()
        self.output = output
        self.revision = 0
        self.previous = None
        self.pending = None
        self.active = True

    def cancel(self):
        self.pending = None
        self.revision += 1

    def close(self):
        self.cancel()
        self.active = False

    def observe(self, data):
        """A physical knob always wins over an older model proposal."""
        if not self.active or not data or data[0] & 0xF0 != 0xB0:
            return False
        if data[0] != self.profile.status:
            self.close()
            raise Blocked("Rocket channel changed. Capture again.")
        if data[1] not in self.profile.ccs.values():
            # Changes to other panel settings also invalidate the model context.
            self.previous = None
            self.cancel()
            return True
        key, value = self.profile.decode(data)
        if self.values[key] == value:
            return False
        self.values[key] = value
        self.previous = None
        self.cancel()
        return True

    def preview(self, changes, revision):
        if not self.active or self.revision != revision:
            raise Blocked("Stale request. Preview again.")
        self.cancel()
        self.pending = adjusted(self.values, changes)

    def recall(self, original=False):
        self.cancel()
        source = self.baseline if original else self.previous
        if not self.active or source is None or source == self.values:
            raise Blocked("Nothing to restore.")
        self.pending = source.copy()

    def packets(self):
        if not self.active or self.pending is None:
            return []
        check_patch(self.pending)
        return [self.profile.packet(k, self.pending[k]) for k in KEYS
                if self.values[k] != self.pending[k]]

    def apply(self):
        packets = self.packets()
        if not packets:
            raise Blocked("Preview a change first.")
        target = self.pending
        self.cancel()
        try:
            for packet in packets:
                self.profile.decode(packet)
                self.output(packet)
        except Exception as exc:
            self.close()
            raise Blocked(f"Send interrupted. Some edits may have reached the Rocket. "
                          f"Reconnect and capture again. {exc}") from exc
        self.previous = self.values
        self.values = target.copy()
        return packets
