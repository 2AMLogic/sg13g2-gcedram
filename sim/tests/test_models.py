"""End-to-end tests against the pinned PDK, OSDI build and ngspice.

These need PDK_ROOT and sim/_osdi (see sim/README.md) and fail, never skip,
without them.
"""

import dataclasses
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sim.harness import integrity
from sim.harness.corners import CORNERS, PvtPoint
from sim.harness.pdk import find_pdk
from sim.harness.runner import run_point
from sim.harness.testbench import load

SIM = Path(__file__).resolve().parents[1]


class ConfigDiscovery(unittest.TestCase):
    def test_tracked_config_is_read_once_and_alone_supplies_the_pins(self):
        with tempfile.TemporaryDirectory() as tmp:
            sim = Path(tmp)
            variant = sim / "store" / "local-variant"
            variant.mkdir(parents=True)
            (variant / "m.lib").touch()
            pins = {"osdi": ["tracked.osdi"], "model_sha256": {"m.lib": "tracked"},
                    "va_sha256": {"m.va": "tracked"}}
            (sim / "pdk.json").write_text(json.dumps({
                "name": "fixture", "default_variant": "tracked-variant",
                "model_libs": ["m.lib"], **pins}))
            (sim / "pdk.local.json").write_text(json.dumps({
                "default_variant": "local-variant",
                "search_roots": [str(sim / "store")],
                "osdi": ["local.osdi"], "model_sha256": {"m.lib": "local"},
                "va_sha256": {"m.va": "local"}}))
            read_text = Path.read_text
            reads = []

            def counting(path, *args, **kwargs):
                reads.append(path.name)
                return read_text(path, *args, **kwargs)

            with mock.patch.dict(os.environ, clear=True), \
                    mock.patch.object(Path, "read_text", counting):
                pdk = find_pdk(sim)
        self.assertEqual(reads.count("pdk.json"), 1)
        self.assertEqual(pdk.path, variant)
        self.assertEqual(pdk.osdi_names, ("tracked.osdi",))
        self.assertEqual(pdk.model_sha256, (("m.lib", "tracked"),))
        self.assertEqual(pdk.va_sha256, (("m.va", "tracked"),))


class PlantedFaults(unittest.TestCase):
    def setUp(self):
        self.pdk = find_pdk(SIM)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def _run(self, netlist, analyses, **kwargs):
        testbench = self.tmp / "exp" / "testbench"
        testbench.mkdir(parents=True, exist_ok=True)
        (testbench / "n.spice").write_text(netlist)
        (testbench / "tb.json").write_text(json.dumps({
            "netlist": "n.spice", "analyses": analyses,
            "measure": {"x": "1"}, "checks": {"x": {"max": 2}}}))
        return run_point(load(testbench), self.pdk,
                         PvtPoint(CORNERS["tt"], 27.0, 1.2), self.tmp / "work",
                         **kwargs)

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
                self.assertRegex(result.message, r"SOA violation: n\.xm\.\S+ vg")
                self.assertIsNotNone(result.soa["violations"][0]["time_s"])

    def test_over_limit_device_is_found_however_it_is_written(self):
        device = "sg13_lv_nmos w={w} l=0.13u"
        for name, netlist, extra in (
            ("expression", "xm 0 g 0 0 " + device.format(w="{0.5u + 0.5u}"), None),
            ("wrapper", "xw g wrapper", lambda pdk: [
                ".subckt wrapper g", "xm 0 g 0 0 " + device.format(w="1u"), ".ends"]),
        ):
            with self.subTest(name=name):
                result = self._run(f"vg g 0 2.0\n{netlist}\n", ["op"], extra_subckts=extra)
                self.assertEqual(result.status, "failed", result.message)
                self.assertEqual(result.soa["devices"]["lv"], 1, result.message)
                self.assertIn("SOA violation", result.message)

    def test_output_settings_cannot_hide_a_transient_peak(self):
        netlist = ("vg g 0 dc 0 pulse(0 2.0 0.2n 20p 20p 50p 10n)\n"
                   "xm 0 g 0 0 sg13_lv_nmos w=1u l=0.13u\n")
        for extra, analysis in ((".option interp\n", "tran 1n 4n"), ("", "tran 1n 4n 1n")):
            with self.subTest(extra=extra, analysis=analysis):
                result = self._run(netlist + extra, [analysis])
                self.assertEqual(result.status, "failed", result.message)
                self.assertIn("discarded part of the waveform", result.message)

    def test_unpinned_model_library_is_refused(self):
        rels = ("elsewhere/cornerMOSlv.lib", self.pdk.model_lib_rels[1])
        with self.assertRaisesRegex(integrity.IntegrityError, "unpinned"):
            integrity.verify_models(dataclasses.replace(self.pdk, model_lib_rels=rels))

    def test_receipt_from_another_compiler_or_flags_is_refused(self):
        copy = self.tmp / "osdi"
        shutil.copytree(self.pdk.osdi_dir, copy)
        pdk = dataclasses.replace(self.pdk, osdi_dir=copy)
        good = json.loads((copy / integrity.RECEIPT).read_text())
        for key, value in (("compiler_release", "v0"), ("build_flags", [])):
            with self.subTest(key=key):
                (copy / integrity.RECEIPT).write_text(json.dumps({**good, key: value}))
                with self.assertRaisesRegex(integrity.IntegrityError, key):
                    integrity.verify_osdi(pdk)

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
