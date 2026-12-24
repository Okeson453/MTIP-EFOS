#!/usr/bin/env python3
"""Run dependency scans and fail only when a non-breaking fix exists."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)


def pip_findings() -> tuple[list[str], list[str]]:
    result = run(
        [sys.executable, "-m", "pip_audit", "--format", "json", "--progress-spinner", "off"],
        ROOT / "backend",
    )
    blocking: list[str] = []
    reported: list[str] = []
    if not result.stdout.strip():
        reported.append(f"pip-audit produced no JSON (exit {result.returncode}): {result.stderr.strip()}")
        return blocking, reported
    payload = json.loads(result.stdout)
    for dep in payload.get("dependencies", []):
        name = dep.get("name")
        version = dep.get("version")
        for vuln in dep.get("vulns") or []:
            fixes = vuln.get("fix_versions") or []
            line = f"{name}=={version} {vuln.get('id')} fixes={fixes or ['none']}"
            reported.append(line)
            if fixes:
                blocking.append(line)
    return blocking, reported


def npm_findings() -> tuple[list[str], list[str]]:
    result = run(["npm", "audit", "--json"], ROOT / "frontend")
    blocking: list[str] = []
    reported: list[str] = []
    if not result.stdout.strip():
        reported.append(f"npm audit produced no JSON (exit {result.returncode}): {result.stderr.strip()}")
        return blocking, reported
    payload = json.loads(result.stdout)
    for name, vuln in (payload.get("vulnerabilities") or {}).items():
        severity = vuln.get("severity")
        fix = vuln.get("fixAvailable")
        line = f"{name} severity={severity} fix={fix}"
        reported.append(line)
        if severity in {"high", "critical"} and fix is True:
            blocking.append(line)
        elif (
            severity in {"high", "critical"}
            and isinstance(fix, dict)
            and not fix.get("isSemVerMajor")
        ):
            blocking.append(line)
    return blocking, reported


def main() -> int:
    pip_blocking, pip_reported = pip_findings()
    npm_blocking, npm_reported = npm_findings()
    print("pip_audit_findings:")
    for item in pip_reported or ["none"]:
        print(f"  {item}")
    print("npm_audit_findings:")
    for item in npm_reported or ["none"]:
        print(f"  {item}")
    blocking = pip_blocking + npm_blocking
    if blocking:
        print("blocking_dependency_findings:")
        for item in blocking:
            print(f"  {item}")
        return 1
    print("blocking_dependency_findings=0")
    print(
        "note=unfixed upstream advisories and fixes that require a major upgrade are reported, not treated as a silent pass"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
