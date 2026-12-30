"""Checks on the loaded-column generator and reducer. Needs no PDK or ngspice."""

import copy
import json
import sys
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM / "retention"))

import analyze  # noqa: E402
import gen  # noqa: E402


class Extraction(unittest.TestCase):
    def test_interior_bit_matches_the_layout_record(self):
        record = json.loads((gen.EXTRACTION / "record.json").read_text())
        for name in gen.CANDIDATES:
            with self.subTest(name):
                magic = record["candidates"][name]["magic"]["mean"]
                delta = 0.003410  # FET gate area, removed by the control extraction
                sn = gen.load_bit(name)["sn"]
                total = sum(sn.values()) * 1e15
                self.assertAlmostEqual(total, magic["total"] - delta, delta=2e-4)
                for key in ("WWL", "RWL", "WBL", "RBL"):
                    self.assertAlmostEqual(sn[key] * 1e15, magic[key], delta=2e-4)


class Netlist(unittest.TestCase):
    def test_column_has_64_rows_and_is_deterministic(self):
        for name in gen.CANDIDATES:
            text = gen.netlist(name, 1.2)
            self.assertEqual(text, gen.netlist(name, 1.2))
            reads = [d for d in gen.mos_devices(text) if d[2][0] == "rbl_d1h0"]
            self.assertEqual(len(reads), gen.ROWS)

    def test_edges_stay_distinct_at_the_longest_hold(self):
        line = next(x for x in gen.netlist("gc2t_lv", 1.2).splitlines() if x.startswith("Vrwl "))
        numbers = [float(x) for x in line.split("PWL(")[1].rstrip(")").split()]
        times = numbers[::2]
        self.assertTrue(all(b > a for a, b in zip(times, times[1:])))

    def test_every_device_terminal_pair_is_covered_by_a_soa_measurement(self):
        for name in gen.CANDIDATES:
            text = gen.netlist(name, 1.32)
            limits, partners = analyze.soa_limits(text)
            names = {m["name"] for m in gen.soa_measurements(text)}
            for _inst, model, nodes in gen.mos_devices(text):
                for i, j in gen.PAIR_TERMS.values():
                    a, b = nodes[i], nodes[j]
                    if a == b:
                        continue
                    mid = [n for n in (a, b) if gen.UNSELECTED_MID.fullmatch(n)]
                    if mid:
                        column = mid[0].split("_")[1]
                        other = b if a == mid[0] else a
                        self.assertLessEqual(partners[(column, other)], gen.SOA_LIMITS[model])
                        self.assertIn(f"soamax__mid_{column}__0", names)
                        if other != "0":
                            self.assertIn(f"soamax__{other}__0", names)
                    else:
                        a, b = sorted((a, b), key=lambda n: (n == "0", n))
                        self.assertLessEqual(limits[(a, b)], gen.SOA_LIMITS[model])
                        self.assertIn(f"soamax__{a}__{b}", names)

    def test_stress_is_flagged_and_mid_nodes_are_bounded(self):
        text = gen.netlist("gc3t_lv", 1.2)
        limits, partners = analyze.soa_limits(text)
        values = {m["name"].lower(): 0.0 for m in gen.soa_measurements(text)}
        values["soamin__sn_d0h1__0"] = -1.7
        values["soamin__mid_d0h0__0"] = -0.5
        values["soamax__rbl_d0h0__0"] = 1.2
        found = {(c, p): (peak, lim)
                 for c, p, peak, lim in analyze.stresses(values, limits, partners)}
        self.assertGreater(*found[("d0h1", "sn_d0h1-0")])
        self.assertAlmostEqual(found[("d0h0", "mid*-rbl_d0h0 (bound)")][0], 1.7)


class Retention(unittest.TestCase):
    def test_stops_at_the_first_failing_read(self):
        n = len(gen.READ_TIMES)
        self.assertEqual(analyze.retention([0.05] * n), (0.0, gen.READ_TIMES[0]))
        self.assertEqual(analyze.retention([0.5] * n), (gen.READ_TIMES[-1], None))
        margins = [0.5, 0.5, 0.0] + [0.5] * (n - 3)
        self.assertEqual(analyze.retention(margins), (gen.READ_TIMES[1], gen.READ_TIMES[2]))


class Identity(unittest.TestCase):
    def setUp(self):
        self.pins = json.loads((SIM / "pdk.json").read_text())["model_sha256"]
        name = "sg13g2_moslv_mismatch.lib"
        pin = self.pins[f"libs.tech/ngspice/models/{name}"]
        self.report = {"environment": {
            "staged_model_inputs": [{"name": name, "sha256": pin, "source_sha256": pin}],
            "osdi_preload_runner_resolved": [{"sha256": analyze.OSDI_SHA256}],
            "monte_carlo": {"family_mismatch": [{"family": "mosfet", "active": True}]},
            "engine_version": "47", "engine_build": {"binary_sha256": "x"},
            "netlist_sha256": "x", "request_identity": "x",
            "remote": {"runner_model_inputs": [{"name": name, "sha256": pin}], "job_id": "j",
                       "runner_klt_version": "x", "client_klt_version": "x"}}}

    def test_pinned_inputs_pass_and_any_other_file_is_refused(self):
        analyze.check_identity(self.report, self.pins)
        for path, value in ((("staged_model_inputs", 0, "source_sha256"), "0"),
                            (("remote", "runner_model_inputs", 0, "sha256"), "0"),
                            (("osdi_preload_runner_resolved", 0, "sha256"), "0"),
                            (("monte_carlo", "family_mismatch", 0, "active"), False)):
            with self.subTest(path):
                bad = copy.deepcopy(self.report)
                node = bad["environment"]
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = value
                with self.assertRaises(analyze.Bad):
                    analyze.check_identity(bad, self.pins)


if __name__ == "__main__":
    unittest.main()
