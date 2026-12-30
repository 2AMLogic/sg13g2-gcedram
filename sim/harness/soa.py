"""Terminal safe-operating-area (SOA) checks for SG13G2 MOS devices.

Every ``sg13_{lv,hv}_{n,p}mos`` instance in a netlist fragment is found
automatically (including inside fragment ``.subckt``s); its d/g/s/b node
voltages are dumped after each ``op`` / ``dc`` / ``tran`` analysis and the
differences are checked at every solved point and accepted timestep, in both
polarities. There is no manifest switch to turn this off, and missing or
nonfinite data fails the point.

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

_MOS_RE = re.compile(r"sg13_(lv|hv)_[np]mos")


class SoaError(ValueError):
    """A netlist or analysis list this module cannot check completely."""


@dataclass(frozen=True)
class Device:
    name: str
    flavor: str
    nodes: tuple[str, str, str, str]  # d, g, s, b


def _cards(text: str) -> list[list[str]]:
    joined: list[str] = []
    for raw in text.lower().splitlines():
        line = re.split(r"(?:^|\s)\$|;|//", raw.strip())[0].strip()
        if not line or line.startswith("*"):
            continue
        if line.startswith("+") and joined:
            joined[-1] += " " + line[1:]
        else:
            joined.append(line)
    return [re.sub(r"\s*=\s*", "=", line).split() for line in joined]


def find_devices(netlist: str) -> list[Device]:
    """Every SG13G2 MOS instance, with ngspice's flattened node names."""
    top: list[list[str]] = []
    subckts: dict[str, tuple[list[str], list[list[str]]]] = {}
    global_nodes = set(GROUND)
    stack: list[list[list[str]]] = [top]
    for card in _cards(netlist):
        if card[0] == ".subckt":
            body: list[list[str]] = []
            subckts[card[1]] = ([t for t in card[2:] if "=" not in t and t != "params:"], body)
            stack.append(body)
        elif card[0].startswith((".ends", ".eom")):
            stack.pop()
        elif card[0] == ".global":
            global_nodes.update(card[1:])
        else:
            stack[-1].append(card)

    devices: list[Device] = []

    def walk(cards, prefix: str, ports: dict[str, str], seen: tuple[str, ...]) -> None:
        def node(name: str) -> str:
            if name in GROUND:
                return "0"
            if name in global_nodes:
                return name
            return ports.get(name, f"{prefix}{name}")

        for card in cards:
            if card[0][0] in "mn":
                raise SoaError(
                    f"direct MOS/OSDI element {prefix}{card[0]!r} is not SOA-checkable; "
                    "instantiate the PDK subcircuits (X... d g s b sg13_*mos)")
            if card[0][0] != "x":
                continue
            fields = [t for t in card[1:] if "=" not in t and t != "params:"]
            if not fields:
                raise SoaError(f"unparsable instance line for {prefix}{card[0]}")
            model, nodes = fields[-1], [node(n) for n in fields[:-1]]
            name = f"{prefix}{card[0]}"
            flavor = _MOS_RE.fullmatch(model)
            if flavor:
                if len(nodes) != 4:
                    raise SoaError(f"{name}: expected 4 terminals (d g s b), got {len(nodes)}")
                devices.append(Device(name, flavor.group(1), tuple(nodes)))
            elif model in subckts:
                formal, body = subckts[model]
                if model in seen or len(formal) != len(nodes):
                    raise SoaError(f"{name}: cannot expand subcircuit {model}")
                walk(body, f"{name}.", dict(zip(formal, nodes)), (*seen, model))
            elif _MOS_RE.search(model):
                raise SoaError(f"{name}: unrecognised MOS model {model!r}")

    walk(top, "", {}, ())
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


def evaluate_dumps(devices: list[Device], dumps: list[tuple[Path, str]]) -> dict:
    nodes = probe_nodes(devices)
    waveforms, errors = [], []
    for path, analysis in dumps:
        if not nodes:  # every terminal grounded: nothing to dump
            waveforms.append((analysis, None, {}))
            continue
        try:
            waveforms.append((analysis, *parse_dump(path.read_text(), nodes)))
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
