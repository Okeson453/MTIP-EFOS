#!/usr/bin/env python3
"""Scan tracked files for secret-like values. Placeholders are allowed."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = (
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("github_pat", re.compile(r"ghp_[A-Za-z0-9]{36}")),
    ("github_fine_grained", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("xai_live_key", re.compile(r"xai-[A-Za-z0-9]{20,}")),
)
ALLOW_SUBSTRINGS = (
    "CHANGE_ME",
    "dev-only",
    "test-secret-key-not-for-production-use",
    "example",
    "placeholder",
)
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2"}


def tracked_files() -> list[Path]:
    output = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        text=True,
    )
    return [ROOT / line for line in output.splitlines() if line]


def main() -> int:
    findings: list[str] = []
    scanned = 0
    for path in tracked_files():
        if path.suffix.lower() in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        scanned += 1
        rel = path.relative_to(ROOT).as_posix()
        for name, pattern in PATTERNS:
            for match in pattern.finditer(text):
                snippet = match.group(0)
                if any(token in snippet for token in ALLOW_SUBSTRINGS):
                    continue
                findings.append(f"{rel}: {name}")
        if rel in {".env", ".env.production"}:
            findings.append(f"{rel}: tracked environment file")
    print(f"scanned_files={scanned}")
    if findings:
        print("secret_findings:")
        for item in findings:
            print(f"  {item}")
        return 1
    print("secret_findings=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
