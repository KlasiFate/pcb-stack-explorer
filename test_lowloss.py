"""Physical/input contracts specific to low-loss material and stack selection."""
import json
from pathlib import Path
import unittest
from dataclasses import replace

from lowloss_catalog import electrical
from lowloss_report import layers
from lowloss_sweep import profile_for, losses
from solver.cross_section import Section, solve
from solver.field_loss import field, wheeler
from sweep import bounds, section_for

ROOT=Path(__file__).resolve().parent


class Materials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=json.loads((ROOT/'lowloss-research/lowloss_catalog.json').read_text())
        cls.components={c['id']:c for c in cls.catalog['components']}
        cls.config=json.loads((ROOT/'lowloss_config.json').read_text())

    def test_interpolation_is_not_silent_extrapolation(self):
        c={'frequency_data':[{'frequency_ghz':5,'dk':3.1,'df':.002},{'frequency_ghz':15,'dk':3.0,'df':.004}]}
        dk,df,status=electrical(c,10)
        self.assertAlmostEqual(dk,3.05);self.assertAlmostEqual(df,.003);self.assertEqual(status,'linear_interpolation')
        self.assertEqual(electrical(c,20),(3.0,.004,'frozen_15GHz_assumption'))
        self.assertEqual(electrical(c,5)[2],'source_point')

    def test_all_recipes_use_discrete_nominals(self):
        self.assertEqual(len(self.catalog['materials']),6)
        for s in self.catalog['stacks']:
            self.assertFalse(s['jlc_exact_material_and_stack_confirmed'])
            self.assertEqual(s['inner_copper_um'],70)
            oo=self.components[s['outer_component_id']]
            self.assertEqual(s['outer_h_um'],oo['nominal_thickness_um']*s['outer_count'])
            for r in s['recipe_options']:
                core=self.components[r['core_id']];pp=self.components[r['centre_id']]
                self.assertEqual(core['material_id'],s['family']);self.assertEqual(pp['material_id'],s['family'])
                h=2*s['outer_copper_um']+280+2*s['outer_h_um']+2*core['nominal_thickness_um']+r['centre_count']*pp['nominal_thickness_um']
                self.assertAlmostEqual(h,r['total_um']);self.assertTrue(1550<=h<=1650)
            self.assertAlmostEqual(sum(l['thickness'] for l in layers(s,self.components)),s['chosen_recipe']['total_um'])

    def test_rogers_field_uses_bondply_not_core(self):
        s=next(s for s in self.catalog['stacks'] if s['family']=='ro4003c' and s['outer_h_um']==128 and s['outer_copper_um']==35)
        p=profile_for(s,self.components,12.9)
        self.assertAlmostEqual(p['dielectrics'][0]['dk'],3.26)
        self.assertAlmostEqual(p['dielectrics'][0]['df'],.0037)
        self.assertIn('assumption',p['reference_status'])

    def test_copper_loss_scaling_and_dielectric_separation(self):
        s=next(s for s in self.catalog['stacks'] if s['family']=='astra_mt77' and s['outer_copper_um']==35)
        p=profile_for(s,self.components,12.9)
        f=wheeler(field(section_for(p,{**self.config,'mesh_step_um':3},180,150)))
        ll=losses(f,p,self.config)
        a=next(x for x in ll if x['frequency_ghz']==8);b=next(x for x in ll if x['frequency_ghz']==16)
        self.assertAlmostEqual(b['copper_db_m']/a['copper_db_m'],2**.5,places=10)
        self.assertAlmostEqual(b['dielectric_db_m']/a['dielectric_db_m'],2*b['df']/a['df'],places=10)
        for l in ll:self.assertAlmostEqual(l['total_db_m'],l['copper_db_m']+l['dielectric_db_m'])

    def test_vacuum_optimization_matches_full_solve(self):
        p=Section(w=.2,s=.15,h=.1,t=.035,er=3.1,mask='none',step=.003)
        a=solve(p);b=solve(p,vacuum_only=True)
        self.assertAlmostEqual(a['cair_pf_m'],b['cair_pf_m'],places=10)


if __name__=='__main__':unittest.main()
