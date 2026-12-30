#!/usr/bin/env python3
"""Build the PSP103 OSDI libraries from the pinned PDK's Verilog-A sources.

    python3 sim/tools/build_osdi.py [--force]   # build (linux x86_64)
    python3 sim/tools/build_osdi.py --check     # verify models + load them

Output goes to sim/_osdi/ (or $SG13G2_OSDI_DIR), untracked, with receipt.json
naming the compiler, source and binary hashes. The compiler and the libLLVM it
needs are checksum-pinned below and unpacked under sim/_tools/; nothing is
installed on the host. Requires curl and dpkg-deb.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))

from harness import integrity  # noqa: E402
from harness.pdk import find_pdk  # noqa: E402

OPENVAF_TAG = "v24.0.1mob"
OPENVAF_ASSET = f"openvaf-r-{OPENVAF_TAG}-linux-x86_64.tar.gz"
OPENVAF_URL = ("https://github.com/OpenVAF/OpenVAF-Reloaded/releases/download/"
               f"{OPENVAF_TAG}/{OPENVAF_ASSET}")
OPENVAF_SHA256 = "3297e32f68becf5e0d4709d7f731d7d26f87f88dc136041334677d3ab36279e3"
# openvaf-r ships lib/libLLVM.so.21.1 as a dangling symlink; supply the real one.
LLVM_URL = ("https://apt.llvm.org/noble/pool/main/l/llvm-toolchain-21/"
            "libllvm21_21.1.8~++20251221032922+2078da43e25a-1~exp1~20251221153059.70_amd64.deb")
LLVM_SHA256 = "f1f058fff19f9d711c32b9efe5cd473dd2f0e7d5338d082fa5a25858322048cd"


def fetch(url: str, sha: str, dest: Path) -> Path:
    if not dest.is_file():
        subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(dest), url], check=True)
    found = integrity.sha256(dest)
    if found != sha:
        dest.unlink()
        raise SystemExit(f"error: sha256 mismatch for {url}: {found}")
    return dest


def build(pdk) -> None:
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise SystemExit("error: only the linux x86_64 compiler is pinned")
    va_dir = pdk.path / "libs.tech" / "verilog-a" / "psp103"
    for rel, pinned in pdk.va_sha256:
        if integrity.sha256(pdk.path / rel) != pinned:
            raise SystemExit(f"error: {rel} differs from the pinned release")

    tools = SIM / "_tools"
    tools.mkdir(exist_ok=True)
    archive = fetch(OPENVAF_URL, OPENVAF_SHA256, tools / OPENVAF_ASSET)
    deb = fetch(LLVM_URL, LLVM_SHA256, tools / "libllvm21.deb")
    compiler_dir, llvm_dir = tools / "openvaf", tools / "llvm"
    for directory in (compiler_dir, llvm_dir):
        shutil.rmtree(directory, ignore_errors=True)
        directory.mkdir()
    with tarfile.open(archive) as tar:
        tar.extractall(compiler_dir, filter="tar")
    subprocess.run(["dpkg-deb", "-x", str(deb), str(llvm_dir)], check=True)
    compiler = next(compiler_dir.rglob("openvaf-r"))
    env = dict(os.environ, LD_LIBRARY_PATH=str(llvm_dir / "usr/lib/x86_64-linux-gnu"))
    version = subprocess.run([str(compiler), "--version"], env=env, check=True,
                             capture_output=True, text=True).stdout.strip()

    pdk.osdi_dir.mkdir(parents=True, exist_ok=True)
    for name, lib in zip(pdk.osdi_names, pdk.osdi_libs):
        # -D__NGSPICE__ mirrors the PDK's own openvaf-compile-va.sh.
        subprocess.run([str(compiler), "-D__NGSPICE__", "-o", str(lib),
                        f"{Path(name).stem}.va"], cwd=va_dir, env=env, check=True)
    receipt = {
        "compiler": version, "compiler_release": OPENVAF_TAG,
        "compiler_archive_sha256": OPENVAF_SHA256, "libllvm_deb_sha256": LLVM_SHA256,
        "build_flags": ["-D__NGSPICE__"], "platform": "linux-x86_64",
        "va_sha256": dict(pdk.va_sha256),
        "outputs": {lib.name: integrity.sha256(lib) for lib in pdk.osdi_libs},
    }
    (pdk.osdi_dir / integrity.RECEIPT).write_text(json.dumps(receipt, indent=2) + "\n")


def main(argv: list[str]) -> int:
    if set(argv) - {"--check", "--force"}:
        print(__doc__, file=sys.stderr)
        return 2
    pdk = find_pdk(SIM)
    try:
        integrity.verify_models(pdk)
        if "--check" not in argv:
            try:
                if "--force" in argv:
                    raise integrity.IntegrityError("forced")
                integrity.verify_osdi(pdk)
            except integrity.IntegrityError:
                build(pdk)
        integrity.verify_osdi(pdk)
        integrity.probe_load(pdk)
    except integrity.IntegrityError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"ok: OSDI models verified and loadable in {pdk.osdi_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
