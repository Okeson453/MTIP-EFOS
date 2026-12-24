#!/usr/bin/env python3
"""Fail if README.md or docs/ contain broken relative Markdown links."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
SKIP_PREFIXES = ("http://", "https://", "mailto:", "#")


def markdown_files() -> list[Path]:
    files = [ROOT / "README.md"]
    files.extend(sorted((ROOT / "docs").rglob("*.md")))
    files.extend(
        [
            ROOT / "CONTRIBUTING.md",
            ROOT / "SECURITY.md",
            ROOT / "CODE_OF_CONDUCT.md",
            ROOT / "CHANGELOG.md",
        ]
    )
    return [path for path in files if path.is_file()]


def target_path(source: Path, raw: str) -> Path | None:
    href = raw.strip().split()[0].strip("<>")
    if not href or href.startswith(SKIP_PREFIXES):
        return None
    href = href.split("#", 1)[0]
    if not href:
        return None
    return (source.parent / href).resolve()


def main() -> int:
    broken: list[str] = []
    checked = 0
    for source in markdown_files():
        text = source.read_text(encoding="utf-8")
        for match in LINK_RE.finditer(text):
            resolved = target_path(source, match.group(1))
            if resolved is None:
                continue
            checked += 1
            try:
                resolved.relative_to(ROOT)
            except ValueError:
                broken.append(f"{source.relative_to(ROOT)} -> {match.group(1)} (escapes repo)")
                continue
            if not resolved.exists():
                broken.append(f"{source.relative_to(ROOT)} -> {match.group(1)}")
    print(f"checked_links={checked}")
    if broken:
        print("broken_links:")
        for item in broken:
            print(f"  {item}")
        return 1
    print("broken_links=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
