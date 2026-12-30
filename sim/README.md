# sim

Testbenches and PVT corner results (ngspice). `harness/` is the runner (see
`harness/README.md`); `device-smoke/` is the SG13G2 device-level smoke
experiment; `retention/` is the loaded-column bitcell retention study.

## Pins

| What | Pin | Where |
|---|---|---|
| PDK | IHP-Open-PDK `v0.3.0` (archive sha256, model and Verilog-A hashes) | `pdk.json` |
| Simulator | ngspice major >= 47 with OSDI (47 is the tested major) | `toolchain.json` |
| Verilog-A compiler | OpenVAF-Reloaded `v24.0.1mob`, linux x86_64 | `tools/build_osdi.py` |

The PDK ships no OSDI binaries for this release, so they are built locally
from its PSP103 sources (`psp103`, `psp103_nqs`) into `_osdi/` (untracked).

## Clean checkout

Needs Python >= 3.10, ngspice >= 47, `curl`, `dpkg-deb`, linux x86_64.

```bash
export PDK_ROOT="$PWD/sim/_pdk" PDK=ihp-sg13g2
python3 sim/tools/fetch_pdk.py "$PDK_ROOT"      # ~370 MB download, sha256-checked
python3 sim/tools/build_osdi.py                 # compiler fetched into sim/_tools/
python3 sim/tools/build_osdi.py --check         # verify models and load them
python3 -m unittest sim.tests.test_soa sim.tests.test_models sim.tests.test_retention
python3 -m sim.harness.cli selftest sim/device-smoke   # 45 normal + 45 sabotaged
python3 -m sim.harness.cli run sim/device-smoke        # writes an append-only record
```

An existing v0.3.0 install works too: point `PDK_ROOT` at it.
`SG13G2_OSDI_DIR` overrides the OSDI directory; it must hold a `receipt.json`
written by `build_osdi.py`, so prebuilt binaries of unknown origin are refused.
CI (`.github/workflows/sim.yml`) runs these same commands.

`run` and `selftest` refuse to simulate on: a wrong or unidentifiable PDK
revision or an old ngspice (`--allow-toolchain-drift` exists, and is recorded;
do not use it for qualifying evidence); a model file that differs from the
pin, or a missing / unreceipted / unloadable OSDI library (no override). Every
model file a deck loads must be listed in the committed `pdk.json`
`model_sha256` (`pdk.local.json` cannot supply pins), and an OSDI receipt from
another compiler release or other build flags is not reused.

## Terminal SOA

Applied automatically to every SG13G2 MOS device ngspice instantiates
(`harness/soa.py`, read from `listing expand`, so wrappers, injected
subcircuits and parameter expressions are covered), after each `op`, `dc` and
`tran` analysis, at every point and timestep. A transient dump must start at
t = 0 and hold every accepted timepoint: `interp`, a nonzero output start and
`uic` fail the point, as does any MOS element whose coverage cannot be
established (including `rfmode=1`, whose terminals are internal).

| Flavor | Limit on the magnitude | Pairs |
|---|---|---|
| LV | 1.65 V | VGS VGD VDS VGB VDB VSB |
| HV | 3.3 V | VGS VGD VDS VGB VDB VSB |

**Source.** `SG13G2_os_process_spec.pdf` chapter 2 of the pinned PDK states
`VGS <= 1.65 V @ 125 C` (LV) and `VGS <= 3.3 V (maximum) @ 27 C` (HV, for
L >= 0.6 um NMOS / 0.5 um PMOS). It gives no separate rating for the other
pairs and the models ship with `SWSOA = 0`; applying the VGS magnitude to all
pairs is this project's conservative convention. **Polarity:** `vXY` is
v(X) - v(Y) at the instance's external terminals; both signs are limited.
A violation, or missing or nonfinite stress data, fails the point and names
the device, pair, value, limit and (transient) time.

## device-smoke: what is measured

W = 1 um for all; L = 0.13 um (LV), 0.6 um (HV NMOS), 0.5 um (HV PMOS).
`VDD` is the grid supply (1.08 / 1.20 / 1.32 V), used for both flavors: the HV
devices are characterized at core bias, not at 3.3 V. PMOS bias is mirrored
(source and body at VDD).

| Measurement | Bias (NMOS; source = body = 0) | Method |
|---|---|---|
| `ioff_*` [A] | VG = 0, VD = VDD | magnitude of the PSP103 total drain current `ide` (subthreshold + GIDL + junction + gate-drain tunneling); the leakage checks apply to this |
| `ioff_branch_*` [A] | same | raw drain-supply branch current, unchecked: `ide` plus the model's fixed 1e-15 S drain-source shunt (about 1 fA per volt; not affected by `.options gmin`) |
| `ig_off_*` [A] | same | magnitude of the DC gate terminal current |
| `ig_on_*` [A] | VG = VDD, VD = 0 | magnitude of the DC gate terminal current |
| `cgg_off_*`, `cgg_on_*` [F] | the two biases above | -Im(IG)/(2 pi f) for 1 V AC on the gate, f = 1 MHz; includes overlap/fringe |
| `iginv_*`, `igov_*`, `igovd_*` | operating point | PSP103 gate-current parameters as evaluated (`lp_*`) |

`gmin` is 1e-15 S. The transient pulses the on-state gates between 0 and VDD
so SOA is exercised on a waveform for both flavors.

**Gate-current model, and what it does not cover.** All four model cards set
`swigate = 1`. LV has nonzero `iginv`/`igov`/`igovd`, and its gate current is
required to be nonzero. **The pinned PDK sets the HV gate-current
coefficients to zero**, so `ig_*_hv_*` are model zeros. The manifest checks
that they are zero only so that a PDK change is noticed. They are **not**
validated HV gate leakage, and a retention study must not rely on them. The
record reports HV gate leakage as **UNSUPPORTED**, and issue #2 stays open for
it until a supported source of evidence exists.

These are isolated-device numbers. They are not bitcell retention: no storage
node, wordline coupling, extracted capacitance or mismatch is involved.
