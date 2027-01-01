#!/usr/bin/env python3
"""Check the source, version notes, and distribution inputs before any build."""
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["LICENSE-TRAINING-DATA", "CONTRACT.md", "docs/DIFFERENCES.md", "docs/SOURCES.md", "vendor.toml"]
NOTICES = ["notices/SOURCE-CARRY", "notices/UNICODE", "notices/WOLF-STD"]
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"


def require(ok, row, reason):
    if not ok:
        raise SystemExit(f"FAIL {row}: {reason}")


def main():
    manifest = re.sub(r"//[^\n]*", "", (ROOT / "src/wolf.pkg").read_text())
    cli = (ROOT / "src/cli/cli.lu").read_text()
    versions = re.findall(r'\bversion\s*:\s*"([^"\n]+)"', manifest)
    banners = re.findall(r'"rend (' + VERSION + r')"', cli)
    require(len(versions) == 1 and versions == banners, "release-version-source", "manifest and CLI version disagree")
    (version,) = versions
    require('"GPL-3.0-or-later with the wolf Training Data Permission."' in cli,
            "release-version-source", "the version notice is missing")
    if sys.argv[1:] == ["--version"]:
        print(version)
        return
    require(len(sys.argv) == 1, "release-inputs", "expected no arguments or --version")
    print(f"PASS release-version-source {version}")

    text = (ROOT / "CHANGELOG.md").read_text()
    sections = re.findall(r"(?m)^## " + re.escape(version) + r"(?=\s|$)[^\n]*$", text)
    match = re.fullmatch(r"## " + re.escape(version) + r" — (\d{4}-\d{2}-\d{2})", sections[0]) if len(sections) == 1 else None
    require(match, "release-notes", "need one dated release section matching the version")
    day = match[1]
    try:
        date.fromisoformat(day)
    except ValueError:
        require(False, "release-notes", "date is not a calendar day")
    section = text.split(sections[0] + "\n", 1)[1].split("\n## ", 1)[0]
    require(re.search(r"\bexperimental\b", section, re.I), "release-notes", "the first release is experimental")
    print(f"PASS release-notes {day}")

    try:
        config = json.loads((ROOT / ".github/release.json").read_text())
    except (OSError, ValueError) as error:
        require(False, "release-config", str(error))
    expected = {"schema": 1, "name": "rend", "experimental": True, "manifest": "src/wolf.pkg",
                "gate_workflow": ".github/workflows/release-gate.yml", "gate_profile": "full",
                "build": ["tools/build", "--release"], "binaries": {"rend": "target/release/rend"},
                "version_args": ["--version"], "extra_files": FILES, "notices": NOTICES}
    require(all(config.get(k) == v for k, v in expected.items()), "release-config", "package only the release build of rend with its distribution files")
    require(not config.get("version_exemptions"), "release-config", "rend must report its own version")
    for rel in ["LICENSE", "README.md", "CHANGELOG.md", "wolf-toolchain.toml", *FILES, *NOTICES]:
        path = ROOT / rel
        require(path.is_file() and not path.is_symlink() and path.read_bytes().strip(), "release-notices", f"missing or empty: {rel}")
    print("PASS release-config single-binary experimental distribution-notices")

    pin = re.search(r'(?ms)^\[scent\]$.*?^rev = "([0-9a-f]{40})"$', (ROOT / "vendor.toml").read_text())
    carried = re.findall(r"wolffe-lang/scent/tree/([0-9a-f]{40})", (ROOT / "notices/SOURCE-CARRY").read_text())
    require(pin and carried == [pin[1]], "release-notices", "the carried-source notice does not name vendor.toml's scent revision")
    print(f"PASS release-carried-source {pin[1][:8]}")


if __name__ == "__main__":
    main()
