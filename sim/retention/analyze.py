#!/usr/bin/env python3
"""Reduce the `klt sim` reports of the loaded-column grid into a record (issue #8).

Standard library only. Refuses to write a record if any run used a model or
OSDI file other than the pinned one, or if the grid is incomplete.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import math
import statistics
import subprocess
from pathlib import Path

import gen

HERE = Path(__file__).resolve().parent
THRESHOLD_V = 0.100     # provisional: the target table is DRAFT (#1)
# psp103.osdi built by sim/tools/build_osdi.py from the pinned sources
# (sim/device-smoke/records/20261230-165915-f0212ad.md).
OSDI_SHA256 = "2e4299c4683997e26469410dc1ab36b02ced924b1ac0972d6c4eae360e1fc796"
COLUMNS = [(f"d{d}h{h}", d, hold) for h, hold in enumerate(gen.HOLD_LEVELS) for d in (1, 0)]


class Bad(RuntimeError):
    pass


def check_identity(report: dict, pins: dict) -> dict:
    """Model files as executed on the worker must be the pinned release files."""
    env = report["environment"]
    remote = env["remote"]
    staged = {f["name"]: f for f in env["staged_model_inputs"]}
    ran = {f["name"]: f["sha256"] for f in remote["runner_model_inputs"]}
    if ran != {n: f["sha256"] for n, f in staged.items()}:
        raise Bad("worker model files differ from the staged ones")
    for name, f in staged.items():
        pin = pins.get(f"libs.tech/ngspice/models/{name}")
        if pin != f["source_sha256"]:
            raise Bad(f"{name}: staged source is not the pinned file")
    osdi = [o["sha256"] for o in env["osdi_preload_runner_resolved"]]
    if osdi != [OSDI_SHA256]:
        raise Bad(f"worker OSDI {osdi} is not the pinned build")
    mos = [m for m in env["monte_carlo"]["family_mismatch"] if m["family"] == "mosfet"]
    if not mos or mos[0]["active"] is not True:
        raise Bad("MOS mismatch not reported active")
    return {
        "job_id": remote["job_id"],
        "engine": f"ngspice-{env['engine_version']}",
        "ngspice_binary_sha256": env["engine_build"]["binary_sha256"],
        "runner_klt": remote["runner_klt_version"],
        "client_klt": remote["client_klt_version"],
        "netlist_sha256": env["netlist_sha256"],
        "request_identity": env["request_identity"],
        "models": {n: f["source_sha256"] for n, f in staged.items()},
    }


def soa_limits(netlist: str):
    """Limit per recorded node pair and, for bounded mid nodes, their partners."""
    limits, partners = {}, {}
    for _name, model, nodes in gen.mos_devices(netlist):
        limit = gen.SOA_LIMITS[model]
        for i, j in gen.PAIR_TERMS.values():
            a, b = nodes[i], nodes[j]
            if a == b:
                continue
            mid = [n for n in (a, b) if gen.UNSELECTED_MID.fullmatch(n)]
            if mid:
                column = mid[0].split("_")[1]
                other = b if a == mid[0] else a
                key = (column, other)
                partners[key] = min(limit, partners.get(key, limit))
            else:
                key = tuple(sorted((a, b), key=lambda n: (n == "0", n)))
                limits[key] = min(limit, limits.get(key, limit))
    return limits, partners


def column_of(*nodes: str) -> str:
    for node in nodes:
        for column, _d, _h in COLUMNS:
            if column in node.split("_"):
                return column
    raise Bad(f"no column for nodes {nodes}")


def stresses(values: dict, limits: dict, partners: dict):
    """Yield (column, pair label, peak magnitude, limit) for one unit."""
    def ext(a, b="0"):
        key = (a.lower(), b.lower())
        return values[f"soamax__{key[0]}__{key[1]}"], values[f"soamin__{key[0]}__{key[1]}"]

    for (a, b), limit in limits.items():
        if a in ("vdd", "rwl", "rwlu") and b == "0":
            continue  # ideal supply / wordline sources, checked through the devices
        hi, lo = ext(a, b)
        yield column_of(a, b), f"{a}-{b}", max(abs(hi), abs(lo)), limit
    for (column, other), limit in partners.items():
        mid_hi = values[f"soamax__mid_{column}__0"]
        mid_lo = values[f"soamin__mid_{column}__0"]
        hi, lo = (0.0, 0.0) if other == "0" else ext(other)
        yield column, f"mid*-{other} (bound)", max(hi - mid_lo, mid_hi - lo), limit


def lower_names(measurements: list) -> dict:
    return {m["name"].lower(): m.get("value") for m in measurements}


def retention(margins: list) -> tuple:
    """(last passing read time, first failing read time); 0 / None at the ends."""
    last = 0.0
    for t, m in zip(gen.READ_TIMES, margins):
        if not m >= THRESHOLD_V:
            return last, t
        last = t
    return last, None


def spread(values: list) -> float:
    return statistics.pstdev(values) if len(values) > 1 else 0.0


def analyze(reports: dict, netlists: dict, pins: dict, samples: int):
    """reports: stem -> callable returning the report dict (loaded one at a time)."""
    rows, points, soa, identity, errors = [], [], {}, {}, []
    for stem, load in reports.items():
        report = load()
        candidate, vdd = stem.rsplit("_", 1)
        identity[stem] = check_identity(report, pins)
        if identity[stem]["netlist_sha256"] != hashlib.sha256(netlists[stem].encode()).hexdigest():
            raise Bad(f"{stem}: the report is for another netlist")
        limits, partners = soa_limits(netlists[stem])
        units = {}
        for c in report["corners"]:
            key = (c["process"], c["temperature_c"])
            index = c["monte_carlo"]["sample_index"]
            v = lower_names(c["measurements"])
            if any(x is None for x in v.values()) or c["status"] != "pass":
                errors.append({"stem": stem, "corner": c["corner_id"], "status": c["status"],
                               "codes": sorted({d["code"] for d in c["diagnostics"]})})
                continue
            units.setdefault(key, {})[index] = v
            for column, pair, peak, limit in stresses(v, limits, partners):
                entry = soa.setdefault((candidate, vdd, column, pair),
                                       {"limit": limit, "peak": 0.0, "violations": 0, "units": 0})
                entry["units"] += 1
                entry["peak"] = max(entry["peak"], peak)
                entry["violations"] += peak > limit + 1e-9
        del report
        expected = {(f"mos_{p}", t) for p in gen.PROCESSES for t in gen.TEMPS}
        have = {(p, int(t)) for (p, t), u in units.items() if len(u) == samples}
        if have != expected and not errors:
            raise Bad(f"{stem}: incomplete grid ({len(have)}/45 points with {samples} samples)")
        for (process, temp), by_index in sorted(units.items()):
            vals = [by_index[i] for i in sorted(by_index)]
            for column, data, hold in COLUMNS:
                for index, v in sorted(by_index.items()):
                    row = [candidate, vdd[:-1], process, int(temp), index, hold, data,
                           v[f"snw_{column}"], v[f"snu_{column}"]]
                    row += [v[f"sn{i}_{column}"] for i in range(len(gen.READ_TIMES))]
                    row += [v[f"rbl{i}s{j}_{column}"] for i in range(len(gen.READ_TIMES))
                            for j in range(len(gen.SENSE_DELAYS))]
                    rows.append(row)
            for h, hold in enumerate(gen.HOLD_LEVELS):
                for j, delay in enumerate(gen.SENSE_DELAYS):
                    one = [[v[f"rbl{i}s{j}_d1h{h}"] for v in vals] for i in range(len(gen.READ_TIMES))]
                    zero = [[v[f"rbl{i}s{j}_d0h{h}"] for v in vals] for i in range(len(gen.READ_TIMES))]
                    margins = [min(z) - max(o) for z, o in zip(zero, one)]
                    last, fail = retention(margins)
                    points.append({
                        "candidate": candidate, "vdd": vdd[:-1], "process": process,
                        "temp": int(temp), "hold": hold, "sense_s": delay,
                        "samples": len(vals), "margins": margins,
                        "v1_max_first": max(one[0]), "v0_min_first": min(zero[0]),
                        "retention_s": last, "first_fail_s": fail,
                        "sn1_written_sigma": spread([v[f"sn0_d1h{h}"] for v in vals]),
                        "rbl1_sigma_first": spread(one[0]),
                    })
    return rows, points, soa, identity, errors


def header() -> list:
    cols = ["candidate", "vdd", "process", "temp_c", "sample", "idle_wwl_v", "data",
            "snw_v", "snu_v"]
    cols += [f"sn_t{i}_v" for i in range(len(gen.READ_TIMES))]
    cols += [f"rbl_t{i}_s{j}_v" for i in range(len(gen.READ_TIMES))
             for j in range(len(gen.SENSE_DELAYS))]
    return cols


def seconds(t: float | None) -> str:
    if t is None:
        return "-"
    if t == 0:
        return "0"
    for unit, scale in (("ms", 1e-3), ("us", 1e-6), ("ns", 1e-9)):
        if t >= scale * 0.999:
            return f"{t / scale:.0f} {unit}"
    return f"{t:g} s"


def ret_text(p: dict) -> str:
    if p["first_fail_s"] is None:
        return f"> {seconds(gen.READ_TIMES[-1])} (never failed)"
    if p["retention_s"] == 0:
        return f"0 (fails at first read, {seconds(p['first_fail_s'])})"
    return f"{seconds(p['retention_s'])} (fails at {seconds(p['first_fail_s'])})"


def where(p: dict) -> str:
    return f"{p['process'][4:]}/{p['temp']}C/{p['vdd']}V"


def worst(points: list) -> dict:
    """Shortest retention, then smallest first-read margin."""
    return min(points, key=lambda p: (p["retention_s"],
                                      p["first_fail_s"] or math.inf, p["margins"][0]))


def soa_count(soa: dict, candidate: str, hold_index: int) -> int:
    return sum(e["violations"] for (c, _v, col, _p), e in soa.items()
               if c == candidate and col.endswith(f"h{hold_index}"))


def summary(points: list, soa: dict, errors: list, meta: dict) -> str:
    out = ["# Loaded-column retention and read margin", "", meta["intro"], "",
           f"Read margin = min V(RBL | data 0) - max V(RBL | data 1) over the {meta['samples']} "
           f"mismatch samples of a PVT point. Failure threshold: **{THRESHOLD_V * 1000:.0f} mV, "
           "provisional** (the target table is DRAFT, #1). Retention is the last read time of "
           "the grid at which this and every earlier read passed; it is resolved only to that "
           "grid. **HV gate current is not modeled by the PDK**, so `gc2t_hv` figures exclude "
           "HV gate leakage; the zero is not evidence of low leakage.", "",
           "## Worst case over the 45-point PVT grid", "",
           "| Candidate | Idle WWL | Sense time | Worst retention | Corner | Margin at first read, "
           "worst (mV) | Corner | SOA violations (unit x pair) |",
           "|---|---|---|---|---|---|---|---|"]
    holds = list(enumerate(gen.HOLD_LEVELS))
    for candidate in gen.CANDIDATES:
        for h, hold in holds:
            for delay in gen.SENSE_DELAYS:
                sel = [p for p in points if p["candidate"] == candidate
                       and p["hold"] == hold and p["sense_s"] == delay]
                if not sel:
                    continue
                w = worst(sel)
                m = min(sel, key=lambda p: p["margins"][0])
                out.append(f"| {candidate} | {hold} V | {delay * 1e9:.0f} ns | {ret_text(w)} | "
                           f"{where(w)} | {m['margins'][0] * 1000:.1f} | {where(m)} | "
                           f"{soa_count(soa, candidate, h)} |")
    out += ["", "## By temperature (worst over process and supply)", "",
            "Data 1 / data 0 are the worst bitline levels at the first read. Margin is the "
            "worst over the point set at that read.", "",
            "| Candidate | Idle WWL | Sense time | Temp | data1 max RBL (V) | data0 min RBL (V) | "
            "Margin (mV) | Worst retention | Points failing at first read |",
            "|---|---|---|---|---|---|---|---|---|"]
    for candidate in gen.CANDIDATES:
        for _h, hold in holds:
            for delay in gen.SENSE_DELAYS:
                for temp in gen.TEMPS:
                    sel = [p for p in points if p["candidate"] == candidate and p["hold"] == hold
                           and p["sense_s"] == delay and p["temp"] == temp]
                    if not sel:
                        continue
                    m = min(sel, key=lambda p: p["margins"][0])
                    failing = sum(p["retention_s"] == 0 for p in sel)
                    out.append(f"| {candidate} | {hold} V | {delay * 1e9:.0f} ns | {temp} C | "
                               f"{m['v1_max_first']:.3f} | {m['v0_min_first']:.3f} | "
                               f"{m['margins'][0] * 1000:.1f} | {ret_text(worst(sel))} | "
                               f"{failing}/{len(sel)} |")
    out += ["", "## Mismatch is active", "",
            "Population standard deviation across samples at each PVT point "
            "(min / median / max over all points).", "",
            "| Candidate | SN data1 at first read (mV) | RBL data1, longest sense (mV) |",
            "|---|---|---|"]
    for candidate in gen.CANDIDATES:
        sel = [p for p in points if p["candidate"] == candidate
               and p["sense_s"] == gen.SENSE_DELAYS[-1]]
        cells = []
        for key in ("sn1_written_sigma", "rbl1_sigma_first"):
            v = sorted(p[key] * 1000 for p in sel)
            cells.append(f"{v[0]:.3f} / {v[len(v) // 2]:.3f} / {v[-1]:.3f}" if v else "-")
        out.append(f"| {candidate} | {cells[0]} | {cells[1]} |")
    out += ["", "## Terminal SOA", "",
            "Limits: 1.65 V (LV) and 3.3 V (HV) on every terminal pair, both signs. Source: "
            "`SG13G2_os_process_spec.pdf` chapter 2 states only |VGS| (HV for L >= 0.6 um, "
            "while `gc2t_hv` writes with L = 0.45 um); the other pairs are the project convention "
            "of `sim/harness/soa.py`. A column with violations is **not a qualified operating "
            "point**, whatever its margin.", "",
            "| Candidate | VDD | Column | Worst pair | Peak (V) | Limit (V) | Violations |",
            "|---|---|---|---|---|---|---|"]
    groups = {}
    for (candidate, vdd, column, pair), e in soa.items():
        g = groups.setdefault((candidate, vdd, column), [None, 0])
        g[1] += e["violations"]
        if g[0] is None or e["peak"] - e["limit"] > g[0][1]["peak"] - g[0][1]["limit"]:
            g[0] = (pair, e)
    for (candidate, vdd, column), ((pair, e), count) in sorted(groups.items()):
        out.append(f"| {candidate} | {vdd[:-1]} | {column} | {pair} | {e['peak']:.3f} | "
                   f"{e['limit']} | {count} |")
    out += ["", f"Runs that errored or lost a measurement: {len(errors)}."]
    out += ["", meta["limits"]]
    return "\n".join(out) + "\n"


LIMITS_TEXT = """## Assumptions and limits

- One protocol, not an optimised one: write 5 ns (WWL to VDD + 0.3 V LV, VDD + 1.2 V HV), then WBL held at the level opposite the stored bit; RBL precharged to VDD through a switch, released 1 ns before the read wordline edge; sensed 1, 4 and 16 ns after it. Sense-amplifier load 2 fF (assumed). Ideal wordline, bitline and supply drivers.
- Reads are non-restoring and sequential on one storage node, so a later read follows the earlier ones.
- 64 rows: the selected cell and 63 unselected read devices with individual mismatch. Unselected storage nodes are held at the level written into a reference "1" cell (2T data-1 column: clamps RBL; 3T data-0 column: stack leakage) or at 0 V. Their write devices are not instantiated (they load only the ideally driven WBL).
- Capacitances: Magic control extraction of the interior bit (#7), nominal only, no capacitance corners, temperature or mismatch, no contact coupling; neighbour storage nodes and lines are treated as AC ground; no wire resistance. Diffusion area and perimeter are the drawn ones.
- No adjacent-column coupling, no alternating-WBL activity during hold (the static opposite level is used), no supply noise, no sense-amplifier offset (the 100 mV threshold stands in for it).
- The sample count is small: min/max over the samples is not a yield or sigma claim.
- LV gate, subthreshold, GIDL and junction leakage are whatever PSP103 evaluates; **HV gate current is zero in the PDK model and is not evidence of low leakage.** `gmin` is 1e-15 S.
- SOA is evaluated from `.meas` max/min over every accepted timestep, because the fleet runner predates `checks.terminal_voltage`. Unselected 3T internal nodes (63 per column) are bounded from their joint extrema, which can only over-state their stress."""


def git_head() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE,
                          capture_output=True, text=True, check=True).stdout.strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run", type=Path, help="directory with the netlists, requests and out/")
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--seed", type=int, default=20261230)
    args = ap.parse_args()
    pins = json.loads((HERE.parent / "pdk.json").read_text())["model_sha256"]
    stems = [gen.stem(c, v) for c in gen.CANDIDATES for v in gen.SUPPLIES]
    reports, netlists = {}, {}
    for stem in stems:
        path = args.run / "out" / stem / "report.json"
        reports[stem] = lambda p=path: json.loads(p.read_text())
        netlists[stem] = (args.run / f"{stem}.cir").read_text()
    rows, points, soa, identity, errors = analyze(reports, netlists, pins, args.samples)

    now = dt.datetime.now(dt.timezone.utc)
    head = git_head()
    rec = HERE / "records" / f"{now:%Y%m%d-%H%M%S}-{head}"
    rec.mkdir(parents=True)
    any_id = next(iter(identity.values()))
    meta = {
        "samples": args.samples,
        "intro": (f"Commit {head}, {now:%Y-%m-%d %H:%M} UTC. PDK IHP-Open-PDK v0.3.0; "
                  f"{any_id['engine']}; klt runner {any_id['runner_klt']}, client "
                  f"{any_id['client_klt']}. 3 candidates x 45 PVT points (tt/ss/ff/sf/fs, "
                  f"-40/27/125 C, 1.08/1.20/1.32 V) x {args.samples} mismatch samples, seed "
                  f"{args.seed} (`seed_scope: point`), run through `klt sim` on the Spot batch fleet."),
        "limits": LIMITS_TEXT,
    }
    (rec / "summary.md").write_text(summary(points, soa, errors, meta))

    def gz(name: str, text: str):
        with open(rec / name, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as z:
            z.write(text.encode())

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header())
    for row in rows:
        w.writerow([f"{x:.4f}" if isinstance(x, float) and i > 6 else x for i, x in enumerate(row)])
    gz("values.csv.gz", buf.getvalue())
    gz("points.json.gz", json.dumps(points))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["candidate", "vdd", "column", "pair", "limit_v", "peak_v", "units", "violations"])
    for (c, v, col, pair), e in sorted(soa.items()):
        w.writerow([c, v[:-1], col, pair, e["limit"], f"{e['peak']:.4f}", e["units"], e["violations"]])
    gz("soa.csv.gz", buf.getvalue())
    for stem in stems:
        gz(f"{stem}.cir.gz", netlists[stem])
    request = json.loads((args.run / f"{stems[0]}.json").read_text())
    request.pop("measurements")
    record = {
        "commit": head, "created_utc": now.isoformat(), "samples": args.samples,
        "seed": args.seed, "threshold_v": THRESHOLD_V, "threshold_status": "provisional",
        "read_times_s": gen.READ_TIMES, "sense_delays_s": gen.SENSE_DELAYS,
        "osdi_sha256": OSDI_SHA256, "soa_limits_v": gen.SOA_LIMITS,
        "soa_violations": sum(e["violations"] for e in soa.values()),
        "errors": errors, "request_template": request, "runs": identity,
    }
    (rec / "record.json").write_text(json.dumps(record, indent=1) + "\n")
    print(rec)


if __name__ == "__main__":
    main()
