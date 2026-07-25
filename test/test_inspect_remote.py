#!/usr/bin/env python3
"""Run skill-search/inspect_remote.py with editable settings and save its output."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path


# Edit these settings before running this file.
URLS = [
    "https://raw.githubusercontent.com/0pen-Sourcer/Hearth/"
    "main/hearth/skills/make-pptx/SKILL.md"
]
WORKERS = 5


TEST_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TEST_DIR.parent
SCRIPT = PROJECT_ROOT / "skill-search" / "scripts" / "inspect_remote.py"
OUTPUT = TEST_DIR / "inspect_remote-output.json"


def main():
    command = [
        sys.executable,
        str(SCRIPT),
        "--json",
        "--workers",
        str(WORKERS),
    ]
    for url in URLS:
        command.extend(["--url", url])

    started = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError:
            payload = {
                "status": "error",
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        exit_code = completed.returncode
    except subprocess.TimeoutExpired as error:
        payload = {
            "status": "error",
            "error": "inspect_remote.py timed out after 60 seconds",
            "stdout": error.stdout or "",
            "stderr": error.stderr or "",
        }
        exit_code = 124

    payload["benchmark"] = {
        "wall_clock_ms": round((time.monotonic() - started) * 1000, 3),
        "network_timings": payload.get("network_timings", []),
    }
    payload["test_configuration"] = {
        "urls": URLS,
        "workers": WORKERS,
    }
    OUTPUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Saved output to {OUTPUT}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
