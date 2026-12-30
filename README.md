# sg13g2-gcedram

A 2T/3T gain-cell eDRAM macro on the [IHP SG13G2](https://github.com/IHP-GmbH/IHP-Open-PDK) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — cocotb + Icarus and Yosys/OpenROAD on the digital side, xschem + ngspice
on the analog side.

It implements a logic-compatible 2T/3T gain-cell embedded-DRAM (eDRAM) macro on IHP SG13G2 CMOS — characterizing storage-node subthreshold and gate-leakage retention across `sg13_lv` and `sg13_hv` write/read device combinations and proving bitcell area density against 6T SRAM. It is the IHP SG13G2 port of [`sky130-gcedram`](https://github.com/2AMLogic/sky130-gcedram).

## Status

```
Area (measured, post-layout): not yet measured
Design stage: spec
```

<!-- The two fields above are correct as they stand for a repo where nothing is
     built yet, so there is nothing to fill in here — only to keep current. They
     are a fixed-location summary a chip-level integrator reads without parsing
     the prose below, so the keys, their spelling, and their order do not change.

     Area (measured, post-layout): the as-built area of a DRC-clean,
     LVS-matched layout, as a number with units (e.g. 1.059 mm²), taken from
     this repo's own committed measurement. Never a target, a plan, or an
     estimate — the ratified bound is the AREA row of the target-specification
     table below. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Just opened, specification phase.** Nothing is designed yet, nothing has been
taped out, and nothing has been measured.

**What does not exist yet:** no SG13G2 bitcell leakage/retention study, no bitcell selection (DRC/LVS-clean 2T/3T candidate tiles with extracted capacitances are recorded under [`layout/records/`](layout/records/)), no sense/refresh periphery, and no array GDS. `sim/` has only a device-level SG13G2 smoke experiment (`sim/device-smoke/`), which is not a retention result.

**Not being built yet, and what it waits on:**

- **Device-flavor leakage and retention study (first gate).** Just as `sky130-gcedram` proved retention and restricted temperature bounds before array design, SG13G2 must first measure worst-case (`125 °C` and `-40 °C` loaded-column) storage retention across `sg13_lv` (`1.2 V`, higher gate/subthreshold leakage) vs `sg13_hv` (`3.3 V` thick-oxide write FET, lower leakage, larger design rules) and compare drawn bitcell area against [`sg13g2-sram`](https://github.com/2AMLogic/sg13g2-sram) (issue #1 and #3).
- **Array periphery and refresh controller.** Waits for ratified bitcell topology (`2T` vs `3T`), wordline boost SOA check, and worst-case retention budget.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13G2, not just this repo.

## Target specification (DRAFT — engineering to ratify, see issue #1)

| Parameter | Target | Stretch |
|---|---|---|
| Macro capacity & organization | OPEN. Draft target `1 Kb – 4 Kb` (`64 × 64` or `128 × 32` decoupled read/write 2-port macro) matching `sky130-gcedram` | `16 Kb` |
| Bitcell topology & device flavors | OPEN. Compare all-LV `2T`/`3T` (`sg13_lv`) vs hybrid HV-write / LV-read gain cell against `sg13g2-sram` 6T bitcell area (issue #3) | — |
| Bitcell area vs SG13G2 6T SRAM | Must beat the drawn SG13G2 6T SRAM bitcell area (`sg13g2-sram` / `RM_IHPSG13`) at DRC-clean repeating-tile pitch | ≤ 0.65× 6T SRAM bitcell area |
| Worst-case data retention time (`T_ret`) | OPEN. Measured at worst PVT + local-mismatch corner on extracted repeating-tile storage capacitance (never typical-corner or assumed `1 fF`) | ≥ 20 µs at 85 °C / 125 °C |
| Refresh interval & availability | Refresh period ≤ `0.5 × T_ret,worst`; refresh bandwidth overhead ≤ 5 % at target clock | ≤ 2 % overhead |
| Supplies & boosted wordline SOA | `VDD = 1.2 V ± 10 %` core; any negative/boosted `WWL` swing must satisfy `sg13_lv` (`|VGS| ≤ 1.65 V`) or `sg13_hv` (`|VGS| ≤ 3.3 V`) terminal limits | Single 1.2 V supply (no boost) |
| Physical signoff | DRC clean on repeating 2×2/4×4 bitcell tile and full macro, LVS match, post-extraction loaded-column read-margin verification | — |

Issue #1 takes this target spec through review. A separate EE reviewer and a
separate market reviewer, neither the author of the PR or of the design, read
centrally pinned instructions and record their reviews against the PR's current
head; once every review that applies approves that head, the PR merges without
prior operator sign-off (the operator holds a 24-hour post-merge veto, and
nothing posts `2am/ratification` here). The review instructions are not stored
in this repo, and a new push to the PR starts the reviews over.

## Repo layout

```
design/        schematics (xschem)
flow/          synthesis + place-and-route (Yosys, OpenROAD)
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
rtl/           Verilog sources
sim/           analog testbenches + PVT corner results
spec/          ratified spec + decision records
verification/  cocotb testbenches
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
