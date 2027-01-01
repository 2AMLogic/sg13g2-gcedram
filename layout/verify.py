#!/usr/bin/env python3
"""Verify and extract the bitcell tiles; write an append-only record.

Run from the repo root with a clean tree (commit the layout first)::

    uv run --no-project --with klayout==0.30.12 python3 layout/verify.py

Needs the pinned `klt` (layout/toolchain.json), a standalone `klayout`,
`magic`, and the pinned PDK under $PDK_ROOT (default ~/share/pdk). Exits
non-zero, leaving no record, if any check fails.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import klayout.db as kdb

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "layout"), str(ROOT / "layout" / "bitcell")]
import generate as gen  # noqa: E402
import toolchain_pin  # noqa: E402

KLT = os.environ.get("KLT", "klt")
PDK_ROOT = Path(os.environ.get("PDK_ROOT") or Path.home() / "share" / "pdk").expanduser().resolve()
PDK = PDK_ROOT / "ihp-sg13g2"
DRC_DIR = PDK / "libs.tech" / "klayout" / "tech" / "drc"
MAGIC_DIR = PDK / "libs.tech" / "magic"
MAGIC_EXTRACT_TECH = "ihp-sg13g2-extract.tech"
NATIVE = {"main": "ihp-sg13g2.drc", "maximal": "rule_decks/sg13g2_maximal.drc"}
# 6T SRAM references, um^2/bit (sources in issue #7; issue #1 picks the binding one)
SRAM_6T = {"foundry_RM_IHPSG13": 2.810 * 1.070, "sg13g2_sram_drawn": 10.346}
# Carried into every record. Re-read these when the pin or the PDK changes.
LIMITATIONS = [
    "klt (pinned sg13g2 deck) has no GatPoly, diffusion or contact capacitance, so its WWL and 3T "
    "RWL coupling is unreported (2AMLogic/klayout-tools#12312).",
    "klt omits nonadjacent Metal1/Metal3 overlap for all three tiles. Reported SN–WBL values "
    "cover only the deck's modeled terms (same-layer Metal1 in these tiles). The JSON includes "
    "the full-tile omitted overlap in um^2 under unmodelled_overlap_by_layer_pair, where 0/2 "
    "means Metal1/Metal3.",
    "klt same-layer lateral coupling depends on polygon order and can drop one side "
    "(2AMLogic/klayout-tools#12311). The LV 2T 4x4 and 6x6 arrays disagree on RWL for otherwise "
    "identical bits (0.0402 vs 0.0213 fF). The extractor also adds lateral coupling while retaining "
    "substrate fringe and omits fringe shielding. The values are partial estimates with unknown "
    "error direction relative to silicon.",
    "magic (PDK ihp-sg13g2-extract.tech, default nominal style) adds GatPoly area, fringe, sidewall "
    "and overlap terms. It has no calibration against a field solver or silicon.",
    "Neither extractor computes contact (Cont) fringe or coupling, including the storage node's two "
    "contacts to nearby gates and contacts.",
    "The stock Magic substrate term includes the FET gate-area contribution shown in the table. "
    "To remove this contribution when combining Magic parasitics with PSP, use the control substrate "
    "value (stock substrate minus the measured contribution). PSP supplies the bias-dependent "
    "intrinsic gate, gate-overlap and junction capacitance. "
    "Poly-to-diffusion fringe near a gate may also overlap device-model terms.",
    "Nominal process only: no capacitance corners, temperature or mismatch.",
    "PDK DRC: main and maximal decks on the extraction tiles. Density and antenna tables were not run.",
    "The area layouts include substrate ties and line terminations. Wordline straps, routing "
    "between banks and periphery are excluded.",
]
SUBARRAY = 32
HV_BANK_COLS = 16    # LU.b: a 32-column HV bank exceeds the 20 um active-to-tap limit.
HV_BANK_GAP_UM = 1.0  # clear space between the independently terminated HV banks' bounding boxes


def fail(msg: str):
    sys.exit(f"FAIL: {msg}")


def run(cmd, ok=(0,), cwd=ROOT, **kw):
    p = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, **kw)
    if p.returncode not in ok:
        fail(f"exit {p.returncode}: {' '.join(map(str, cmd))}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return p.stdout


def scrub(text: str) -> str:
    """Drop host paths from committed evidence."""
    return text.replace(str(ROOT) + "/", "").replace(str(ROOT), ".").replace(str(Path.home()), "~")


def klt_json(args, out: Path, ok=(0,)):
    text = run([KLT, *args, "--format", "json"], ok=ok)
    out.write_text(scrub(text))
    return json.loads(text)


# ----------------------------------------------------------------- DRC / LVS


def bad_fixture(path: Path) -> None:
    """Known-bad layout: Metal1 0.10 apart (M1.b), a 0.10 wide line (M1.a) and a
    contact 0.04 from a gate (Cnt.f, which only the maximal deck checks)."""
    ly = kdb.Layout()
    ly.dbu = 0.001
    top = ly.create_cell("drc_negative_control")
    m1 = ly.layer(*gen.METAL1)
    for x in (0.0, 0.30):
        top.shapes(m1).insert(kdb.DBox(x, 0.0, x + 0.20, 2.0))
    top.shapes(m1).insert(kdb.DBox(1.0, 0.0, 1.10, 2.0))
    for layer, b in ((gen.ACTIV, kdb.DBox(3.0, 0.0, 3.30, 1.0)),
                     (gen.GATPOLY, kdb.DBox(2.8, 0.40, 3.50, 0.53)),
                     (gen.CONT, kdb.DBox(3.07, 0.20, 3.23, 0.36))):
        top.shapes(ly.layer(*layer)).insert(b)
    gen.write_gds(ly, path)


def require_no_sram_marker(gds: Path) -> None:
    layout = kdb.Layout()
    layout.read(str(gds))
    layer = layout.find_layer(*gen.SRAM_MARKER)
    if layer is not None and any(
        not kdb.Region(top.begin_shapes_rec(layer)).is_empty() for top in layout.top_cells()
    ):
        fail(f"{gds.name} contains SRAM marker geometry on drawing layer 25/0")


def native_drc(gds: str | Path, deck: str, out: Path, bad: Path, ok=(0,)) -> dict:
    return klt_json(["drc", gds, "--engine", "klayout", "--deck-file", DRC_DIR / NATIVE[deck],
                     "--pdk", "ihp-sg13g2", "--pdk-root", PDK_ROOT, "--deck-var", "threads=2",
                     "--expect-rule-categories-file", f"layout/drc-categories/{deck}.txt",
                     "--negative-control", bad, "--portable-paths"], out, ok=ok)


def drc(gds: str, name: str, rec: Path, bad: Path) -> dict:
    out = {}
    r = klt_json(["drc", gds, "--deck", "sg13g2", "--portable-paths",
                  "--negative-control", bad], rec / f"{name}.drc-curated.json")
    if r["status"] != "clean" or r["violation_count"]:
        fail(f"curated DRC on {name}: {r['status']} {r['rule_counts']}")
    out["curated"] = r["status"]
    for deck in NATIVE:
        r = native_drc(gds, deck, rec / f"{name}.drc-pdk-{deck}.json", bad)
        if r["status"] != "clean" or r["violation_count"]:
            fail(f"PDK {deck} DRC on {name}: {r['status']} {r['rule_counts']}")
        out[f"pdk_{deck}"] = r["status"]
    return out


def lvs_request(gds: str, top: str, ref) -> str:
    return json.dumps({
        "layout": {"file": gds, "deck": "sg13g2", "top": top},
        "reference": {"netlist": str(ref), "top": top, "form": "subckt-call", "deck": "sg13g2"},
        "options": {
            "compare_mos_flavour": True,  # off by default: HV would match LV
            "strict_top_level_pin_count": True,  # reject a missing external terminal
        },
    })


def lvs(gds: str, top: str, cell, rec: Path, scratch: Path) -> str:
    ref = f"design/bitcell/{top}.spice"
    r = klt_json(["lvs", lvs_request(gds, top, ref)], rec / f"{top}.lvs.json")
    if r["status"] != "match" or r["error_count"]:
        fail(f"LVS on {top}: {r['status']} {r['category_counts']}")
    # Keep WBL1 on the instances so the port control only changes external access.
    text = (ROOT / ref).read_text()
    flavour = ("sg13_hv_nmos", "sg13_lv_nmos") if cell.hv_write else ("sg13_lv_nmos", "sg13_hv_nmos")
    controls = {
        "flavour": text.replace(flavour[0], flavour[1], 1),
        "wiring": text.replace("XMW1_1 WBL1 WWL1", "XMW1_1 WBL1 WWL2", 1),
        "missing-port": re.sub(r"(?m)^(\.subckt [^\n]*?) WBL1(?= |$)", r"\1", text, count=1),
    }
    for kind, bad in controls.items():
        if bad == text:
            fail(f"LVS negative control {kind} did not change {ref}")
        path = scratch / f"{top}.{kind}.spice"
        path.write_text(bad)
        r = json.loads(run([KLT, "lvs", lvs_request(gds, top, path), "--format", "json"], ok=(3,)))
        if r["status"] != "mismatch":
            fail(f"LVS negative control {kind} on {top} did not mismatch")
        if kind == "missing-port" and not r["category_counts"].get("pin.count"):
            fail(f"LVS missing-port control on {top} did not report a pin-count mismatch")
    return "match (flavour, wiring and missing-port negative controls mismatch)"


# ---------------------------------------------------------------- extraction


def roles(cell, i: int, j: int) -> dict[str, str]:
    r = {"WWL": f"WWL{i}", "RWL": f"RWL{i}", "WBL": f"WBL{j}", "RBL": f"RBL{j}"}
    if cell.three_t:
        r["VSS"] = "VSS"
    return r


def summarise(cell, i, j, ground_ff: float, coupled: dict[str, float], *,
              missing_pair_ff: float | None = 0.0) -> dict:
    """Split one storage node's capacitance into own lines and everything else."""
    own = roles(cell, i, j)
    out = {"to_substrate": ground_ff}
    for role, net in own.items():
        out[role] = coupled.get(net, missing_pair_ff)
    others = {n: c for n, c in coupled.items() if n not in own.values()}
    for kind in ("WWL", "RWL", "WBL", "RBL", "SN"):
        out[f"neighbour_{kind}"] = sum(c for n, c in others.items() if n.startswith(kind))
    out["other"] = sum(c for n, c in others.items() if not re.match(r"(WWL|RWL|WBL|RBL|SN)\d", n))
    out["total"] = ground_ff + sum(coupled.values())
    return {k: round(v, 6) if v is not None else None for k, v in out.items()}


def extract_klt(gds: str, top: str, cell, bits, rec: Path, scratch: Path):
    netlist = scratch / f"{top}.klt-pex.spice"
    cmd = ["extract", gds, "--deck", "sg13g2", "--parasitics", "--critical-net-all",
           "-o", netlist]
    text = run([KLT, *cmd, "--format", "json"])
    report = json.loads(text)
    par = report["parasitics"]
    if par["lateral_coupling"] != "computed":
        fail(f"lateral coupling not computed on {top}: {par['lateral_coupling']}")
    nets = {n["net"]: n for n in par["nets"]}
    out = {}
    for i, j in bits:
        n = nets[f"SN{i}_{j}"]
        coupled = {c["net"]: c["capacitance_ff"] for c in n["coupled"]}
        out[f"{i},{j}"] = summarise(cell, i, j, n["capacitance_ff"], coupled, missing_pair_ff=None)
    if rec:
        (rec / f"{top}.klt-pex.spice").write_text(scrub(netlist.read_text()))
        (rec / f"{top}.klt-extract.json").write_text(scrub(text))
    command = "klt " + " ".join(["extract", gds, "--deck sg13g2 --parasitics --critical-net-all"])
    return out, command, par["lateral_coupling"], par["unmodelled_overlap_by_layer_pair"]


def magic_gate_area_control(scratch: Path) -> tuple[Path, float]:
    """Copy the Magic deck and exclude FETs from the nominal poly area rule only."""
    deck = (MAGIC_DIR / MAGIC_EXTRACT_TECH).read_text()
    nominal = re.search(r"^variants \(\)\n# Nominal capacitances\n.*?(?=^variants )", deck, re.M | re.S)
    if nominal is None:
        fail(f"cannot locate the nominal capacitance section in {MAGIC_EXTRACT_TECH}")
    rules = list(re.finditer(
        r"^[ \t]*defaultareacap[ \t]+(allpoly)[ \t]+active[ \t]+(\d+(?:\.\d+)?)[ \t]*$",
        nominal[0], re.M,
    ))
    if len(rules) != 1:
        fail(f"expected one nominal allpoly area rule in {MAGIC_EXTRACT_TECH}, found {len(rules)}")
    rule = rules[0]
    start, end = (nominal.start() + offset for offset in rule.span(1))
    control = scratch / "magic-gate-area-control-tech"
    shutil.copytree(MAGIC_DIR, control)
    (control / MAGIC_EXTRACT_TECH).write_text(deck[:start] + "allpolynonfet" + deck[end:])
    return control / "ihp-sg13g2.magicrc", float(rule[2])


def prepare_magic_gds(gds: Path, top: str, out: Path) -> Path:
    """Write the copy of a tile that Magic reads, with poly text moved to the pin layer."""
    # magic reads poly pin text on GatPoly.pin (5/2), not GatPoly.label (5/1)
    ly = kdb.Layout()
    ly.read(str(gds))
    src, dst = ly.layer(*gen.POLY_LBL), ly.layer(5, 2)
    for t in ly.cell(top).shapes(src).each(kdb.Shapes.STexts):
        ly.cell(top).shapes(dst).insert(t.text)
    ly.cell(top).shapes(src).clear()
    gen.write_gds(ly, out)
    return out


def extract_magic(prepared: Path, top: str, cell, bits, rec: Path | None, scratch: Path, *,
                  rc: Path | None = None, suffix: str = ""):
    work = scratch / f"magic-{top}{suffix}"
    work.mkdir()
    (work / "ext.tcl").write_text(
        f"gds readonly true\ngds rescale false\ngds read {{{prepared}}}\nload {top}\n"
        "select top cell\nextract all\nquit -noprompt\n")
    rc = rc or MAGIC_DIR / "ihp-sg13g2.magicrc"
    run(["magic", "-dnull", "-noconsole", "-rcfile", rc, "ext.tcl"], cwd=work,
        env={**os.environ, "PDK_ROOT": str(PDK_ROOT)}, stdin=subprocess.DEVNULL, timeout=600)
    ext = (work / f"{top}.ext").read_text()
    ground, pairs, alias = {}, {}, {}
    for line in ext.splitlines():
        f = [x.strip('"') for x in line.split()]
        if not f:
            continue
        if f[0] in ("node", "substrate"):
            ground[f[1]] = float(f[3]) / 1000 if f[0] == "node" else 0.0  # aF -> fF
        elif f[0] == "equiv":
            alias[f[2]] = f[1]
    for line in ext.splitlines():
        f = [x.strip('"') for x in line.split()]
        if f and f[0] == "cap":
            a, b = (alias.get(n, n) for n in f[1:3])
            for x, y in ((a, b), (b, a)):
                pairs.setdefault(x, {})[y] = pairs.get(x, {}).get(y, 0.0) + float(f[3]) / 1000
    names = set(ground) | set(alias)
    out = {}
    for i, j in bits:
        for net in [f"SN{i}_{j}", *roles(cell, i, j).values()]:
            if net not in names:
                fail(f"magic lost net {net} on {top}")
        sn = f"SN{i}_{j}"
        out[f"{i},{j}"] = summarise(cell, i, j, ground[alias.get(sn, sn)], pairs.get(sn, {}))
    if rec:
        (rec / f"{top}.magic{suffix}.ext").write_text(scrub(ext))
    return out


def magic_gate_area_delta(stock: dict, control: dict, top: str, expected_ff: float) -> dict:
    """Measure the substrate term removed by the one-rule control."""
    per_bit = {}
    for bit, original in stock.items():
        changed = control[bit]
        if any(changed[key] != val for key, val in original.items() if key not in ("to_substrate", "total")):
            fail(f"Magic gate-area control changed coupling on {top} SN{bit.replace(',', '_')}")
        delta = round(original["to_substrate"] - changed["to_substrate"], 6)
        # Magic prints ground capacitance in aF, which is rounded again in the bit summary.
        if abs(delta - expected_ff) > 0.000002:
            fail(f"Magic gate-area control on {top} SN{bit.replace(',', '_')}: "
                 f"expected about {expected_ff:.6f} fF, measured {delta:.6f} fF")
        per_bit[bit] = delta
    return {"interior_bits": per_bit, "mean": round(sum(per_bit.values()) / len(per_bit), 6)}


def interior(rows: int, cols: int):
    return [(i, j) for i in range(1, rows - 1) for j in range(1, cols - 1)]


def mean(bits: dict) -> dict:
    result = {}
    for key in next(iter(bits.values())):
        values = [b[key] for b in bits.values()]
        result[key] = None if None in values else round(sum(values) / len(values), 6)
    return result


def spread(*groups) -> float:
    """Largest max-min (fF) of a component reported for every listed bit."""
    every = [b for g in groups for b in g.values()]
    spreads = []
    for key in every[0]:
        values = [b[key] for b in every]
        if None not in values:
            spreads.append(max(values) - min(values))
    return round(max(spreads), 6)


# ---------------------------------------------------------------------- area


def subarray_area(cell: gen.Cell, rec: Path, scratch: Path, bad: Path) -> dict:
    n = SUBARRAY
    cols = HV_BANK_COLS if cell.hv_write else n
    banks = n // cols
    layout = gen.build(cell, n, cols, right_tap=True)
    top = layout.top_cell()
    gap = HV_BANK_GAP_UM if banks > 1 else 0.0
    if banks > 1:
        bank = top
        top = layout.create_cell(f"{cell.name}_tapped_{n}x{n}")
        step = bank.bbox().width() + round(gap / layout.dbu)
        for i in range(banks):
            top.insert(kdb.CellInstArray(bank.cell_index(), kdb.Trans(i * step, 0)))
    name = f"{cell.name}.area-{n}x{n}"
    gds = scratch / f"{name}.gds"
    gen.write_gds(layout, gds)
    require_no_sram_marker(gds)
    report = native_drc(gds, "main", rec / f"{name}.drc-pdk-main.json", bad)
    if report["status"] != "clean" or report["violation_count"]:
        fail(f"PDK main DRC on {name}: {report['status']} {report['rule_counts']}")
    bounding_box = top.dbbox()
    bit = cell.width * cell.height
    with_edges = bounding_box.area() / n**2
    return {
        "pitch_um": [cell.width, cell.height],
        "area_per_bit_um2": bit,
        "ratio": {k: bit / v for k, v in SRAM_6T.items()},
        f"area_per_bit_with_edges_{n}x{n}_um2": round(with_edges, 4),
        "ratio_with_edges": {k: with_edges / v for k, v in SRAM_6T.items()},
        "bank_count": banks,
        "columns_per_bank": cols,
        "tap_columns_per_bank": 2,
        "gap_between_banks_um": gap,
        "bbox_um": [round(bounding_box.width(), 3), round(bounding_box.height(), 3)],
        "gds_sha256": hashlib.sha256(gds.read_bytes()).hexdigest(),
        "drc_pdk_main": report["status"],
    }


def tap_negative_control(rec: Path, scratch: Path, bad: Path) -> int:
    """The unsplit HV array is too wide for edge taps alone."""
    cell = gen.CELLS["gc2t_hv"]
    layout = gen.build(cell, SUBARRAY, SUBARRAY, right_tap=True)
    gds = scratch / "gc2t_hv.area-unsplit-negative-control.gds"
    gen.write_gds(layout, gds)
    report = native_drc(gds, "main", rec / gds.with_suffix(".drc-pdk-main.json").name, bad, ok=(3,))
    violations = report["rule_counts"].get("LU.b", 0)
    if not violations:
        fail("unsplit HV area negative control did not trigger LU.b")
    return violations


# -------------------------------------------------------------------- record


def table(results: dict, tap_control_violations: int, poly_area_density: float) -> str:
    refs = list(SRAM_6T)
    out = ["# Bitcell tile record", "", "## Area", "",
           f"Per bit from the repeating pitch. Ratios are against {refs[0]} "
           f"({SRAM_6T[refs[0]]} um^2) and {refs[1]} ({SRAM_6T[refs[1]]} um^2). "
           f"'With edges' uses the drawn {SUBARRAY}x{SUBARRAY} bounding box with two substrate "
           f"tie columns per bank and bitline terminations. The HV array uses two {HV_BANK_COLS}-column "
           f"banks with a {HV_BANK_GAP_UM:g} um gap. The PDK main deck passed each array and reported "
           f"{tap_control_violations} LU.b violations on the unsplit HV control.", "",
           "| Candidate | Pitch x (um) | Pitch y (um) | um^2/bit | vs foundry 6T | vs drawn 6T "
           "| um^2/bit with edges | vs foundry 6T | vs drawn 6T |",
           "|---|---|---|---|---|---|---|---|---|"]
    for name, r in results.items():
        a = r["area"]
        edged = a[f"area_per_bit_with_edges_{SUBARRAY}x{SUBARRAY}_um2"]
        out.append(f"| {name} | {a['pitch_um'][0]:.3f} | {a['pitch_um'][1]:.3f} "
                   f"| {a['area_per_bit_um2']:.3f} | {a['ratio'][refs[0]]:.2f} | {a['ratio'][refs[1]]:.3f} "
                   f"| {edged:.3f} | {a['ratio_with_edges'][refs[0]]:.2f} | {a['ratio_with_edges'][refs[1]]:.3f} |")
    out += ["", "## Storage-node capacitance, interior bit of the 4x4 tile (fF)", "",
            "Mean of the four interior bits. WWL/RWL/WBL/RBL are the bit's own lines. "
            "'Neighbours' covers the other lines and storage nodes. For `klt`, **unreported** "
            "means the extractor emitted no pair for one or more of the bits (JSON `null`). "
            "The WBL entries marked **partial** include Metal1 lateral coupling and omit "
            "Metal1/Metal3 overlap. Totals and neighbour sums include the terms each extractor reported. "
            "The stock Magic measurement includes GatPoly. Its gate-area row shows the contribution "
            "already included in `to_substrate` and `total`.", ""]
    cols = [(n, t) for n in results for t in ("klt", "magic")]
    out.append("| Component | " + " | ".join(f"{n} {t}" for n, t in cols) + " |")
    out.append("|---" * (len(cols) + 1) + "|")
    all_keys = list(dict.fromkeys(k for n, t in cols for k in results[n][t]["mean"]))
    for k in all_keys:
        vals = []
        for name, tool in cols:
            averages = results[name][tool]["mean"]
            if k not in averages:
                vals.append("-")
            elif averages[k] is None:
                vals.append("unreported")
            else:
                suffix = f" ({results[name][tool]['wbl_coverage']})" if tool == "klt" and k == "WBL" else ""
                vals.append(f"{averages[k]:.4f}{suffix}")
        out.append(f"| {k} | " + " | ".join(vals) + " |")
    gate_area = [f"{results[n][t]['fet_gate_area_to_substrate_ff']['mean']:.6f}" if t == "magic"
                 else "-" for n, t in cols]
    out.append("| FET gate area included in substrate | " + " | ".join(gate_area) + " |")
    out += ["",
            "The FET gate-area row is the stock-minus-control substrate capacitance. "
            "The control uses the same GDS and a scratch copy of the Magic deck with the nominal "
            "`defaultareacap` selector changed from `allpoly` to `allpolynonfet`. The drop agrees with "
            f"the {gen.W_DEV:.2f} × {gen.L_LV:.2f} µm² storage-node gate footprint multiplied by "
            f"{poly_area_density:g} aF/µm². The stock and control `.ext` files are included."]
    out += ["", "## Periodicity", "",
            "Largest difference (fF) among components reported for every interior bit of both "
            "the 4x4 tile and a 6x6 array from the same generator.", ""]
    for name, r in results.items():
        out.append(f"- {name}: klt {r['klt']['spread_4x4_vs_6x6_ff']}, magic {r['magic']['spread_4x4_vs_6x6_ff']}")
    out += ["", "## How the interior-bit values were obtained", "",
            "Every line and storage node of the whole array is labelled and extracted flat. The values "
            "are read from the storage nodes that have a neighbouring bit on all eight sides "
            "(rows and columns 1-2 of the 4x4 tile), so no edge bit is included.",
            "", "## Extraction commands", ""]
    out += [f"- `{r['klt']['command']}` (`parasitics.lateral_coupling`: {r['klt']['lateral_coupling']})"
            for r in results.values()]
    out += ["- magic: `gds read; load <top>; select top cell; extract all`, PDK `ihp-sg13g2.magicrc`; "
            "GatPoly.label text is copied to GatPoly.pin in a scratch GDS so poly nets keep their names.",
            "", "## Not modelled, and other limits", ""]
    out += [f"- {x}" for x in LIMITATIONS]
    out += ["", "## Signoff", "",
            "Curated `klt drc` and PDK main and maximal decks passed on every 4x4 tile without "
            "waivers. GDS geometry checks found no `SRAM` drawing polygons on layer 25/0. "
            "`klt lvs` matched with `compare_mos_flavour` and `strict_top_level_pin_count` enabled. "
            "The wrong-flavour, rewired-gate and missing-WBL1-port references each failed LVS."]
    return "\n".join(out) + "\n"


def main() -> None:
    klt_version = toolchain_pin.check_klt(KLT)
    pin = json.loads((ROOT / "sim" / "pdk.json").read_text())["release_tag"].lstrip("v")
    version_file = PDK / ".fetched-version"
    required = [version_file, *(DRC_DIR / deck for deck in NATIVE.values()),
                MAGIC_DIR / "ihp-sg13g2.magicrc", MAGIC_DIR / MAGIC_EXTRACT_TECH]
    missing = [str(path.relative_to(PDK)) for path in required if not path.is_file()]
    if missing:
        fail(f"layout PDK files missing at {PDK}: {', '.join(missing)}. "
             "Run python3 sim/tools/fetch_pdk.py --layout <fresh-dir> and set PDK_ROOT.")
    pdk_version = version_file.read_text().strip()
    if pdk_version != pin:
        fail(f"PDK {pdk_version} at {PDK} is not the pinned {pin}")
    # the record names the commit it verified, so that commit must hold the inputs
    dirty = run(["git", "status", "--porcelain", "--", "layout", "design", ":!layout/records"])
    if dirty:
        fail(f"commit the layout inputs before recording:\n{dirty}")
    sha = run(["git", "rev-parse", "--short=7", "HEAD"]).strip()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    final = ROOT / "layout" / "records" / f"{stamp}-{sha}"
    if final.exists():
        fail(f"{final} exists; records are append-only")

    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        rec = scratch / "record"
        rec.mkdir()
        bad = scratch / "bad.gds"
        bad_fixture(bad)
        tap_control_violations = tap_negative_control(rec, scratch, bad)
        magic_control_rc, poly_area_density = magic_gate_area_control(scratch)
        gate_area_um2 = round(gen.W_DEV * gen.L_LV, 6)
        expected_gate_area_ff = gate_area_um2 * poly_area_density / 1000
        results = {}
        for name, cell in gen.CELLS.items():
            top = gen.cell_name(cell, 4, 4)
            gds = f"layout/bitcell/{top}.gds"
            print(f"== {name}", flush=True)
            require_no_sram_marker(ROOT / gds)
            # committed inputs must be what the generator produces
            gen.write_gds(gen.build(cell, 4, 4), scratch / "regen.gds")
            if (scratch / "regen.gds").read_bytes() != (ROOT / gds).read_bytes():
                fail(f"{gds} differs from the generator's output")
            if (ROOT / f"design/bitcell/{top}.spice").read_text() != gen.reference(cell, 4, 4):
                fail(f"reference netlist for {top} differs from the generator's output")
            top6 = gen.cell_name(cell, 6, 6)
            gds6 = scratch / f"{top6}.gds"
            gen.write_gds(gen.build(cell, 6, 6), gds6)
            magic4 = prepare_magic_gds(ROOT / gds, top, scratch / f"{top}.magic-in.gds")
            magic6 = prepare_magic_gds(gds6, top6, scratch / f"{top6}.magic-in.gds")

            res = {"gds_sha256": hashlib.sha256((ROOT / gds).read_bytes()).hexdigest(),
                   "area": subarray_area(cell, rec, scratch, bad),
                   "drc": drc(gds, top, rec, bad),
                   "lvs": lvs(gds, top, cell, rec, scratch)}
            k4, command, lateral, omitted = extract_klt(gds, top, cell, interior(4, 4), rec, scratch)
            k6, _, _, _ = extract_klt(str(gds6), top6, cell, interior(6, 6), None, scratch)
            m4 = extract_magic(magic4, top, cell, interior(4, 4), rec, scratch)
            m6 = extract_magic(magic6, top6, cell, interior(6, 6), None, scratch)
            m4_control = extract_magic(magic4, top, cell, interior(4, 4), rec, scratch,
                                       rc=magic_control_rc, suffix="-no-fet-gate-area")
            gate_area_delta = magic_gate_area_delta(m4, m4_control, top, expected_gate_area_ff)
            klt_mean = mean(k4)
            res["klt"] = {"command": command, "lateral_coupling": lateral,
                          "interior_bits_ff": k4, "mean": klt_mean,
                          "wbl_coverage": "unreported" if klt_mean["WBL"] is None else "partial",
                          "unmodelled_overlap_by_layer_pair": omitted,
                          "spread_4x4_vs_6x6_ff": spread(k4, k6)}
            res["magic"] = {"interior_bits_ff": m4, "mean": mean(m4),
                            "fet_gate_area_to_substrate_ff": gate_area_delta,
                            "spread_4x4_vs_6x6_ff": spread(m4, m6)}
            results[name] = res

        record = {
            "commit": sha,
            "created_utc": stamp,
            "versions": {
                "klt": klt_version,
                "klayout_application": run(["klayout", "-v"]).strip(),
                "klayout_python": kdb.__version__,
                "magic": run(["magic", "--version"]).strip(),
                "pdk": f"ihp-sg13g2 {pdk_version}",
            },
            "sram_6t_reference_um2": SRAM_6T,
            "waivers": [],
            "limitations": LIMITATIONS,
            "magic_gate_area_control": {
                "rule": "defaultareacap",
                "stock_selector": "allpoly",
                "control_selector": "allpolynonfet",
                "area_density_af_per_um2": poly_area_density,
                "storage_node_gate_area_um2": gate_area_um2,
            },
            "sram_marker_layer_used": False,  # checked on every tile and area GDS
            "unsplit_hv_control_lu_b_violations": tap_control_violations,
            "candidates": results,
        }
        (rec / "record.json").write_text(json.dumps(record, indent=2) + "\n")
        head = f"Commit {sha}, {stamp} UTC. " + "; ".join(f"{k}: {v}" for k, v in record["versions"].items())
        summary = table(results, tap_control_violations, poly_area_density)
        (rec / "summary.md").write_text(summary.replace("\n\n", f"\n\n{head}\n\n", 1))
        final.parent.mkdir(exist_ok=True)
        shutil.copytree(rec, final)
    print((final / "summary.md").read_text())
    print(f"record: {final.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
