"""End-to-end tests against the pinned PDK, OSDI build and ngspice.

These need PDK_ROOT and sim/_osdi (see sim/README.md) and fail, never skip,
without them.
"""

import dataclasses
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from sim.harness import integrity
from sim.harness.corners import CORNERS, PvtPoint
from sim.harness.pdk import find_pdk
from sim.harness.runner import run_point
from sim.harness.testbench import load

SIM = Path(__file__).resolve().parents[1]


class PlantedFaults(unittest.TestCase):
    def setUp(self):
        self.pdk = find_pdk(SIM)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def _run(self, netlist, analyses):
        testbench = self.tmp / "exp" / "testbench"
        testbench.mkdir(parents=True, exist_ok=True)
        (testbench / "n.spice").write_text(netlist)
        (testbench / "tb.json").write_text(json.dumps({
            "netlist": "n.spice", "analyses": analyses,
            "measure": {"x": "1"}, "checks": {"x": {"max": 2}}}))
        return run_point(load(testbench), self.pdk,
                         PvtPoint(CORNERS["tt"], 27.0, 1.2), self.tmp / "work")

    def test_transient_gate_pulse_beyond_limit_fails_the_point(self):
        for model, length, peak in (("sg13_lv_nmos", "0.13u", 1.8),
                                    ("sg13_lv_pmos", "0.13u", -1.8),
                                    ("sg13_hv_nmos", "0.6u", 3.5),
                                    ("sg13_hv_pmos", "0.5u", -3.5)):
            with self.subTest(model=model):
                result = self._run(
                    f"vg g 0 dc 0 pulse(0 {peak} 1n 100p 100p 1n 10n)\n"
                    f"xm 0 g 0 0 {model} w=1u l={length}\n",
                    ["op", "tran 50p 4n"])
                self.assertEqual(result.status, "failed", result.message)
                self.assertIn("SOA violation: xm vg", result.message)
                self.assertIsNotNone(result.soa["violations"][0]["time_s"])

    def test_in_range_point_passes(self):
        result = self._run("vg g 0 1.65\nxm 0 g 0 0 sg13_lv_nmos w=1u l=0.13u\n", ["op"])
        self.assertEqual(result.status, "ok", result.message)

    def test_altered_model_file_is_refused(self):
        copy = self.tmp / "pdk"
        for rel, _ in self.pdk.model_sha256:
            (copy / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.pdk.path / rel, copy / rel)
        altered = copy / self.pdk.model_lib_rels[1]
        altered.write_text(altered.read_text() + "\n* edited\n")
        with self.assertRaisesRegex(integrity.IntegrityError, "cornerMOShv.lib"):
            integrity.verify_models(dataclasses.replace(self.pdk, path=copy))

    def test_missing_wrong_and_unloadable_osdi_are_refused(self):
        integrity.verify_osdi(self.pdk)
        copy = self.tmp / "osdi"
        pdk = dataclasses.replace(self.pdk, osdi_dir=copy)
        with self.assertRaisesRegex(integrity.IntegrityError, "build_osdi.py"):
            integrity.verify_osdi(pdk)
        shutil.copytree(self.pdk.osdi_dir, copy)
        (copy / "psp103.osdi").write_bytes(b"not a model")
        with self.assertRaisesRegex(integrity.IntegrityError, "build receipt"):
            integrity.verify_osdi(pdk)
        with self.assertRaisesRegex(integrity.IntegrityError, "cannot load"):
            integrity.probe_load(pdk)


if __name__ == "__main__":
    unittest.main()
