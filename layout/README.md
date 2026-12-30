# layout

Physical verification (DRC/LVS/extraction) and its tooling.

| Path | Content |
|---|---|
| `bitcell/generate.py` | source of the bitcell tiles and their reference netlists (`design/bitcell/`) |
| `bitcell/*_4x4.gds` | 4x4 tiles: `gc2t_lv`, `gc3t_lv`, `gc2t_hv` (thick-oxide write FET) |
| `verify.py` | DRC (curated + both PDK decks), LVS, klt and magic extraction, area; writes a record |
| `records/<UTC>-<commit>/` | append-only evidence; start at `summary.md` |
| `drc-categories/` | rule categories each PDK deck must declare, so a deck that silently skips rules fails |
| `toolchain.json`, `toolchain_pin.py` | pinned `klt` and the shared check |

```bash
uv run --no-project --with klayout==0.30.12 python3 layout/bitcell/generate.py
uv run --no-project --with klayout==0.30.12 python3 layout/verify.py   # needs a clean tree
```

`verify.py` also needs the pinned `klt`, a standalone KLayout, magic and the
PDK at `$PDK_ROOT` (default `~/share/pdk`).

A superseded result stays in `records/`; add a new record and say why in the
commit message. `drc-categories/` was listed with
`klt drc --engine klayout --deck-file <deck> --deck-var threads=2 --list-rule-categories`;
re-derive it when the PDK changes.

The tiles are bitcell studies, not an array: see the "Not modelled, and other
limits" section of a record before using their numbers.
