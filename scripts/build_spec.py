#!/usr/bin/env python3
"""Assembles docs/SPECIFICATION.md from modular chapters in docs/spec/.

Usage:
    python scripts/build_spec.py          # rebuild docs/SPECIFICATION.md
    python scripts/build_spec.py --check  # fail if docs/SPECIFICATION.md has drifted
"""

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEC_DIR = REPO_ROOT / "docs" / "spec"
SPEC_FILE = REPO_ROOT / "docs" / "SPECIFICATION.md"


def assemble_spec() -> str:
    chapters = sorted(
        p for p in SPEC_DIR.glob("*.md")
        if p.name != "README.md"
    )
    if not chapters:
        raise RuntimeError(f"No chapter files found in {SPEC_DIR}")
    parts = [p.read_text(encoding="utf-8") for p in chapters]
    return "".join(parts)


def main() -> int:
    check_only = "--check" in sys.argv[1:]
    assembled = assemble_spec()
    if check_only:
        current = SPEC_FILE.read_text(encoding="utf-8") if SPEC_FILE.is_file() else ""
        if current != assembled:
            sys.stderr.write(
                "FAIL: docs/SPECIFICATION.md has drifted from docs/spec/*.md!\n"
                "Run 'python scripts/build_spec.py' to synchronize.\n"
            )
            return 1
        print(f"OK: docs/SPECIFICATION.md matches docs/spec/*.md ({len(assembled)} chars).")
        return 0

    SPEC_FILE.write_text(assembled, encoding="utf-8", newline="\n")
    print(f"Generated {SPEC_FILE} ({len(assembled)} chars) from {SPEC_DIR}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
