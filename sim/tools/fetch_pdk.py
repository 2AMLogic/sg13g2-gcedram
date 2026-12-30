#!/usr/bin/env python3
"""Fetch the PDK release pinned in sim/pdk.json into <dest>/ihp-sg13g2.

Usage: python3 sim/tools/fetch_pdk.py <dest-root>; then export PDK_ROOT=<dest-root>.
Only the ngspice models, Verilog-A sources and process documents are
extracted. The archive is verified against the pinned sha256 first.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
KEEP = ("libs.tech/ngspice/", "libs.tech/verilog-a/", "libs.doc/doc/")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    pin = json.loads((SIM / "pdk.json").read_text())
    dest = Path(argv[0]).resolve()
    target = dest / pin["default_variant"]
    if target.exists():
        print(f"error: {target} already exists; choose a new directory", file=sys.stderr)
        return 1
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / f"ihp-open-pdk-{pin['release_tag']}.tar.gz"
    if not archive.is_file():
        urllib.request.urlretrieve(pin["release_url"], archive)
    digest = hashlib.sha256()
    with archive.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != pin["tarball_sha256"]:
        archive.unlink()
        print("error: archive sha256 mismatch; removed", file=sys.stderr)
        return 1
    with tarfile.open(archive) as tar:
        for member in tar:
            parts = member.name.split("/", 2)
            if len(parts) < 3 or parts[1] != pin["default_variant"]:
                continue
            if not (member.isfile() and parts[2].startswith(KEEP)):
                continue
            member.name = f"{parts[1]}/{parts[2]}"
            tar.extract(member, dest, filter="data")
    (target / ".fetched-version").write_text(pin["release_tag"].lstrip("v") + "\n")
    archive.unlink()
    print(f"ok: {target}; export PDK_ROOT={dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
