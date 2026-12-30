"""Terminal safe-operating-area (SOA) checks for SG13G2 MOS devices.

Every SG13G2 MOS device ngspice instantiates is found automatically from its expanded
circuit listing; its d/g/s/b node
voltages are dumped after each ``op`` / ``dc`` / ``tran`` analysis and the
differences are checked at every solved point and accepted timestep, in both
polarities. There is no manifest switch to turn this off, and missing or
nonfinite data fails the point. A transient table must hold every accepted
timestep, so output settings that drop or resample points (``interp``, a
nonzero output start, ``uic``) fail the point.

LIMITS. The pinned PDK (libs.doc/doc/SG13G2_os_process_spec.pdf, chapter 2)
states |VGS| <= 1.65 V @ 125 C for the LV devices and <= 3.3 V (maximum)
@ 27 C for the HV devices (L >= 0.6 um NMOS, >= 0.5 um PMOS). It states no
separate VGD / VDS / body limit (and the models ship with SWSOA = 0), so this
repo applies the same magnitude to every terminal pair. That extension is a
project convention, not a foundry rating. AC small-signal results are not
stress waveforms and are not checked.

CONVENTION. ``vXY`` = v(X) - v(Y) at the instance's external terminals, signed
as reported; the limit applies to the magnitude.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

LIMITS_V = {"lv": 1.65, "hv": 3.3}
TERMINALS = "dgsb"
PAIRS = ("gs", "gd", "ds", "gb", "db", "sb")
GROUND = ("0", "gnd")
#: Floating-point allowance so a value exactly at a limit passes.
_TOLERANCE_V = 1e-9

# `listing expand` element line: "  253 : n.x1.xi.nsg13_lv_nmos d g s b model ..."
_ELEMENT_RE = re.compile(r"^\s*\d+ : (\S+)\s+(.*)$")
_MODEL_RE = re.compile(r"(?:^|:)sg13g2_(lv|hv)_[np]mos_psp$")


class SoaError(ValueError):
    """A netlist or analysis list this module cannot check completely."""


@dataclass(frozen=True)
class Device:
    name: str
    flavor: str
    nodes: tuple[str, str, str, str]  # d, g, s, b


def instantiated_devices(listing: str) -> list[Device]:
    """Every MOS device ngspice actually built, from its ``listing expand``.

    Reading ngspice's own flattened circuit covers subcircuit wrappers,
    included files, injected subcircuits and parameter expressions. Any MOS or
    OSDI element that is not a recognised SG13G2 device with its four external
    terminals is refused.
    """
    devices: list[Device] = []
    elements = 0
    for line in listing.splitlines():
        match = _ELEMENT_RE.match(line)
        if not match:
            continue
        name, fields = match.group(1), match.group(2).split()
        if name.startswith("."):
            continue
        elements += 1
        if name[0] not in "mn":
            continue
        model = _MODEL_RE.search(fields[4]) if len(fields) > 4 else None
        if name[0] != "n" or not model:
            raise SoaError(f"MOS/OSDI element {name!r} is not a recognised SG13G2 device")
        nodes = tuple(fields[:4])
        if name.startswith("n."):
            instance = name[2:].rsplit(".", 1)[0]
            if any(node.startswith(f"{instance}.") for node in nodes):
                raise SoaError(
                    f"{name}: connects through nodes internal to its PDK subcircuit "
                    "(e.g. rfmode=1), so its external terminals cannot be checked")
        devices.append(Device(name, model.group(1), nodes))
    if not elements:
        raise SoaError("ngspice listed no circuit elements")
    return devices


def probe_nodes(devices: list[Device]) -> list[str]:
    return sorted({n for d in devices for n in d.nodes if n != "0"})


def is_waveform(analysis: str) -> bool:
    words = analysis.split()
    return bool(words) and words[0].lower() in ("op", "dc", "tran")


def check_analyses(analyses) -> None:
    """With MOS devices present, every analysis command must be one whose
    stress is either checked (op/dc/tran) or small-signal (ac)."""
    for analysis in analyses:
        if ";" in analysis or "\n" in analysis:
            raise SoaError(f"analysis {analysis!r}: one command per entry")
        if "uic" in analysis.lower().split():
            raise SoaError(f"analysis {analysis!r}: uic omits the initial point from the data")
        if not (is_waveform(analysis) or analysis.split()[0].lower() == "ac"):
            raise SoaError(f"analysis {analysis!r}: only op, dc, tran and ac can be SOA-covered")
    if not any(is_waveform(a) for a in analyses):
        raise SoaError("no op/dc/tran analysis, so device stress cannot be checked")


def data_name(corner_id: str, index: int) -> str:
    return f"{corner_id}.soa{index}.data"


def parse_dump(text: str, nodes: list[str]) -> tuple[list[float] | None, dict[str, list[float]]]:
    """Parse one ``wrdata`` table (``wr_singlescale`` + ``wr_vecnames``).

    Returns (time axis or None, node -> samples). Raises :class:`SoaError` on
    a missing column, a short row or an empty table.
    """
    rows = [line.split() for line in text.splitlines() if line.strip()]
    if len(rows) < 2:
        raise SoaError("stress table has no samples")
    header = [h.lower() for h in rows[0]]
    if header[1:] != [f"v({n})" for n in nodes]:
        raise SoaError(f"stress table columns {header[1:]} do not match nodes {nodes}")
    if any(len(row) != len(header) for row in rows[1:]):
        raise SoaError("stress table has a truncated row")
    try:
        columns = [[float(v) for v in col] for col in zip(*rows[1:])]
    except ValueError as exc:
        raise SoaError(f"stress table holds a non-number: {exc}") from exc
    time = columns[0] if header[0] == "time" else None
    return time, dict(zip(nodes, columns[1:]))


def evaluate(devices: list[Device], waveforms) -> dict:
    """Judge ``waveforms``: an iterable of (label, time|None, node->samples).

    Returns ``{"ok", "devices", "samples", "max_abs_v", "violations",
    "errors"}``. One violation is kept per device/pair/waveform: the worst
    sample.
    """
    max_abs: dict[str, dict[str, float]] = {}
    violations: list[dict] = []
    errors: list[str] = []
    samples = 0
    waveforms = list(waveforms)
    if devices and not waveforms:
        errors.append("no stress waveform was produced")
    for label, time, values in waveforms:
        length = max((len(v) for v in values.values()), default=1)
        samples += length
        for device in devices:
            terminals = {}
            for terminal, node in zip(TERMINALS, device.nodes):
                series = [0.0] * length if node == "0" else values.get(node)
                if series is None or len(series) != length or not length:
                    errors.append(f"{label}: {device.name} has no data for node {node}")
                    break
                terminals[terminal] = series
            else:
                limit = LIMITS_V[device.flavor]
                for pair in PAIRS:
                    diff = [a - b for a, b in zip(terminals[pair[0]], terminals[pair[1]])]
                    bad = [i for i, v in enumerate(diff) if not math.isfinite(v)]
                    if bad:
                        errors.append(f"{label}: {device.name} v{pair} is not finite")
                        continue
                    worst = max(range(length), key=lambda i: abs(diff[i]))
                    peak = abs(diff[worst])
                    seen = max_abs.setdefault(device.flavor, {})
                    seen[pair] = max(peak, seen.get(pair, 0.0))
                    if peak > limit + _TOLERANCE_V:
                        violations.append({
                            "device": device.name, "pair": f"v{pair}", "value_v": diff[worst],
                            "limit_v": limit, "analysis": label,
                            "time_s": time[worst] if time else None,
                        })
    return {
        "ok": not (violations or errors),
        "devices": {f: sum(d.flavor == f for d in devices) for f in LIMITS_V},
        "samples": samples,
        "max_abs_v": max_abs,
        "violations": violations,
        "errors": errors,
    }


def check_time_axis(time: list[float] | None, solved: int | None) -> None:
    """A transient table must be the whole solved waveform."""
    if time is None or solved is None:
        raise SoaError("no time axis or no accepted-timestep count")
    if not all(math.isfinite(t) for t in time) or any(b < a for a, b in zip(time, time[1:])):
        raise SoaError("time axis is not finite and monotonic")
    if time[0] != 0.0 or len(time) != solved:
        raise SoaError(
            f"{len(time)} samples from t={time[0]:.6g} s for {solved} accepted timepoints; "
            "output settings discarded part of the waveform")


def evaluate_dumps(
    devices: list[Device], dumps: list[tuple[Path, str]], solved: list[int] | None = None,
) -> dict:
    """``solved``: accepted timepoints of each ``tran`` dump, in order."""
    nodes = probe_nodes(devices)
    waveforms, errors = [], []
    counts = iter(solved or [])
    for path, analysis in dumps:
        is_tran = analysis.split()[0].lower() == "tran"
        count = next(counts, None) if is_tran else None
        if not nodes:  # every terminal grounded: nothing to dump
            waveforms.append((analysis, None, {}))
            continue
        try:
            time, values = parse_dump(path.read_text(), nodes)
            if is_tran:
                check_time_axis(time, count)
            waveforms.append((analysis, time, values))
        except (OSError, SoaError) as exc:
            errors.append(f"{analysis}: missing or invalid stress data: {exc}")
    result = evaluate(devices, waveforms)
    result["errors"] = errors + result["errors"]
    result["ok"] = not (result["violations"] or result["errors"])
    return result


def describe(result: dict, limit: int = 4) -> str:
    lines = [
        f"SOA violation: {v['device']} {v['pair']}={v['value_v']:.6g} V exceeds "
        f"{v['limit_v']} V ({v['analysis']}"
        + ("" if v["time_s"] is None else f", t={v['time_s']:.6g} s") + ")"
        for v in result["violations"]
    ] + [f"SOA data error: {e}" for e in result["errors"]]
    more = len(lines) - limit
    return "; ".join(lines[:limit]) + (f"; and {more} more" if more > 0 else "")


def summary_lines(results: list[dict]) -> list[str]:
    """Markdown bullets over the per-point results of one run."""
    lines = [
        f"- Points checked: {len(results)}; violations: "
        f"{sum(len(r['violations']) for r in results)}; data errors: "
        f"{sum(len(r['errors']) for r in results)}"
    ]
    for flavor, limit in LIMITS_V.items():
        peaks = {
            pair: max((r["max_abs_v"].get(flavor, {}).get(pair, 0.0) for r in results))
            for pair in PAIRS
        }
        lines.append(
            f"- {flavor.upper()} limit {limit} V; largest magnitude seen: "
            + ", ".join(f"v{p} {v:.3f}" for p, v in peaks.items()))
    return lines
