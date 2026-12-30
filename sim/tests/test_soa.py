"""Planted-fault tests for the terminal SOA checks (no PDK or ngspice needed)."""

import math
import unittest

from sim.harness import soa
from sim.harness.toolchain import check

NODES = ["b", "d", "g", "s"]


def device(flavor):
    return soa.Device("xm", flavor, ("d", "g", "s", "b"))


def waves(time=None, **node_values):
    length = max([len(v) for v in node_values.values()] or [1])
    values = {n: node_values.get(n, [0.0] * length) for n in NODES}
    return [("tran 1n 3n" if time else "op", time, values)]


class Limits(unittest.TestCase):
    def test_at_limit_and_in_range_pass_both_polarities(self):
        for flavor, limit in soa.LIMITS_V.items():
            for value in (limit, -limit, 0.5 * limit):
                with self.subTest(flavor=flavor, value=value):
                    self.assertTrue(soa.evaluate([device(flavor)], waves(g=[value]))["ok"])

    def test_over_limit_fails_every_flavor_polarity_and_pair(self):
        for flavor, limit in soa.LIMITS_V.items():
            for sign in (1, -1):
                over = sign * (limit + 0.01)
                for pair in soa.PAIRS:
                    a, b = pair
                    with self.subTest(flavor=flavor, sign=sign, pair=pair):
                        result = soa.evaluate(
                            [device(flavor)], waves(**{a: [over / 2], b: [-over / 2]}))
                        self.assertFalse(result["ok"])
                        found = {v["pair"]: v for v in result["violations"]}[f"v{pair}"]
                        self.assertEqual((found["device"], found["limit_v"]), ("xm", limit))
                        self.assertAlmostEqual(found["value_v"], over)
                        self.assertIn(f"xm v{pair}=", soa.describe(result, limit=20))

    def test_transient_peak_is_reported_with_its_time(self):
        for flavor, limit in soa.LIMITS_V.items():
            for sign in (1, -1):
                with self.subTest(flavor=flavor, sign=sign):
                    result = soa.evaluate(
                        [device(flavor)],
                        waves(time=[0.0, 1e-9, 2e-9], g=[0.0, sign * (limit + 0.2), 0.0]))
                    self.assertEqual(result["violations"][0]["time_s"], 1e-9)
                    self.assertIn("t=1e-09 s", soa.describe(result))

    def test_nonfinite_and_missing_data_fail(self):
        for bad in (math.nan, math.inf, -math.inf):
            self.assertFalse(soa.evaluate([device("lv")], waves(g=[bad]))["ok"])
        self.assertFalse(soa.evaluate([device("lv")], [("op", None, {"d": [0.0]})])["ok"])
        self.assertFalse(soa.evaluate([device("hv")], [])["ok"])

    def test_bad_dump_tables_are_rejected(self):
        good = "v(a) v(a)\n1 1\n"
        self.assertEqual(soa.parse_dump(good, ["a"])[1], {"a": [1.0]})
        for text in ("", "v(a) v(a)\n", "v(a) v(b)\n1 1\n", "v(a) v(a)\n1\n",
                     "v(a) v(a)\n1 x\n"):
            with self.subTest(text=text), self.assertRaises(soa.SoaError):
                soa.parse_dump(text, ["a"])


def listing(*elements):
    return "".join(f"    {i} : {line}\n" for i, line in enumerate(elements, 1))


class Netlist(unittest.TestCase):
    def test_devices_come_from_the_expanded_listing(self):
        found = soa.instantiated_devices(listing(
            ".global gnd",
            "vg g 0 1",
            "n.x1.xi.nsg13_lv_nmos bl g x1.sn 0 x1.xi:sg13g2_lv_nmos_psp w= 1e-06",
            "n.x2.nsg13_hv_pmos d g vdd vdd x2:sg13g2_hv_pmos_psp w= 1e-06"))
        self.assertEqual(
            {(d.name, d.flavor, d.nodes) for d in found},
            {("n.x1.xi.nsg13_lv_nmos", "lv", ("bl", "g", "x1.sn", "0")),
             ("n.x2.nsg13_hv_pmos", "hv", ("d", "g", "vdd", "vdd"))})

    def test_uncheckable_circuits_and_analyses_are_refused(self):
        for text in ("", listing("m1 d g s b somemodel"), listing("n1 d g s b somemodel"),
                     listing("n.x1.nsg13_lv_nmos d x1.g 0 0 x1:sg13g2_lv_nmos_psp")):
            with self.subTest(text=text), self.assertRaises(soa.SoaError):
                soa.instantiated_devices(text)
        for analyses in (["run"], ["ac lin 1 1 1"], ["tran 1n 4n uic"], ["op; tran 1n 4n"]):
            with self.subTest(analyses=analyses), self.assertRaises(soa.SoaError):
                soa.check_analyses(analyses)

    def test_incomplete_or_invalid_time_axis_is_refused(self):
        soa.check_time_axis([0.0, 1e-9], 2)
        for time, solved in (([0.0, math.nan], 2), ([0.0, 2e-9, 1e-9], 3), ([1e-9, 2e-9], 2),
                             ([0.0, 1e-9], 80), (None, 2), ([0.0], None)):
            with self.subTest(time=time, solved=solved), self.assertRaises(soa.SoaError):
                soa.check_time_axis(time, solved)


class Toolchain(unittest.TestCase):
    PINS = {"pdk_version": "0.3.0", "ngspice_min_major": 47}

    def test_wrong_unknown_pdk_and_old_simulator_drift(self):
        for pdk, ngspice in (("0.2.0", "ngspice-47"), ("unknown", "ngspice-47"),
                             ("0.3.0", "ngspice-46")):
            with self.subTest(pdk=pdk, ngspice=ngspice):
                self.assertTrue(check(pdk, ngspice, "3.12.0", self.PINS))
        self.assertEqual(check("0.3.0", "ngspice-47", "3.12.0", self.PINS), [])


if __name__ == "__main__":
    unittest.main()
