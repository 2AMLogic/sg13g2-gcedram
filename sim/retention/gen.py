#!/usr/bin/env python3
"""Generate the 64-row loaded-column netlists and `klt sim` requests (issue #8).

Capacitances and diffusion geometry are read from the Magic control extraction
of #7 (stock Magic minus the FET gate area, which PSP already supplies).
Standard library only. See README.md for the protocol and its assumptions.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EXTRACTION = REPO / "layout/records/20261230-193807-57914d0"

ROWS = 64
SUPPLIES = (1.08, 1.2, 1.32)
TEMPS = (-40, 27, 125)
PROCESSES = ("tt", "ss", "ff", "sf", "fs")
HOLD_LEVELS = (0.0, -0.3)            # unselected / idle WWL level (V)
READ_TIMES = (10e-9, 40e-9, 100e-9, 300e-9, 1e-6, 3e-6, 10e-6, 30e-6,
              100e-6, 300e-6, 1e-3, 3e-3, 10e-3, 30e-3, 100e-3)
SENSE_DELAYS = (1e-9, 4e-9, 16e-9)   # after the RWL edge
MANIFEST = "manifest.json"
C_SA = 2e-15                         # assumed sense-amplifier input load (F)
EDGE = 50e-12
REF_SAMPLE = 8e-9   # reference-cell level is held from here (WWL idle since 6.05 ns)
MINBREAK = 2e-11
TMAX = 1e-3   # explicit: ngspice otherwise caps every step at tstep

CANDIDATES = {
    # topology, write device, WWL boost above VDD
    "gc2t_lv": ("2t", "sg13_lv_nmos", 0.13e-6, 0.30),
    "gc3t_lv": ("3t", "sg13_lv_nmos", 0.13e-6, 0.30),
    "gc2t_hv": ("2t", "sg13_hv_nmos", 0.45e-6, 1.20),
}
SOA_LIMITS = {"sg13_lv_nmos": 1.65, "sg13_hv_nmos": 3.3}
PAIRS = ("vgs", "vgd", "vds", "vgb", "vdb", "vsb")
# One parameter per MOS library whose value differs in all five corner sections.
# Each deck measures both, so every unit shows which sections it actually ran,
# whatever the simulator report says about them.
SECTION_PROBES = {"sec_lv": "sg13g2_lv_nmos_ctl", "sec_hv": "sg13g2_hv_nmos_toxo"}
SECTION_VALUES = {   # as set by mos_<process>_mismatch in the pinned libraries
    "tt": {"sec_lv": 1.2080, "sec_hv": 1.00},
    "ss": {"sec_lv": 0.4939, "sec_hv": 1.04},
    "ff": {"sec_lv": 1.4310, "sec_hv": 0.96},
    "sf": {"sec_lv": 0.8509, "sec_hv": 1.02},
    "fs": {"sec_lv": 1.3195, "sec_hv": 0.98},
}


def parse_ext(path: Path) -> dict:
    """Node ground capacitance (F), coupling capacitance (F) and FETs."""
    nodes, caps, fets = {}, {}, []
    for line in path.read_text().splitlines():
        tok = line.split()
        if not tok:
            continue
        if tok[0] in ("node", "substrate"):
            nodes[tok[1].strip('"')] = float(tok[3]) * 1e-18
        elif tok[0] == "cap":
            key = frozenset((tok[1].strip('"'), tok[2].strip('"')))
            caps[key] = caps.get(key, 0.0) + float(tok[3]) * 1e-18
        elif tok[0] == "device":
            names = re.findall(r'"([^"]+)"', line)
            geo = re.findall(r'"[^"]+" \d+ (\d+),(\d+)', line)
            _sub, gate, a, b = names
            # ext length unit is 5 nm
            fets.append({"gate": gate, "terms": {
                n: (int(ar) * 25e-18, int(pe) * 5e-9) for n, (ar, pe) in zip((a, b), geo)}})
    return {"nodes": nodes, "caps": caps, "fets": fets}


def bit_model(ext: dict, topo: str) -> dict:
    """Average the four interior bits (rows/cols 1,2) of the 4x4 tile."""
    bits = [(r, c) for r in (1, 2) for c in (1, 2)]
    sn = {k: 0.0 for k in ("gnd", "WWL", "RWL", "WBL", "RBL", "VSS")}
    for r, c in bits:
        name = f"SN{r}_{c}"
        sn["gnd"] += ext["nodes"][name]
        own = {f"WWL{r}": "WWL", f"RWL{r}": "RWL", f"WBL{c}": "WBL",
               f"RBL{c}": "RBL", "VSS": "VSS"}
        for key, value in ext["caps"].items():
            if name in key:
                (other,) = key - {name}
                sn[own.get(other, "gnd")] += value
    sn = {k: v / len(bits) for k, v in sn.items()}

    # RBL capacitance per row, without the coupling to this column's own SNs.
    line = 0.0
    for c in (1, 2):
        name = f"RBL{c}"
        own_sn = {f"SN{r}_{c}" for r in range(4)}
        line += ext["nodes"][name]
        for key, value in ext["caps"].items():
            if name in key and not key & own_sn:
                line += value
    rbl_per_row = line / (2 * 4)
    # RBL to its own row's RWL: part of rbl_per_row, but that wire switches for
    # the selected row, so netlist() moves one row of it onto the driven node.
    rbl_rwl = sum(ext["caps"][frozenset((f"RBL{c}", f"RWL{r}"))] for r, c in bits) / len(bits)

    def fet(gate: str, term: str):
        (found,) = [f for f in ext["fets"] if f["gate"] == gate and term in f["terms"]]
        (other,) = [t for t in found["terms"] if t != term]
        return found["terms"], other

    terms, _ = fet("WWL1", "SN1_1")
    geom = {"write": (terms["WBL1"], terms["SN1_1"])}  # (drain, source)
    mid = 0.0
    if topo == "2t":
        terms, _ = fet("SN1_1", "RBL1")
        geom["read"] = (terms["RBL1"], terms["RWL1"])
    else:
        terms, node = fet("SN1_1", "VSS")
        geom["store"] = (terms[node], terms["VSS"])
        sel, _ = fet("RWL1", "RBL1")
        geom["read"] = (sel["RBL1"], sel[node])
        mid = ext["nodes"][node] + sum(v for k, v in ext["caps"].items() if node in k)
    return {"sn": sn, "rbl_per_row": rbl_per_row, "rbl_rwl": rbl_rwl,
            "mid": mid, "geom": geom}


def load_bit(candidate: str) -> dict:
    path = EXTRACTION / f"{candidate}_4x4.magic-no-fet-gate-area.ext"
    return bit_model(parse_ext(path), CANDIDATES[candidate][0])


def fmt(x: float) -> str:
    return f"{x:.12g}"


def pwl(name: str, node: str, points) -> str:
    body = " ".join(f"{fmt(t)} {fmt(v)}" for t, v in points)
    return f"{name} {node} 0 PWL({body})"


def fet_line(name, nodes, model, length, geom) -> str:
    (ad, pd), (as_, ps) = geom
    return (f"X{name} {' '.join(nodes)} {model} w=0.3u l={fmt(length)} "
            f"ad={fmt(ad)} pd={fmt(pd)} as={fmt(as_)} ps={fmt(ps)}")


WRITE_END = 8e-9   # WWL is back at the hold level and WBL has moved; t_r counts from here


def read_pulses(read_times):
    """Wordline and precharge breakpoints in seconds, checked at deck precision."""
    if not read_times:
        raise ValueError("read times must include at least one hold")
    pulses = []
    # Compare the timestamps ngspice receives, including its minimum breakpoint spacing.
    minbreak = Decimal(fmt(MINBREAK))
    reference_end = Decimal(fmt(REF_SAMPLE + EDGE))
    previous = Decimal(0)
    for hold in read_times:
        if type(hold) not in (int, float) or not math.isfinite(hold) or hold <= 0:
            raise ValueError("read times must be finite positive numbers")
        start = WRITE_END + hold
        rwl = (start, start + EDGE, start + 17e-9, start + 17e-9 + EDGE)
        pre = (start - 1e-9, start - 1e-9 + EDGE, start + 18e-9, start + 18e-9 + EDGE)
        if Decimal(fmt(pre[0])) < reference_end:
            raise ValueError("the first release must follow the reference-cell sample")
        sense = [start + delay for delay in SENSE_DELAYS]
        for t in (*pre[:2], *rwl[:2], *sense, *rwl[2:], *pre[2:]):
            stamp = Decimal(fmt(t))
            if stamp - previous < minbreak:
                raise ValueError("read times must separate release, sense, reset and "
                                 f"precharge events by at least {fmt(MINBREAK)} s")
            previous = stamp
        pulses.append((rwl, pre))
    return pulses


def netlist(candidate: str, vdd: float) -> str:
    topo, write_model, write_l, boost = CANDIDATES[candidate]
    bit = load_bit(candidate)
    sn, geom = bit["sn"], bit["geom"]
    lines = [f"* {candidate} {ROWS}-row loaded column, VDD={vdd} V (generated by sim/retention/gen.py)",
             f"Vvdd vdd 0 {fmt(vdd)}",
             ".model swmod sw(vt=0.5 vh=0.1 ron=200 roff=1e15)",
             f".options gmin=1e-15 reltol=1e-3 minbreak={fmt(MINBREAK)}"]
    lines += [f"B{node} {node} 0 V={{{param}}}" for node, param in SECTION_PROBES.items()]

    # Shared read wordlines and precharge control.
    rwl_idle, rwl_on = (vdd, 0.0) if topo == "2t" else (0.0, vdd)
    rwl = [(0, rwl_idle)]
    pre = [(0, 1.0)]
    for rwl_times, pre_times in read_pulses(READ_TIMES):
        rwl.extend(zip(rwl_times, (rwl_idle, rwl_on, rwl_on, rwl_idle)))
        pre.extend(zip(pre_times, (1.0, 0.0, 0.0, 1.0)))
    lines.append(pwl("Vrwl", "rwl", rwl))
    lines.append(f"Vrwlu rwlu 0 {fmt(rwl_idle)}")
    lines.append(pwl("Vpre", "pre", pre))
    lines.append(pwl("Vsmp", "smp", [(0, 1.0), (REF_SAMPLE, 1.0), (REF_SAMPLE + EDGE, 0.0)]))

    for h, hold in enumerate(HOLD_LEVELS):
        for data in (1, 0):
            k = f"d{data}h{h}"
            d_v, opp = (vdd, 0.0) if data else (0.0, vdd)
            lines.append(f"* column {k}: stored {data}, idle WWL {hold} V")
            # Write 1-6 ns; WBL leaves for the worst-case opposite level after WWL is off.
            lines.append(pwl(f"Vwwl_{k}", f"wwl_{k}", [
                (0, hold), (1e-9, hold), (1e-9 + EDGE, vdd + boost),
                (6e-9, vdd + boost), (6e-9 + EDGE, hold)]))
            lines.append(pwl(f"Vwbl_{k}", f"wbl_{k}", [
                (0, d_v), (7e-9, d_v), (7e-9 + EDGE, opp)]))
            lines.append(f"Vwwlu_{k} wwlu_{k} 0 {fmt(hold)}")
            lines.append(f"Spre_{k} vdd rbl_{k} pre 0 swmod on")
            # RBL: line + sense amp + coupling to the 63 unselected (ideally held) SNs.
            # The selected RWL switches after RBL is released: keep that mutual
            # capacitance between the two driven nodes, not in the shunt load.
            cbl = (ROWS * bit["rbl_per_row"] - bit["rbl_rwl"]
                   + (ROWS - 1) * sn["RBL"] + C_SA)
            lines.append(f"Crbl_{k} rbl_{k} 0 {fmt(cbl)}")
            lines.append(f"Crblrwl_{k} rbl_{k} rwl {fmt(bit['rbl_rwl'])}")
            # Selected cell (mismatch-sampled write and read devices).
            s = f"sn_{k}"
            lines.append(fet_line(f"mw_{k}", (f"wbl_{k}", f"wwl_{k}", s, "0"),
                                  write_model, write_l, geom["write"]))
            for tag, node in (("gnd", "0"), ("WWL", f"wwl_{k}"), ("RWL", "rwl"),
                              ("WBL", f"wbl_{k}"), ("RBL", f"rbl_{k}"), ("VSS", "0")):
                if sn[tag]:
                    lines.append(f"Csn_{k}_{tag} {s} {node} {fmt(sn[tag])}")
            # Unselected rows. Their SN is held at the level actually written
            # into a reference "1" cell at this corner and sample (fresh after a
            # refresh): written, WWL returned to idle, then sampled and held.
            # 2T: 1 in the data-1 column (clamps RBL) and 0 otherwise;
            # 3T: 1 in the data-0 column (stack leakage) and 0 otherwise.
            if data == (1 if topo == "2t" else 0):
                r = f"ref_{k}"
                lines.append(fet_line(f"mw_{k}_ref", ("vdd", f"wwl_{k}", r, "0"),
                                      write_model, write_l, geom["write"]))
                for tag, node in (("gnd", "0"), ("WWL", f"wwl_{k}"), ("RWL", "rwlu"),
                                  ("WBL", "vdd"), ("RBL", f"rbl_{k}"), ("VSS", "0")):
                    if sn[tag]:
                        lines.append(f"Cref_{k}_{tag} {r} {node} {fmt(sn[tag])}")
                # The same read/storage transistors as a real cell, so the
                # reference node carries its gate load. Their RBL side sits at
                # the idle (precharged) level and adds nothing to the column.
                b = f"rblref_{k}"
                lines.append(f"Vrblref_{k} {b} 0 {fmt(vdd)}")
                if topo == "2t":
                    lines.append(fet_line(f"mr_{k}_ref", (b, r, "rwlu", "0"),
                                          "sg13_lv_nmos", 0.13e-6, geom["read"]))
                else:
                    m = f"mid_{k}_ref"
                    lines.append(fet_line(f"ms_{k}_ref", (m, r, "0", "0"),
                                          "sg13_lv_nmos", 0.13e-6, geom["store"]))
                    lines.append(fet_line(f"mr_{k}_ref", (b, "rwlu", m, "0"),
                                          "sg13_lv_nmos", 0.13e-6, geom["read"]))
                    lines.append(f"Cmid_{k}_ref {m} 0 {fmt(bit['mid'])}")
                lines += [f"Eref_{k} buf_{k} 0 {r} 0 1",
                          f"Sref_{k} buf_{k} hold_{k} smp 0 swmod on",
                          f"Chold_{k} hold_{k} 0 1e-12",
                          f"Esnu_{k} snu_{k} 0 hold_{k} 0 1"]
            else:
                lines.append(f"Vsnu_{k} snu_{k} 0 0")
            for row in range(1, ROWS):
                sel_line = "rwlu"
                if topo == "2t":
                    lines.append(fet_line(f"mr_{k}_{row}", (f"rbl_{k}", f"snu_{k}", sel_line, "0"),
                                          "sg13_lv_nmos", 0.13e-6, geom["read"]))
                else:
                    m = f"mid_{k}_{row}"
                    lines.append(fet_line(f"ms_{k}_{row}", (m, f"snu_{k}", "0", "0"),
                                          "sg13_lv_nmos", 0.13e-6, geom["store"]))
                    lines.append(fet_line(f"mr_{k}_{row}", (f"rbl_{k}", sel_line, m, "0"),
                                          "sg13_lv_nmos", 0.13e-6, geom["read"]))
                    lines.append(f"Cmid_{k}_{row} {m} 0 {fmt(bit['mid'])}")
            if topo == "2t":
                lines.append(fet_line(f"mr_{k}_0", (f"rbl_{k}", s, "rwl", "0"),
                                      "sg13_lv_nmos", 0.13e-6, geom["read"]))
            else:
                m = f"mid_{k}_0"
                lines.append(fet_line(f"ms_{k}_0", (m, s, "0", "0"),
                                      "sg13_lv_nmos", 0.13e-6, geom["store"]))
                lines.append(fet_line(f"mr_{k}_0", (f"rbl_{k}", "rwl", m, "0"),
                                      "sg13_lv_nmos", 0.13e-6, geom["read"]))
                lines.append(f"Cmid_{k}_0 {m} 0 {fmt(bit['mid'])}")
    text = "\n".join(lines) + "\n"
    return text + soa_probes(text)


def mos_devices(text: str) -> list[tuple[str, str, tuple[str, ...]]]:
    """(instance, model, (d, g, s, b)) for every MOS wrapper call in a netlist."""
    out = []
    for line in text.splitlines():
        tok = line.split()
        if len(tok) > 5 and tok[0][0] == "X" and tok[5] in SOA_LIMITS:
            out.append((tok[0], tok[5], tuple(tok[1:5])))
    return out


PAIR_TERMS = {"vgs": (1, 2), "vgd": (1, 0), "vds": (0, 2), "vgb": (1, 3),
              "vdb": (0, 3), "vsb": (2, 3)}
UNSELECTED_MID = re.compile(r"mid_d\dh\d_[1-9]\d*")


def soa_plan(text: str) -> tuple[list[tuple[str, str]], dict[str, list[str]]]:
    """Node pairs to record, and the unselected 3T mid nodes of each column.

    Devices on the same nodes share one measurement. A pair touching an
    unselected mid node (63 per column) is bounded afterwards from the column's
    mid-node extrema and the other node's extrema, which can only over-state
    the stress.
    """
    pairs, mids, singles = set(), {}, set()
    for _name, _model, nodes in mos_devices(text):
        for i, j in PAIR_TERMS.values():
            a, b = nodes[i], nodes[j]
            if a == b:
                continue
            mid = [n for n in (a, b) if UNSELECTED_MID.fullmatch(n)]
            if mid:
                column = mid[0].split("_")[1]
                if mid[0] not in mids.setdefault(column, []):
                    mids[column].append(mid[0])
                singles.update(n for n in (a, b) if n not in mid and n != "0")
            else:
                a, b = sorted((a, b), key=lambda n: (n == "0", n))
                pairs.add((a, b))
    pairs.update((n, "0") for n in singles)
    return sorted(pairs), mids


def probe(a: str, b: str) -> str:
    """Node carrying v(a) - v(b); a unity VCVS observes it without loading."""
    return a if b == "0" else f"p_{a}__{b}"


def nest(func: str, nodes: list[str]) -> str:
    if len(nodes) == 1:
        return f"v({nodes[0]})"
    half = len(nodes) // 2
    return f"{func}({nest(func, nodes[:half])},{nest(func, nodes[half:])})"


def soa_probes(text: str) -> str:
    pairs, mids = soa_plan(text)
    out = [f"E{probe(a, b)} {probe(a, b)} 0 {a} {b} 1\n" for a, b in pairs if b != "0"]
    for column, nodes in sorted(mids.items()):
        out += [f"B{func}mid_{column} {func}mid_{column} 0 V={nest(func, nodes)}\n"
                for func in ("max", "min")]
    return "".join(out)


def soa_measurements(text: str) -> list[dict]:
    pairs, mids = soa_plan(text)
    cards = [(kind, f"{a}__{b}", probe(a, b)) for a, b in pairs for kind in ("max", "min")]
    cards += [(kind, f"mid_{c}__0", f"{kind}mid_{c}") for c in sorted(mids)
              for kind in ("max", "min")]
    return [{"name": f"soa{kind}__{name}",
             "spice": f".meas tran soa{kind}__{name} {kind} v({node})"}
            for kind, name, node in cards]


def measurements() -> list[dict]:
    out = [{"name": node, "spice": f".meas tran {node} find v({node}) at={fmt(REF_SAMPLE)}"}
           for node in SECTION_PROBES]
    for h in range(len(HOLD_LEVELS)):
        for data in (1, 0):
            k = f"d{data}h{h}"

            def meas(name, sig, at):
                out.append({"name": name, "spice":
                            f".meas tran {name} find v({sig}) at={fmt(at)}"})

            meas(f"snw_{k}", f"sn_{k}", 5.9e-9)
            meas(f"snu_{k}", f"snu_{k}", WRITE_END + READ_TIMES[0])
            for i, t in enumerate(READ_TIMES):
                t0 = WRITE_END + t
                meas(f"sn{i}_{k}", f"sn_{k}", t0 - 1e-9)
                for j, delay in enumerate(SENSE_DELAYS):
                    meas(f"rbl{i}s{j}_{k}", f"rbl_{k}", t0 + delay)
    return out


def transient_analysis() -> dict:
    stop = WRITE_END + READ_TIMES[-1] + 30e-9
    return {"kind": "tran", "args": f"1n {fmt(stop)} 0 {fmt(TMAX)}"}


def request(candidate: str, vdd: float, netlist_name: str, samples: int, seed: int,
            processes=PROCESSES, temps=TEMPS) -> dict:
    lv = "libs.tech/ngspice/models/cornerMOSlv.lib"
    hv = "libs.tech/ngspice/models/cornerMOShv.lib"
    req = {
        "netlist": netlist_name,
        "engine": "ngspice",
        "models": {"pdk": "ihp-sg13g2", "lib": lv},
        "corners": {
            "process": [{"name": f"mos_{p}", "sections": [
                f"mos_{p}_mismatch",
                {"lib": hv, "section": f"mos_{p}_mismatch"}]}
                for p in processes],
            "temperature_c": list(temps),
        },
        "monte_carlo": {"n": samples, "seed": seed, "vary": "mismatch", "seed_scope": "point"},
        "analysis": transient_analysis(),
        "measurements": measurements() + soa_measurements(netlist(candidate, vdd)),
        "options": {
            "osdi_preload": ["$PDK_ROOT/ihp-sg13g2/libs.tech/ngspice/osdi/psp103.osdi"],
            "keep_artifacts": False,
            "stage_model_inputs": True,   # run the hash-pinned files, not the image's
            "timeout_s": 900,
        },
        "batch": {"capacity_wait_s": 600},
    }
    return req


def stem(candidate: str, vdd: float) -> str:
    return f"{candidate}_{vdd:.2f}v"


def write_all(out: Path, samples: int, seed: int, candidates=tuple(CANDIDATES),
              **kw) -> list[Path]:
    if ROWS < 1:
        raise ValueError(f"column depth must be at least 1 row, not {ROWS}")
    read_pulses(READ_TIMES)  # Validate the entire schedule before writing the manifest or jobs.
    out.mkdir(parents=True, exist_ok=True)
    # The intended scope, so that the reducer can tell a missing job from a
    # job that was never asked for.
    (out / MANIFEST).write_text(json.dumps(
        {"candidates": list(candidates), "rows": ROWS, "read_times_s": list(READ_TIMES)}) + "\n")
    paths = []
    for candidate in candidates:
        for vdd in SUPPLIES:
            name = stem(candidate, vdd)
            (out / f"{name}.cir").write_text(netlist(candidate, vdd))
            path = out / f"{name}.json"
            path.write_text(json.dumps(request(candidate, vdd, f"{name}.cir",
                                               samples, seed, **kw), indent=1) + "\n")
            paths.append(path)
    return paths


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--seed", type=int, default=20261230)
    ap.add_argument("--rows", type=int, default=ROWS, help="cells on the column")
    ap.add_argument("--candidates", nargs="+", choices=list(CANDIDATES), default=list(CANDIDATES))
    ap.add_argument("--read-times", nargs="+", type=float, default=list(READ_TIMES),
                    help="hold times of the successive reads (s); one value gives a "
                         "first read after an uninterrupted hold")
    args = ap.parse_args()
    ROWS, READ_TIMES = args.rows, tuple(args.read_times)
    try:
        paths = write_all(args.out, args.samples, args.seed, candidates=args.candidates)
    except ValueError as err:
        ap.error(str(err))
    for p in paths:
        print(p)
