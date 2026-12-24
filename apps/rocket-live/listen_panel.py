"""Audio evidence for the desktop editor. UI mutations stay on the Tk thread."""
import threading

import ears
import mx1
from rocket import Blocked
from studio import Studio


class ListenPanel:
    def __init__(self, desk, theme):
        self.d = d = desk
        card, accent, soft, dim = theme
        self.accent = accent
        self.samples = ears.Comparison()
        self.source = None
        self.cancel = threading.Event()
        self.review = ""
        group = d.row(d.root, card, padx=24, pady=(10, 0))
        header = d.row(group, card, padx=12, pady=(8, 1))
        self.title = d.label(header, "Audio feedback", accent, 10, True, side="left")
        self.select = d.button(header, "MX-1 input", self.scan, side="left", padx=(12, 8))
        self.capture = d.button(header, "Simulate take", self.record, side="left")
        self.clear = d.button(header, "New A/B", self.reset, side="right")
        self.info = d.label(header, "", dim, 9, mono=True, side="right", padx=9)
        self.line = d.label(group, "", soft, 10, mono=True, fill="x", padx=13, pady=(5, 3))
        self.line.configure(justify="left", wraplength=864)
        self.verdict = d.label(group, "", accent, 9, fill="x", padx=13, pady=(0, 8))
        self.verdict.configure(justify="left", wraplength=864)

    def reset(self, clear_input=False):
        self.d.stop()
        self.samples = ears.Comparison()
        self.review = ""
        if clear_input:
            self.source = None
        self.d.say("New comparison.", "Take a baseline, then compare after each approved edit.")
        self.d.refresh()

    def changed(self):
        self.samples.fresh = False
        self.review = ""

    def refresh(self, ready):
        d, series = self.d, self.samples
        physical = bool(d.usb)
        has_audio = bool(series.current)
        def state(yes):
            return "normal" if yes else "disabled"
        self.capture.configure(text="Capture 3 s" if physical else "Simulate take",
                               state=state(ready and (not physical or self.source)))
        self.select.configure(state=state(ready and physical))
        self.clear.configure(state=state(ready and has_audio))
        d.ask.configure(text="Evaluate take" if has_audio else "Ask GPT-OSS",
                        state=state(ready and (not has_audio or series.fresh)))
        self.info.configure(text=(
            f"IN {self.source.physical}  /  {self.source.rate} Hz  /  {self.source.api}"
            if physical and self.source else "Choose a direct input" if physical
            else "Virtual estimates   /   No audio"))
        self.title.configure(text=f"Take {series.count}" if has_audio else "Audio feedback")
        if not has_audio:
            self.line.configure(text="Play the same short passage from the Circuit on each take."
                                if physical else "Simulate a baseline, ask GPT-OSS, apply the preview, then simulate again.")
            self.verdict.configure(text="No recording saved. Keep the source and input gain fixed."
                if physical else "The virtual test uses numbers only. No device is listening.")
            return
        metrics = series.current.metrics
        def value(key, label, unit):
            current = metrics[key]
            if current is None:
                return label+" —"
            old = series.previous.metrics[key] if series.previous else None
            delta = f" ({current-old:+.0f})" if old is not None and key == "center_hz" else ""
            return f"{label} {current}{unit}{delta}"
        self.line.configure(text="   ·   ".join((
            value("center_hz", "Center", " Hz"), value("high_pct", "High", "%"),
            value("rms_dbfs", "RMS", " dBFS"), value("peak_dbfs", "Peak", " dBFS"),
            value("drop12_ms", "Drop", " ms"))))
        msg = self.review
        if not series.fresh:
            msg = "Previous take shown. Capture again to evaluate your latest settings."
        elif not msg:
            msg = "Evaluate this baseline against your goal." if series.count == 1 else (
                f"Compared with take {series.count-1}. Evaluate again to review the change.")
        self.verdict.configure(text=msg)

    def run(self, kind, action, status, hint):
        d = self.d
        if d.job or not d.session:
            return
        d.session.cancel()
        d.job = job = object()
        rev = d.session.revision
        d.requested = d.prompt.get()
        self.cancel = cancel = threading.Event()
        d.say(status, hint)
        d.refresh()
        def work():
            try:
                result = action(cancel)
            except Exception as exc:
                result = exc
            d.results.put((job, rev, result, kind))
        threading.Thread(target=work, daemon=kind == "review").start()

    def scan(self):
        if self.d.usb:
            self.run("scan", lambda cancel: mx1.query(cancel), "Scanning MX-1 inputs…",
                     "Looking for direct analog channels. No audio is being captured.")

    def choose(self, routes):
        d = self.d
        session = d.session
        dialog = d.tk.Toplevel(d.root)
        dialog.title("Select the Rocket’s analog input")
        dialog.configure(bg="#101515")
        dialog.transient(d.root)
        d.label(dialog, "Choose the jack connected to the Rocket. Check the channel number.",
                padx=15, pady=12)
        choices = d.tk.Listbox(dialog, width=69, height=min(12, len(routes)),
                               font=("Consolas", 10), bg="#222c2c", fg="#eff4ed",
                               selectbackground=self.accent, selectforeground="#101515",
                               highlightthickness=0, bd=0, exportselection=False)
        for item in routes:
            choices.insert("end", item.title)
        choices.pack(padx=15, fill="x")
        def select():
            if not choices.curselection():
                return
            source = routes[choices.curselection()[0]]
            dialog.destroy()
            if d.usb and session is d.session:
                if source != self.source:
                    self.source = source
                    self.reset()
                d.say("MX-1 ready. Play a repeatable passage, then capture.", source.title)
        d.button(dialog, "Use selected input", select, self.accent, pady=12)
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.grab_set()

    def record(self):
        d = self.d
        if not d.session or d.job:
            return
        patch = d.session.values.copy()
        source = self.source if d.usb else None
        if d.usb and source is None:
            raise Blocked("First choose the physical input connected to your Rocket.")
        self.changed()
        if source:
            self.run("take", lambda cancel: mx1.query(cancel, source), "Capturing three seconds…",
                     "Keep playing the same passage. Esc cancels this take.")
        else:
            self.run("take", lambda cancel: ears.simulate(patch), "Simulating measurements…",
                     "Virtual estimates only. No input opened.")

    def evaluate(self):
        d = self.d
        data = self.samples.evidence(d.session.values)
        prompt = d.prompt.get()
        self.review = ""
        self.run("review", lambda cancel: Studio().evaluate(prompt, data),
                 "GPT-OSS 20B is evaluating the take…",
                 "Only the goal, control values and measurements go to local LM Studio.")

    def finish(self, kind, result, revision):
        d = self.d
        if not d.session or revision != d.session.revision:
            return
        if kind == "scan":
            self.choose(result)
        elif kind == "take":
            self.samples.add(self.source if d.usb else "virtual", d.session.values, result)
            d.say(f"Take {self.samples.count} ready. Choose Evaluate take.",
                  "The virtual comparison uses estimated measurements." if not d.usb else
                  "Only measurements have been retained in memory.")
        elif kind == "review":
            if d.prompt.get() != d.requested:
                raise Blocked("The target changed. Evaluate again.")
            model, report = result
            action = report["action"]
            self.review = f'{report["verdict"].capitalize()}  /  {report["assessment"]}'
            if action == "refine":
                d.preview(report["changes"], revision, "GPT-OSS 20B refinement")
            else:
                d.say("Keep these settings." if action == "keep" else "Take another measurement.",
                      f"{model} suggested no edits. Nothing sent.")
