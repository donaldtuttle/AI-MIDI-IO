"""AI MIDI IO Live • Rocket. Run with Python 3.10+."""
import argparse
import queue
import sys
import threading
import time

import ports
import ears
from listen_panel import ListenPanel
from rocket import DEMO, KEYS, LABELS, NAMES, Blocked, Profile, Session, VirtualRocket, capture
from studio import Studio

EXAMPLE = "Make it darker with a shorter decay. Leave resonance alone."
SAMPLE = dict.fromkeys(KEYS, 0) | {"cutoff": -10, "decay": -6}


def preflight():
    for mapping in (0, 1):
        for ch in range(1, 17):
            device = VirtualRocket(Profile(ch, mapping))
            p, values = capture(device.dump())
            session = Session(p, values, device.send)
            session.preview(SAMPLE, session.revision)
            if device.sent or p != device.profile:
                raise Blocked("Virtual preview failed.")
            session.apply()
            if device.values != DEMO | {"cutoff": 72, "decay": 59}:
                raise Blocked("Virtual controls failed.")
            session.recall()
            session.apply()
            if device.values != DEMO or len(device.sent) != 4:
                raise Blocked("Virtual restore failed.")
    return "Virtual check passed: 2 maps x 16 channels"


BG, CARD, PANEL, TEXT = "#101515", "#1a2121", "#222c2c", "#eff4ed"
SOFT, DIM, LIME, GOLD, ALERT = "#b4c3c0", "#92aaa7", "#c0f57e", "#ffc885", "#ff9785"
UI = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
MONO = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"


class Desk:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import messagebox
        self.tk, self.box = tk, messagebox
        self.root = root
        self.session = self.usb = self.job = None
        self.results = queue.SimpleQueue()
        self.display = []
        self.root.title("AI MIDI IO Live   /   Waldorf Rocket")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.bind("<Escape>", lambda e: self.stop())
        self.last_verify = 0
        self.build()
        self.virtual()
        self.timer = root.after(32, self.loop)

    def row(self, parent, bg=BG, **pack):
        frame = self.tk.Frame(parent, bg=bg)
        frame.pack(fill="x", **pack)
        return frame

    def label(self, parent, text, color=TEXT, size=10, bold=False, mono=False, **pack):
        el = self.tk.Label(parent, text=text, bg=parent["bg"], fg=color,
                           font=(MONO if mono else UI, size, "bold" if bold else "normal"),
                           anchor="w", bd=0, highlightthickness=0)
        el.pack(**pack)
        return el

    def button(self, parent, text, action, color=PANEL, **pack):
        el = self.tk.Button(parent, text=text, command=self.guard(action),
                            font=(UI, 10, "bold"), bd=0, highlightthickness=0, cursor="hand2",
                            padx=14, pady=8, bg=color, fg=BG if color == LIME else TEXT,
                            disabledforeground="#71817f", activebackground=SOFT,
                            activeforeground=BG, relief="flat")
        el.pack(**pack)
        return el

    def build(self):
        top = self.row(self.root, padx=24, pady=(12, 9))
        self.label(top, "AI MIDI IO", size=16, bold=True, side="left")
        self.label(top, "  LIVE", LIME, 16, True, side="left")
        self.link = self.button(top, "Connect Rocket USB", self.connect, side="right")
        self.mode = self.label(top, "", LIME, 10, True, True, side="right", padx=16)
        group = self.row(self.root, CARD, padx=24)
        head = self.row(group, CARD, padx=18, pady=(9, 1))
        self.label(head, "Waldorf Rocket", size=15, bold=True, side="left")
        self.route = self.label(head, "", SOFT, 10, mono=True, side="right")
        frame = self.row(group, CARD, padx=8, pady=(2, 5))
        for key in KEYS:
            col = self.tk.Frame(frame, bg=CARD)
            col.pack(side="left", expand=True, fill="both")
            self.label(col, LABELS[key], TEXT, 10, True, pady=(3, 0))
            canvas = self.tk.Canvas(col, bg=CARD, width=116, height=102,
                                    bd=0, highlightthickness=0)
            canvas.pack(expand=True, fill="x")
            cap = self.label(col, "", DIM, 10, mono=True, pady=(0, 5))
            self.display.append((key, canvas, cap))
            canvas.bind("<Configure>", lambda e: self.dials())
        foot = self.row(group, PANEL, padx=0)
        self.label(foot, "MX-1   /   Clock master", SOFT, 10, side="left", padx=18, pady=9)
        self.label(foot, "Circuit   /   Controller", SOFT, 10, side="left")
        self.label(foot, "CC only    ·    Thru off    ·    Clock out off", LIME, 9,
                   mono=True, side="right", padx=18)
        self.listen = ListenPanel(self, (CARD, LIME, SOFT, DIM))
        area = self.row(self.root, padx=24, pady=(10, 0))
        self.label(area, "Describe the change", TEXT, 12, True, side="left")
        self.model_label = self.label(area, "LM Studio   /   GPT-OSS 20B", DIM, 10,
                                      mono=True, side="right")
        entry = self.row(self.root, PANEL, padx=24, pady=(9, 10))
        self.ask = self.button(entry, "Ask GPT-OSS", self.request, LIME, side="right", fill="y")
        self.prompt = self.tk.Entry(entry, bg=PANEL, fg=TEXT, insertbackground=LIME,
                                    font=(UI, 11), bd=0, highlightthickness=0)
        self.prompt.pack(side="left", fill="x", expand=True, padx=14, pady=14)
        self.prompt.insert(0, EXAMPLE)
        self.prompt.bind("<Return>", self.guard(self.request))
        self.prompt.bind("<KeyRelease>", self.edited)
        bar = self.row(self.root, padx=24)
        self.example = self.button(bar, "Offline example", self.demo, side="left")
        self.undo = self.button(bar, "Undo last edit", lambda: self.restore(False),
                                side="left", padx=(8, 8))
        self.reset = self.button(bar, "Original settings", lambda: self.restore(True), side="left")
        self.send = self.button(bar, "Apply", self.apply, side="right")
        self.stop_btn = self.button(bar, "Cancel  /  Esc", self.stop, side="right", padx=8)
        log = self.tk.Frame(self.root, bg=CARD)
        log.pack(padx=24, pady=(10,12), fill="both", expand=True)
        self.status = self.label(log, "", LIME, 10, True, fill="x", padx=15, pady=(13, 4))
        self.detail = self.label(log, "", SOFT, 10, mono=True, fill="x", padx=15, pady=(0, 11))
        log.bind("<Configure>", lambda e: [w.configure(wraplength=max(300, e.width-36),
                 justify="left") for w in (self.status, self.detail)])
        self.root.update_idletasks()
        self.root.minsize(max(930, self.root.winfo_reqwidth()+18), self.root.winfo_reqheight()+24)
        self.root.resizable(True, True)

    def guard(self, action):
        def run(*_):
            try:
                action()
            except Exception as exc:
                if self.usb and (not self.session or not self.session.active):
                    self.virtual()
                self.say(str(exc), "Check the settings before retrying.", ALERT)
                self.refresh()
        return run

    def say(self, text, detail="", color=LIME):
        self.status.configure(text=text, fg=color)
        self.detail.configure(text=detail)

    def dials(self):
        s = self.session
        for key, canvas, cap in self.display:
            canvas.delete("all")
            x, y = canvas.winfo_width()/2, 51
            value = s.values[key] if s else None
            new = s.pending[key] if s and s.pending else value
            different = new != value
            color = GOLD if different else LIME
            box = (x-35, y-35, x+35, y+35)
            canvas.create_arc(*box, start=230, extent=-280, style="arc", width=6, outline="#354541")
            if s:
                for v, shade in ((value, LIME), (new, color)) if different else [(value, color)]:
                    if v:
                        canvas.create_arc(*box, start=230, extent=-280*v/127, style="arc",
                                          width=6, outline=shade)
            canvas.create_text(x, y, text=str(new) if s else "–", fill=color if different else TEXT,
                               font=(MONO, 17, "bold"))
            tag = f"CC {s.profile.ccs[key]}" if s else "Waiting"
            if different:
                tag = f"{value} → {new}"
            cap.configure(text=tag, fg=color if different else DIM)

    def refresh(self):
        s = self.session
        ready = bool(s and s.active and not self.job)
        self.mode.configure(text="●  USB ROCKET" if self.usb else "●  VIRTUAL",
                            fg=GOLD if self.usb else LIME)
        self.link.configure(text="Disconnect USB" if self.usb else "Connect Rocket USB")
        self.route.configure(text=f"{NAMES[s.profile.mapping]} map   /   Channel {s.profile.channel}"
                             if s else "Read only   /   Waiting for Launch")
        armed = ready and bool(s.pending)
        self.send.configure(text="Apply to Rocket" if self.usb else "Apply virtually",
                            bg=GOLD if armed else PANEL, fg=BG if armed else TEXT)
        def enable(button, yes):
            button.configure(state="normal" if yes else "disabled")
        enable(self.send, armed)
        enable(self.ask, ready)
        enable(self.example, ready and not self.usb)
        enable(self.undo, ready and s.previous is not None)
        enable(self.reset, ready and s.baseline != s.values)
        self.listen.refresh(ready)
        self.dials()

    def cancel_job(self):
        self.listen.cancel.set()
        self.job = None

    def reset_audio(self):
        self.cancel_job()
        self.listen.samples = ears.Comparison()
        self.listen.source = None
        self.listen.review = ""

    def virtual(self):
        self.reset_audio()
        if self.session:
            self.session.close()
        if self.usb:
            self.usb.close()
        self.usb = None
        self.sim = VirtualRocket()
        self.session = Session(*capture(self.sim.dump()), self.sim.send)
        self.say("Virtual Rocket ready. No hardware connected.",
                 "Try Simulate take for audio feedback or Offline example for a fixed edit.")
        self.refresh()

    def connect(self):
        if self.usb:
            self.virtual()
            return
        mm = ports.winmm()
        pair = ports.discover(mm)
        if not self.box.askokcancel("Listen to the Rocket?",
                f"Input   {pair[0][1]}\nOutput   {pair[1][1]}\n\n"
                "Keep the Circuit on its existing note path. Use a low monitor level.\n"
                "Hold Launch for about one second after clicking OK. It can sound a note.\n"
                "The app will only listen until you approve a preview."):
            return
        self.reset_audio()
        self.session.close()
        self.session = None
        self.usb = ports.RocketUSB(mm, pair)
        self.burst = []
        self.usb.start()
        self.say("Hold the Rocket’s Launch button for one second, then release.",
                 "Waiting for a single settings dump. Esc returns to virtual mode.", GOLD)
        self.refresh()

    def poll_ports(self):
        now = time.monotonic()
        if now - self.last_verify > 1:
            self.usb.verify()
            self.last_verify = now
        incoming = self.usb.read()
        if self.session is None:
            for stamp, packet in incoming:
                if self.burst and stamp - self.burst[-1][0] > .25:
                    self.burst = []
                self.burst.append((stamp, packet))
                if stamp - self.burst[0][0] > 1.5 or len(self.burst) > 96:
                    self.burst = []
            if self.burst and now - self.burst[-1][0] > .25:
                frames = [data for _, data in self.burst]
                self.burst = []
                try:
                    profile, values = self.usb.arm_profile(frames)
                except Blocked as exc:
                    self.say(str(exc), "Listening only. No USB output opened.", GOLD)
                    return
                self.session = Session(profile, values, self.usb.send)
                self.say("Captured six settings. Check the channel and map before applying.",
                         "Ask GPT-OSS to preview. You control every send.", GOLD)
                self.refresh()
        else:
            for _, packet in incoming:
                if self.session.observe(packet):
                    self.cancel_job()
                    self.listen.changed()
                    self.say("Panel movement detected. Previous proposal cancelled.",
                             "The Rocket has priority. Ask again when ready.", GOLD)
                    self.refresh()

    def loop(self):
        try:
            if self.usb:
                self.poll_ports()
            while not self.results.empty():
                job, revision, result, kind = self.results.get()
                if job is not self.job:
                    continue
                self.job = None
                if isinstance(result, Exception):
                    self.say(str(result), "No edits sent. Check the source or local server and retry.", ALERT)
                elif kind != "plain":
                    self.guard(lambda: self.listen.finish(kind, result, revision))()
                else:
                    model, changes = result
                    self.guard(lambda: self.preview(changes, revision, model))()
                self.refresh()
        except Exception as exc:
            self.virtual()
            self.say(str(exc), "Link closed. Back in virtual mode.", ALERT)
        finally:
            self.timer = self.root.after(32, self.loop)

    def edited(self, event):
        if event.keysym not in ("Escape", "Return") and self.prompt.get() != getattr(self, "requested", ""):
            reviewed = bool(self.listen.review)
            self.listen.review = ""
            if self.session and (self.job or self.session.pending or reviewed):
                self.stop()

    def request(self):
        if not self.session or self.job:
            return
        if self.listen.samples.current:
            self.listen.evaluate()
            return
        self.session.cancel()
        self.job = job = object()
        self.requested = prompt = self.prompt.get()
        rev, values = self.session.revision, self.session.values.copy()
        self.say("Waiting for GPT-OSS 20B…", "Only your request and six values go to LM Studio.")
        self.refresh()
        def work():
            try:
                reply = Studio().propose(prompt, values)
            except Exception as exc:
                reply = exc
            self.results.put((job, rev, reply, "plain"))
        threading.Thread(target=work, daemon=True).start()

    def preview(self, offsets, revision, origin):
        self.session.preview(offsets, revision)
        self.show_preview(origin)

    def show_preview(self, origin):
        self.requested = self.prompt.get()
        parts = []
        for packet in self.session.packets():
            key, v = self.session.profile.decode(packet)
            parts.append(f"{LABELS[key]} CC{packet[1]}   {self.session.values[key]} → {v}")
        self.say(f"Preview   /   {origin}   ·   Nothing sent", "     ".join(parts), GOLD)
        self.refresh()

    def demo(self):
        if self.usb:
            raise Blocked("Example is virtual only.")
        self.listen.review = ""
        self.preview(SAMPLE, self.session.revision, "Fixed example, no AI")

    def restore(self, original):
        self.listen.review = ""
        self.session.recall(original)
        self.show_preview("Restore captured settings" if original else "Undo last apply")

    def apply(self):
        s = self.session
        if not s or not s.pending or self.job:
            return
        if self.prompt.get() != self.requested:
            self.stop()
            return
        if self.usb:
            revision = s.revision
            if not self.box.askokcancel("Confirm Rocket CCs", self.detail["text"] +
                    f"\n\nUSB  {self.usb.pair[1][1]}   /   Ch {s.profile.channel}   /   "
                    f"{NAMES[s.profile.mapping]}\nApply these edits now?"):
                return
            if self.session is not s or revision != s.revision:
                return
            self.poll_ports()
            if revision != s.revision:
                return
        packets = s.apply()
        self.listen.changed()
        info = "  ".join(f"CC {p[1]} = {p[2]}" for p in packets)
        self.say("Sent to Rocket. Values reflect sent commands." if self.usb else
                 "Applied to virtual Rocket. No MIDI ports opened.", info)
        self.refresh()

    def stop(self):
        if not self.session:
            self.virtual()
            return
        self.cancel_job()
        self.session.cancel()
        self.say("Pending edits cancelled.", "No reset sent. Use Undo to preview the previous settings.")
        self.refresh()

    def quit(self):
        self.cancel_job()
        self.root.after_cancel(self.timer)
        if self.usb:
            self.usb.close()
        self.root.destroy()


def check_listening():
    """Check the real local model with two virtual takes, without any device access."""
    desk = VirtualRocket()
    session = Session(*capture(desk.dump()), desk.send)
    samples = ears.Comparison()
    studio = Studio()
    goal = ("Low-pass mode. Lower cutoff only, from 82 to exactly 78 to sound darker. "
            "Once cutoff is 78 and both brightness readings fall, report closer and keep.")
    for i in (1, 2):
        samples.add("virtual", desk.values, ears.simulate(desk.values))
        evidence = samples.evidence(desk.values)
        model, report = studio.evaluate(goal, evidence)
        print("Virtual take", i, model, evidence["current"]["measurements"])
        print(report["verdict"], report["action"], ascii(report["assessment"]), report["changes"])
        if i == 1:
            expected = dict.fromkeys(KEYS, 0) | {"cutoff": -4}
            if report["action"] != "refine" or report["changes"] != expected:
                raise Blocked("The model did not follow the one-control test request.")
            session.preview(report["changes"], session.revision)
            session.apply()
        elif (report["verdict"], report["action"]) != ("closer", "keep"):
            raise Blocked("The model did not recognize the measured change and stop.")
    print("PASS: two simulated takes, one virtual edit. No MIDI or audio device opened.")


def main():
    parser = argparse.ArgumentParser(description="AI MIDI IO Live for Waldorf Rocket")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Run offline virtual checks and exit")
    group.add_argument("--check-model", action="store_true", help="Ask local GPT-OSS about a virtual Rocket")
    group.add_argument("--check-listening", action="store_true", help="Evaluate two simulated takes")
    args = parser.parse_args()
    print(preflight())
    if args.check:
        return
    if args.check_listening:
        return check_listening()
    if args.check_model:
        model, proposal = Studio().propose(EXAMPLE, DEMO)
        print("Reply from", model, proposal)
        s = Session(Profile(1, 0), DEMO, VirtualRocket().send)
        s.preview(proposal, s.revision)
        if not (proposal["cutoff"] < 0 and proposal["decay"] < 0 and proposal["resonance"] == 0):
            raise Blocked("Valid JSON, but the example's requested edits were not followed.")
        print("PASS: darker, shorter decay, unchanged resonance. No MIDI ports opened.")
        return
    import tkinter as tk
    root = tk.Tk()
    Desk(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except (Blocked, ValueError) as error:
        print("Check failed:", error, file=sys.stderr)
        sys.exit(1)
