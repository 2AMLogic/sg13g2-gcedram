# Bitcell tile record

Commit 57914d0, 20261230-193807 UTC. klt: klt 0.10.17.dev548+gc7f6493f9973; klayout_application: KLayout 0.30.12; klayout_python: 0.30.12; magic: 8.3.683; pdk: ihp-sg13g2 0.3.0

## Area

Per bit from the repeating pitch. Ratios are against foundry_RM_IHPSG13 (3.5 um^2) and sg13g2_sram_drawn (10.346 um^2). 'With edges' uses the drawn 32x32 bounding box with two substrate tie columns per bank and bitline terminations. The HV array uses two 16-column banks with a 1 um gap. The PDK main deck passed each array and reported 264 LU.b violations on the unsplit HV control.

| Candidate | Pitch x (um) | Pitch y (um) | um^2/bit | vs foundry 6T | vs drawn 6T | um^2/bit with edges | vs foundry 6T | vs drawn 6T |
|---|---|---|---|---|---|---|---|---|
| gc2t_lv | 1.030 | 1.240 | 1.277 | 0.36 | 0.123 | 1.370 | 0.39 | 0.132 |
| gc3t_lv | 1.030 | 1.530 | 1.576 | 0.45 | 0.152 | 1.687 | 0.48 | 0.163 |
| gc2t_hv | 1.605 | 1.560 | 2.504 | 0.72 | 0.242 | 2.889 | 0.83 | 0.279 |

## Storage-node capacitance, interior bit of the 4x4 tile (fF)

Mean of the four interior bits. WWL/RWL/WBL/RBL are the bit's own lines. 'Neighbours' covers the other lines and storage nodes. For `klt`, **unreported** means the extractor emitted no pair for one or more of the bits (JSON `null`). The WBL entries marked **partial** include Metal1 lateral coupling and omit Metal1/Metal3 overlap. Totals and neighbour sums include the terms each extractor reported. The stock Magic measurement includes GatPoly. Its gate-area row shows the contribution already included in `to_substrate` and `total`.

| Component | gc2t_lv klt | gc2t_lv magic | gc3t_lv klt | gc3t_lv magic | gc2t_hv klt | gc2t_hv magic |
|---|---|---|---|---|---|---|
| to_substrate | 0.0781 | 0.0586 | 0.0781 | 0.0532 | 0.0781 | 0.0870 |
| WWL | unreported | 0.0070 | unreported | 0.0071 | unreported | 0.0147 |
| RWL | 0.0402 | 0.0838 | unreported | 0.0224 | 0.0040 | 0.0299 |
| WBL | 0.0086 (partial) | 0.0266 | 0.0086 (partial) | 0.0268 | unreported | 0.0143 |
| RBL | 0.0120 | 0.0045 | unreported | 0.0037 | unreported | 0.0047 |
| neighbour_WWL | 0.0000 | 0.0002 | 0.0000 | 0.0002 | 0.0000 | 0.0004 |
| neighbour_RWL | 0.0000 | 0.0021 | 0.0000 | 0.0008 | 0.0000 | 0.0025 |
| neighbour_WBL | 0.0000 | 0.0002 | 0.0000 | 0.0002 | 0.0000 | 0.0001 |
| neighbour_RBL | 0.0075 | 0.0004 | 0.0000 | 0.0004 | 0.0000 | 0.0004 |
| neighbour_SN | 0.0000 | 0.0521 | 0.0000 | 0.0381 | 0.0000 | 0.0675 |
| other | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| total | 0.1465 | 0.2355 | 0.1080 | 0.2387 | 0.0822 | 0.2215 |
| VSS | - | - | 0.0213 | 0.0857 | - | - |
| FET gate area included in substrate | - | 0.003410 | - | 0.003410 | - | 0.003410 |

The FET gate-area row is the stock-minus-control substrate capacitance. The control uses the same GDS and a scratch copy of the Magic deck with the nominal `defaultareacap` selector changed from `allpoly` to `allpolynonfet`. The drop agrees with the 0.30 × 0.13 µm² storage-node gate footprint multiplied by 87.433 aF/µm². The stock and control `.ext` files are included.

## Periodicity

Largest difference (fF) among components reported for every interior bit of both the 4x4 tile and a 6x6 array from the same generator.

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

- klt (pinned sg13g2 deck) has no GatPoly, diffusion or contact capacitance, so its WWL and 3T RWL coupling is unreported (2AMLogic/klayout-tools#12312).
- klt omits nonadjacent Metal1/Metal3 overlap for all three tiles. Reported SN–WBL values cover only the deck's modeled terms (same-layer Metal1 in these tiles). The JSON includes the full-tile omitted overlap in um^2 under unmodelled_overlap_by_layer_pair, where 0/2 means Metal1/Metal3.
- klt same-layer lateral coupling depends on polygon order and can drop one side (2AMLogic/klayout-tools#12311). The LV 2T 4x4 and 6x6 arrays disagree on RWL for otherwise identical bits (0.0402 vs 0.0213 fF). The extractor also adds lateral coupling while retaining substrate fringe and omits fringe shielding. The values are partial estimates with unknown error direction relative to silicon.
- magic (PDK ihp-sg13g2-extract.tech, default nominal style) adds GatPoly area, fringe, sidewall and overlap terms. It has no calibration against a field solver or silicon.
- Neither extractor computes contact (Cont) fringe or coupling, including the storage node's two contacts to nearby gates and contacts.
- The stock Magic substrate term includes the FET gate-area contribution shown in the table. To remove this contribution when combining Magic parasitics with PSP, use the control substrate value (stock substrate minus the measured contribution). PSP supplies the bias-dependent intrinsic gate, gate-overlap and junction capacitance. Poly-to-diffusion fringe near a gate may also overlap device-model terms.
- Nominal process only: no capacitance corners, temperature or mismatch.
- PDK DRC: main and maximal decks on the extraction tiles. Density and antenna tables were not run.
- The area layouts include substrate ties and line terminations. Wordline straps, routing between banks and periphery are excluded.

## Signoff

Curated `klt drc` and PDK main and maximal decks passed on every 4x4 tile without waivers. GDS geometry checks found no `SRAM` drawing polygons on layer 25/0. `klt lvs` matched with `compare_mos_flavour` and `strict_top_level_pin_count` enabled. The wrong-flavour, rewired-gate and missing-WBL1-port references each failed LVS.
