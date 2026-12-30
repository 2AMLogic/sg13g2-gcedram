# Loaded-column retention and read margin

Commit 4af452b, 2026-12-30 22:07 UTC. PDK IHP-Open-PDK v0.3.0; ngspice-47; klt runner 0.10.9, client 0.10.17.dev609+g068168ed8d3f. 3 candidates x 45 PVT points (tt/ss/ff/sf/fs, -40/27/125 C, 1.08/1.20/1.32 V) x 24 mismatch samples, seed 20261230 (`seed_scope: point`), run through `klt sim` on the Spot batch fleet.

**Supersedes [`20261230-214240-1c07751`](../20261230-214240-1c07751/summary.md)**, which stays as evidence but must not be used for retention conclusions: its reference storage node lacked the read/storage transistor gate load (so the level held on the 63 unselected rows was wrong), and it grounded the RBL coupling to the switching selected RWL. This run fixes both, with the same seed, grid and protocol.

Read margin = min V(RBL | data 0) - max V(RBL | data 1) over the 24 mismatch samples of a PVT point. Failure threshold: **100 mV, provisional** (the target table is DRAFT, #1). Retention is the last read time of the grid at which this and every earlier read passed; it is resolved only to that grid. **HV gate current is not modeled by the PDK**, so `gc2t_hv` figures exclude HV gate leakage; the zero is not evidence of low leakage.

## Worst case over the 45-point PVT grid

| Candidate | Idle WWL | Sense time | Worst retention | Corner | Margin at first read, worst (mV) | Corner | SOA violations (unit x pair) |
|---|---|---|---|---|---|---|---|
| gc2t_lv | 0.0 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.3 | ss/-40C/1.08V | 968 |
| gc2t_lv | 0.0 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.4 | ss/-40C/1.08V | 968 |
| gc2t_lv | 0.0 V | 16 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.5 | ss/-40C/1.08V | 968 |
| gc2t_lv | -0.3 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.1 | ss/-40C/1.08V | 1440 |
| gc2t_lv | -0.3 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.1 | ss/-40C/1.08V | 1440 |
| gc2t_lv | -0.3 V | 16 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.1 | ss/-40C/1.08V | 1440 |
| gc3t_lv | 0.0 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 42.8 | ss/-40C/1.08V | 1 |
| gc3t_lv | 0.0 V | 4 ns | 100 ns (fails at 300 ns) | ff/125C/1.08V | 178.2 | ss/-40C/1.08V | 1 |
| gc3t_lv | 0.0 V | 16 ns | 100 ns (fails at 300 ns) | ff/125C/1.08V | 666.6 | ss/-40C/1.08V | 1 |
| gc3t_lv | -0.3 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 23.8 | ss/-40C/1.08V | 0 |
| gc3t_lv | -0.3 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 98.7 | ss/-40C/1.08V | 0 |
| gc3t_lv | -0.3 V | 16 ns | 30 us (fails at 100 us) | ff/125C/1.08V | 382.9 | ss/-40C/1.08V | 0 |
| gc2t_hv | 0.0 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.3 | ss/-40C/1.08V | 1166 |
| gc2t_hv | 0.0 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.5 | ss/-40C/1.08V | 1166 |
| gc2t_hv | 0.0 V | 16 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.8 | ss/-40C/1.08V | 1166 |
| gc2t_hv | -0.3 V | 1 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.2 | ss/-40C/1.08V | 1864 |
| gc2t_hv | -0.3 V | 4 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.2 | ss/-40C/1.08V | 1864 |
| gc2t_hv | -0.3 V | 16 ns | 0 (fails at first read, 10 ns) | ss/-40C/1.08V | 0.2 | ss/-40C/1.08V | 1864 |

## By temperature (worst over process and supply)

Data 1 / data 0 are the worst bitline levels at the first read. Margin is the worst over the point set at that read.

| Candidate | Idle WWL | Sense time | Temp | data1 max RBL (V) | data0 min RBL (V) | Margin (mV) | Worst retention | Points failing at first read |
|---|---|---|---|---|---|---|---|---|
| gc2t_lv | 0.0 V | 1 ns | -40 C | 1.076 | 1.076 | 0.3 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | 0.0 V | 1 ns | 27 C | 1.076 | 1.077 | 0.5 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | 0.0 V | 1 ns | 125 C | 1.075 | 1.077 | 1.4 | 0 (fails at first read, 10 ns) | 14/15 |
| gc2t_lv | 0.0 V | 4 ns | -40 C | 1.076 | 1.076 | 0.4 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | 0.0 V | 4 ns | 27 C | 1.076 | 1.077 | 0.7 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | 0.0 V | 4 ns | 125 C | 1.073 | 1.077 | 3.7 | 0 (fails at first read, 10 ns) | 7/15 |
| gc2t_lv | 0.0 V | 16 ns | -40 C | 1.076 | 1.077 | 0.5 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | 0.0 V | 16 ns | 27 C | 1.076 | 1.077 | 1.0 | 0 (fails at first read, 10 ns) | 12/15 |
| gc2t_lv | 0.0 V | 16 ns | 125 C | 1.065 | 1.077 | 12.1 | 0 (fails at first read, 10 ns) | 4/15 |
| gc2t_lv | -0.3 V | 1 ns | -40 C | 1.076 | 1.076 | 0.1 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 1 ns | 27 C | 1.076 | 1.076 | 0.1 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 1 ns | 125 C | 1.076 | 1.076 | 0.5 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 4 ns | -40 C | 1.076 | 1.076 | 0.1 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 4 ns | 27 C | 1.076 | 1.076 | 0.1 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 4 ns | 125 C | 1.075 | 1.076 | 1.2 | 0 (fails at first read, 10 ns) | 12/15 |
| gc2t_lv | -0.3 V | 16 ns | -40 C | 1.076 | 1.076 | 0.1 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_lv | -0.3 V | 16 ns | 27 C | 1.076 | 1.076 | 0.2 | 0 (fails at first read, 10 ns) | 14/15 |
| gc2t_lv | -0.3 V | 16 ns | 125 C | 1.073 | 1.077 | 3.8 | 0 (fails at first read, 10 ns) | 6/15 |
| gc3t_lv | 0.0 V | 1 ns | -40 C | 1.041 | 1.084 | 42.8 | 0 (fails at first read, 10 ns) | 1/15 |
| gc3t_lv | 0.0 V | 1 ns | 27 C | 0.977 | 1.083 | 106.4 | 3 us (fails at 10 us) | 0/15 |
| gc3t_lv | 0.0 V | 1 ns | 125 C | 0.784 | 1.082 | 298.5 | 100 ns (fails at 300 ns) | 0/15 |
| gc3t_lv | 0.0 V | 4 ns | -40 C | 0.905 | 1.084 | 178.2 | 100 us (fails at 300 us) | 0/15 |
| gc3t_lv | 0.0 V | 4 ns | 27 C | 0.657 | 1.083 | 425.9 | 3 us (fails at 10 us) | 0/15 |
| gc3t_lv | 0.0 V | 4 ns | 125 C | 0.115 | 1.081 | 966.6 | 100 ns (fails at 300 ns) | 0/15 |
| gc3t_lv | 0.0 V | 16 ns | -40 C | 0.417 | 1.083 | 666.6 | 100 us (fails at 300 us) | 0/15 |
| gc3t_lv | 0.0 V | 16 ns | 27 C | 0.017 | 1.082 | 1065.0 | 3 us (fails at 10 us) | 0/15 |
| gc3t_lv | 0.0 V | 16 ns | 125 C | 0.000 | 0.998 | 997.6 | 100 ns (fails at 300 ns) | 0/15 |
| gc3t_lv | -0.3 V | 1 ns | -40 C | 1.061 | 1.085 | 23.8 | 0 (fails at first read, 10 ns) | 2/15 |
| gc3t_lv | -0.3 V | 1 ns | 27 C | 1.015 | 1.084 | 68.3 | 0 (fails at first read, 10 ns) | 1/15 |
| gc3t_lv | -0.3 V | 1 ns | 125 C | 0.860 | 1.082 | 222.4 | 30 us (fails at 100 us) | 0/15 |
| gc3t_lv | -0.3 V | 4 ns | -40 C | 0.986 | 1.085 | 98.7 | 0 (fails at first read, 10 ns) | 1/15 |
| gc3t_lv | -0.3 V | 4 ns | 27 C | 0.804 | 1.083 | 279.5 | 1 ms (fails at 3 ms) | 0/15 |
| gc3t_lv | -0.3 V | 4 ns | 125 C | 0.270 | 1.081 | 811.3 | 30 us (fails at 100 us) | 0/15 |
| gc3t_lv | -0.3 V | 16 ns | -40 C | 0.702 | 1.085 | 382.9 | 1 ms (fails at 3 ms) | 0/15 |
| gc3t_lv | -0.3 V | 16 ns | 27 C | 0.177 | 1.083 | 905.4 | 1 ms (fails at 3 ms) | 0/15 |
| gc3t_lv | -0.3 V | 16 ns | 125 C | 0.000 | 1.015 | 1014.6 | 30 us (fails at 100 us) | 0/15 |
| gc2t_hv | 0.0 V | 1 ns | -40 C | 1.075 | 1.076 | 0.3 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | 0.0 V | 1 ns | 27 C | 1.075 | 1.076 | 0.9 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | 0.0 V | 1 ns | 125 C | 1.074 | 1.076 | 2.4 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | 0.0 V | 4 ns | -40 C | 1.075 | 1.076 | 0.5 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | 0.0 V | 4 ns | 27 C | 1.075 | 1.076 | 1.7 | 0 (fails at first read, 10 ns) | 14/15 |
| gc2t_hv | 0.0 V | 4 ns | 125 C | 1.069 | 1.077 | 7.4 | 0 (fails at first read, 10 ns) | 9/15 |
| gc2t_hv | 0.0 V | 16 ns | -40 C | 1.075 | 1.076 | 0.8 | 0 (fails at first read, 10 ns) | 13/15 |
| gc2t_hv | 0.0 V | 16 ns | 27 C | 1.072 | 1.077 | 4.2 | 0 (fails at first read, 10 ns) | 9/15 |
| gc2t_hv | 0.0 V | 16 ns | 125 C | 1.052 | 1.077 | 25.2 | 0 (fails at first read, 10 ns) | 4/15 |
| gc2t_hv | -0.3 V | 1 ns | -40 C | 1.075 | 1.076 | 0.2 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 1 ns | 27 C | 1.075 | 1.076 | 0.3 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 1 ns | 125 C | 1.075 | 1.076 | 1.5 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 4 ns | -40 C | 1.075 | 1.076 | 0.2 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 4 ns | 27 C | 1.075 | 1.076 | 0.4 | 0 (fails at first read, 10 ns) | 15/15 |
| gc2t_hv | -0.3 V | 4 ns | 125 C | 1.073 | 1.076 | 3.8 | 0 (fails at first read, 10 ns) | 13/15 |
| gc2t_hv | -0.3 V | 16 ns | -40 C | 1.075 | 1.076 | 0.2 | 0 (fails at first read, 10 ns) | 14/15 |
| gc2t_hv | -0.3 V | 16 ns | 27 C | 1.075 | 1.076 | 0.7 | 0 (fails at first read, 10 ns) | 12/15 |
| gc2t_hv | -0.3 V | 16 ns | 125 C | 1.064 | 1.077 | 12.4 | 0 (fails at first read, 10 ns) | 8/15 |

## Mismatch is active

Population standard deviation across samples at each PVT point (min / median / max over all points).

| Candidate | SN data1 at first read (mV) | RBL data1, longest sense (mV) |
|---|---|---|
| gc2t_lv | 3.717 / 15.242 / 22.461 | 0.022 / 15.936 / 93.607 |
| gc3t_lv | 5.265 / 16.489 / 23.558 | 0.000 / 0.002 / 174.354 |
| gc2t_hv | 3.855 / 5.163 / 7.755 | 0.309 / 39.579 / 82.255 |

## Terminal SOA

Limits: 1.65 V (LV) and 3.3 V (HV) on every terminal pair, both signs. Source: `SG13G2_os_process_spec.pdf` chapter 2 states only |VGS| (HV for L >= 0.6 um, while `gc2t_hv` writes with L = 0.45 um); the other pairs are the project convention of `sim/harness/soa.py`. A column with violations is **not a qualified operating point**, whatever its margin.

| Candidate | VDD | Column | Worst pair | Peak (V) | Limit (V) | Violations |
|---|---|---|---|---|---|---|
| gc2t_hv | 1.08 | d0h0 | rbl_d0h0-sn_d0h0 | 1.648 | 1.65 | 0 |
| gc2t_hv | 1.08 | d0h1 | rbl_d0h1-sn_d0h1 | 1.731 | 1.65 | 360 |
| gc2t_hv | 1.08 | d1h0 | sn_d1h0-0 | 1.415 | 1.65 | 0 |
| gc2t_hv | 1.08 | d1h1 | sn_d1h1-0 | 1.456 | 1.65 | 0 |
| gc2t_hv | 1.20 | d0h0 | rbl_d0h0-sn_d0h0 | 1.789 | 1.65 | 291 |
| gc2t_hv | 1.20 | d0h1 | rbl_d0h1-sn_d0h1 | 1.877 | 1.65 | 526 |
| gc2t_hv | 1.20 | d1h0 | sn_d1h0-0 | 1.553 | 1.65 | 0 |
| gc2t_hv | 1.20 | d1h1 | sn_d1h1-0 | 1.595 | 1.65 | 0 |
| gc2t_hv | 1.32 | d0h0 | rbl_d0h0-sn_d0h0 | 1.928 | 1.65 | 681 |
| gc2t_hv | 1.32 | d0h1 | rbl_d0h1-sn_d0h1 | 2.021 | 1.65 | 720 |
| gc2t_hv | 1.32 | d1h0 | sn_d1h0-0 | 1.692 | 1.65 | 194 |
| gc2t_hv | 1.32 | d1h1 | sn_d1h1-0 | 1.736 | 1.65 | 258 |
| gc2t_lv | 1.08 | d0h0 | sn_d0h0-wbl_d0h0 | 1.539 | 1.65 | 0 |
| gc2t_lv | 1.08 | d0h1 | sn_d0h1-wbl_d0h1 | 1.592 | 1.65 | 0 |
| gc2t_lv | 1.08 | d1h0 | wwl_d1h0-0 | 1.380 | 1.65 | 0 |
| gc2t_lv | 1.08 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.380 | 1.65 | 0 |
| gc2t_lv | 1.20 | d0h0 | sn_d0h0-wbl_d0h0 | 1.688 | 1.65 | 151 |
| gc2t_lv | 1.20 | d0h1 | sn_d0h1-wbl_d0h1 | 1.746 | 1.65 | 720 |
| gc2t_lv | 1.20 | d1h0 | rbl_d1h0-sn_d1h0 | 1.521 | 1.65 | 0 |
| gc2t_lv | 1.20 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.500 | 1.65 | 0 |
| gc2t_lv | 1.32 | d0h0 | sn_d0h0-wbl_d0h0 | 1.832 | 1.65 | 667 |
| gc2t_lv | 1.32 | d0h1 | sn_d0h1-wbl_d0h1 | 1.900 | 1.65 | 720 |
| gc2t_lv | 1.32 | d1h0 | rbl_d1h0-sn_d1h0 | 1.666 | 1.65 | 150 |
| gc2t_lv | 1.32 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.620 | 1.65 | 0 |
| gc3t_lv | 1.08 | d0h0 | sn_d0h0-wwl_d0h0 | 1.383 | 1.65 | 0 |
| gc3t_lv | 1.08 | d0h1 | sn_d0h1-wwl_d0h1 | 1.386 | 1.65 | 0 |
| gc3t_lv | 1.08 | d1h0 | wwl_d1h0-0 | 1.380 | 1.65 | 0 |
| gc3t_lv | 1.08 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.380 | 1.65 | 0 |
| gc3t_lv | 1.20 | d0h0 | sn_d0h0-wwl_d0h0 | 1.502 | 1.65 | 0 |
| gc3t_lv | 1.20 | d0h1 | sn_d0h1-wwl_d0h1 | 1.505 | 1.65 | 0 |
| gc3t_lv | 1.20 | d1h0 | mid_d1h0_0-0 | 1.553 | 1.65 | 0 |
| gc3t_lv | 1.20 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.500 | 1.65 | 0 |
| gc3t_lv | 1.32 | d0h0 | sn_d0h0-wwl_d0h0 | 1.622 | 1.65 | 0 |
| gc3t_lv | 1.32 | d0h1 | sn_d0h1-wwl_d0h1 | 1.624 | 1.65 | 0 |
| gc3t_lv | 1.32 | d1h0 | mid_d1h0_0-0 | 1.763 | 1.65 | 1 |
| gc3t_lv | 1.32 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.620 | 1.65 | 0 |

Runs that errored or lost a measurement: 0.

## Assumptions and limits

- One protocol, not an optimised one: write 5 ns (WWL to VDD + 0.3 V LV, VDD + 1.2 V HV), then WBL held at the level opposite the stored bit; RBL precharged to VDD through a switch, released 1 ns before the read wordline edge; sensed 1, 4 and 16 ns after it. Sense-amplifier load 2 fF (assumed). Ideal wordline, bitline and supply drivers.
- Reads are non-restoring and sequential on one storage node, so a later read follows the earlier ones.
- 64 rows: the selected cell and 63 unselected read devices with individual mismatch. Unselected storage nodes are held at the level written into a reference "1" cell (2T data-1 column: clamps RBL; 3T data-0 column: stack leakage) or at 0 V. The reference cell has the same write, storage and read transistors and extracted capacitances as a real one, its RBL side held at VDD. Their write devices are not instantiated (they load only the ideally driven WBL).
- Capacitances: Magic control extraction of the interior bit (#7), nominal only, no capacitance corners, temperature or mismatch, no contact coupling; neighbour storage nodes and lines are treated as AC ground, except that the RBL coupling to the selected RWL is kept between those two driven nodes; no wire resistance. Diffusion area and perimeter are the drawn ones.
- No adjacent-column coupling, no alternating-WBL activity during hold (the static opposite level is used), no supply noise, no sense-amplifier offset (the 100 mV threshold stands in for it).
- The sample count is small: min/max over the samples is not a yield or sigma claim.
- LV gate, subthreshold, GIDL and junction leakage are whatever PSP103 evaluates; **HV gate current is zero in the PDK model and is not evidence of low leakage.** `gmin` is 1e-15 S.
- SOA is evaluated from `.meas` max/min over every accepted timestep, because the fleet runner predates `checks.terminal_voltage`. Unselected 3T internal nodes (63 per column) are bounded from their joint extrema, which can only over-state their stress.
