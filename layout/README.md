# layout

Physical verification (DRC/LVS/extraction) and its tooling.

| Path | Content |
|---|---|
| `bitcell/generate.py` | source of the bitcell tiles and their reference netlists (`design/bitcell/`) |
| `bitcell/*_4x4.gds` | 4x4 tiles: `gc2t_lv`, `gc3t_lv`, `gc2t_hv` (thick-oxide write FET) |
| `verify.py` | Tile DRC, LVS and extraction, plus PDK main-deck DRC on the tapped area layouts. Writes a record. |
| `records/<UTC>-<commit>/` | append-only evidence; start at `summary.md` |
| `drc-categories/` | rule categories each PDK deck must declare, so a deck that silently skips rules fails |
| `toolchain.json`, `toolchain_pin.py` | pinned `klt` and the shared check |

Install the `klt_install` pin from [toolchain.json](toolchain.json), standalone
KLayout and Magic. From the repository root, use a fresh directory for the PDK
install. The fetcher verifies the v0.3.0 archive against [the simulation PDK
pin](../sim/pdk.json) and `--layout` adds the KLayout and Magic technology trees.
For an existing simulation-only install, choose a new `PDK_ROOT`.

```bash
export PDK_ROOT="$PWD/sim/_pdk"
python3 sim/tools/fetch_pdk.py --layout "$PDK_ROOT"
uv run --no-project --with klayout==0.30.12 python3 layout/bitcell/generate.py
uv run --no-project --with klayout==0.30.12 python3 -m unittest layout.test_verify
uv run --no-project --with klayout==0.30.12 python3 layout/verify.py  # commit layout inputs first
```

A superseded result stays in `records/`. Add a new record and give the reason
in the commit message. `drc-categories/` was listed with
`klt drc --engine klayout --deck-file <deck> --deck-var threads=2 --list-rule-categories`;
re-derive it when the PDK changes.

The area comparison uses tapped 32×32 layouts. The capacitance comparison
uses the four interior bits of each 4×4 tile. See the extraction limits in
the record before using the values in simulation.

The [latest record](records/20261230-193807-57914d0/summary.md) reports the gate-area
contribution included in the stock Magic total, exercises strict LVS terminal counts,
and describes the limits of the klt estimates. It includes the verified tap spacing
and SN–WBL coverage from the previous comparison.
