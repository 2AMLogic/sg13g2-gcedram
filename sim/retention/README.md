# sim/retention

Loaded-column retention and read margin of the drawn bitcells (64 rows, issue
#8; 32 rows of the selected 3T cell, issue #1), from the capacitances extracted in #7, over the 45-point PVT grid
with MOS mismatch Monte Carlo.

| File | Role |
|---|---|
| `gen.py` | netlists and `klt sim` requests (protocol, sense points, SOA measurements) |
| `analyze.py` | checks model identity, reduces the reports, writes a record |
| `records/<UTC>-<commit>/` | append-only evidence; start at `summary.md` |

A record is only as good as its latest successor: an earlier record stays as
evidence, and the newest `summary.md` says what it replaces. `analyze.py` takes
samples and seed from the requests, which must agree. An absent,
duplicated, errored or non-finite run yields a record marked INCOMPLETE, with
diagnostics and no worst-case or SOA conclusion, and a non-zero exit.

Records hold the netlists, per-sample values (`values.csv.gz`), per-point
margins (`points.json.gz`), SOA peaks (`soa.csv.gz`) and the run identity
(`record.json`). Raw `klt` reports (several GB) are not committed.

## Run

`gen.py --rows 32 --candidates gc3t_lv` produces the 32-row run. Adding
`--read-times 30e-6` replaces the sequence of reads with a single read after an
uninterrupted 30 µs hold. Hold times are finite and measured from the end of
the write sequence. The first precharge release must follow reference sampling
(first hold at least 1.05 ns). Between reads, precharge finishes turning on
18.05 ns after the preceding RWL edge and starts releasing 1 ns before the next
one. Allow at least the simulator's 20 ps minimum breakpoint spacing between
those events (at least 19.07 ns between reads), at the precision of the deck.

`gen.py` writes the intended candidates, row count and hold times to
`manifest.json`. For every candidate and supply, `analyze.py` regenerates the
expected deck from that manifest and checks the local deck, transient stop and
measurement cards. It matches the local inputs to the simulator report's
`netlist_sha256` and `request_identity` before publishing a retention bound.

Each deck also measures one corner-section parameter of the LV and of the HV
library (`sec_lv`, `sec_hv`). A unit whose values do not match its process label
makes the run incomplete. The simulator report is not relied on for this: the
fleet runner used so far does not say which sections a unit ran.

Needs the pinned PDK ([../README.md](../README.md)); its files are staged with
each job, so the worker runs exactly the hash-pinned models. The grid goes to
the Spot batch fleet; do not run it locally.

```bash
export PDK_ROOT="$PWD/sim/_pdk"
python3 sim/retention/gen.py /tmp/retention          # 9 requests, 24 samples, seed 20261230
(cd /tmp/retention && klt sim --batch-set gc*.json --backend batch \
    --max-in-flight 9 --wait-for-capacity 600 -o out --format json > set.json)
python3 sim/retention/analyze.py /tmp/retention      # writes records/<UTC>-<commit>/
python3 -m unittest sim.tests.test_retention
```

The assumptions and limits of the bench are listed at the end of each record's
`summary.md`.
