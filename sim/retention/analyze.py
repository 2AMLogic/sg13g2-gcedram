#!/usr/bin/env python3
"""Reduce the `klt sim` reports of the loaded-column grid into a record (issue #8).

Standard library only. Refuses to write a record if any run used a model or
OSDI file other than the pinned one. An incomplete grid (a missing, duplicated,
errored or non-finite run) is recorded with its diagnostics only, without any
worst-case or SOA conclusion, and the exit status is non-zero.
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
THRESHOLD_V = 0.100     # required read margin: spec/target-spec.md section 5
THRESHOLD_STATUS = "required, spec/target-spec.md section 5"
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
    prefix = "libs.tech/ngspice/models/"
    required = sorted(k[len(prefix):] for k in pins if k.startswith(prefix))
    for label, files in (("staged", env["staged_model_inputs"]),
                         ("runner", remote["runner_model_inputs"])):
        if not required or sorted(f["name"] for f in files) != required:
            raise Bad(f"{label} model manifest does not cover exactly the pinned files")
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


def run_scope(requests: dict) -> dict:
    """Samples, seed and PVT scope as requested; every job must agree."""
    scopes = {stem: {"monte_carlo": r["monte_carlo"],
                     "processes": [p["name"] for p in r["corners"]["process"]],
                     "temperature_c": r["corners"]["temperature_c"]}
              for stem, r in requests.items()}
    first = next(iter(scopes.values()))
    for stem, scope in scopes.items():
        if scope != first:
            raise Bad(f"{stem}: seed or scope differs between the jobs")
    if (first["processes"] != [f"mos_{p}" for p in gen.PROCESSES]
            or first["temperature_c"] != list(gen.TEMPS)):
        raise Bad("the requests do not cover the 45-point PVT grid")
    selected = gen.request("gc3t_lv", 1.2, "", 1, 0)["corners"]["process"]
    for stem, request in requests.items():
        if request["corners"]["process"] != selected:
            raise Bad(f"{stem}: a process label does not select its mismatch sections")
    return first["monte_carlo"]


def load_scope(run: Path) -> tuple[list, list]:
    """Set the column depth and read times from the manifest; return candidates and stems.

    Every job of every intended candidate must be present, whatever files survive.
    """
    path = run / gen.MANIFEST
    if not path.exists():
        raise Bad(f"{path} is missing: the intended scope of the run is unknown")
    scope = json.loads(path.read_text())
    candidates, rows = scope["candidates"], scope["rows"]
    if not candidates or set(candidates) - set(gen.CANDIDATES):
        raise Bad(f"bad candidate set {candidates}")
    if type(rows) is not int or rows < 1:
        raise Bad(f"bad column depth {rows}")
    stems = [gen.stem(c, v) for c in candidates for v in gen.SUPPLIES]
    missing = [f"{s}.{ext}" for s in stems for ext in ("json", "cir")
               if not (run / f"{s}.{ext}").exists()]
    if missing:
        raise Bad(f"intended jobs are missing: {', '.join(missing)}")
    times = scope["read_times_s"]
    try:
        gen.read_pulses(times)
    except (TypeError, ValueError, OverflowError) as err:
        raise Bad(f"{path}: invalid read schedule: {err}") from err
    gen.ROWS, gen.READ_TIMES = rows, tuple(times)
    return candidates, stems


def check_protocol(stem: str, request: dict, deck: str) -> None:
    """Bind a job's actual stimulus and sample instants to the manifest."""
    candidate, supply = stem.rsplit("_", 1)
    if deck != gen.netlist(candidate, float(supply[:-1])):
        raise Bad(f"{stem}: netlist differs from the manifest's column or read stimulus")
    if request["netlist"] != f"{stem}.cir" or request["analysis"] != gen.transient_analysis():
        raise Bad(f"{stem}: requested netlist or transient differs from the manifest")
    cards = {m["name"].lower(): m.get("spice") for m in request["measurements"]}
    expected = gen.measurements() + gen.soa_measurements(deck)
    if len(cards) != len(request["measurements"]) or any(
            cards.get(m["name"]) != m["spice"] for m in expected):
        raise Bad(f"{stem}: measurement cards differ from the manifest's protocol")


def request_identity(request: dict) -> str:
    """Reproduce klt sim's environment.request_identity for generated jobs."""
    # klt checks the corner grid separately and omits dispatch settings.
    definition = {k: v for k, v in request.items()
                  if k not in ("corners", "exclude", "backend", "remote", "batch")}
    options = dict(definition.pop("options", {}))
    options.pop("require_pdk_match", None)
    if options:
        definition["options"] = options
    definition["measurements"] = [{k: v for k, v in m.items() if k != "on_unreached"}
                                  for m in request["measurements"]]
    encoded = json.dumps(definition, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def check_executed(report: dict, request: dict) -> dict:
    """Check the measured request definition as well as its executed sampling."""
    env = report["environment"]
    if env.get("request_identity") != request_identity(request):
        raise Bad("the report is for another request definition")
    ran = env["monte_carlo"]
    if any(ran.get(key) != value for key, value in request["monte_carlo"].items()):
        raise Bad("the report's Monte Carlo seed or scope differs from the request")
    return report


def finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def sections_problem(corner: dict, values: dict, pins: dict) -> str | None:
    """Why this unit is not shown to have run its label's LV and HV sections."""
    process = corner["process"].removeprefix("mos_")
    if any(abs(values[node] - want) > 1e-4
           for node, want in gen.SECTION_VALUES[process].items()):
        return "executed model sections differ from the process label"
    # Newer simulator reports also name the sections and libraries; check them too.
    ran = corner.get("process_sections")
    if ran is not None and ran != [f"mos_{process}_mismatch"] * 2:
        return "reported model sections differ from the process label"
    libs = corner.get("process_section_lib_sha256")
    if libs is not None and libs != [
            pins.get(f"libs.tech/ngspice/models/cornerMOS{kind}.lib") for kind in ("lv", "hv")]:
        return "reported section libraries are not the pinned files"
    return None


def collect(stem: str, corners: list, required: set, samples: int,
            pins: dict) -> tuple[dict, list]:
    """Units by (process, temperature) and index, plus every completeness problem."""
    expected = {(f"mos_{p}", t, i) for p in gen.PROCESSES for t in gen.TEMPS
                for i in range(samples)}
    seen, units, errors = set(), {}, []
    required = required | set(gen.SECTION_PROBES)
    for c in corners:
        unit = (c["process"], c["temperature_c"], c["monte_carlo"]["sample_index"])
        v = lower_names(c["measurements"])
        bad = sorted(n for n in required if not finite(v.get(n)))
        problem = ("unexpected unit" if unit not in expected else
                   "duplicated unit" if unit in seen else
                   "status" if c["status"] != "pass" else
                   "missing or non-finite measurement" if bad else
                   sections_problem(c, v, pins))
        seen.add(unit)
        if problem:
            errors.append({"stem": stem, "corner": c["corner_id"], "sample": unit[2],
                           "problem": problem, "status": c["status"],
                           "measurements": bad[:5], "bad_measurements": len(bad),
                           "codes": sorted({d["code"] for d in c["diagnostics"]})})
            continue
        units.setdefault(unit[:2], {})[unit[2]] = v
    errors += [{"stem": stem, "corner": f"{p}/{t}", "sample": i, "problem": "absent unit"}
               for p, t, i in sorted(expected - seen)]
    return units, errors


def analyze(reports: dict, netlists: dict, pins: dict, samples: int):
    """reports: stem -> callable returning the report dict (loaded one at a time).

    With any error, points and soa come back empty: no conclusion is drawn from
    a partial grid.
    """
    rows, points, soa, identity, errors = [], [], {}, {}, []
    for stem, load in reports.items():
        report = load()
        candidate, vdd = stem.rsplit("_", 1)
        identity[stem] = check_identity(report, pins)
        if identity[stem]["netlist_sha256"] != hashlib.sha256(netlists[stem].encode()).hexdigest():
            raise Bad(f"{stem}: the report is for another netlist")
        limits, partners = soa_limits(netlists[stem])
        required = {m["name"].lower()
                    for m in gen.measurements() + gen.soa_measurements(netlists[stem])}
        units, problems = collect(stem, report["corners"], required, samples, pins)
        del report
        errors += problems
        for by_index in units.values():
            for v in by_index.values():
                for column, pair, peak, limit in stresses(v, limits, partners):
                    entry = soa.setdefault((candidate, vdd, column, pair),
                                           {"limit": limit, "peak": 0.0, "violations": 0,
                                            "units": 0})
                    entry["units"] += 1
                    entry["peak"] = max(entry["peak"], peak)
                    entry["violations"] += peak > limit + 1e-9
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
    if errors:
        points, soa = [], {}
    return rows, points, soa, identity, errors


def incomplete_summary(errors: list, meta: dict) -> str:
    out = ["# Loaded-column retention: INCOMPLETE run", "", meta["intro"], "",
           f"{len(errors)} runs are absent, duplicated, errored or lack a finite measurement. "
           "**No worst-case retention, read margin or SOA conclusion is drawn.** Every "
           "problem is listed in `record.json`; the first ones:", "",
           "| Job | Corner | Sample | Problem |", "|---|---|---|---|"]
    out += [f"| {e['stem']} | {e['corner']} | {e['sample']} | {e['problem']} |"
            for e in errors[:20]]
    return "\n".join(out) + "\n"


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
            return f"{gen.fmt(t / scale)} {unit}"
    return f"{gen.fmt(t)} s"


def ret_text(p: dict) -> str:
    if p["first_fail_s"] is None:
        return f"{seconds(p['retention_s'])} (all evaluated reads passed)"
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
           f"mismatch samples of a PVT point. Failure threshold: **{THRESHOLD_V * 1000:.0f} mV**, "
           "required by section 5 of `spec/target-spec.md`. Retention is the last read time of "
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


def limits_text(rows: int) -> str:
    reads = ("One read only, after an uninterrupted hold." if len(gen.READ_TIMES) == 1 else
             "Reads are non-restoring and sequential on one storage node, so a later read "
             "follows the earlier ones.")
    return f"""## Assumptions and limits

- One protocol, not an optimised one: write 5 ns (WWL to VDD + 0.3 V LV, VDD + 1.2 V HV), then WBL held at the level opposite the stored bit; RBL precharged to VDD through a switch, released 1 ns before the read wordline edge; sensed 1, 4 and 16 ns after it. Sense-amplifier load 2 fF (assumed). Ideal wordline, bitline and supply drivers.
- {reads}
- {rows} rows: the selected cell and {rows - 1} unselected read devices with individual mismatch. Unselected storage nodes are held at the level written into a reference "1" cell (2T data-1 column: clamps RBL; 3T data-0 column: stack leakage) or at 0 V. The reference cell has the same write, storage and read transistors and extracted capacitances as a real one, its RBL side held at VDD. Their write devices are not instantiated (they load only the ideally driven WBL).
- Capacitances: Magic control extraction of the interior bit (#7), nominal only, no capacitance corners, temperature or mismatch, no contact coupling; neighbour storage nodes and lines are treated as AC ground, except that the RBL coupling to the selected RWL is kept between those two driven nodes; no wire resistance. Diffusion area and perimeter are the drawn ones.
- No adjacent-column coupling, no alternating-WBL activity during hold (the static opposite level is used), no supply noise, no sense-amplifier offset (the 100 mV threshold stands in for it).
- The sample count is small: min/max over the samples is not a yield or sigma claim.
- LV gate, subthreshold, GIDL and junction leakage are whatever PSP103 evaluates; **HV gate current is zero in the PDK model and is not evidence of low leakage.** `gmin` is 1e-15 S.
- SOA is evaluated from `.meas` max/min over every accepted timestep, because the fleet runner predates `checks.terminal_voltage`. Unselected 3T internal nodes ({rows - 1} per column) are bounded from their joint extrema, which can only over-state their stress."""


def git_head() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE,
                          capture_output=True, text=True, check=True).stdout.strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run", type=Path, help="directory with the netlists, requests and out/")
    args = ap.parse_args()
    pins = json.loads((HERE.parent / "pdk.json").read_text())["model_sha256"]
    candidates, stems = load_scope(args.run)
    reports, netlists = {}, {}
    requests = {s: json.loads((args.run / f"{s}.json").read_text()) for s in stems}
    mc = run_scope(requests)
    for stem in stems:
        path = args.run / "out" / stem / "report.json"
        req = requests[stem]
        netlists[stem] = (args.run / f"{stem}.cir").read_text()
        check_protocol(stem, req, netlists[stem])
        reports[stem] = lambda p=path, r=req: check_executed(json.loads(p.read_text()), r)
    rows, points, soa, identity, errors = analyze(reports, netlists, pins, mc["n"])

    now = dt.datetime.now(dt.timezone.utc)
    head = git_head()
    rec = HERE / "records" / f"{now:%Y%m%d-%H%M%S}-{head}"
    rec.mkdir(parents=True)
    any_id = next(iter(identity.values()))
    meta = {
        "samples": mc["n"],
        "intro": (f"Commit {head}, {now:%Y-%m-%d %H:%M} UTC. PDK IHP-Open-PDK v0.3.0; "
                  f"{any_id['engine']}; klt runner {any_id['runner_klt']}, client "
                  f"{any_id['client_klt']}. {', '.join(candidates)}; {gen.ROWS} rows; 45 PVT points (tt/ss/ff/sf/fs, "
                  f"-40/27/125 C, 1.08/1.20/1.32 V) x {mc['n']} mismatch samples, seed "
                  f"{mc['seed']} (`seed_scope: {mc['seed_scope']}`), run through `klt sim` on the Spot batch fleet."),
        "limits": limits_text(gen.ROWS),
    }
    (rec / "summary.md").write_text(incomplete_summary(errors, meta) if errors
                                    else summary(points, soa, errors, meta))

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
    request = dict(requests[stems[0]])
    request.pop("measurements")
    record = {
        "commit": head, "created_utc": now.isoformat(), "samples": mc["n"],
        "seed": mc["seed"], "complete": not errors, "threshold_v": THRESHOLD_V, "threshold_status": THRESHOLD_STATUS,
        "section_probe_values": gen.SECTION_VALUES,
        "read_times_s": gen.READ_TIMES, "sense_delays_s": gen.SENSE_DELAYS,
        "osdi_sha256": OSDI_SHA256, "soa_limits_v": gen.SOA_LIMITS,
        "soa_violations": None if errors else sum(e["violations"] for e in soa.values()),
        "errors": errors, "request_template": request, "runs": identity,
    }
    (rec / "record.json").write_text(json.dumps(record, indent=1) + "\n")
    print(rec)
    if errors:
        raise SystemExit(f"incomplete run: {len(errors)} problems, no conclusion recorded")


if __name__ == "__main__":
    main()
