# sg13g2-gcedram target specification

Status: RATIFIED

Rationale, alternatives and evidence: [DR-0001](decision-records/DR-0001-target-spec.md).
A "requirement" binds the design. A "target" is a goal that no result here has to meet.
Nothing here is a silicon measurement.

## 1. Organization and interface (requirements)

| Item | Value |
|---|---|
| Usable capacity | 4096 bit: 64 words × 64 bit |
| Array | 2 banks, each 32 rows × 64 columns; 32 cells per bitline |
| Ports | Decoupled: one write port (WWL, WBL) and one read port (RWL, RBL); synchronous, with a `ready` / `rvalid` handshake (section 6) |
| Read polarity | Single-ended, inverting: a stored 1 discharges the precharged RBL |

A 16 Kb macro is a target.

## 2. Bitcell (requirements)

3T gain cell, all `sg13_lv_nmos` (write, storage and read), W/L = 0.30/0.13 µm:
the drawn `gc3t_lv` tile of [`layout/bitcell/`](../layout/bitcell/).

## 3. Operating envelope (requirements)

| Item | Value |
|---|---|
| Junction temperature | −40 °C to 125 °C |
| Core supply `VDD` | 1.2 V ± 10 % (1.08 V to 1.32 V) |
| WWL, selected (write) | `VDD` + 0.30 V; never above `VDD` + 0.33 V |
| WWL, idle and unselected | −0.30 V; never below −0.33 V |
| RWL and WBL drive levels; RBL precharge level | 0 V to `VDD` |

The WWL therefore swings 1.68 V, 1.80 V and 1.92 V at 1.08, 1.20 and 1.32 V.
Both extra rails are required. A 0 V idle WWL is not an allowed operating mode,
and a single-supply (no boost) macro is a target only.
The 0.03 V allowances are SOA ceilings, not qualified operating points. SOA,
retention and read margin are evaluated at the nominal WWL levels only.
**The `VDD` + 0.33 V and −0.33 V endpoints are pending qualification:** at
`VDD` = 1.32 V the nominal levels already reach 1.6235 V across the write
transistor's gate and source, 26.5 mV below the 1.65 V limit, and the storage
node moves with the rails, so the effect of a 30 mV excursion is not known.
Before a rail may use its allowance, the macro must check every terminal pair
with both rails at both ends of their ranges (section 7). Rail tolerance, ripple
and droop must also be covered by post-layout retention and read-margin
evidence.

The RBL row bounds what a driver applies, not the node voltage once the line is
released. A floating RBL is moved by coupling from the RWL edge and may leave
the 0 V to `VDD` range; its excursion is limited by terminal SOA (below), checked
on every RBL terminal pair at every accepted timestep, not only at the sense
instant. In the 32-row record the selected configuration peaks at 1.347 V at
`VDD` = 1.32 V, against 1.65 V, and goes no lower than −15.2 mV at any recorded
sample instant. The sense amplifier and precharge circuit must tolerate this.

### Terminal SOA

Model and PDK revision: IHP-Open-PDK `v0.3.0` (release archive and model hashes
pinned in [`sim/pdk.json`](../sim/pdk.json)), PSP103.

| Device | Pairs | Limit (magnitude) | Basis |
|---|---|---|---|
| `sg13_lv_*` | `VGS` | 1.65 V | documented, `SG13G2_os_process_spec.pdf` ch. 2 (at 125 °C) |
| `sg13_lv_*` | `VGD`, `VDS`, `VGB`, `VDB`, `VSB` | 1.65 V | project convention ([`sim/harness/soa.py`](../sim/harness/soa.py)), not a foundry rating |

The selected configuration uses no `sg13_hv` device. Should one be added, its
`|VGS|` limit is 3.3 V (documented at 27 °C, for NMOS `L` ≥ 0.6 µm) and needs a
decision record.

Checks: every MOS terminal pair, both signs, at every accepted transient
timestep, over all PVT points and mismatch samples, including write, hold,
read, refresh, power-up and power-down. Any violation disqualifies the
operating point. Power sequencing is not yet simulated (future macro evidence).

Model gaps that affect this configuration: the models do not enforce SOA
(`SWSOA` = 0); mismatch comes from the PDK mismatch sections and has not been
checked against silicon; leakage is what PSP103 evaluates and has no silicon
correlation. The pinned PDK's zero HV gate current does not affect an all-LV
cell, but it rules out using these models to claim an HV-write improvement.

## 4. Area (requirement)

Area per bit at DRC-clean repeating-tile pitch must be **strictly lower than
3.0067 µm²/bit**, the repeating pitch of the SG13G2 foundry 6T SRAM bitcell
(2.810 µm × 1.070 µm).

Baseline source: IHP-Open-PDK `v0.3.0`,
`ihp-sg13g2/libs.ref/sg13g2_sram/gds/RM_IHPSG13_1P_256x32_c2_bm_bist.gds`
(SHA-256 `e77a4d177e02541fe6c58351008455f9a05a715b504f8e318599f3d41bf5f959`),
array `RM_IHPSG13_1P_BITKIT_16x2_SRAM`. Its 32 `RM_IHPSG13_1P_BITKIT_CELL`
instances sit at x = 1.405 and 4.215 µm and at y steps of 1.070 µm from 0 to
16.050 µm, and each has six MOS devices in the matching CDL. The 1.76 µm ×
1.99 µm bounding box of its `BITKIT_CELL_SUB` child is not the cell pitch.
Edge taps are excluded, as for the eDRAM tile.

The drawn `sg13g2-sram` 6T cell (10.346 µm²/bit, commit `c7ee045`) is
informational; beating it alone does not meet the requirement. At most 0.65 ×
the baseline (1.954 µm²/bit) is a target. The current `gc3t_lv` tile is
1.576 µm²/bit (0.524 ×). Area with periphery is not specified.

## 5. Read margin and retention (requirements)

**Read margin** at one PVT point and read time: the minimum RBL voltage over all
samples storing 0, minus the maximum RBL voltage over all samples storing 1, at
the sense instant. **The margin must be at least 100 mV.** The sense amplifier's
offset, noise and reference error must together fit inside it.

**`T_ret,worst`** is determined as follows:

1. Use the storage-node and line capacitances extracted from the drawn repeating
   tile, and a fully loaded column.
2. Cover processes `tt`, `ss`, `ff`, `sf`, `fs`; −40, 27 and 125 °C; `VDD`
   1.08, 1.20 and 1.32 V (45 points), each with local-mismatch Monte Carlo.
3. Hold the unfavourable level on WBL after the write.
4. At each point, retention is the latest evaluated read time at which that read
   and every earlier one meet the margin. No interpolation between read times.
   A row may also reach its refresh with no intervening read, so the bound must
   additionally pass as the first and only read after an uninterrupted hold.
5. `T_ret,worst` is the minimum over the 45 points, for a protocol with no SOA
   violation.

**Current bound: `T_ret,worst` = 30 µs**, from the 32-row record
[`20261231-033556-65322f6`](../sim/retention/records/20261231-033556-65322f6/summary.md). Protocol: 5 ns write at the WWL levels
of section 3; RBL precharged to `VDD`; sensed 16 ns after the RWL edge; 2 fF
assumed sense-amplifier load. It is set at 125 °C (next evaluated time, 100 µs,
fails). The worst margin up to 30 µs is 670 mV, at `ss`, −40 °C, 1.08 V.

In the same record, the shortest retention over the points at −40 °C is 3 ms,
and at 27 °C is 1 ms. These two figures are **sequential-read results only**: no
first read after an uninterrupted hold has been simulated at either time, so
they do not meet step 4, are not retention bounds, and must not be used to
lengthen the refresh period.

The first read after an uninterrupted 30 µs hold passes at all 45 points
(record [`20261231-033557-65322f6`](../sim/retention/records/20261231-033557-65322f6/summary.md)):
worst margin 669 mV at the same point. Its margins are up to 11 mV lower than
those after seven earlier reads, so the sequential history alone is not
conservative. Refresh (section 6) is budgeted against both.

This is a schematic-level simulation bound, not a guarantee for 4096 bits: see
the limitations in DR-0001. 20 µs or more at 85 °C and 125 °C is a target; 85 °C
has not been simulated. A later record that finds less than 30 µs requires a new
decision record; the threshold and method are not to be relaxed to keep it.

## 6. Clock and refresh (requirements)

| Item | Value |
|---|---|
| Target clock | 50 MHz (20 ns) |
| Refresh period (maximum time between rewrites of any row) | ≤ 15 µs = 0.5 × `T_ret,worst` |
| Refresh bandwidth overhead per aligned 700-cycle frame | ≤ 5 % (≤ 2 % is a target) |

Scheduling assumptions that the refresh controller must meet:

- One burst refreshes both banks at the same time, each with its own sense
  amplifiers and write-back path.
- Each bank reads rows 0 through 31 in order and writes each row back one cycle
  after its read. The read and write ports operate concurrently on different
  rows. A burst lasts 33 cycles (660 ns) and blocks both external ports throughout.
- Count rising edges from zero at the first edge of normal operation after reset.
  Frame `k` comprises edges `700k` through `700k + 699`, inclusive. Its burst
  starts on one of edges `700k` through `700k + 50`. Each row has a fixed
  write-back offset in the burst, so successive rewrites are at most 750 cycles
  (15 µs) apart.
- Apply the 5 % overhead limit to **each aligned 700-cycle frame**. Count each
  edge with `ready` low once, regardless of traffic on either port. All 33
  blocked edges fall inside their frame, giving 33 / 700 = **4.71 %**. A late
  burst followed by an on-time burst can put their starts 650 cycles apart.
- Write-back restores the stored polarity (the read is inverting).

Read timing within 20 ns: RBL precharge released 1 ns before the RWL edge,
sense 16 ns after it, leaving 3 ns for sense resolution and precharge.

**The 50 MHz budget is conditional.** The clock, the 33-cycle burst, its
overhead and the at-rate refresh that the 15 µs period relies on have not been
demonstrated. The column bench's closest RWL edges are 30 ns apart and it has
no concurrent write. At 20 ns spacing, its precharge control would finish
turning on 18.05 ns after an RWL edge and start releasing at 19 ns, fully on for
only 0.95 ns. The macro must show, over the PVT points and mismatch samples of
section 5, sensing, RBL precharge and the overlapping write-back of the previous
row at a 20 ns cycle (section 7). If it cannot, a new decision record must
revise the clock or the organization; the refresh period and overhead limits
are not to be relaxed to fit.

### Port handshake during refresh

Both ports share one synchronous, registered output, `ready`.

- A read or write request is **accepted** on a rising clock edge at which that
  port's request is asserted and `ready` is high.
- If both ports are accepted for the same word on one edge, the write stores
  the full 64-bit word and the read returns that new word. Its response follows
  the same `rvalid` and ordering rules as every other accepted read.
- At an edge where `ready` is low, neither port accepts or queues a request.
  A stalled write leaves memory unchanged and a stalled read generates no
  response. The caller holds the request, or issues it again, until accepted.
- `ready` is low for exactly the 33 cycles of each burst. An access accepted
  before it falls completes normally. Its read response may assert `rvalid`
  during the burst.
- Requests are accepted again from the first edge at which `ready` is high.
- Read data is flagged by a `rvalid` output, once per accepted read and in order.
  The read latency is left to the macro design.

The caller gets no advance notice of a burst and must not predict one from the
700-cycle schedule, since the start may move by up to 50 cycles.

## 7. Physical signoff

| Check | Evidence now | Required from the macro |
|---|---|---|
| DRC (PDK main and maximal decks, `klt drc`) | repeating tiles; area arrays on the main deck | full macro, including density and antenna |
| LVS (strict, device flavour and port count) | 4×4 tile | full macro |
| Capacitance extraction | interior bit of the repeating tile, nominal | full macro with wire resistance and corners |
| Post-extraction loaded-column read margin ≥ 100 mV over section 5 | cell capacitances in a schematic column | extracted column with real drivers, precharge, sense amplifier and reference |
| Terminal SOA | column bench | all macro devices, including drivers and rail generators |
| WWL rail endpoints | nominal levels only | terminal SOA on all devices with both WWL rails at both ends of their section 3 ranges |
| 20 ns refresh pipeline | none | post-layout simulation of consecutive reads 20 ns apart, each row written back while the next is read, showing sense resolution, RBL precharge, read margin, restored storage level and terminal SOA |
| Refresh schedule and overhead | section 6 cycle counts | RTL checks one 33-cycle burst per aligned 700-cycle frame, counts blocked edges, and checks the 750-cycle rewrite deadline for every row at both extremes of burst start delay |
| Port handshake | section 6 interface contract | RTL checks acceptance and ordered read responses across stalls. A same-address read/write with `ready` high returns the new word and updates memory. With `ready` low, neither request is accepted. |
