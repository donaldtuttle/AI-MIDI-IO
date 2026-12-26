"""Refresh the portable skill from the repository's authoritative package files."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/ai-midi-io"


def payload():
    metadata = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    metadata = metadata.replace('readme = "README.md"', 'readme = "SKILL.md"')
    metadata = metadata.replace('where = ["src"]', 'where = ["scripts"]')
    metadata = metadata.replace('license-files = ["LICENSE"]', 'license-files = ["LICENSE.txt"]')
    yield "pyproject.toml", metadata.encode("utf-8")
    yield "LICENSE.txt", (ROOT / "LICENSE").read_bytes()
    src_dir = ROOT / "src/ai_midi_io"
    for src in sorted(src_dir.glob("*.py")):
        yield f"scripts/ai_midi_io/{src.name}", src.read_bytes()
    yield "references/QUICK_REFERENCE.md", (ROOT / "plugin/public/QUICK_REFERENCE.md").read_bytes()


if __name__ == "__main__":
    for name, data in payload():
        target = SKILL / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
