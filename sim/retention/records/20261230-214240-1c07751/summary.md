# Loaded-column retention and read margin

Commit 1c07751, 2026-12-30 21:42 UTC. PDK IHP-Open-PDK v0.3.0; ngspice-47; klt runner 0.10.9, client 0.10.17.dev609+g068168ed8d3f. 3 candidates x 45 PVT points (tt/ss/ff/sf/fs, -40/27/125 C, 1.08/1.20/1.32 V) x 24 mismatch samples, seed 20261230 (`seed_scope: point`), run through `klt sim` on the Spot batch fleet.

Read margin = min V(RBL | data 0) - max V(RBL | data 1) over the 24 mismatch samples of a PVT point. Failure threshold: **100 mV, provisional** (the target table is DRAFT, #1). Retention is the last read time of the grid at which this and every earlier read passed; it is resolved only to that grid. **HV gate current is not modeled by the PDK**, so `gc2t_hv` figures exclude HV gate leakage; the zero is not evidence of low leakage.

## Worst case over the 45-point PVT grid

| Candidate | Idle WWL | Sense time | Worst retention | Corner | Margin at first read, worst (mV) | Corner | SOA violations (unit x pair) |
|---|---|---|---|---|---|---|---|
| gc2t_lv | 0.0 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.3 | ss/-40C/1.08V | 1015 |
| gc2t_lv | 0.0 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.5 | ss/-40C/1.08V | 1015 |
| gc2t_lv | 0.0 V | 16 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.6 | ss/-40C/1.08V | 1015 |
| gc2t_lv | -0.3 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.1 | ss/-40C/1.08V | 1440 |
| gc2t_lv | -0.3 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.1 | ss/-40C/1.08V | 1440 |
| gc2t_lv | -0.3 V | 16 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.1 | ss/-40C/1.08V | 1440 |
| gc3t_lv | 0.0 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 42.7 | ss/-40C/1.08V | 1 |
| gc3t_lv | 0.0 V | 4 ns | 100 ns (fails at 300 ns) | ff/125C/1.08V | 178.2 | ss/-40C/1.08V | 1 |
| gc3t_lv | 0.0 V | 16 ns | 100 ns (fails at 300 ns) | ff/125C/1.08V | 666.5 | ss/-40C/1.08V | 1 |
| gc3t_lv | -0.3 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 19.5 | ss/-40C/1.08V | 0 |
| gc3t_lv | -0.3 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 81.0 | ss/-40C/1.08V | 0 |
| gc3t_lv | -0.3 V | 16 ns | 30 us (fails at 100 us) | ff/125C/1.08V | 316.3 | ss/-40C/1.08V | 0 |
| gc2t_hv | 0.0 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.4 | ss/-40C/1.08V | 1121 |
| gc2t_hv | 0.0 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.6 | ss/-40C/1.08V | 1121 |
| gc2t_hv | 0.0 V | 16 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.9 | ss/-40C/1.08V | 1121 |
| gc2t_hv | -0.3 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.3 | ss/-40C/1.08V | 1781 |
| gc2t_hv | -0.3 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.3 | ss/-40C/1.08V | 1781 |
| gc2t_hv | -0.3 V | 16 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.4 | ss/-40C/1.08V | 1781 |

## By temperature (worst over process and supply)

Data 1 / data 0 are the worst bitline levels at the first read. Margin is the worst over the point set at that read.

| Candidate | Idle WWL | Sense time | Temp | data1 max RBL (V) | data0 min RBL (V) | Margin (mV) | Worst retention | Points failing at first read |
|---|---|---|---|---|---|---|---|---|
| gc2t_lv | 0.0 V | 1 ns | -40 C | 1.079 | 1.079 | 0.3 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | 0.0 V | 1 ns | 27 C | 1.079 | 1.079 | 0.5 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | 0.0 V | 1 ns | 125 C | 1.078 | 1.079 | 1.4 | 0 (fails at first read, 10 ns) | 14/15 |
| gc2t_lv | 0.0 V | 4 ns | -40 C | 1.079 | 1.079 | 0.5 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | 0.0 V | 4 ns | 27 C | 1.079 | 1.079 | 0.8 | 0 (fails at first read, 10 ns) | 14/15 |
| gc2t_lv | 0.0 V | 4 ns | 125 C | 1.076 | 1.080 | 3.5 | 0 (fails at first read, 10 ns) | 6/15 |
| gc2t_lv | 0.0 V | 16 ns | -40 C | 1.079 | 1.079 | 0.6 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | 0.0 V | 16 ns | 27 C | 1.078 | 1.079 | 1.0 | 0 (fails at first read, 10 ns) | 12/15 |
| gc2t_lv | 0.0 V | 16 ns | 125 C | 1.069 | 1.080 | 11.1 | 0 (fails at first read, 10 ns) | 4/15 |
| gc2t_lv | -0.3 V | 1 ns | -40 C | 1.079 | 1.079 | 0.1 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 1 ns | 27 C | 1.079 | 1.079 | 0.2 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 1 ns | 125 C | 1.078 | 1.079 | 0.5 | 0 (fails at first read, 10 ns) | 14/15 |
| gc2t_lv | -0.3 V | 4 ns | -40 C | 1.079 | 1.079 | 0.1 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 4 ns | 27 C | 1.079 | 1.079 | 0.2 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 4 ns | 125 C | 1.078 | 1.079 | 1.1 | 0 (fails at first read, 10 ns) | 10/15 |
| gc2t_lv | -0.3 V | 16 ns | -40 C | 1.079 | 1.079 | 0.1 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 16 ns | 27 C | 1.079 | 1.079 | 0.3 | 0 (fails at first read, 10 ns) | 14/15 |
| gc2t_lv | -0.3 V | 16 ns | 125 C | 1.076 | 1.079 | 3.1 | 0 (fails at first read, 10 ns) | 6/15 |
| gc3t_lv | 0.0 V | 1 ns | -40 C | 1.041 | 1.084 | 42.7 | 0 (fails at first read, 10 ns) | 1/15 |
| gc3t_lv | 0.0 V | 1 ns | 27 C | 0.977 | 1.083 | 106.4 | 3 us (fails at 10 us) | 0/15 |
| gc3t_lv | 0.0 V | 1 ns | 125 C | 0.784 | 1.082 | 298.7 | 100 ns (fails at 300 ns) | 0/15 |
| gc3t_lv | 0.0 V | 4 ns | -40 C | 0.905 | 1.083 | 178.2 | 100 us (fails at 300 us) | 0/15 |
| gc3t_lv | 0.0 V | 4 ns | 27 C | 0.655 | 1.082 | 427.7 | 3 us (fails at 10 us) | 0/15 |
| gc3t_lv | 0.0 V | 4 ns | 125 C | 0.118 | 1.081 | 963.5 | 100 ns (fails at 300 ns) | 0/15 |
| gc3t_lv | 0.0 V | 16 ns | -40 C | 0.417 | 1.083 | 666.5 | 100 us (fails at 300 us) | 0/15 |
| gc3t_lv | 0.0 V | 16 ns | 27 C | 0.016 | 1.082 | 1066.2 | 3 us (fails at 10 us) | 0/15 |
| gc3t_lv | 0.0 V | 16 ns | 125 C | 0.000 | 0.999 | 998.8 | 100 ns (fails at 300 ns) | 0/15 |
| gc3t_lv | -0.3 V | 1 ns | -40 C | 1.065 | 1.085 | 19.5 | 0 (fails at first read, 10 ns) | 2/15 |
| gc3t_lv | -0.3 V | 1 ns | 27 C | 1.006 | 1.083 | 77.1 | 0 (fails at first read, 10 ns) | 1/15 |
| gc3t_lv | -0.3 V | 1 ns | 125 C | 0.868 | 1.082 | 214.4 | 30 us (fails at 100 us) | 0/15 |
| gc3t_lv | -0.3 V | 4 ns | -40 C | 1.004 | 1.085 | 81.0 | 0 (fails at first read, 10 ns) | 1/15 |
| gc3t_lv | -0.3 V | 4 ns | 27 C | 0.770 | 1.083 | 313.1 | 1 ms (fails at 3 ms) | 0/15 |
| gc3t_lv | -0.3 V | 4 ns | 125 C | 0.291 | 1.081 | 790.2 | 30 us (fails at 100 us) | 0/15 |
| gc3t_lv | -0.3 V | 16 ns | -40 C | 0.768 | 1.084 | 316.3 | 1 ms (fails at 3 ms) | 0/15 |
| gc3t_lv | -0.3 V | 16 ns | 27 C | 0.137 | 1.083 | 945.9 | 1 ms (fails at 3 ms) | 0/15 |
| gc3t_lv | -0.3 V | 16 ns | 125 C | 0.000 | 1.015 | 1014.7 | 30 us (fails at 100 us) | 0/15 |
| gc2t_hv | 0.0 V | 1 ns | -40 C | 1.079 | 1.079 | 0.4 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | 0.0 V | 1 ns | 27 C | 1.078 | 1.079 | 1.0 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | 0.0 V | 1 ns | 125 C | 1.077 | 1.079 | 2.5 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | 0.0 V | 4 ns | -40 C | 1.078 | 1.079 | 0.6 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | 0.0 V | 4 ns | 27 C | 1.078 | 1.080 | 1.4 | 0 (fails at first read, 10 ns) | 13/15 |
| gc2t_hv | 0.0 V | 4 ns | 125 C | 1.072 | 1.080 | 7.5 | 0 (fails at first read, 10 ns) | 9/15 |
| gc2t_hv | 0.0 V | 16 ns | -40 C | 1.078 | 1.079 | 0.9 | 0 (fails at first read, 10 ns) | 12/15 |
| gc2t_hv | 0.0 V | 16 ns | 27 C | 1.077 | 1.080 | 2.5 | 0 (fails at first read, 10 ns) | 9/15 |
| gc2t_hv | 0.0 V | 16 ns | 125 C | 1.055 | 1.080 | 25.4 | 0 (fails at first read, 10 ns) | 4/15 |
| gc2t_hv | -0.3 V | 1 ns | -40 C | 1.079 | 1.079 | 0.3 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 1 ns | 27 C | 1.079 | 1.079 | 0.4 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 1 ns | 125 C | 1.078 | 1.079 | 1.4 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 4 ns | -40 C | 1.079 | 1.079 | 0.3 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 4 ns | 27 C | 1.078 | 1.079 | 0.5 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 4 ns | 125 C | 1.076 | 1.080 | 3.4 | 0 (fails at first read, 10 ns) | 12/15 |
| gc2t_hv | -0.3 V | 16 ns | -40 C | 1.078 | 1.079 | 0.4 | 0 (fails at first read, 10 ns) | 14/15 |
| gc2t_hv | -0.3 V | 16 ns | 27 C | 1.078 | 1.079 | 0.9 | 0 (fails at first read, 10 ns) | 13/15 |
| gc2t_hv | -0.3 V | 16 ns | 125 C | 1.069 | 1.080 | 10.4 | 0 (fails at first read, 10 ns) | 7/15 |

## Mismatch is active

Population standard deviation across samples at each PVT point (min / median / max over all points).

| Candidate | SN data1 at first read (mV) | RBL data1, longest sense (mV) |
|---|---|---|
| gc2t_lv | 4.051 / 14.661 / 21.744 | 0.022 / 22.685 / 100.270 |
| gc3t_lv | 5.265 / 16.570 / 23.482 | 0.000 / 0.002 / 185.324 |
| gc2t_hv | 3.743 / 5.314 / 7.295 | 0.104 / 34.414 / 87.874 |

## Terminal SOA

Limits: 1.65 V (LV) and 3.3 V (HV) on every terminal pair, both signs. Source: `SG13G2_os_process_spec.pdf` chapter 2 states only |VGS| (HV for L >= 0.6 um, while `gc2t_hv` writes with L = 0.45 um); the other pairs are the project convention of `sim/harness/soa.py`. A column with violations is **not a qualified operating point**, whatever its margin.

| Candidate | VDD | Column | Worst pair | Peak (V) | Limit (V) | Violations |
|---|---|---|---|---|---|---|
| gc2t_hv | 1.08 | d0h0 | rbl_d0h0-sn_d0h0 | 1.649 | 1.65 | 0 |
| gc2t_hv | 1.08 | d0h1 | rbl_d0h1-sn_d0h1 | 1.728 | 1.65 | 360 |
| gc2t_hv | 1.08 | d1h0 | sn_d1h0-0 | 1.420 | 1.65 | 0 |
| gc2t_hv | 1.08 | d1h1 | sn_d1h1-0 | 1.458 | 1.65 | 0 |
| gc2t_hv | 1.20 | d0h0 | rbl_d0h0-sn_d0h0 | 1.789 | 1.65 | 294 |
| gc2t_hv | 1.20 | d0h1 | rbl_d0h1-sn_d0h1 | 1.873 | 1.65 | 532 |
| gc2t_hv | 1.20 | d1h0 | sn_d1h0-0 | 1.553 | 1.65 | 0 |
| gc2t_hv | 1.20 | d1h1 | sn_d1h1-0 | 1.592 | 1.65 | 0 |
| gc2t_hv | 1.32 | d0h0 | rbl_d0h0-sn_d0h0 | 1.928 | 1.65 | 689 |
| gc2t_hv | 1.32 | d0h1 | rbl_d0h1-sn_d0h1 | 2.017 | 1.65 | 720 |
| gc2t_hv | 1.32 | d1h0 | sn_d1h0-0 | 1.701 | 1.65 | 138 |
| gc2t_hv | 1.32 | d1h1 | sn_d1h1-0 | 1.735 | 1.65 | 169 |
| gc2t_lv | 1.08 | d0h0 | sn_d0h0-wbl_d0h0 | 1.534 | 1.65 | 0 |
| gc2t_lv | 1.08 | d0h1 | sn_d0h1-wbl_d0h1 | 1.590 | 1.65 | 0 |
| gc2t_lv | 1.08 | d1h0 | wwl_d1h0-0 | 1.380 | 1.65 | 0 |
| gc2t_lv | 1.08 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.380 | 1.65 | 0 |
| gc2t_lv | 1.20 | d0h0 | sn_d0h0-wbl_d0h0 | 1.683 | 1.65 | 162 |
| gc2t_lv | 1.20 | d0h1 | sn_d0h1-wbl_d0h1 | 1.745 | 1.65 | 720 |
| gc2t_lv | 1.20 | d1h0 | rbl_d1h0-sn_d1h0 | 1.522 | 1.65 | 0 |
| gc2t_lv | 1.20 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.500 | 1.65 | 0 |
| gc2t_lv | 1.32 | d0h0 | sn_d0h0-wbl_d0h0 | 1.827 | 1.65 | 690 |
| gc2t_lv | 1.32 | d0h1 | sn_d0h1-wbl_d0h1 | 1.896 | 1.65 | 720 |
| gc2t_lv | 1.32 | d1h0 | rbl_d1h0-sn_d1h0 | 1.668 | 1.65 | 163 |
| gc2t_lv | 1.32 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.620 | 1.65 | 0 |
| gc3t_lv | 1.08 | d0h0 | sn_d0h0-wwl_d0h0 | 1.383 | 1.65 | 0 |
| gc3t_lv | 1.08 | d0h1 | sn_d0h1-wwl_d0h1 | 1.385 | 1.65 | 0 |
| gc3t_lv | 1.08 | d1h0 | wwl_d1h0-0 | 1.380 | 1.65 | 0 |
| gc3t_lv | 1.08 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.380 | 1.65 | 0 |
| gc3t_lv | 1.20 | d0h0 | sn_d0h0-wwl_d0h0 | 1.502 | 1.65 | 0 |
| gc3t_lv | 1.20 | d0h1 | sn_d0h1-wwl_d0h1 | 1.504 | 1.65 | 0 |
| gc3t_lv | 1.20 | d1h0 | mid_d1h0_0-0 | 1.554 | 1.65 | 0 |
| gc3t_lv | 1.20 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.500 | 1.65 | 0 |
| gc3t_lv | 1.32 | d0h0 | sn_d0h0-wwl_d0h0 | 1.622 | 1.65 | 0 |
| gc3t_lv | 1.32 | d0h1 | sn_d0h1-wwl_d0h1 | 1.623 | 1.65 | 0 |
| gc3t_lv | 1.32 | d1h0 | mid_d1h0_0-0 | 1.764 | 1.65 | 1 |
| gc3t_lv | 1.32 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.620 | 1.65 | 0 |

Runs that errored or lost a measurement: 0.

## Assumptions and limits

- One protocol, not an optimised one: write 5 ns (WWL to VDD + 0.3 V LV, VDD + 1.2 V HV), then WBL held at the level opposite the stored bit; RBL precharged to VDD through a switch, released 1 ns before the read wordline edge; sensed 1, 4 and 16 ns after it. Sense-amplifier load 2 fF (assumed). Ideal wordline, bitline and supply drivers.
- Reads are non-restoring and sequential on one storage node, so a later read follows the earlier ones.
- 64 rows: the selected cell and 63 unselected read devices with individual mismatch. Unselected storage nodes are held at the level written into a reference "1" cell (2T data-1 column: clamps RBL; 3T data-0 column: stack leakage) or at 0 V. Their write devices are not instantiated (they load only the ideally driven WBL).
- Capacitances: Magic control extraction of the interior bit (#7), nominal only, no capacitance corners, temperature or mismatch, no contact coupling; neighbour storage nodes and lines are treated as AC ground; no wire resistance. Diffusion area and perimeter are the drawn ones.
- No adjacent-column coupling, no alternating-WBL activity during hold (the static opposite level is used), no supply noise, no sense-amplifier offset (the 100 mV threshold stands in for it).
- The sample count is small: min/max over the samples is not a yield or sigma claim.
- LV gate, subthreshold, GIDL and junction leakage are whatever PSP103 evaluates; **HV gate current is zero in the PDK model and is not evidence of low leakage.** `gmin` is 1e-15 S.
- SOA is evaluated from `.meas` max/min over every accepted timestep, because the fleet runner predates `checks.terminal_voltage`. Unselected 3T internal nodes (63 per column) are bounded from their joint extrema, which can only over-state their stress.
