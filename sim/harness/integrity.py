"""Pre-simulation proof that the pinned models are present, intact and loadable.

Checked on every ``run`` / ``selftest``, with no override:

1. the model libraries match the hashes pinned in sim/pdk.json;
2. the OSDI binaries were built by sim/tools/build_osdi.py from the pinned
   Verilog-A sources (its receipt names exactly these bytes);
3. ngspice can load them and solve one LV/HV NMOS/PMOS operating point.

Returns the identity recorded in evidence: hashes, compiler, simulator.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from .pdk import Pdk

RECEIPT = "receipt.json"
#: Pinned OSDI toolchain; a receipt that names anything else is not reused.
OPENVAF_TAG = "v24.0.1mob"
OPENVAF_SHA256 = "3297e32f68becf5e0d4709d7f731d7d26f87f88dc136041334677d3ab36279e3"
LLVM_SHA256 = "f1f058fff19f9d711c32b9efe5cd473dd2f0e7d5338d082fa5a25858322048cd"
BUILD_PINS = {
    "compiler_release": OPENVAF_TAG,
    "compiler_archive_sha256": OPENVAF_SHA256,
    "libllvm_deb_sha256": LLVM_SHA256,
    "build_flags": ["-D__NGSPICE__"],  # mirrors the PDK's openvaf-compile-va.sh
    "platform": "linux-x86_64",
}
BUILD_HINT = "build them with: python3 sim/tools/build_osdi.py"
PROBE_DEVICES = ("sg13_lv_nmos", "sg13_lv_pmos", "sg13_hv_nmos", "sg13_hv_pmos")


class IntegrityError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise IntegrityError(f"cannot read {path}: {exc.strerror or exc}") from exc


def verify_models(pdk: Pdk) -> dict:
    """Hash every pinned file, and require every file a deck loads to be one."""
    pinned_rels = {rel for rel, _ in pdk.model_sha256}
    loaded = (*pdk.model_lib_rels, *filter(None, [pdk.design_include_rel]))
    unpinned = [rel for rel in loaded if rel not in pinned_rels]
    if unpinned:
        raise IntegrityError(
            f"decks would load unpinned model file(s): {', '.join(unpinned)}; "
            "only files listed in sim/pdk.json model_sha256 may be used")
    for rel, pinned in pdk.model_sha256:
        found = sha256(pdk.path / rel)
        if found != pinned:
            raise IntegrityError(
                f"model file {pdk.path / rel} differs from the pinned release "
                f"(sha256 {found}, expected {pinned}); re-fetch with sim/tools/fetch_pdk.py")
    return dict(pdk.model_sha256)


def verify_osdi(pdk: Pdk) -> dict:
    if not pdk.osdi_names:
        return {}
    receipt_path = pdk.osdi_dir / RECEIPT
    missing = [p.name for p in (*pdk.osdi_libs, receipt_path) if not p.is_file()]
    if missing:
        raise IntegrityError(f"missing {', '.join(missing)} in {pdk.osdi_dir}; {BUILD_HINT}")
    try:
        receipt = json.loads(receipt_path.read_text())
        outputs, sources = receipt["outputs"], receipt["va_sha256"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise IntegrityError(f"unusable {receipt_path}: {exc!r}; {BUILD_HINT}") from exc
    if sources != dict(pdk.va_sha256):
        raise IntegrityError(f"OSDI binaries were built from other Verilog-A sources; {BUILD_HINT}")
    stale = [key for key, value in BUILD_PINS.items() if receipt.get(key) != value]
    if stale:
        raise IntegrityError(
            f"OSDI build receipt differs from the pinned {', '.join(stale)}; {BUILD_HINT} --force")
    for lib in pdk.osdi_libs:
        if outputs.get(lib.name) != sha256(lib):
            raise IntegrityError(f"{lib} does not match its build receipt; {BUILD_HINT} --force")
    return receipt


def probe_load(pdk: Pdk, ngspice: str = "ngspice") -> None:
    lines = ["* sg13g2 model load probe"]
    lines += [f'.lib "{lib}" mos_tt' for lib in pdk.model_libs]
    for i, device in enumerate(PROBE_DEVICES):
        lines += [f"v{i} d{i} 0 0.1", f"x{i} d{i} 0 0 0 {device} w=1u l=0.6u"]
    lines += [".control"]
    lines += [f"pre_osdi {lib}" for lib in pdk.osdi_libs]
    lines += ["op"] + [f"print i(v{i})" for i in range(len(PROBE_DEVICES))]
    lines += [".endc", ".end", ""]
    with tempfile.TemporaryDirectory() as work:
        deck = Path(work) / "probe.cir"
        deck.write_text("\n".join(lines))
        try:
            proc = subprocess.run([ngspice, "-b", str(deck)], capture_output=True,
                                  text=True, cwd=work, timeout=120, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise IntegrityError(f"ngspice model-load probe did not run: {exc}") from exc
    output = proc.stdout + proc.stderr
    bad = [ln for ln in output.splitlines() if any(
        s in ln.lower() for s in ("unknown model type", "couldn't be loaded",
                                  "unable to find definition", "error"))]
    solved = all(f"i(v{i}) =" in output for i in range(len(PROBE_DEVICES)))
    if proc.returncode or bad or not solved:
        raise IntegrityError(
            "ngspice cannot load the SG13G2 MOS models "
            f"(exit {proc.returncode}): {'; '.join(bad[:3]) or output[-500:]}\n"
            f"Check ngspice has OSDI support and {BUILD_HINT} --force")


def verify(pdk: Pdk, ngspice_version: str) -> dict:
    identity = {"ngspice_version": ngspice_version, "model_sha256": verify_models(pdk)}
    receipt = verify_osdi(pdk)
    if pdk.osdi_names:
        probe_load(pdk)
        exe = Path(shutil.which("ngspice"))
        identity["ngspice_binary_sha256"] = sha256(exe.resolve())
        identity["osdi"] = receipt
    return identity
