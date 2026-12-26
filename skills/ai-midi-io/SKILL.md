---
name: ai-midi-io
description: "Generate, validate, and inspect Standard MIDI Files with the AI MIDI IO package. Use for multi-track composition, absolute-tick scheduling, structural validation, and reproducible MIDI workflows. Not for live hardware, OSC bridges, or DAW playback claims."
metadata:
  version: "0.1.0"
---

# AI MIDI IO — Local MIDI Composition and Validation

Generate and validate Standard MIDI Files using the AI MIDI IO package (Mido-based). Prefer the installed package over historical scripts or the legacy MIDIFile.py writer.

## Set up AI MIDI IO 0.1.0

Use Python 3.10+ and activate a virtual environment outside the skill folder. Start in the installed directory containing SKILL.md and [pyproject.toml](pyproject.toml). Use a fresh build copy for each install or upgrade. This keeps build files out of the skill and prevents a previous copy from shadowing an update.

In a POSIX shell, run

```sh
(
  set -e
  build_dir=$(mktemp -d "${VIRTUAL_ENV:?Activate your virtual environment}/ai-midi-io-src.XXXXXXXX")
  cp -R . "$build_dir/"
  cd "$build_dir"
  python -m pip install .
  python -m pip check
  python -m ai_midi_io --help
)
```

In PowerShell, run

```powershell
if (-not $env:VIRTUAL_ENV) { throw "Activate your virtual environment first" }
$buildDir = Join-Path $env:VIRTUAL_ENV ("ai-midi-io-src." + [guid]::NewGuid().ToString("N"))
Copy-Item -LiteralPath . -Destination $buildDir -Recurse -ErrorAction Stop
python -m pip install "$buildDir"
if ($LASTEXITCODE -ne 0) { throw "Package installation failed" }
python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependency check failed" }
python -m ai_midi_io --help
```

The local project contains the toolkit. Pip resolves Mido 1.3.3 or a later 1.x release, its packaging dependency and build tools. No PyPI release of AI MIDI IO or separate checkout is needed. If the interpreter already has compatible Mido, you can instead run `python -m ai_midi_io --help` from the bundled scripts directory and use that directory on the Python import path. Report missing dependencies before claiming a result.

Run the example in an empty working directory with that same interpreter. Choose a new destination if out.mid already exists.

## Core Workflow

1. Preserve the user's requested tempo, meter, key, arrangement, instruments, and dynamics. Disclose any reasonable defaults.
2. Build events as absolute integer ticks + Mido messages.
3. Convert with `scheduled_track(events, end_tick)`.
4. For Type 1: include a conductor track (tempo + time signature) plus named musical tracks.
5. Save the file.
6. Validate with `validate_midi`. Supply expected musical track count and end tick when known.

## Generation Pattern

```python
from pathlib import Path
import mido
from ai_midi_io.composition import scheduled_track
from ai_midi_io.validation import validate_midi

path = Path("out.mid")
midi = mido.MidiFile(type=1, ticks_per_beat=480)

conductor = scheduled_track([
    (0, mido.MetaMessage("track_name", name="Conductor")),
    (0, mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120))),
    (0, mido.MetaMessage("time_signature", numerator=4, denominator=4)),
], end_tick=1920)
midi.tracks.append(conductor)

events = [
    (0, mido.MetaMessage("track_name", name="Piano")),
    (0, mido.Message("program_change", channel=0, program=0)),
    (0, mido.Message("note_on", channel=0, note=60, velocity=90)),
    (480, mido.Message("note_off", channel=0, note=60)),
]
midi.tracks.append(scheduled_track(events, end_tick=1920))
midi.save(path)

report = validate_midi(path, expected_musical_tracks=1, expected_end_tick=1920)
```

## Key Rules

- Channels in code: 0–15. GM percussion: channel 9.
- Programs: zero-based.
- Positive PPQ required. Verification fixture uses 480.
- Explicit note releases (note-off or zero-velocity note-on).
- Overlaps are reported, not rejected.
- Always validate generated files.

## Verification Fixture (reference only)

- 16 bars, C major, 120 BPM, 4/4
- 1 conductor + 4 musical tracks
- End tick: 30720
- PPQ: 480
- Use for regression checks, not as a substitute for user compositions.

## Boundaries

- Do not claim live MIDI, OSC, hardware, or DAW playback succeeded.
- Do not invent sandbox links or file paths.
- Do not execute historical knowledge-library examples unchanged.
- Structural validation does not prove musical quality or DAW compatibility.
- Diagnostic WAV tones are not MIDI renders.

## Knowledge References

Use the included [MIDI essentials](references/QUICK_REFERENCE.md) for timing, channels and events. The standalone skill omits historical plugin archives. Use the package API and `validate_midi` for execution. See the [MIT license](LICENSE.txt).
