# design/bitcell

Reference netlists for the bitcell tiles, **generated** by
`layout/bitcell/generate.py` (do not edit). No xschem schematic exists yet.

Per bit: `XMW` is the write FET (WBL to SN, gate WWL). 2T: `XMR` reads with gate
SN from RWL to RBL. 3T: `XMS` (gate SN, to VSS) in series with `XMR` (gate RWL,
to RBL). All devices are NMOS with W = 0.30 um; L = 0.13 um (LV) or 0.45 um
(the HV write FET).
