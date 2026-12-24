"""Direct USB Rocket only. Windows Multimedia API, loaded on explicit connection."""
import ctypes as c
import queue
import re
import sys
import time

from rocket import Blocked, capture

CALLBACK_FUNCTION = 0x00030000
MIM_DATA, MIM_ERROR, MIM_CLOSE, MIM_MOREDATA = 0x3C3, 0x3C5, 0x3C2, 0x3CC
UINT, DWORD, HANDLE, PTR = c.c_uint, c.c_uint32, c.c_void_p, c.c_size_t
ROCKET = re.compile(r"(?:\d+-\s*)?(?:waldorf\s+)?rocket(?:[ -]+(?:midi|in|out|\d+))*", re.I)


class InputCaps(c.Structure):
    _fields_ = [("mid", c.c_ushort), ("pid", c.c_ushort), ("version", DWORD),
                ("name", c.c_wchar * 32), ("support", DWORD)]


class OutputCaps(c.Structure):
    _fields_ = InputCaps._fields_[:-1] + [
        ("technology", c.c_ushort), ("voices", c.c_ushort), ("notes", c.c_ushort),
        ("channels", c.c_ushort), ("support", DWORD)]


def winmm():
    if sys.platform != "win32":
        raise Blocked("USB mode requires Windows. Virtual mode is available here.")
    mm = c.WinDLL("winmm.dll", winmode=0x800)  # system32 only
    for kind, caps in (("In", InputCaps), ("Out", OutputCaps)):
        prefix = "midi" + kind
        for suffix, args in {
            "GetNumDevs": [], "GetDevCapsW": [PTR, c.POINTER(caps), UINT],
            "Open": [c.POINTER(HANDLE), UINT, PTR, PTR, DWORD], "Close": [HANDLE],
            "GetID": [HANDLE, c.POINTER(UINT)],
        }.items():
            fn = getattr(mm, prefix + suffix)
            fn.argtypes = args
            fn.restype = UINT
    mm.midiInStart.argtypes = mm.midiInStop.argtypes = [HANDLE]
    mm.midiOutShortMsg.argtypes = [HANDLE, DWORD]
    return mm


def check(code, operation):
    if code:
        raise Blocked(f"{operation} failed (WinMM {code}). Close other Rocket apps and retry.")


def discover(mm):
    pair = []
    for kind, caps in (("In", InputCaps), ("Out", OutputCaps)):
        matches = []
        count = getattr(mm, "midi" + kind + "GetNumDevs")()
        query = getattr(mm, "midi" + kind + "GetDevCapsW")
        for index in range(count):
            info = caps()
            check(query(index, c.byref(info), c.sizeof(info)), "Read MIDI ports")
            name = info.name.strip()
            if ROCKET.fullmatch(name):
                matches.append((index, name))
        if len(matches) != 1:
            raise Blocked(f"Found {len(matches)} Rocket MIDI {kind} ports. "
                          "Use one named Rocket USB connection, not a shared MIDI interface.")
        pair.append(matches[0])
    return tuple(pair)


# Keep native callback wrappers alive until the corresponding input handle is closed.
_callbacks = set()


class RocketUSB:
    """Input first. Output opens only on a separately approved send."""
    def __init__(self, mm, pair):
        self.mm = mm
        self.pair = pair
        self.inp, self.out = HANDLE(), HANDLE()
        self.queue = queue.Queue(512)
        self.fault = False
        self.callback = None
        self.profile = None
        self.closed = False

    def _receive(self, _handle, kind, _instance, word, _ms):
        # No I/O or calls into WinMM from the callback. Ignore all non-CC traffic.
        if self.closed:
            return
        if kind in (MIM_ERROR, MIM_CLOSE, MIM_MOREDATA):
            self.fault = True
        elif kind == MIM_DATA and word & 0xF0 == 0xB0:
            try:
                self.queue.put_nowait((time.monotonic(), (word & 0xFFFFFF).to_bytes(3, "little")))
            except queue.Full:
                self.fault = True

    def verify(self):
        if self.closed or self.fault or discover(self.mm) != self.pair:
            raise Blocked("MIDI connection changed. Disconnect and capture again.")
        for kind, handle, expected in zip(("In", "Out"), (self.inp, self.out), self.pair):
            if handle.value:
                index = UINT()
                check(getattr(self.mm, "midi" + kind + "GetID")(handle, c.byref(index)), "Check port")
                if index.value != expected[0]:
                    raise Blocked("Rocket port moved. Reconnect.")

    def start(self):
        self.verify()
        fn_type = getattr(c, "WINFUNCTYPE", c.CFUNCTYPE)(None, HANDLE, UINT, PTR, PTR, PTR)
        self.callback = fn_type(self._receive)
        _callbacks.add(self)
        try:
            check(self.mm.midiInOpen(c.byref(self.inp), self.pair[0][0],
                                     c.cast(self.callback, HANDLE).value, 0,
                                     CALLBACK_FUNCTION), "Open Rocket input")
            self.verify()
            check(self.mm.midiInStart(self.inp), "Listen to Rocket")
        except Exception:
            self.close()
            raise

    def arm_profile(self, frames):
        self.verify()
        if not self.inp.value or self.profile is not None:
            raise Blocked("Reconnect before capturing another profile.")
        self.profile, values = capture(frames)
        return self.profile, values

    def read(self):
        if self.fault or self.closed:
            raise Blocked("MIDI input interrupted. Capture again.")
        packets = []
        while len(packets) < 512:
            try:
                packets.append(self.queue.get_nowait())
            except queue.Empty:
                break
        return packets

    def send(self, data):
        if not self.profile or not self.inp.value:
            raise Blocked("A verified settings capture is required.")
        self.profile.decode(data)
        self.verify()
        if not self.out.value:
            check(self.mm.midiOutOpen(c.byref(self.out), self.pair[1][0], 0, 0, 0),
                  "Open Rocket output")
            self.verify()
        if not self.queue.empty() or self.fault:
            raise Blocked("Incoming edit detected. Check the panel.")
        check(self.mm.midiOutShortMsg(self.out, int.from_bytes(data, "little")), "Send Rocket CC")

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.inp.value:
            self.mm.midiInStop(self.inp)
            code = self.mm.midiInClose(self.inp)
            if code == 0:
                _callbacks.discard(self)
        else:
            _callbacks.discard(self)
        if self.out.value:
            self.mm.midiOutClose(self.out)  # never reset, send All Notes Off, or change transport
