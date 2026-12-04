"""Checks of dimensional rules, missing data and physical invariants."""
from dataclasses import replace
import math
import unittest

from sweep import ROOT, load_json, gap_values, bounds, outer_profile, section_for, loss_rows, select_stacks
from solver.cross_section import Section, solve
from solver.field_loss import field, wheeler


class Constraints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_json(ROOT/"config.json")
        cls.catalog = load_json(ROOT/"research/factory_catalog.json")

    def test_grid_and_boundary(self):
        values = list(gap_values(self.config))
        self.assertEqual((values[0], values[-1], len(values)), (100, 750, 66))
        thin = {"min_width_um": 90, "min_gap_um": 90}
        self.assertEqual(bounds(self.config, thin, 750), ((100, 100), "candidate"))
        self.assertEqual(bounds(self.config, thin, 760)[1], "pair_envelope")

    def test_thick_copper_factory_rules(self):
        thick = {"min_width_um": 160, "min_gap_um": 200}
        self.assertEqual(bounds(self.config, thick, 190)[1], "factory_gap")
        self.assertEqual(bounds(self.config, thick, 200), ((160, 280), "candidate"))
        self.assertEqual(bounds(self.config, thick, 640)[1], "pair_envelope")

    def test_factory_symmetry_and_copper(self):
        for stack in self.catalog["stacks"]:
            self.assertAlmostEqual(sum(x["thickness_um"] for x in stack["layers"])/1000, stack["pressed_sum_mm"])
            if stack["inner_copper_oz"] == 2:
                self.assertEqual(stack["copper_um"][1:-1], [61]*4)
                self.assertFalse(stack["actual_inner_70um"])
                self.assertEqual(outer_profile(stack, "F.Cu"), outer_profile(stack, "B.Cu"))

    def test_missing_df_cannot_be_zero_loss(self):
        fake = {"eps_eff": 3, "energy_fractions": {"substrate": .8, "mask": 0},
                "dielectric_energy_fractions": [.3, .5], "z_diff": 85,
                "current_geometry_per_m": {"trace": 1500, "ground": 200}}
        profile = {"dielectrics": [{"df": None, "frequency_ghz": None}]*2}
        rows = loss_rows(fake, profile, self.config)
        for row in rows:
            self.assertIsNone(row["dielectric_db_m"])
            self.assertIsNone(row["total_db_m"])
            self.assertGreater(row["sensitivity"][0]["total_db_m"], row["copper_db_m"])
        self.assertAlmostEqual(rows[-1]["copper_db_m"]/rows[0]["copper_db_m"], math.sqrt(2))
        self.assertAlmostEqual(rows[-1]["k_df_db_m"]/rows[0]["k_df_db_m"], 2)
        profile["dielectrics"] = [{"df": .01, "frequency_ghz": 8}, {"df": .02, "frequency_ghz": 8}]
        known = loss_rows(fake, profile, self.config)
        self.assertIsNotNone(known[0]["total_db_m"])
        self.assertIsNone(known[1]["total_db_m"])
        self.assertAlmostEqual(known[0]["dielectric_db_m"], sum(x*y for x,y in zip(known[0]["layer_k_df_db_m"], [.01,.02])))

    def test_custom_candidates_remain_unconfirmed(self):
        catalog = load_json(ROOT/"research/custom_candidates.json")
        selected, excluded = select_stacks(catalog, self.config)
        self.assertEqual(selected, [])
        selected, excluded = select_stacks(catalog, self.config, allow_proposed=True)
        self.assertGreater(len(selected), 0)
        self.assertTrue(any("outer_dielectric_dk_missing" in s["reasons"] for s in excluded))
        for s in catalog["stacks"]:
            self.assertEqual(s["status"], "proposed_from_factory_packages")
            self.assertEqual(len([l for l in s["layers"] if l["kind"] == "copper"]), 6)
            self.assertAlmostEqual(sum(l["thickness_um"] for l in s["layers"])/1000,s["pressed_sum_mm"])
            self.assertTrue(1.55 <= s["pressed_sum_mm"] <= 1.65)
            for pack in s["component_evidence"].values():
                self.assertGreater(len(pack["sources"]), 0)


class FieldPhysics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Section(w=.23, s=.12, h=.1375, t=.035, er=3.91,
                        mask="none", step=.002, extent=16)
        cls.f = wheeler(field(cls.p))

    def test_energy_and_residual(self):
        self.assertAlmostEqual(sum(self.f["energy_fractions"].values()), 1, places=10)
        self.assertAlmostEqual(sum(self.f["dielectric_energy_fractions"]), self.f["energy_fractions"]["substrate"], places=10)
        self.assertLess(max(self.f["relative_residuals"]), 1e-8)

    def test_equal_dk_split_not_material_change(self):
        split = field(replace(self.p, dielectric_layers=((.0535,3.91),(.084,3.91))))
        self.assertLess(abs(split["z_diff"]-self.f["z_diff"]), .15)
        self.assertAlmostEqual(sum(split["dielectric_energy_fractions"]), split["energy_fractions"]["substrate"], places=9)

    def test_geometric_scaling(self):
        p = self.p
        doubled = replace(p, w=2*p.w, s=2*p.s, h=2*p.h, t=2*p.t,
                          etch=2*p.etch, step=2*p.step,
                          mask_base=2*p.mask_base, mask_coat=2*p.mask_coat)
        f = wheeler(field(doubled), recession_mm=.0002)
        self.assertAlmostEqual(f["z_diff"], self.f["z_diff"], places=8)
        self.assertAlmostEqual(sum(f["current_geometry_per_m"].values())*2,
                               sum(self.f["current_geometry_per_m"].values()), places=5)

    def test_coupling_and_width_directions(self):
        self.assertGreater(solve(replace(self.p, s=.22))["z_diff"], self.f["z_diff"])
        self.assertLess(solve(replace(self.p, w=.28))["z_diff"], self.f["z_diff"])


if __name__ == "__main__":
    unittest.main()
