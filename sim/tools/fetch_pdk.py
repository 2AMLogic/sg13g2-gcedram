#!/usr/bin/env python3
"""Fetch the PDK release pinned in sim/pdk.json into <dest>/ihp-sg13g2.

The default install includes ngspice models, Verilog-A and process documents.
Pass --layout to also install the KLayout and Magic technology trees.
The release archive is checked against the pinned SHA-256 before extraction.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
KEEP = ("libs.tech/ngspice/", "libs.tech/verilog-a/", "libs.doc/doc/")
LAYOUT_KEEP = ("libs.tech/klayout/", "libs.tech/magic/")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest_root", type=Path)
    parser.add_argument("--layout", action="store_true", help="include KLayout and Magic files")
    args = parser.parse_args(argv)
    keep = KEEP + LAYOUT_KEEP if args.layout else KEEP
    pin = json.loads((SIM / "pdk.json").read_text())
    dest = args.dest_root.resolve()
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
            if not (member.isfile() and parts[2].startswith(keep)):
                continue
            member.name = f"{parts[1]}/{parts[2]}"
            tar.extract(member, dest, filter="data")
    (target / ".fetched-version").write_text(pin["release_tag"].lstrip("v") + "\n")
    archive.unlink()
    print(f"ok: {target}; export PDK_ROOT={dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
