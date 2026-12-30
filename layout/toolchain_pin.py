"""Shared check of layout/toolchain.json: every layout runner calls this first."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

PIN_FILE = Path(__file__).with_name("toolchain.json")


class PinError(RuntimeError):
    pass


def check_klt(klt: str | None = None) -> str:
    """Return the `klt --version` string, or raise naming what is wrong and the fix."""
    klt = klt or os.environ.get("KLT", "klt")
    pin = json.loads(PIN_FILE.read_text())
    fix = f'install with: uv tool install "{pin["klt_install"]}" (or set KLT to that build)'
    help_text = subprocess.run([klt, "--help"], capture_output=True, text=True, check=True).stdout
    for command in pin["klt_required_commands"]:
        if not re.search(rf"^    {re.escape(command)}(\s|$)", help_text, re.M):
            raise PinError(f"`klt {command}` is missing from this install; {fix}")
    version = subprocess.run([klt, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    built = re.search(r"\+g([0-9a-f]+)", version)
    if not built or not pin["klt_last_verified_commit"].startswith(built.group(1)):
        raise PinError(f"{version} is not the pinned commit {pin['klt_last_verified_commit']}; {fix}")
    return version
