# Bitcell tile record

Commit 0d067fc, 20261230-174036 UTC. klt: klt 0.10.17.dev548+gc7f6493f9973; klayout_application: KLayout 0.30.12; klayout_python: 0.30.12; magic: 8.3.683; pdk: ihp-sg13g2 0.3.0

## Area

Per bit from the repeating pitch. Ratios are against foundry_RM_IHPSG13 (3.5 um^2) and sg13g2_sram_drawn (10.346 um^2). 'With edges' is a 32x32 sub-array with the drawn tie column on both sides and the bitline termination; it is computed, not drawn, and has no periphery.

| Candidate | Pitch x (um) | Pitch y (um) | um^2/bit | vs foundry 6T | vs drawn 6T | um^2/bit with edges | vs foundry 6T | vs drawn 6T |
|---|---|---|---|---|---|---|---|---|
| gc2t_lv | 1.030 | 1.240 | 1.277 | 0.36 | 0.123 | 1.370 | 0.39 | 0.132 |
| gc3t_lv | 1.030 | 1.530 | 1.576 | 0.45 | 0.152 | 1.687 | 0.48 | 0.163 |
| gc2t_hv | 1.605 | 1.560 | 2.504 | 0.71 | 0.242 | 2.702 | 0.77 | 0.261 |

## Storage-node capacitance, interior bit of the 4x4 tile (fF)

Mean of the four interior bits. WWL/RWL/WBL/RBL are the bit's own lines; 'neighbours' is every other line and storage node. `klt` sees metal only, so its WWL (and 3T RWL) values are zero by omission, not by measurement. `magic` includes GatPoly. Neither includes contact fringe or the FET's own gate/junction capacitance.

| Component | gc2t_lv klt | gc2t_lv magic | gc3t_lv klt | gc3t_lv magic | gc2t_hv klt | gc2t_hv magic |
|---|---|---|---|---|---|---|
| to_substrate | 0.0781 | 0.0586 | 0.0781 | 0.0532 | 0.0781 | 0.0870 |
| WWL | 0.0000 | 0.0070 | 0.0000 | 0.0071 | 0.0000 | 0.0147 |
| RWL | 0.0402 | 0.0838 | 0.0000 | 0.0224 | 0.0040 | 0.0299 |
| WBL | 0.0086 | 0.0266 | 0.0086 | 0.0268 | 0.0000 | 0.0143 |
| RBL | 0.0120 | 0.0045 | 0.0000 | 0.0037 | 0.0000 | 0.0047 |
| neighbour_WWL | 0.0000 | 0.0002 | 0.0000 | 0.0002 | 0.0000 | 0.0004 |
| neighbour_RWL | 0.0000 | 0.0021 | 0.0000 | 0.0008 | 0.0000 | 0.0025 |
| neighbour_WBL | 0.0000 | 0.0002 | 0.0000 | 0.0002 | 0.0000 | 0.0001 |
| neighbour_RBL | 0.0075 | 0.0004 | 0.0000 | 0.0004 | 0.0000 | 0.0004 |
| neighbour_SN | 0.0000 | 0.0521 | 0.0000 | 0.0381 | 0.0000 | 0.0675 |
| other | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| total | 0.1465 | 0.2355 | 0.1080 | 0.2387 | 0.0822 | 0.2215 |
| VSS | - | - | 0.0213 | 0.0857 | - | - |

## Periodicity

Largest difference (fF) of any component between the interior bits of the 4x4 tile and of a 6x6 array from the same generator:

- gc2t_lv: klt 0.018966, magic 0.000212
- gc3t_lv: klt 0.0, magic 0.001044
- gc2t_hv: klt 0.0, magic 0.000109

## How the interior-bit values were obtained

Every line and storage node of the whole array is labelled and extracted flat. The values are read from the storage nodes that have a neighbouring bit on all eight sides (rows and columns 1-2 of the 4x4 tile), so no edge bit is included.

## Extraction commands

- `klt extract layout/bitcell/gc2t_lv_4x4.gds --deck sg13g2 --parasitics --critical-net-all` (`parasitics.lateral_coupling`: computed)
- `klt extract layout/bitcell/gc3t_lv_4x4.gds --deck sg13g2 --parasitics --critical-net-all` (`parasitics.lateral_coupling`: computed)
- `klt extract layout/bitcell/gc2t_hv_4x4.gds --deck sg13g2 --parasitics --critical-net-all` (`parasitics.lateral_coupling`: computed)
- magic: `gds read; load <top>; select top cell; extract all`, PDK `ihp-sg13g2.magicrc`; GatPoly.label text is copied to GatPoly.pin in a scratch GDS so poly nets keep their names.

## Not modelled, and other limits

- klt (pinned sg13g2 deck) has no GatPoly, diffusion or contact capacitance, so its WWL and 3T RWL coupling is absent rather than zero (2AMLogic/klayout-tools#12312).
- klt same-layer lateral coupling depends on polygon order and can drop one side (2AMLogic/klayout-tools#12311). Treat its values as lower bounds: the 2T 4x4 and 6x6 arrays disagree on RWL for otherwise identical bits (0.0402 vs 0.0213 fF).
- magic (PDK ihp-sg13g2-extract.tech, default nominal style) adds GatPoly area, fringe, sidewall and overlap terms. It was not calibrated against a field solver or silicon.
- Neither extractor computes contact (Cont) fringe or coupling, including the storage node's two contacts to nearby gates and contacts. Totals are therefore likely low by an unquantified amount.
- FET gate, gate-overlap (including WWL to storage node through the write FET) and junction capacitance are not in these numbers; they belong to the device model. Poly-to-diffusion fringe next to a gate may overlap the model's terms, so check before adding both.
- Nominal process only: no capacitance corners, temperature or mismatch.
- PDK DRC: main and maximal decks. Density and antenna tables were not run (tile-level layout).
- The tile has unstrapped GatPoly wordlines and one tie column. An array needs ties at most 40 um apart (LU.b) and may need metal wordline straps; neither cost is in the area figures beyond the edge columns.

## Signoff

Curated `klt drc`, PDK main and maximal decks: clean on every tile, no waivers, no `SRAM` marker layer. `klt lvs` with `compare_mos_flavour`: match.
