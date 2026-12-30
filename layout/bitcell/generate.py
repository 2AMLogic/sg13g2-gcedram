#!/usr/bin/env python3
"""Generate the SG13G2 gain-cell bitcell tiles and their reference netlists.

Run from the repo root (byte-stable output, GDS timestamps disabled)::

    uv run --no-project --with klayout==0.30.12 python3 layout/bitcell/generate.py

Writes, per candidate, ``layout/bitcell/<cell>.gds`` (a 4x4 tile with a p+
substrate tie column) and ``design/bitcell/<cell>.spice``. ``--rows/--cols/
--out`` write another array size elsewhere (used for the periodicity check).

Candidates (all NMOS, p-substrate, no NWell, no SRAM marker layer):

* ``gc2t_lv``  2T: MW(WBL, WWL, SN), MR(RWL -> RBL, gate SN)
* ``gc3t_lv``  3T: MW, MS(VSS -> x, gate SN), MR(x -> RBL, gate RWL)
* ``gc2t_hv``  2T with a thick-oxide (sg13_hv) write FET, LV read FET

Cell plan (one bit; y=0 is the WBL contact, y=H the RBL contact):

* write FET: vertical Activ on the left, WWL = horizontal GatPoly over the
  full width, storage contact above it;
* storage node: Metal1 bar from that contact up to a GatPoly pad, whose poly
  runs right and is the gate of the read-column FET;
* read column: vertical Activ on the right; 2T: RWL contact below the SN gate;
  3T: VSS contact below it and a second GatPoly gate (RWL) above it;
* rows mirror in Y, so both bitline contacts are shared by two rows;
* RWL (2T) / VSS (3T) = horizontal Metal2, WBL / RBL = vertical Metal3.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import klayout.db as kdb

ROOT = Path(__file__).resolve().parents[2]

# SG13G2 drawing / label layers (libs.tech/klayout/tech/sg13g2.lyp).
ACTIV, GATPOLY, CONT, PSD = (1, 0), (5, 0), (6, 0), (14, 0)
METAL1, VIA1, METAL2, VIA2, METAL3 = (8, 0), (19, 0), (10, 0), (29, 0), (30, 0)
TGO, PRBOUNDARY = (44, 0), (189, 4)
SRAM_MARKER = (25, 0)
POLY_LBL, M1_LBL, M2_LBL, M3_LBL = (5, 1), (8, 25), (10, 25), (30, 25)
NAMES = {
    ACTIV: "Activ", GATPOLY: "GatPoly", CONT: "Cont", PSD: "pSD", METAL1: "Metal1",
    VIA1: "Via1", METAL2: "Metal2", VIA2: "Via2", METAL3: "Metal3",
    TGO: "ThickGateOx", PRBOUNDARY: "prBoundary", POLY_LBL: "GatPoly.label",
    M1_LBL: "Metal1.text", M2_LBL: "Metal2.text", M3_LBL: "Metal3.text",
}

# Rule values (um); rule ids from sg13g2_tech_default.json.
CO = 0.16          # Cnt.a
VIA = 0.19         # V1.a / V2.a
PAD = 0.30         # CO + 2 * Cnt.c (0.07); also CO + 2 * Cnt.d
W_DEV = PAD        # drawn channel width of every FET
L_LV = 0.13        # Gat.a
L_HV = 0.45        # Gat.a3
CO_GATE = 0.11     # Cnt.f
CO_ACT = 0.14      # Cnt.e
POLY_SPACE = 0.18  # Gat.b (also Gat.c end cap)
LINE = 0.20        # Metal2 / Metal3 line width


@dataclass(frozen=True)
class Cell:
    name: str
    three_t: bool
    hv_write: bool
    width: float
    height: float
    wx: float        # write-column centre
    rx: float        # read-column centre
    mirror_x: bool   # odd columns mirrored (needed to share ThickGateOx)

    @property
    def l_write(self) -> float:
        return L_HV if self.hv_write else L_LV


CELLS = {
    # width: read-gate end cap (0.99) - SN pad left edge (0.14) + Gat.b 0.18
    "gc2t_lv": Cell("gc2t_lv", False, False, 1.03, 1.24, 0.15, 0.66, False),
    "gc3t_lv": Cell("gc3t_lv", True, False, 1.03, 1.53, 0.15, 0.66, False),
    # Mirrored write columns 0.25 apart (Gat.b1); ThickGateOx edge at 0.695
    # (TGO.a 0.27), read Activ 0.34 beyond it (TGO.d); read-gate end caps 0.18
    # apart across the other mirror boundary.
    "gc2t_hv": Cell("gc2t_hv", False, True, 1.605, 1.56, 0.275, 1.185, True),
}

TAP_W = 0.66  # width of the p+ tie column left of the array


def box(x0, y0, x1, y1) -> kdb.DBox:
    return kdb.DBox(x0, y0, x1, y1)


def sq(cx, cy, s) -> kdb.DBox:
    return box(cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2)


def rect(cx, cy, w, h) -> kdb.DBox:
    return box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def unit_shapes(c: Cell):
    """(layer, box) list of one unmirrored bit inside [0, width] x [0, height]."""
    h, wx, rx = c.height, c.wx, c.rx
    s: list[tuple[tuple[int, int], kdb.DBox]] = []
    add = lambda layer, b: s.append((layer, b))

    # write FET
    wg0 = CO / 2 + CO_GATE                   # 0.19
    wg1 = wg0 + c.l_write
    sn_co = wg1 + CO_GATE + CO / 2           # storage diffusion contact centre
    wtop = sn_co + PAD / 2
    add(ACTIV, box(wx - W_DEV / 2, 0.0, wx + W_DEV / 2, wtop))
    add(GATPOLY, box(0.0, wg0, c.width, wg1))
    add(CONT, sq(wx, 0.0, CO))
    add(CONT, sq(wx, sn_co, CO))

    # storage node: poly pad (Cnt.e from the write Activ) and Metal1 bar
    pc_y = wtop + CO_ACT + CO / 2            # poly contact centre
    pc_x = wx + 0.14
    add(GATPOLY, sq(pc_x, pc_y, PAD))
    add(CONT, sq(pc_x, pc_y, CO))
    add(METAL1, box(wx - 0.08, sn_co - 0.13, wx + 0.22, pc_y + CO / 2 + 0.05))

    # read column, referenced to the shared RBL contact at y = h
    top_gate = (h - wg0 - L_LV, h - wg0)     # gate next to the RBL contact
    if c.three_t:
        sn_gate = (top_gate[0] - POLY_SPACE - L_LV, top_gate[0] - POLY_SPACE)
        add(GATPOLY, box(0.0, top_gate[0], c.width, top_gate[1]))  # RWL
    else:
        sn_gate = top_gate
    low_co = sn_gate[0] - CO_GATE - CO / 2   # RWL (2T) / VSS (3T)
    add(GATPOLY, box(pc_x, sn_gate[0], rx + W_DEV / 2 + POLY_SPACE, sn_gate[1]))
    add(ACTIV, box(rx - W_DEV / 2, low_co - PAD / 2, rx + W_DEV / 2, h))
    add(CONT, sq(rx, low_co, CO))
    add(CONT, sq(rx, h, CO))

    # RWL / VSS: Metal2 row line, via-stacked down to the lower read contact
    add(METAL1, rect(rx + 0.07, low_co, 0.36, 0.30))
    add(VIA1, sq(rx, low_co, VIA))
    add(METAL2, box(0.0, low_co - LINE / 2, c.width, low_co + LINE / 2))

    # bitlines: Cont - M1 - Via1 - M2 pad - Via2 - M3 line
    for x, y, m2w, m2h in ((wx, 0.0, 0.30, 0.50), (rx, h, 0.40, 0.38)):
        # the RBL pad is offset away from the storage node's Metal1 (M1.b)
        add(METAL1, sq(x + (0.03 if x == rx else 0.0), y, PAD))
        add(VIA1, sq(x, y, VIA))
        add(METAL2, rect(x, y, m2w, m2h))
        add(VIA2, sq(x, y, VIA))
        add(METAL3, box(x - LINE / 2, 0.0, x + LINE / 2, h))

    points = {
        "wwl": (0.05 if not c.mirror_x else 0.5, (wg0 + wg1) / 2),
        "sn": (wx + 0.07, (sn_co + pc_y) / 2),
        "row_m2": (c.width - 0.02, low_co),
        "rwl_poly": (c.width / 2, sum(top_gate) / 2),
    }
    return s, points


def cell_name(c: Cell, rows: int, cols: int) -> str:
    return f"{c.name}_{rows}x{cols}"


def build(c: Cell, rows: int, cols: int, *, right_tap: bool = False) -> kdb.Layout:
    ly = kdb.Layout()
    ly.dbu = 0.001
    layers = {}

    def layer(lp):
        if lp not in layers:
            layers[lp] = ly.layer(kdb.LayerInfo(lp[0], lp[1], NAMES[lp]))
        return layers[lp]

    top = ly.create_cell(cell_name(c, rows, cols))
    bit = ly.create_cell(f"{c.name}_bit")
    shapes, pts = unit_shapes(c)
    for lp, b in shapes:
        bit.shapes(layer(lp)).insert(b)

    w, h = c.width, c.height

    def place(i, j):
        """Transform (um) of bit (row i, column j)."""
        my, mx = i % 2 == 1, c.mirror_x and j % 2 == 1
        x0 = (j + 1) * w if mx else j * w
        y0 = (i + 1) * h if my else i * h
        rot, mirror = {(False, False): (0, False), (True, False): (2, True),
                       (False, True): (0, True), (True, True): (2, False)}[(mx, my)]
        return kdb.DCplxTrans(1.0, rot * 90.0, mirror, x0, y0)

    def label(lp, text, i, j, pt):
        p = place(i, j) * kdb.DPoint(*pt)
        top.shapes(layer(lp)).insert(kdb.DText(text, kdb.DTrans(p.x, p.y)))

    for i in range(rows):
        for j in range(cols):
            t = place(i, j)
            top.insert(kdb.DCellInstArray(bit.cell_index(), t))
            label(M1_LBL, f"SN{i}_{j}", i, j, pts["sn"])
    for i in range(rows):
        label(POLY_LBL, f"WWL{i}", i, 0, pts["wwl"])
        if c.three_t:
            label(POLY_LBL, f"RWL{i}", i, 0, pts["rwl_poly"])
            label(M2_LBL, "VSS", i, cols - 1, pts["row_m2"])
        else:
            label(M2_LBL, f"RWL{i}", i, cols - 1, pts["row_m2"])
    for j in range(cols):
        label(M3_LBL, f"WBL{j}", 0, j, (c.wx, h / 2))
        label(M3_LBL, f"RBL{j}", 0, j, (c.rx, h / 2))

    # Array-edge termination: complete the shared contacts cut by the top and
    # bottom edges, and run the bitlines past them. Edge overhead, not per bit.
    for j in range(cols):
        for col, co_y in ((c.wx, 0.0), (c.rx, h)):
            x = place(0, j).trans(kdb.DPoint(col, 0.0)).x
            for y in (0.0, rows * h):
                k = round(y / h)  # row boundary index: even = WBL, odd = RBL
                if k % 2 == (0 if co_y == 0.0 else 1):
                    top.shapes(layer(ACTIV)).insert(sq(x, y, PAD))
            top.shapes(layer(METAL3)).insert(box(x - LINE / 2, -0.25, x + LINE / 2, rows * h + 0.25))

    # Row poly end caps (Gat.c) past the outer columns.
    for i in range(rows):
        for lp, b in shapes:
            if lp == GATPOLY and b.left == 0.0 and b.right == w:
                t = b.transformed(place(i, 0))
                top.shapes(layer(GATPOLY)).insert(
                    box(-POLY_SPACE, t.bottom, cols * w + POLY_SPACE, t.top))

    # 3T: VSS is one global net; strap the row lines at the right edge.
    if c.three_t:
        ys = [(place(i, 0) * kdb.DPoint(*pts["row_m2"])).y for i in range(rows)]
        x_s = cols * w + 0.45
        for y in ys:
            top.shapes(layer(METAL2)).insert(box(cols * w, y - LINE / 2, x_s + LINE / 2, y + LINE / 2))
        top.shapes(layer(METAL2)).insert(
            box(x_s - LINE / 2, min(ys) - LINE / 2, x_s + LINE / 2, max(ys) + LINE / 2))

    # ThickGateOx over every write column (mirrored neighbours share a stripe)
    if c.hv_write:
        for j in range(cols):
            x = c.wx if j % 2 == 0 else w - c.wx
            x0 = j * w + x - W_DEV / 2 - 0.27
            x1 = j * w + x + W_DEV / 2 + 0.27
            # an unshared stripe at an array edge widens outward to TGO.f 0.86
            if j == 0:
                x0 = x1 - 0.86
            elif j == cols - 1 and j % 2 == 1:
                x1 = x0 + 0.86
            top.shapes(layer(TGO)).insert(box(x0, -0.6, x1, rows * h + 0.6))

    # p+ substrate tie columns (LU.b <= 20 um from active).
    tap_offset = 1.05 if c.hv_write else 0.65
    tap_centres = [-tap_offset]
    if right_tap:
        tap_centres.append(cols * w + tap_offset)
    y_lo, y_hi = 0.0, rows * h
    n = int((y_hi - 0.3) / 0.36) + 1
    for tap_x in tap_centres:
        top.shapes(layer(ACTIV)).insert(box(tap_x - PAD / 2, y_lo, tap_x + PAD / 2, y_hi))
        top.shapes(layer(PSD)).insert(box(tap_x - TAP_W / 2, y_lo - 0.18, tap_x + TAP_W / 2, y_hi + 0.18))
        top.shapes(layer(METAL1)).insert(box(tap_x - PAD / 2, y_lo, tap_x + PAD / 2, y_hi))
        for k in range(n):
            top.shapes(layer(CONT)).insert(sq(tap_x, 0.15 + 0.36 * k, CO))
        top.shapes(layer(M1_LBL)).insert(kdb.DText("SUB", kdb.DTrans(tap_x, 0.5)))

    top.shapes(layer(PRBOUNDARY)).insert(box(0.0, 0.0, cols * w, rows * h))

    # Flatten: one merged polygon set per layer, so abutment is explicit geometry.
    top.flatten(True)
    for li in layers.values():
        region = kdb.Region(top.shapes(li))
        if region.is_empty():
            continue
        texts = [t.text for t in top.shapes(li).each(kdb.Shapes.STexts)]
        if texts:
            continue
        region.merge()
        top.shapes(li).clear()
        top.shapes(li).insert(region)
    return ly


def reference(c: Cell, rows: int, cols: int) -> str:
    wmodel = "sg13_hv_nmos" if c.hv_write else "sg13_lv_nmos"
    ports = [f"WWL{i}" for i in range(rows)] + [f"RWL{i}" for i in range(rows)]
    ports += [f"WBL{j}" for j in range(cols)] + [f"RBL{j}" for j in range(cols)]
    ports += [f"SN{i}_{j}" for i in range(rows) for j in range(cols)]
    ports += (["VSS"] if c.three_t else []) + ["SUB"]
    out = [
        f"* {cell_name(c, rows, cols)}: reference netlist (generated by layout/bitcell/generate.py)",
        f".subckt {cell_name(c, rows, cols)} {' '.join(ports)}",
    ]
    for i in range(rows):
        for j in range(cols):
            b = f"{i}_{j}"
            out.append(f"XMW{b} WBL{j} WWL{i} SN{b} SUB {wmodel} w={W_DEV:g}u l={c.l_write:g}u")
            if c.three_t:
                out.append(f"XMS{b} N{b} SN{b} VSS SUB sg13_lv_nmos w={W_DEV:g}u l={L_LV:g}u")
                out.append(f"XMR{b} RBL{j} RWL{i} N{b} SUB sg13_lv_nmos w={W_DEV:g}u l={L_LV:g}u")
            else:
                out.append(f"XMR{b} RBL{j} SN{b} RWL{i} SUB sg13_lv_nmos w={W_DEV:g}u l={L_LV:g}u")
    out.append(".ends")
    return "\n".join(out) + "\n"


def write_gds(ly: kdb.Layout, path: Path) -> None:
    opts = kdb.SaveLayoutOptions()
    opts.gds2_write_timestamps = False
    ly.write(str(path), opts)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rows", type=int, default=4)
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--out", type=Path, help="write GDS and netlists here instead of the repo")
    args = ap.parse_args()
    gds_dir = args.out or ROOT / "layout" / "bitcell"
    net_dir = args.out or ROOT / "design" / "bitcell"
    for c in CELLS.values():
        name = cell_name(c, args.rows, args.cols)
        write_gds(build(c, args.rows, args.cols), gds_dir / f"{name}.gds")
        (net_dir / f"{name}.spice").write_text(reference(c, args.rows, args.cols))
        area = c.width * c.height
        print(f"{name}: pitch {c.width:.3f} x {c.height:.3f} um = {area:.4f} um^2/bit")


if __name__ == "__main__":
    main()
