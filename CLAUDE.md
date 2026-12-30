# sg13g2-gcedram — agent instructions

Open-source canary block: a 2T/3T gain-cell eDRAM macro on the IHP SG13G2 PDK,
designed and verified by AI agents — a **mixed-signal** block.

- **PDK**: IHP SG13G2 (open PDK).
  Digital: cocotb + Icarus, Yosys, OpenROAD. Analog: xschem + ngspice.
  Layout, DRC, and LVS go through klayout-tools (`klt`).
- **Friction protocol (the canary's job)**: every time klayout-tools is
  awkward, missing a capability, or wrong for what you need, file an issue at
  `2AMLogic/klayout-tools` describing the tool gap generically — that tracker is
  scoped to the tool, so keep design-specific detail (spec values, this repo's
  content) out of it and describe the gap, not the design.
- **Verification is the product**: no claim without a testbench. Recorded
  results are append-only evidence; a result is not superseded by deletion, it
  is superseded by a later record that says why.
- Spec changes go through `spec/` with a decision record. Agents do not relax
  the ratified spec to make a result pass.
- **Ratification is a merged PR, and the status line merges with it.**
  Open the record's PR with `Status: proposed`. When ready, set
  `Status: RATIFIED` or mark only the ratified rows for a partial ratification.
  Push the status change in the ratifying PR before requesting any review.
  A change to a spec row or bound needs an EE review and a market review. A
  process record (no spec row or bound) needs the EE review plus the market
  key's `not-applicable` verdict, with its out-of-scope row list; a missing
  market verdict holds the merge. A record whose classification is unclear
  gets two scored reviews. The reviewers must be distinct, and neither may
  have authored the PR or the design. They follow centrally pinned
  instructions and record their reviews against that head. The gate needs an
  EE `approve` and, from the market key, `competitive`,
  `adequate-for-catalog`, or `not-applicable` (never beside an EE
  `relax-after-fail` finding), both at the current head. Once it passes, merge
  that head with `./.loom/scripts/merge-pr.sh`. The operator does not sign off
  first (operator ruling of 2026-12-03; `2AMLogic/loom#16708`) and can veto
  for 24 hours after the merge. Do not wait for `2am/ratification`: that
  status was removed on 2026-12-25. If you push again, both keys must be
  recorded again on the new head. Keep reviewer files out of this repo.

- **Never assume a `1 fF` storage node or report typical-corner retention.** In a gain cell, write-wordline (`WWL`) coupling and extracted storage-gate capacitance (~0.1–0.3 fF on minimum-sized FETs) set both initial voltage step and hold time. Extract the drawn repeating bitcell tile before locking retention or refresh numbers, and enforce transistor terminal SOA across every boosted-wordline pulse.

## Harness bootstrap

Extend `sim/harness/` and `layout/` from two siblings (issue #2):

- `2AMLogic/sg13g2-sram` and `2AMLogic/sg13g2-comparator` for IHP SG13G2 `.osdi` MOS/varactor models, 45-corner + Monte Carlo mismatch decks, and SG13G2 bitcell DRC/LVS rules.
- `2AMLogic/sky130-gcedram` for the leakage/retention methodology, loaded-column cold/hot corner disturbance benches, and refresh-controller verification structure.

<!-- BEGIN LOOM ORCHESTRATION -->
This repository uses [Loom](https://github.com/2AMLogic/loom) for AI-powered development orchestration — see the Loom repository for the full guide (roles, labels, worktrees, configuration). When installed, Loom also writes a locally-substituted copy of that guide to `.loom/CLAUDE.md`.

Work is coordinated through `loom:` labels on issues and pull requests, and the same roles run either under `loom-daemon` or by hand in an attended session — daemon mode is optional. Create the labels once with `.loom/scripts/sync-labels.sh` (an install ships `.github/labels.yml` but does not create the labels on the forge). A pull request ready for review carries `loom:review-requested`; Judge reviews it and applies `loom:pr` (approved) or `loom:changes-requested`; Doctor fixes a `loom:changes-requested` pull request and returns it to `loom:review-requested`. Only a `loom:pr` pull request gets merged, and always via this repo's merge script (`.loom/scripts/merge-pr.sh`) — never a raw forge merge command such as `gh pr merge`. Full state machine: `.loom/docs/label-state-machine.md`.
<!-- END LOOM ORCHESTRATION -->

<!-- BEGIN REPO-SKILLS -->
This repository has [Repo Skills](https://github.com/2AMLogic/repo) v0.31.18 installed —
general repository hygiene and environment commands invoked as `/repo:<command>`. Run
`/repo:help` for the command list, or see `.claude/skills/repo/SKILL.md` for the full
guide. Hygiene commands apply safe, reversible fixes by default and report each
change; run with `--ask` to review first, and `--prune` to allow irreversible
removals. Managed by `install.sh` — edit outside the markers only.
<!-- END REPO-SKILLS -->
