# AI MIDI IO Live · Waldorf Rocket

Use your Circuit to play the Rocket, then ask GPT-OSS 20B to compare the sound before
and after an edit. Live measures three seconds of audio from the MX-1 input you select.
You hear the synth through your usual monitors. GPT-OSS sees the measurements, your
description and six control values. It can suggest an edit, keep the sound or request
a cleaner take. Every edit is a preview until you approve it.

This is a Windows desktop app with a silent virtual mode.
Your Circuit continues to play the synth. Your MX-1 continues to set tempo and transport.
The desktop app never forwards MIDI or sends notes, clock, start, stop, program changes,
SysEx or resets. It runs independently of the existing MIDI file player.

**Preview release.** The simulation checks control data and routing. It makes no sound.
The offline tests use simulated MIDI and audio drivers, numerical fixtures and a mock
LM Studio server. Windows drivers, actual GPT-OSS responses and audible results require
a local test.

## First run with no equipment

1. Extract the entire ZIP to a writable folder. Use Python 3.10+ with Tcl/Tk.
   Windows with the standard Python installer is the intended host. The virtual mode needs no pip install.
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
Double-click **Check-Listening.cmd**. It makes two real local requests with simulated
measurements. The first asks the model to move only cutoff from 82 to 78. The second checks
whether it sees both brightness indicators fall and chooses to keep the result. A single
PASS verifies the model followed this specific instruction. No MIDI or audio devices open.

1. Open **Start-Live.cmd** and stay in **VIRTUAL**. Click **Simulate take**.
2. Enter your sound goal. Try *Make this a little darker. Leave resonance alone.*
3. Click **Evaluate take**. An amber value shows what GPT-OSS would change. Reject an
   unwanted edit with **Cancel** or accept it with **Apply virtually**.
4. Click **Simulate take** again and **Evaluate take**. Check how the readings changed.
   Try **Undo last edit** and apply the preview to reverse the previous edit.

The simulation uses simple illustrative estimates. It models no analog circuit and
predicts no actual Rocket response. A different virtual cutoff changes the simulated
brightness. Resonance and LFO speed have no effect on those estimates.

**New A/B** clears the comparison and keeps your current settings. Before the first take,
**Ask GPT-OSS** requests a control edit based on your prompt alone. **Check-LM-Studio.cmd**
tests that independent mode. Press **Esc** to cancel a pending edit, capture or reply.
A request already running in LM Studio may finish there. Live ignores cancelled results.

## Listen through the MX-1 after the virtual checks

Keep your current clock, transport and controller routing. The MX-1 stays master.
The Circuit plays the Rocket over the existing MIDI connection. Live uses the Rocket's
USB MIDI port for controls and the MX-1's computer USB connection for audio input.

1. Install the [Roland MX-1 driver](https://www.roland.com/global/support/by_product/mx-1/updates_drivers/)
   appropriate for your Windows version. Confirm Windows can see the MX-1 via USB.
   Connect the Rocket's **Audio Out** to a dedicated MX-1 analog input. Use a mono
   input 1–4 if available. For stereo 5/6, choose the side carrying the Rocket.
   Keep the monitor level low. The Rocket's Launch button itself may sound a note.
2. Close Live and run **Setup-MX1.cmd** once from the extracted folder. The installer
   uses the internet to install sounddevice 0.5.6 and its dependencies into a private
   .mx1-venv folder. It leaves system Python and the Roland driver alone. Restart with
   **Start-Live.cmd**. The audio driver is only loaded during a hardware scan or capture.
3. Connect the Rocket by USB data cable. Check that your Circuit still plays it. Avoid
   a second MIDI Thru route and close other apps using these MIDI or audio ports.
   Click **Connect Rocket USB**. Verify both Rocket ports. Hold **Launch** for about
   one second and release. Check that the channel and map are correct. If the dump
   is incomplete, Live waits for another. It sends nothing at this stage.
4. Click **MX-1 input** and select the physical input number used in step 1. Prefer
   the ASIO listing. Live never picks a default input. Check the cable and channel
   yourself. Live cannot tell which instrument is plugged into that jack.
5. Start a repeatable passage from your Circuit and click **Capture 3 s**. Keep playing
   through capture. Keep pitch, velocity, timing, gain, routing, filter mode and effects
   fixed for each comparison. To measure a decay, play one isolated sound with a short
   quiet lead-in and let it fade. Leave time for the driver to open.
6. Try *Low-pass filter. Make this slightly darker using cutoff only.* Click **Evaluate
   take**. Review the assessment and exact CC values. To accept, click **Apply to Rocket**
   and confirm the dialog. No MIDI output opens until you confirm the first edit.
7. Repeat the same playing and **Capture 3 s** again. Click **Evaluate take** to compare.
   If you liked the previous sound better, preview **Undo last edit** and approve it.
   Use **Original settings** to preview all six initial values. Closing the editor or
   disconnecting leaves the sound where it is. **New A/B** starts another comparison.

### How to read a take

| Reading | Interpretation |
| --- | --- |
| Center | Median spectral center of energy from 40 Hz to 12 kHz during active frames. The signed number compares with the preceding take. |
| High | Median percentage of in-band energy at or above 2 kHz. A drop in both Center and High often suggests a darker sound. |
| RMS and Peak | Average signal level and highest absolute sample in dBFS. Zero is digital full scale. |
| Drop | Time from the strongest frame to a sustained 12 dB fall. A dash means the fall could not be measured reliably. |
| Level variation | The model also sees the spread between the 10th and 90th percentiles of active frame levels. |

Drop depends on playing and envelope behavior. It does not measure the physical decay knob.
Two different sounds can produce similar measurements. Use your ears for the final call.
Live rejects near-clipping, very weak or short input, invalid samples and reported overflows.
A failed capture invalidates the current review. Recapture after every edit. A detected
panel change cancels a pending review or edit. Start a new comparison after changing the
goal, source, gain or playing. A source change clears the previous history.

### Routing and troubleshooting

- [Roland's USB routing table](https://static.roland.com/assets/media/pdf/MX-1_Readme_e.pdf)
  separates direct inputs 1–6 from MIX. The mixer mode determines which effects reach USB.
  See the [signal flow diagram](https://static.roland.com/assets/media/pdf/MX-1_Signalflow.pdf).
  Use a dedicated input and bypass processing on that source when judging the raw Rocket.
- The selector supports 44.1, 48 and 96 kHz. It recognizes an MX-1 endpoint with 18 inputs
  or labeled analog pairs 1–2, 3–4 and 5–6. It excludes ambiguous stereo endpoints.
  ASIO requests one channel. Other drivers can deliver an interleaved buffer, from which
  Live extracts only the chosen channel for analysis. Live opens no audio outputs.
- If no route appears, check Roland's USB driver and close apps holding the ASIO device.
  If driver scanning fails, launch Start-Live.cmd from a Command Prompt after running
  `set ROCKET_NO_ASIO=1` to try Windows endpoints. If only MIX is available, stop here.
- A changed USB port, driver or sample rate requires a new selection. If an input
  fails, check cabling, gain and the Windows sound settings before trying again.
  If LM Studio rejects the response format, check structured JSON support and the model
  identifier. A malformed response sends nothing.

### Data and recovery

A separate process reads input into memory only long enough to analyze a take.
Live saves no audio file and sends no waveform to the model. It keeps measurements
for the first, preceding and current takes in memory. The local model receives the
goal, those measurements, the six control values and the evaluation instructions.
The client uses /v1/models and /v1/chat/completions on 127.0.0.1 only, with no redirects
or cloud fallback. LM Studio controls its own logging. Optional variables are
LM_STUDIO_PORT, LM_STUDIO_API_TOKEN and ROCKET_MODEL_ID for an exact listed GPT-OSS 20B ID.

The channel comes from the Rocket's Launch dump. Displayed settings reflect the last
observed or sent values. External edits can go undetected. Reconnect and capture again
after external edits, map changes, a partial write or a lost connection. CCs are sent
individually. Undo and original settings cover only these six controls in the current
session. No preset is written.

## Control limits

| Control | Standard CC | Alternate CC |
| --- | ---: | ---: |
| Cutoff | 74 | 69 |
| Resonance | 71 | 70 |
| Filter envelope amount | 73 | 73 |
| Envelope decay | 75 | 102 |
| LFO speed | 76 | 16 |
| LFO depth | 77 | 50 |

After a take, each refinement may move **up to two controls by at most six steps each**.
A keep or retake decision must contain zero changes. Before a take, prompt-only proposals
may move up to three controls by at most 12 steps each.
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
python -m unittest -v test_live test_ears
python live.py --check-model
python live.py --check-listening
python live.py
```

The optional **python test_desk.py** suite opens temporary windows using simulated
MIDI and HTTP responses. It requires a graphical desktop. The repository additionally tests
a six-CC snapshot through the existing AI MIDI IO scheduler and validator.

Run the app separately from the file player. The latter has its own file transport and
note cleanup policy. Only real audio capture requires the extra Python audio package.
