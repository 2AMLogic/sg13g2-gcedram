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
uninterrupted 30 µs hold.

`gen.py` writes `manifest.json` (candidates, rows, read times). `analyze.py`
refuses a run without it, or one missing any job of an intended candidate.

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
