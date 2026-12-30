import tempfile
import unittest
from pathlib import Path

import klayout.db as kdb

from layout import verify


class SramMarkerTest(unittest.TestCase):
    def test_rejects_flat_and_hierarchical_sram_geometry(self):
        for hierarchical in (False, True):
            with self.subTest(hierarchical=hierarchical), tempfile.TemporaryDirectory() as work:
                gds = Path(work) / "marker.gds"
                layout = kdb.Layout()
                top = layout.create_cell("TOP")
                cell = layout.create_cell("CHILD") if hierarchical else top
                if hierarchical:
                    top.insert(kdb.CellInstArray(cell.cell_index(), kdb.Trans(100, 200)))
                cell.shapes(layout.layer(25, 1)).insert(kdb.Box(0, 0, 300, 300))
                verify.gen.write_gds(layout, gds)
                verify.require_no_sram_marker(gds)

                cell.shapes(layout.layer(25, 0)).insert(kdb.Box(0, 0, 300, 300))
                verify.gen.write_gds(layout, gds)
                with self.assertRaisesRegex(SystemExit, "SRAM marker geometry"):
                    verify.require_no_sram_marker(gds)


class CouplingCoverageTest(unittest.TestCase):
    def test_unreported_pair_stays_unknown_without_changing_extracted_total(self):
        cell = verify.gen.CELLS["gc2t_hv"]
        first = verify.summarise(cell, 1, 1, 0.08, {"WBL1": 0.0, "RWL1": 0.01},
                                 missing_pair_ff=None)
        second = verify.summarise(cell, 1, 2, 0.08, {"RWL1": 0.01}, missing_pair_ff=None)
        self.assertEqual(first["WBL"], 0.0)
        self.assertIsNone(second["WBL"])
        self.assertEqual(second["total"], 0.09)
        averages = verify.mean({"1,1": first, "1,2": second})
        self.assertIsNone(averages["WBL"])
        self.assertEqual(averages["RWL"], 0.01)
        self.assertEqual(verify.spread({"1,1": first, "1,2": second}), 0.0)
