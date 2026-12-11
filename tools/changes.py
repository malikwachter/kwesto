"""Writes the release notes of all version tags into app/changes.json (read by app/changes.py).

    python3 tools/changes.py            # in the project folder, writes app/changes.json
    python3 tools/changes.py out.json   # somewhere else

The release workflow runs it before building the image. Run it locally to try the version line and the
news popup; delete app/changes.json afterwards to be back on "dev". The file is in .gitignore.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def tag_field(tag, field):
    return git("for-each-ref", f"refs/tags/{tag}", f"--format=%({field})").strip()


def versions():
    """[{"version": "0.3.0", "date": "2026-12-11", "text": "…"}] for every tag like v1.2.3.
    The tag's first line (its title, "Kwesto v0.3.0") is left out: the app shows the version itself.
    creatordate = when the tag was made (for a tag without text: its commit's date)."""
    tags = [t for t in git("for-each-ref", "refs/tags", "--format=%(refname:short)").split()
            if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    return [{"version": t[1:], "date": tag_field(t, "creatordate:short"), "text": tag_field(t, "contents:body")}
            for t in tags]


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "app" / "changes.json"
    found = versions()
    out.write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(found)} versions written to {out}")
