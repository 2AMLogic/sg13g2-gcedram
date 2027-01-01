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
     estimate — the ratified bound is the area requirement in
     spec/target-spec.md. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Specification phase.** Only candidate bitcell tiles are drawn; nothing has been
taped out, and no silicon has been measured.

**What does not exist yet:** no sense/refresh periphery and no array GDS. There are candidate bitcell tiles ([`layout/records/`](layout/records/)) and schematic-level loaded-column retention studies ([`sim/retention/`](sim/retention/)).

**Not being built yet, and what it waits on:**

- **Array periphery and refresh controller.** Waits for the ratified specification.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13G2, not just this repo.

## Target specification

[`spec/target-spec.md`](spec/target-spec.md) is the specification; its status
line says whether it is ratified, and
[DR-0001](spec/decision-records/DR-0001-target-spec.md) records why. In short: a
4 Kb (64 × 64) 1W1R macro of all-`sg13_lv` 3T gain cells, −40 to 125 °C,
1.2 V ± 10 % with −0.3 V / `VDD` + 0.3 V write-wordline rails, 30 µs worst-case
retention (simulation bound), refresh every 15 µs at most, 50 MHz (conditional on
a refresh pipeline that is not yet simulated).

A spec change needs a decision record and goes through a PR reviewed by a
separate EE reviewer and a separate market reviewer, neither the author of the
PR or of the design. Both record their verdicts against the PR's current head,
and the merge is the ratification (the operator holds a 24-hour post-merge
veto). The review instructions are not stored in this repo.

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
