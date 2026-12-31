# Loaded-column retention and read margin

Commit 65322f6, 2026-12-31 03:35 UTC. PDK IHP-Open-PDK v0.3.0; ngspice-47; klt runner 0.10.9, client 0.10.17.dev639+gd45c8e91680e. gc3t_lv; 32 rows; 45 PVT points (tt/ss/ff/sf/fs, -40/27/125 C, 1.08/1.20/1.32 V) x 24 mismatch samples, seed 20261230 (`seed_scope: point`), run through `klt sim` on the Spot batch fleet.

Read margin = min V(RBL | data 0) - max V(RBL | data 1) over the 24 mismatch samples of a PVT point. Failure threshold: **100 mV**, required by section 5 of `spec/target-spec.md`. Retention is the last read time of the grid at which this and every earlier read passed; it is resolved only to that grid. **HV gate current is not modeled by the PDK**, so `gc2t_hv` figures exclude HV gate leakage; the zero is not evidence of low leakage.

## Worst case over the 45-point PVT grid

| Candidate | Idle WWL | Sense time | Worst retention | Corner | Margin at first read, worst (mV) | Corner | SOA violations (unit x pair) |
|---|---|---|---|---|---|---|---|
| gc3t_lv | 0.0 V | 1 ns | 0 (fails at first read, 30 us) | ff/125C/1.32V | -341.3 | ff/125C/1.32V | 0 |
| gc3t_lv | 0.0 V | 4 ns | 0 (fails at first read, 30 us) | ff/125C/1.32V | -985.8 | ff/125C/1.32V | 0 |
| gc3t_lv | 0.0 V | 16 ns | 0 (fails at first read, 30 us) | ff/125C/1.32V | -1281.5 | ff/125C/1.32V | 0 |
| gc3t_lv | -0.3 V | 1 ns | 0 (fails at first read, 30 us) | ss/-40C/1.08V | 44.9 | ss/-40C/1.08V | 0 |
| gc3t_lv | -0.3 V | 4 ns | 30 us (all evaluated reads passed) | ss/-40C/1.08V | 183.4 | ss/-40C/1.08V | 0 |
| gc3t_lv | -0.3 V | 16 ns | 30 us (all evaluated reads passed) | ss/-40C/1.08V | 669.2 | ss/-40C/1.08V | 0 |

## By temperature (worst over process and supply)

Data 1 / data 0 are the worst bitline levels at the first read. Margin is the worst over the point set at that read.

| Candidate | Idle WWL | Sense time | Temp | data1 max RBL (V) | data0 min RBL (V) | Margin (mV) | Worst retention | Points failing at first read |
|---|---|---|---|---|---|---|---|---|
| gc3t_lv | 0.0 V | 1 ns | -40 C | 0.996 | 1.088 | 92.1 | 0 (fails at first read, 30 us) | 1/15 |
| gc3t_lv | 0.0 V | 1 ns | 27 C | 1.326 | 1.305 | -20.9 | 0 (fails at first read, 30 us) | 7/15 |
| gc3t_lv | 0.0 V | 1 ns | 125 C | 1.322 | 0.981 | -341.3 | 0 (fails at first read, 30 us) | 15/15 |
| gc3t_lv | 0.0 V | 4 ns | -40 C | 0.716 | 1.088 | 371.9 | 30 us (all evaluated reads passed) | 0/15 |
| gc3t_lv | 0.0 V | 4 ns | 27 C | 1.325 | 1.236 | -88.5 | 0 (fails at first read, 30 us) | 6/15 |
| gc3t_lv | 0.0 V | 4 ns | 125 C | 1.313 | 0.327 | -985.8 | 0 (fails at first read, 30 us) | 15/15 |
| gc3t_lv | 0.0 V | 16 ns | -40 C | 0.090 | 1.087 | 997.4 | 30 us (all evaluated reads passed) | 0/15 |
| gc3t_lv | 0.0 V | 16 ns | 27 C | 1.320 | 0.977 | -343.0 | 0 (fails at first read, 30 us) | 6/15 |
| gc3t_lv | 0.0 V | 16 ns | 125 C | 1.282 | 0.000 | -1281.5 | 0 (fails at first read, 30 us) | 15/15 |
| gc3t_lv | -0.3 V | 1 ns | -40 C | 1.045 | 1.089 | 44.9 | 0 (fails at first read, 30 us) | 1/15 |
| gc3t_lv | -0.3 V | 1 ns | 27 C | 0.927 | 1.087 | 160.0 | 30 us (all evaluated reads passed) | 0/15 |
| gc3t_lv | -0.3 V | 1 ns | 125 C | 0.701 | 1.087 | 385.9 | 30 us (all evaluated reads passed) | 0/15 |
| gc3t_lv | -0.3 V | 4 ns | -40 C | 0.906 | 1.089 | 183.4 | 30 us (all evaluated reads passed) | 0/15 |
| gc3t_lv | -0.3 V | 4 ns | 27 C | 0.472 | 1.086 | 614.6 | 30 us (all evaluated reads passed) | 0/15 |
| gc3t_lv | -0.3 V | 4 ns | 125 C | 0.002 | 1.014 | 1012.4 | 30 us (all evaluated reads passed) | 0/15 |
| gc3t_lv | -0.3 V | 16 ns | -40 C | 0.419 | 1.089 | 669.2 | 30 us (all evaluated reads passed) | 0/15 |
| gc3t_lv | -0.3 V | 16 ns | 27 C | 0.000 | 1.084 | 1084.0 | 30 us (all evaluated reads passed) | 0/15 |
| gc3t_lv | -0.3 V | 16 ns | 125 C | 0.000 | 0.792 | 791.7 | 30 us (all evaluated reads passed) | 0/15 |

## Mismatch is active

Population standard deviation across samples at each PVT point (min / median / max over all points).

| Candidate | SN data1 at first read (mV) | RBL data1, longest sense (mV) |
|---|---|---|
| gc2t_lv | - | - |
| gc3t_lv | 6.178 / 15.426 / 190.919 | 0.003 / 0.053 / 558.289 |
| gc2t_hv | - | - |

## Terminal SOA

Limits: 1.65 V (LV) and 3.3 V (HV) on every terminal pair, both signs. Source: `SG13G2_os_process_spec.pdf` chapter 2 states only |VGS| (HV for L >= 0.6 um, while `gc2t_hv` writes with L = 0.45 um); the other pairs are the project convention of `sim/harness/soa.py`. A column with violations is **not a qualified operating point**, whatever its margin.

| Candidate | VDD | Column | Worst pair | Peak (V) | Limit (V) | Violations |
|---|---|---|---|---|---|---|
| gc3t_lv | 1.08 | d0h0 | sn_d0h0-wwl_d0h0 | 1.383 | 1.65 | 0 |
| gc3t_lv | 1.08 | d0h1 | sn_d0h1-wwl_d0h1 | 1.385 | 1.65 | 0 |
| gc3t_lv | 1.08 | d1h0 | wwl_d1h0-0 | 1.380 | 1.65 | 0 |
| gc3t_lv | 1.08 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.380 | 1.65 | 0 |
| gc3t_lv | 1.20 | d0h0 | sn_d0h0-wwl_d0h0 | 1.502 | 1.65 | 0 |
| gc3t_lv | 1.20 | d0h1 | sn_d0h1-wwl_d0h1 | 1.504 | 1.65 | 0 |
| gc3t_lv | 1.20 | d1h0 | wwl_d1h0-0 | 1.500 | 1.65 | 0 |
| gc3t_lv | 1.20 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.500 | 1.65 | 0 |
| gc3t_lv | 1.32 | d0h0 | sn_d0h0-wwl_d0h0 | 1.622 | 1.65 | 0 |
| gc3t_lv | 1.32 | d0h1 | sn_d0h1-wwl_d0h1 | 1.623 | 1.65 | 0 |
| gc3t_lv | 1.32 | d1h0 | wwl_d1h0-0 | 1.620 | 1.65 | 0 |
| gc3t_lv | 1.32 | d1h1 | wbl_d1h1-wwl_d1h1 | 1.620 | 1.65 | 0 |

Runs that errored or lost a measurement: 0.

## Assumptions and limits

- One protocol, not an optimised one: write 5 ns (WWL to VDD + 0.3 V LV, VDD + 1.2 V HV), then WBL held at the level opposite the stored bit; RBL precharged to VDD through a switch, released 1 ns before the read wordline edge; sensed 1, 4 and 16 ns after it. Sense-amplifier load 2 fF (assumed). Ideal wordline, bitline and supply drivers.
- One read only, after an uninterrupted hold.
- 32 rows: the selected cell and 31 unselected read devices with individual mismatch. Unselected storage nodes are held at the level written into a reference "1" cell (2T data-1 column: clamps RBL; 3T data-0 column: stack leakage) or at 0 V. The reference cell has the same write, storage and read transistors and extracted capacitances as a real one, its RBL side held at VDD. Their write devices are not instantiated (they load only the ideally driven WBL).
- Capacitances: Magic control extraction of the interior bit (#7), nominal only, no capacitance corners, temperature or mismatch, no contact coupling; neighbour storage nodes and lines are treated as AC ground, except that the RBL coupling to the selected RWL is kept between those two driven nodes; no wire resistance. Diffusion area and perimeter are the drawn ones.
- No adjacent-column coupling, no alternating-WBL activity during hold (the static opposite level is used), no supply noise, no sense-amplifier offset (the 100 mV threshold stands in for it).
- The sample count is small: min/max over the samples is not a yield or sigma claim.
- LV gate, subthreshold, GIDL and junction leakage are whatever PSP103 evaluates; **HV gate current is zero in the PDK model and is not evidence of low leakage.** `gmin` is 1e-15 S.
- SOA is evaluated from `.meas` max/min over every accepted timestep, because the fleet runner predates `checks.terminal_voltage`. Unselected 3T internal nodes (31 per column) are bounded from their joint extrema, which can only over-state their stress.

## Replaces `20261231-024715-317e11f`

Same protocol, samples and seed; `values.csv.gz`, `points.json.gz` and `soa.csv.gz` hold identical data. The earlier record cannot show which model sections each unit ran, because the fleet report does not say. Here every unit measured `sec_lv` and `sec_hv` and matched its process label.
