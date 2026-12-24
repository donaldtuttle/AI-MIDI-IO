# AI MIDI IO Live · Waldorf Rocket

A six-control patch editor for a virtual Rocket or a single USB-connected Rocket on Windows.
Your Circuit continues to play the synth. Your MX-1 continues to set tempo and transport.
The desktop app never forwards MIDI or sends notes, clock, start, stop, program changes,
SysEx or resets. It runs independently of the existing MIDI file player.

**Preview release.** The simulation checks control data and routing. It makes no sound.
Windows drivers, actual GPT-OSS responses and audible results require a local test.

## First run with no equipment

1. Extract the entire ZIP to a writable folder. Use Python 3.10+ with Tcl/Tk.
   Windows with the standard Python installer is the intended host. No pip install is needed.
2. Double-click **Start-Live.cmd**. Check that the top right says **VIRTUAL**.
   Startup checks the two maps on all 16 channels. No MIDI port or model connection opens.
3. Click **Offline example**. This fixed example previews cutoff 82 → 72 and decay 65 → 59.
   The amber values are proposed settings. Click **Apply virtually** to change the simulation.
4. Click **Undo last edit** and then **Apply virtually**. Confirm the original values return.
   **Original settings** previews the six starting values from this session.
5. For the full offline regression suite, double-click **Test-Virtual.cmd**.
   It includes an imitation LM Studio server on a temporary loopback port.

## Test the real model without a synth

Load **openai/gpt-oss-20b** in LM Studio and start its local server on port 1234.
Double-click **Check-LM-Studio.cmd**. It requests a darker sound and shorter decay with
unchanged resonance. A pass requires a real JSON reply with those changes. No MIDI ports open.
In the desktop app stay in **VIRTUAL** and try **Ask GPT-OSS** with your own request.

> Soften the top end a little. Leave the LFO and decay alone.

Watch the old and proposed values. Click **Apply virtually** to accept, or **Cancel** to discard.
Cancelling ignores late replies. A request already running inside LM Studio may finish there.
If a proposal misses your intent, discard it. The app validates allowed controls and ranges.
It cannot determine whether the result sounds right to you.

The client calls /v1/models and /v1/chat/completions directly on 127.0.0.1. It uses
JSON schema output and does not follow redirects. Only the prompt, the six settings and
control instructions are sent for inference. Nothing is recorded to disk by Live. LM Studio
has its own log settings. Optional environment variables are LM_STUDIO_PORT,
LM_STUDIO_API_TOKEN and ROCKET_MODEL_ID for an exact listed GPT-OSS 20B identifier.
No cloud fallback or alternate model is used.

## Optional physical test after virtual approval

Use a low monitor level. The Launch button itself can sound a note.

1. Keep the MX-1 as clock master and the Circuit on its existing note path. Do not add
   another Thru route through a DAW, the iOS app or MIDI utilities. Keep the Rocket's
   analog audio connected to the mixer. USB handles the editor data.
2. Connect the Rocket's USB port directly to Windows with a data cable. Close other apps
   using its USB MIDI ports. Keep the current hardware MIDI path from the Circuit.
   Verify the Circuit still plays the Rocket before editing. If connecting USB interferes
   with that path, disconnect and check the physical routing before changing anything.
3. Click **Connect Rocket USB**. Verify the names. Live requires one Rocket-labeled input
   and one Rocket-labeled output. It refuses generic shared MIDI ports. Confirmation opens
   only the input. Hold **Launch** for around one second, then release. Leave the knobs alone.
4. Verify the detected map and channel. If the dump is incomplete or ambiguous, Live
   waits for another. A full capture starts a new session. No CCs have been sent.
5. Start with the filter in low-pass mode. Ask for a small cutoff reduction only.
   Review the CC and target, then click **Apply to Rocket** and confirm. The output opens
   at this point. Play from the Circuit and listen. Check tempo and transport at the MX-1.
6. Preview **Undo last edit** and confirm the restore. Use **Disconnect USB** to return
   to simulation. To restore the initial six settings, apply **Original settings** before
   disconnecting. Closing the editor leaves the current sound unchanged.

The channel comes from the Rocket, never from an assumed Circuit assignment. A panel move
seen by Live cancels a pending proposal. Live shows its last observed or sent values, not
readback confirmation. Other inputs can change the sound without notifying Live.
Reconnect and capture again after external edits, map changes, a partial write or a lost
connection. Changes are individual MIDI messages and cannot be rolled back atomically.
Undo and original settings live in memory for the current session. They cover only
these six controls. No preset is written.

## Control limits

| Control | Standard CC | Alternate CC |
| --- | ---: | ---: |
| Cutoff | 74 | 69 |
| Resonance | 71 | 70 |
| Filter envelope amount | 73 | 73 |
| Envelope decay | 75 | 102 |
| LFO speed | 76 | 16 |
| LFO depth | 77 | 50 |

Model proposals may move up to three controls by at most 12 steps each.
Live clamps values to 0–127 and limits new increases in resonance to 96.
Undo and original settings can restore previously observed values above that limit.
The physical filter type, Boost and LFO target affect what you hear. Use the VCF target
for filter modulation. The simulation does not model the analog circuit or analyze audio.

See [Waldorf's archive](https://waldorfmusic.com/legacy-rocket/),
the [controller table](https://cf3.zzounds.com/media/rocket_manual-f99b1223d1112e89b358ed4a7e24dfe5.pdf#page=34)
and [LM Studio's structured output guide](https://lmstudio.ai/docs/developer/openai-compat/structured-output).

## Terminal and development

From this folder, the corresponding commands are

```sh
python live.py --check
python test_live.py
python live.py --check-model
python live.py
```

The optional **python test_desk.py** suite opens temporary windows using simulated
MIDI and HTTP responses. It requires a graphical desktop. The repository additionally tests
a six-CC snapshot through the existing AI MIDI IO scheduler and validator.

Run the app separately from the file player. The latter has its own file transport and
note cleanup policy. No player, third-party Python package or plugin installation is
needed for Live.
