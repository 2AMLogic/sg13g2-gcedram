# DR-0001: target specification

Status: RATIFIED
Date: 2026-12-31
Issue: #1
Specification: [`spec/target-spec.md`](../target-spec.md)

Classification: sets spec rows and bounds, so it needs both the EE and the
market review.

## Decision

A 4096-bit (64 × 64) decoupled 1W1R macro of all-LV 3T gain cells in two 32-row
banks, −40 to 125 °C, `VDD` 1.2 V ± 10 %, WWL from −0.3 V to `VDD` + 0.3 V,
`T_ret,worst` = 30 µs at a 100 mV margin, refresh period ≤ 15 µs, 50 MHz, area
below 3.0067 µm²/bit.

## Evidence

| Id | Record | Used for |
|---|---|---|
| E1 | [tile record](../../layout/records/20261230-193807-57914d0/summary.md) | area, DRC/LVS, extracted capacitances |
| E2 | [64-row study](../../sim/retention/records/20261230-220759-4af452b/summary.md) | topology, WWL level, sense time |
| E3 | [32-row study](../../sim/retention/records/20261231-033556-65322f6/summary.md) | retention bound, margin and SOA of the selected column |
| E4 | [device smoke](../../sim/device-smoke/records/20261230-165915-f0212ad.md) | model loading, LV gate current, HV model gap |
| E5 | [32-row uninterrupted hold](../../sim/retention/records/20261231-033557-65322f6/summary.md) | first read of an idle row at 30 µs |

E3 and E5 confirm on every unit, by a measured parameter of each MOS library,
that the model sections of its process label ran. They reproduce the data of the
earlier 32-row records exactly. E2 predates that check, and its fleet report does
not name the sections run; it is used only to compare alternatives.

## Bitcell alternatives

Worst case over 45 PVT points, 24 mismatch samples each (E2, 64 rows, unless
noted). Area is per bit at repeating pitch (E1).

| Alternative | µm²/bit | Result | Decision |
|---|---|---|---|
| LV 2T | 1.277 | fails 100 mV at the first read at every tested idle level and sense time (worst-case margin at most 0.5 mV); SOA violations | rejected |
| HV write / LV read 2T | 2.504 | fails at the first read (worst-case margin at most 0.8 mV); SOA violations; HV gate leakage not modelled (E4) | rejected |
| LV 3T, 0 V idle WWL | 1.576 | 100 ns; one SOA violation | rejected |
| LV 3T, −0.3 V idle WWL | 1.576 | 30 µs at 16 ns sense; no SOA violation | **selected** |
| 6T SRAM | 3.007 | no refresh; not a gain cell | area baseline only |
| HV-write 3T | not drawn | not evaluated | open; needs its own record |

The 2T results reject these tiles under one protocol with single-ended sensing.
They do not show that no 2T design works on this process.

Sense time (E3, −0.3 V idle): 1 ns fails at −40 °C (45.1 mV). 4 ns passes with
30 µs retention but only 184 mV worst first-read margin. 16 ns gives 672 mV and
fits the 20 ns clock, so it is selected.

## Organization

Refresh overhead limits the column depth. The table counts blocked cycles per
aligned 14 µs frame, with a 20 ns clock and one row per cycle after the first.

| Organization | Burst | Overhead |
|---|---|---|
| 1 bank × 64 rows | 65 cycles | 9.3 % |
| 2 banks × 32 rows, refreshed together | 33 cycles | **4.71 %** |
| 2 banks × 32 rows, read and write not overlapped | 64 cycles | 9.1 % |

- **4 Kb** is the top of the draft range. 1 to 2 Kb would need only one bank but
  spreads the periphery over fewer bits. 16 Kb needs eight such banks with
  concurrent refresh and has no evidence; it stays a target.
- **128 × 32** was not chosen: with 64 columns per bank, a 64-bit word lets the
  two banks be two 32-row halves of the address space with no column
  multiplexer.
- The cost is a second set of 64 sense amplifiers and row drivers. That area is
  unmeasured.
- A slower clock does not fit. Holding the 15 µs rewrite deadline and the 33
  cycle burst fixed, 15 µs is 600 cycles at 40 MHz. With the 50-cycle start
  window the frame is at most 550 cycles and overhead at least 6.0 %; with no
  window at all it is still 5.5 %. (Keeping the 700-cycle frame instead would
  hold 4.71 % but stretch the rewrite interval to 18.75 µs.)
- The 50 MHz figures are conditional: sense, precharge and overlapping
  write-back at a 20 ns cycle are not simulated (target spec, section 6).

## Operating envelope

- **Temperature.** The full −40 to 125 °C range is kept. Retention is set by the
  125 °C end; narrowing to 85 °C might lengthen it, but 85 °C is not simulated.
- **Margin threshold.** 100 mV, the value the studies used while provisional. It
  now becomes the requirement. It is an allowance for a sense amplifier that
  does not exist yet, not a measured offset.
- **Reference feasibility (E3, E5).** Over all samples, PVT points and reads up
  to 30 µs at 16 ns, data 1 is at most 0.389 `VDD` and data 0 at least
  0.599 `VDD` (the uninterrupted hold of E5 sets the data 0 end). A 0.5 `VDD`
  reference therefore has at least 0.099 `VDD` (107 mV at 1.08 V) on each side,
  before reference error and offset.
- **Read history (E3, E5).** The E3 bench reads one cell repeatedly, so its
  30 µs read follows seven others, while an idle row reaches refresh unread. The
  cell couples to RWL and RBL, so neither history was assumed conservative: E5
  reads once after 30 µs. It passes, with margins 0.3 to 11 mV below E3's (worst
  669 mV against 670 mV). Both are therefore part of the definition of
  `T_ret,worst`. The 3 ms (−40 °C) and 1 ms (27 °C) figures come from E3 alone
  and are sequential-read results, not bounds.
- **RBL excursion.** At `VDD` = 1.32 V and −0.3 V idle WWL, E3 records a
  released RBL peak of 1.3470 V on the stored-1 column (`rbl_d1h1-0`) and
  1.3325 V on the stored-0 column (`rbl_d0h1-0`). Both lines couple to the
  RWL edge. The drive and precharge levels and the terminal SOA requirement
  for the released line are specified in section 3 of the target spec.
  [E3 terminal peaks](../../sim/retention/records/20261231-033556-65322f6/soa.csv.gz)
- **Refresh handshake.** A caller cannot infer a burst from the schedule because
  its start may move, so the ports expose `ready`. Queueing requests inside the
  macro was not chosen: 33 cycles of traffic on two ports would need storage that
  is not otherwise required. When both ports accept the same address, the write
  data is already available to supply the read response. This gives callers a
  deterministic result without depending on the analog read during that write.
- **WWL rails.** −0.3 V is needed for retention. At `VDD` = 1.32 V, the
  selected E3 configuration peaks at 1.6235 V between WWL and SN on the
  stored-0 write transistor `Xmw_d0h1` (pair `sn_d0h1-wwl_d0h1`). WWL is its
  gate and SN its source, leaving about 27 mV against the documented 1.65 V
  LV `|VGS|` limit. Rail regulation is a design risk. The generators' area
  and power are unmeasured. Only the nominal levels are simulated, so the
  0.33 V magnitude endpoints are pending qualification.
  [E3 transistor terminals](../../sim/retention/records/20261231-033556-65322f6/gc3t_lv_1.32v.cir.gz)
- **Refresh.** 0.5 × 30 µs = 15 µs. The factor of two is derating, not a
  statistical analysis.

## Area baseline

The foundry cell (3.0067 µm²/bit) is binding because it is the stricter and the
one a user would actually buy. It is the placement pitch of `BITKIT_CELL` in the
PDK `v0.3.0` 16 × 2 tile (2.810 µm × 1.070 µm, measured from the GDS with
KLayout 0.30.12), not the 1.76 µm × 1.99 µm bounding box of its half-cell child,
which overlaps its neighbours. The 3T tile is 0.524 × of it (0.561 × with taps
and bitline terminations, 32 × 32 array, E1). E1 itself reports ratios against
the earlier 3.50 µm² figure; its measured areas are unchanged. This is a cell
comparison: the macro with sense amplifiers, rail generators and refresh logic
may well be larger per bit than an SRAM macro at 4 Kb, and nothing here shows
otherwise.

## What the 30 µs bound does not cover

- 24 mismatch samples per point and a 32-cell column. It is not a sigma or yield
  claim for 4096 bits, whose tail cells will be worse.
- Uninterrupted holds were evaluated at 30 µs only; shorter ones are expected to
  have more margin but are not simulated. Rows read more than seven times
  between rewrites are not simulated either.
- Read times are a coarse grid (10, 30, 100 µs …): the failure lies somewhere in
  (30, 100] µs.
- WWL rail tolerance: neither endpoint of either rail is simulated.
- The 20 ns refresh pipeline: the bench's closest RWL edges are 30 ns apart and
  it has no concurrent write.
- Nominal capacitance extraction only: no extraction corners, contact coupling,
  wire resistance or neighbour-column coupling (E1, E2).
- Ideal drivers and rails, assumed 2 fF sense load, no sense amplifier.
- Static opposite level on WBL during hold; no write activity on other rows, no
  supply noise, no read concurrent with a write.
- Simulation models without silicon correlation.

Each is work for the macro. A later result below 30 µs, or a margin below
100 mV, is superseded by a new decision record, not absorbed by relaxing either.
