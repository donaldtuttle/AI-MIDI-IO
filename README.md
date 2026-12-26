# AI MIDI IO

[![skills.sh](https://skills.sh/b/donaldtuttle/AI-MIDI-IO)](https://skills.sh/donaldtuttle/ai-midi-io)

**AI MIDI IO is a MIDI toolkit for AI-assisted composition**, originally created by Donald Tuttle as a Custom GPT. It is designed to let an AI agent, plugin, or skill interpret musical instructions, draw on MIDI and music-theory references, and use executable tools to generate and validate Standard MIDI Files.

The Python package is the project's local MIDI execution layer, not its entire identity. Built on [Mido](https://mido.readthedocs.io/), it provides absolute-tick scheduling, MIDI file serialization, structural validation, note accounting, project initialization, and a reproducible four-part demonstration. Its file workflows also work independently of an AI service.

## From Custom GPT to AI-assisted MIDI workflows

AI MIDI IO began as a knowledge-driven Custom GPT focused on MIDI composition, music theory, instrument selection, and practical MIDI workflows. The project now supports multiple ways of using that foundation:

1. **AI agent, ChatGPT plugin, or compatible skill:** Interprets prompts about tempo, key, harmony, instrumentation, arrangement, and expression, then coordinates an appropriate MIDI workflow.
2. **Python MIDI toolkit and CLI:** Turns explicit MIDI events into standard `.mid` files, performs repeatable generation and structural checks, and provides an interface that agents and developers can call.
3. **Windows MIDI Player:** Independently opens exported MIDI files for playback using the Windows General MIDI sound bank, with optional MIDI Out routing.

The intended flow is **musical prompt → AI agent or skill → Python MIDI generation and validation → MIDI file → player, DAW, or other MIDI software**.

The Python package does not contain its own language model or autonomously interpret natural-language prompts. AI-assisted composition requires a compatible agent or plugin with access to the tools; actual file generation requires a Python execution environment with Mido. Developers can also use the Python modules directly without an AI agent.

## Install the agent skill with skills.sh

From your agent project directory, run:

```sh
npx skills add https://github.com/donaldtuttle/AI-MIDI-IO/tree/main/skills/ai-midi-io --skill ai-midi-io
```

The [standalone skill](skills/ai-midi-io/SKILL.md) includes the AI MIDI IO 0.1.0 toolkit and [MIDI essentials](skills/ai-midi-io/references/QUICK_REFERENCE.md). No separate source checkout or AI MIDI IO download is needed. Pip resolves Mido from the declared dependencies. Playback and hardware remain separate.

Use Python 3.10+ from your agent project. In a POSIX shell, adjust the sample skill path to match the install location. See the [skill setup](skills/ai-midi-io/SKILL.md) for PowerShell.

```sh
(
  set -e
  python -m venv .venv-ai-midi-io
  . .venv-ai-midi-io/bin/activate
  build_dir=$(mktemp -d "$VIRTUAL_ENV/ai-midi-io-src.XXXXXXXX")
  cp -R "./.agents/skills/ai-midi-io/." "$build_dir/"
  python -m pip install "$build_dir"
  python -m pip check
  python -m ai_midi_io --help
)
```

The commands run in a subshell. For subsequent work, activate the environment with `. .venv-ai-midi-io/bin/activate`.

For maintainers, edit the canonical package first, then run `python tools/sync_skill.py` to refresh the portable copy. The test suite checks the files and the version against the source.

## Install

The package requires Python 3.10 or later. The included GitHub Actions workflow targets 3.10 through 3.14. See [test results](docs/TESTING.md) for verified interpreters and execution environments.

```sh
python -m venv .venv
# Activate .venv using your shell, then run:
python -m pip install .
ai-midi-io --help
```

The CLI is also available as `python -m ai_midi_io`. Mido 1.3.3 or a compatible 1.x release is the sole direct runtime dependency. Mido brings in `packaging`. Optional MIDI port backends are outside the install.

## Generate and validate MIDI

```sh
ai-midi-io demo --output-root ./out > demo-report.json
ai-midi-io validate out/midi_generation/AI_MIDI_IO_Verification_4track_120BPM.mid \
  --expected-musical-tracks 4 --expected-end-tick 30720
```

The demo has four musical tracks plus one conductor track. It runs for 16 bars in C major at 120 BPM in 4/4. The repository includes the [MIDI file and validation report](examples/README.md).

Create your own one-track export with Mido messages and the AI MIDI IO scheduler.

```python
from pathlib import Path

import mido

from ai_midi_io.composition import scheduled_track
from ai_midi_io.validation import validate_midi

path = Path("two-notes.mid")
midi = mido.MidiFile(type=0, ticks_per_beat=480)
events = [
    (0, mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120))),
    (0, mido.MetaMessage("time_signature", numerator=4, denominator=4)),
    (0, mido.Message("program_change", channel=0, program=0)),
    (0, mido.Message("note_on", channel=0, note=60, velocity=90)),
    (480, mido.Message("note_off", channel=0, note=60)),
    (480, mido.Message("note_on", channel=0, note=64, velocity=83)),
    (960, mido.Message("note_off", channel=0, note=64)),
]
midi.tracks.append(scheduled_track(events, end_tick=1920))
midi.save(path)
print(validate_midi(path, expected_musical_tracks=1, expected_end_tick=1920))
```

For a Type 1 arrangement, append a conductor track with tempo and meter, then append the named musical tracks. Use Mido’s zero-based channels and GM programs. GM percussion is code channel `9`, which is channel 10 in MIDI convention.

## Repository layout

| Path | Contents |
| --- | --- |
| `src/ai_midi_io/` | Installable scheduling, validation, project initialization, diagnostic WAV, example composition and CLI |
| `plugin/` | Plugin configuration, preserved reference material, adapters, and versioned source snapshots |
| `legacy/` | Independently evaluated MIDIUtil writer and applicable third-party notices |
| `examples/` | Reproducible MIDI fixture with its validation report |
| `tests/` | Standalone package and staged plugin tests |
| `tools/build_plugin.py` | Local plugin overlay builder using the same package source |
| `apps/windows-midi-player/` | Independent C# Windows player with offline GM playback and external MIDI output |

## Windows MIDI Player

A standalone Windows x64 MIDI player is included in [apps/windows-midi-player](apps/windows-midi-player/README.md). Its C# source provides file playback, offline General MIDI DLS synthesis, and optional Windows MIDI Out for connected instruments, virtual MIDI ports, or DAWs. The player is independent of the Python library and can open exported Standard MIDI Files directly. See the [source and build notes](apps/windows-midi-player/ABOUT.md).

## Public plugin distribution

Build a privacy-reviewed skills plugin using:

```sh
python tools/build_public_plugin.py dist/AI-MIDI-IO-plugin-public.zip
```

This ZIP includes the Python engine, a standalone MIDI skill, a concise MIDI reference, a working icon, and its third-party notices. It intentionally excludes the archived prompts and historical reference collection. The plugin requires an available Python runtime and Mido for generation or validation; installation alone does not create a Python execution environment.

The source repository is public. See the [distribution guide](docs/PUBLIC_RELEASE.md) for building the plugin and preparing downloadable releases. The original software uses the [MIT License](LICENSE); archived references and third-party material retain their applicable rights, as described in the [third-party notices](THIRD_PARTY_NOTICES.md).

## Documentation

- [Python API and file validation](docs/API.md)
- [Source audit and dependency map](docs/SOURCE_INVENTORY.md)
- [Legacy backend and dependency provenance](docs/LEGACY.md)
- [Plugin integration and overlay build](docs/PLUGIN.md)
- [Runtime and plugin compatibility](docs/MIGRATION.md)
- [Testing and performance](docs/TESTING.md)
- [Changelog](CHANGELOG.md) and [roadmap](docs/ROADMAP.md)

## Scope

The package handles PPQ Standard MIDI Files and explicit note releases. Type 0 and Type 1 exports are exercised, and the validator checks Type 2 sequences independently. The validator reports same-pitch overlaps and preserves them in the file workflow. Hardware MIDI, OSC, receiver-side tuning, DAW playback and the mobile browser app were outside the verified runtime. The WAV helper generates four diagnostic oscillator shapes as mono PCM. The scale, rhythm, arpeggio, instrument and tuning documents remain available as musical references.

## License

AI MIDI IO's original Python toolkit and C# Windows MIDI Player source are
licensed under the [MIT License](LICENSE).

Copyright (c) 2026 Donald Tuttle.

Third-party MIDI libraries retain their original attribution and license
terms. Preserved plugin archives, imported references and external assets
are not automatically relicensed. See the
[third-party notices](THIRD_PARTY_NOTICES.md) and
[licensing documentation](docs/LICENSING.md) for scope and redistribution details.

## Run the tests

```sh
python -m unittest discover -s tests -v
python -m unittest discover -s legacy -p test_backend.py -v
python -m unittest discover -s plugin/skills/instructions/tests -v
```
