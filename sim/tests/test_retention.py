"""Checks on the loaded-column generator and reducer. Needs no PDK or ngspice."""

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_reference_node_carries_the_same_transistor_gates(self):
        for name, (topo, *_rest) in gen.CANDIDATES.items():
            with self.subTest(name):
                devices = gen.mos_devices(gen.netlist(name, 1.2))
                gates = lambda node: sorted(n for n, _m, t in devices if t[1] == node)
                real = [n.replace("_d1h0_0", "") for n in gates("sn_d1h0")]
                column = "d1h0" if topo == "2t" else "d0h0"
                ref = [n.replace(f"_{column}_ref", "") for n in gates(f"ref_{column}")]
                self.assertEqual(ref, real)

    def test_selected_rwl_coupling_stays_between_rbl_and_rwl(self):
        for name in gen.CANDIDATES:
            with self.subTest(name):
                bit = gen.load_bit(name)
                cards = dict((x.split()[0], x.split()[1:])
                             for x in gen.netlist(name, 1.2).splitlines()
                             if x.startswith("Crbl"))
                self.assertEqual(cards["Crblrwl_d1h0"][:2], ["rbl_d1h0", "rwl"])
                total = float(cards["Crbl_d1h0"][2]) + float(cards["Crblrwl_d1h0"][2])
                self.assertAlmostEqual(
                    total, gen.ROWS * bit["rbl_per_row"]
                    + (gen.ROWS - 1) * bit["sn"]["RBL"] + gen.C_SA, delta=1e-20)
        self.assertAlmostEqual(gen.load_bit("gc2t_hv")["rbl_rwl"], 92.8309e-18, delta=1e-21)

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

    def test_last_passing_read_is_reported_at_its_tested_time(self):
        point = {"retention_s": 29.6e-6, "first_fail_s": None}
        self.assertEqual(analyze.ret_text(point), "29.6 us (all evaluated reads passed)")


class Completeness(unittest.TestCase):
    REQUIRED = {"a", "b"}

    def corners(self):
        return [{"process": f"mos_{p}", "temperature_c": t, "corner_id": f"{p}/{t}/{i}",
                 "status": "pass", "diagnostics": [], "monte_carlo": {"sample_index": i},
                 "measurements": [{"name": n, "value": 0.5} for n in ("a", "b")]
                 + [{"name": n, "value": x} for n, x in gen.SECTION_VALUES[p].items()]}
                for p in gen.PROCESSES for t in gen.TEMPS for i in range(2)]

    def problems(self, corners):
        return [e["problem"] for e in analyze.collect("s", corners, self.REQUIRED, 2, {})[1]]

    def test_a_complete_grid_has_no_problem(self):
        self.assertEqual(self.problems(self.corners()), [])

    def test_every_kind_of_hole_is_reported(self):
        def edit(change):
            corners = self.corners()
            change(corners)
            return self.problems(corners)

        self.assertEqual(edit(lambda c: c.pop()), ["absent unit"])
        self.assertEqual(edit(lambda c: c.append(copy.deepcopy(c[0]))), ["duplicated unit"])
        self.assertEqual(edit(lambda c: c[0]["monte_carlo"].update(sample_index=2)),
                         ["unexpected unit", "absent unit"])
        self.assertEqual(edit(lambda c: c[0].update(status="error")), ["status"])
        self.assertEqual(edit(lambda c: c[0]["measurements"].pop()),
                         ["missing or non-finite measurement"])
        for value in (None, float("nan"), float("inf")):
            with self.subTest(value):
                self.assertEqual(edit(lambda c: c[0]["measurements"][0].update(value=value)),
                                 ["missing or non-finite measurement"])

    def test_a_unit_that_ran_another_process_section_is_reported(self):
        for node in gen.SECTION_PROBES:      # LV or HV section swapped, labels kept
            with self.subTest(node):
                corners = self.corners()
                ff = next(c for c in corners if c["process"] == "mos_ff")
                next(m for m in ff["measurements"]
                     if m["name"] == node)["value"] = gen.SECTION_VALUES["tt"][node]
                self.assertEqual(self.problems(corners),
                                 ["executed model sections differ from the process label"])
        corners = self.corners()
        corners[0]["process_sections"] = ["mos_tt_mismatch", "mos_ff_mismatch"]
        self.assertEqual(self.problems(corners),
                         ["reported model sections differ from the process label"])
        corners = self.corners()
        corners[0]["measurements"] = corners[0]["measurements"][:2]
        self.assertEqual(self.problems(corners), ["missing or non-finite measurement"])

    def test_probe_values_separate_all_processes(self):
        for node in gen.SECTION_PROBES:
            self.assertEqual(len({v[node] for v in gen.SECTION_VALUES.values()}), 5)

    def test_one_error_withholds_every_conclusion(self):
        requests = {"gc3t_lv_1.20v": gen.netlist("gc3t_lv", 1.2)}
        report = {"corners": []}
        original = analyze.check_identity
        digest = hashlib.sha256(requests["gc3t_lv_1.20v"].encode()).hexdigest()
        analyze.check_identity = lambda _r, _p: {"netlist_sha256": digest}
        try:
            _rows, points, soa, _id, errors = analyze.analyze(
                {"gc3t_lv_1.20v": lambda: report}, requests, {}, 1)
        finally:
            analyze.check_identity = original
        self.assertEqual((points, soa, len(errors)), ([], {}, 15))


class Scope(unittest.TestCase):
    def test_seed_comes_from_the_requests_and_all_jobs_agree(self):
        requests = {s: gen.request("gc3t_lv", 1.2, "n.cir", 3, 7) for s in ("a", "b")}
        self.assertEqual(analyze.run_scope(requests)["seed"], 7)
        swapped = copy.deepcopy(requests)
        for request in swapped.values():
            request["corners"]["process"][2]["sections"][0] = "mos_tt_mismatch"
        with self.assertRaisesRegex(analyze.Bad, "mismatch sections"):
            analyze.run_scope(swapped)
        requests["b"] = gen.request("gc3t_lv", 1.2, "n.cir", 3, 8)
        with self.assertRaises(analyze.Bad):
            analyze.run_scope(requests)

    def test_a_report_run_with_another_seed_is_refused(self):
        req = gen.request("gc3t_lv", 1.2, "n.cir", 3, 7)
        env = {"monte_carlo": dict(req["monte_carlo"]),
               "request_identity": analyze.request_identity(req)}
        analyze.check_executed({"environment": env}, req)
        env["monte_carlo"]["seed"] = 8
        with self.assertRaisesRegex(analyze.Bad, "seed or scope"):
            analyze.check_executed({"environment": env}, req)

    def test_recorded_request_identity_binds_the_sample_instants(self):
        record = gen.HERE / "records/20261231-033556-65322f6/record.json"
        saved = gen.ROWS
        self.addCleanup(setattr, gen, "ROWS", saved)
        gen.ROWS = 32
        meta = json.loads(record.read_text())
        stem = gen.stem("gc3t_lv", 1.2)
        req = gen.request("gc3t_lv", 1.2, f"{stem}.cir", meta["samples"], meta["seed"])
        env = {"monte_carlo": req["monte_carlo"],
               "request_identity": meta["runs"][stem]["request_identity"]}
        analyze.check_executed({"environment": env}, req)
        card = next(m for m in req["measurements"] if m["name"] == "rbl0s2_d0h1")
        card["spice"] = ".meas tran rbl0s2_d0h1 find v(rbl_d0h1) at=1.9e-8"
        with self.assertRaisesRegex(analyze.Bad, "another request"):
            analyze.check_executed({"environment": env}, req)


class Manifest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name)
        saved = gen.ROWS, gen.READ_TIMES
        self.addCleanup(lambda: (setattr(gen, "ROWS", saved[0]),
                                 setattr(gen, "READ_TIMES", saved[1])))

    def test_an_intentional_single_candidate_run_is_complete(self):
        gen.ROWS = 4
        gen.write_all(self.run_dir, 2, 7, candidates=("gc3t_lv",))
        gen.ROWS = 64
        candidates, stems = analyze.load_scope(self.run_dir)
        self.assertEqual((candidates, len(stems), gen.ROWS), (["gc3t_lv"], 3, 4))

    def test_a_default_run_missing_a_whole_candidate_is_refused(self):
        gen.ROWS = 4
        gen.write_all(self.run_dir, 2, 7)
        for path in self.run_dir.glob("gc2t_lv_*"):
            path.unlink()
        with self.assertRaisesRegex(analyze.Bad, "gc2t_lv_1.08v"):
            analyze.load_scope(self.run_dir)

    def test_a_run_without_a_manifest_is_refused(self):
        with self.assertRaises(analyze.Bad):
            analyze.load_scope(self.run_dir)

    def test_a_changed_hold_with_the_same_read_count_is_refused(self):
        gen.ROWS, gen.READ_TIMES = 32, (10e-9,)
        gen.write_all(self.run_dir, 2, 7, candidates=("gc3t_lv",))
        path = self.run_dir / gen.MANIFEST
        manifest = json.loads(path.read_text())
        manifest["read_times_s"] = [30e-6]
        path.write_text(json.dumps(manifest))
        with patch.object(sys, "argv", ["analyze.py", str(self.run_dir)]):
            with self.assertRaisesRegex(analyze.Bad, "gc3t_lv_1.08v:.*read stimulus"):
                analyze.main()

    def test_sample_cards_and_transient_are_checked_for_each_job(self):
        gen.ROWS, gen.READ_TIMES = 4, (10e-9, 40e-9)
        paths = gen.write_all(self.run_dir, 2, 7, candidates=("gc3t_lv",))
        path = paths[-1]
        req = json.loads(path.read_text())
        with patch.object(sys, "argv", ["analyze.py", str(self.run_dir)]):
            card = next(m for m in req["measurements"] if m["name"] == "rbl0s2_d0h1")
            correct = card["spice"]
            card["spice"] = ".meas tran rbl0s2_d0h1 find v(rbl_d0h1) at=1.9e-8"
            path.write_text(json.dumps(req))
            with self.assertRaisesRegex(analyze.Bad, "gc3t_lv_1.32v: measurement"):
                analyze.main()
            card["spice"] = correct
            req["analysis"]["args"] = "1n 48n 0 0.001"
            path.write_text(json.dumps(req))
            with self.assertRaisesRegex(analyze.Bad, "gc3t_lv_1.32v:.*transient"):
                analyze.main()

    def test_invalid_read_times_are_rejected_before_any_output(self):
        dest = self.run_dir / "jobs"
        for times in ((), (0,), (-1e-9,), (1e-12,), (float("nan"),),
                      (10e-9, float("inf")), (10e-9, 10e-9), (20e-9, 10e-9),
                      (10e-9, 20e-9), (10e-9, 29.05e-9), (10e-9, 29.06e-9), (1e8,)):
            gen.READ_TIMES = times
            with self.subTest(times):
                with self.assertRaises(ValueError):
                    gen.write_all(dest, 2, 7)
                self.assertFalse(dest.exists())

    def test_closest_distinct_read_pulses_are_accepted(self):
        # The first release coincides with the end of reference sampling.
        # The second starts one minbreak after precharge finishes turning on.
        gen.ROWS, gen.READ_TIMES = 4, (1.05e-9, 20.12e-9)
        paths = gen.write_all(self.run_dir, 2, 7, candidates=("gc3t_lv",))
        path = paths[0]
        analyze.check_protocol(path.stem, json.loads(path.read_text()),
                               path.with_suffix(".cir").read_text())

    def test_nonpositive_depth_is_refused(self):
        for rows in (0, -1):
            gen.ROWS = rows
            with self.subTest(rows), self.assertRaises(ValueError):
                gen.write_all(self.run_dir, 2, 7)


class Identity(unittest.TestCase):
    def setUp(self):
        self.pins = json.loads((SIM / "pdk.json").read_text())["model_sha256"]
        files = [(k.rsplit("/", 1)[1], v) for k, v in self.pins.items()]
        self.report = {"environment": {
            "staged_model_inputs": [{"name": n, "sha256": v, "source_sha256": v}
                                    for n, v in files],
            "osdi_preload_runner_resolved": [{"sha256": analyze.OSDI_SHA256}],
            "monte_carlo": {"family_mismatch": [{"family": "mosfet", "active": True}]},
            "engine_version": "47", "engine_build": {"binary_sha256": "x"},
            "netlist_sha256": "x", "request_identity": "x",
            "remote": {"runner_model_inputs": [{"name": n, "sha256": v} for n, v in files],
                       "job_id": "j",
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

    def test_a_manifest_that_omits_a_dependency_is_refused(self):
        for keep in (slice(0, 0), slice(1, None)):
            with self.subTest(keep):
                bad = copy.deepcopy(self.report)
                env = bad["environment"]
                env["staged_model_inputs"] = env["staged_model_inputs"][keep]
                env["remote"]["runner_model_inputs"] = env["remote"]["runner_model_inputs"][keep]
                with self.assertRaises(analyze.Bad):
                    analyze.check_identity(bad, self.pins)


if __name__ == "__main__":
    unittest.main()
