#!/usr/bin/env python3
"""Write Blocklist.txt and light.txt from lists.toml. --check only compares."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import sync  # noqa: E402


def stale(root=ROOT):
    """Generated files that do not match lists.toml."""
    wanted = sync.render_generated(sync.load_catalogue(root))
    return [name for name, text in wanted.items()
            if not (root / name).is_file() or (root / name).read_bytes() != text.encode()]


def main():
    if "--check" in sys.argv[1:]:
        names = stale()
        for name in names:
            print(f"{name} is out of date: run python3 tools/build.py", file=sys.stderr)
        return 1 if names else 0
    for name, text in sync.render_generated(sync.load_catalogue(ROOT)).items():
        (ROOT / name).write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
