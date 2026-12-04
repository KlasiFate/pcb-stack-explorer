"""Build conditional JLC low-loss proposals from discrete manufacturer offerings.

No KiCad edits. Nominal material dimensions are NOT JLC pressed dimensions.
Run: python lowloss_catalog.py
"""
from itertools import product
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parent
R = ROOT / 'lowloss-research'
RO4000 = 'https://www.rogerscorp.com/-/media/project/rogerscorp/documents/advanced-electronics-solutions/english/data-sheets/ro4000-laminates-ro4003c-and-ro4350b---data-sheet.pdf'
RO4450 = 'https://www.rogerscorp.com/-/media/project/rogerscorp/documents/advanced-electronics-solutions/english/data-sheets/ro4450t-bondply-data-sheet.pdf'
JLC = 'https://jlcpcb.com/blog/low-df-materials-high-speed-pcb'


def electrical(component, frequency):
    """Linear interpolation within source range; frozen endpoint outside it, tagged."""
    points = sorted(component['frequency_data'], key=lambda p: p['frequency_ghz'])
    for p in points:
        if abs(p['frequency_ghz'] - frequency) < 1e-9:
            return p['dk'], p['df'], 'source_point'
    for a, b in zip(points, points[1:]):
        if a['frequency_ghz'] < frequency < b['frequency_ghz']:
            k = (frequency-a['frequency_ghz'])/(b['frequency_ghz']-a['frequency_ghz'])
            return a['dk']+k*(b['dk']-a['dk']), a['df']+k*(b['df']-a['df']), 'linear_interpolation'
    p = min(points, key=lambda x: abs(x['frequency_ghz']-frequency))
    return p['dk'], p['df'], f"frozen_{p['frequency_ghz']:g}GHz_assumption"


def rogers():
    components, materials = [], {}
    for mid, label, thicknesses, dk, df in [
        ('ro4003c', 'Rogers RO4003C / RO4450T', [203,305,406,508,813],3.55,.0027),
        ('ro4350b', 'Rogers RO4350B / RO4450T', [100,170,250,510,760],3.66,.0037),
    ]:
        materials[mid] = {'name':label, 'jlc_supply_status':'family_named_exact_supply_unconfirmed',
            'copper_note':'RO4000: standard 18/35 µm; other weights by request. 70 µm core cladding requires explicit manufacturer + JLC confirmation.',
            'prepreg_compatibility':'RO4450T explicitly lists compatibility with RO4003C and RO4350B.',
            'source_url':RO4000}
        for h in thicknesses:
            components.append({'id':f'{mid}-core-{h}', 'material_id':mid,'kind':'core',
                'nominal_thickness_um':h,'construction':f'{mid.upper()} {h} µm',
                'frequency_data':[{'frequency_ghz':10,'dk':dk,'df':df}],
                'source_url':RO4000,'source_page':4,'electrical_source_page':3,
                'note':'Design Dk 8–40 GHz, Df measured at 10 GHz. Metric thickness exactly as printed. 4 mil RO4350B process Dk differs; design Dk here is family model.'})
        for h,dk,df,glass,rc in zip([64,76,89,102,114,127,152],
            [3.26,3.23,3.19,3.35,3.29,3.28,3.24],
            [.0037,.0039,.0033,.0042,.0044,.0038,.0044],
            ['106']*3+['1078']*4,[79,82,84,75,77,79,83]):
            components.append({'id':f'{mid}-ro4450t-{h}','material_id':mid,'kind':'prepreg',
                'nominal_thickness_um':h,'construction':f'RO4450T {glass} RC{rc}%',
                'glass_style':glass,'resin_content_percent':rc,
                'frequency_data':[{'frequency_ghz':10,'dk':dk,'df':df}],
                'source_url':RO4450,'source_page':2,'electrical_source_page':3,
                'confirmed_pressed_thickness_um':None})
    return materials, components


def build():
    materials, components = rogers()
    sources = [{'url':RO4000,'snapshot':'ro4000.pdf'}, {'url':RO4450,'snapshot':'ro4450t.pdf'},
               {'url':JLC,'role':'JLC names material families; no exact six-layer recipe/stock confirmation'},
               {'url':'https://jlcpcb.com/resources/pcb-design','role':'general custom multilayer Rogers claim'}]
    for name in ['isola_materials.json','panasonic_materials.json']:
        data=json.loads((R/name).read_text())
        materials.update(data['materials']);components.extend(data['components']);sources.extend(data['sources'])
    lookup={c['id']:c for c in components}
    candidates=[]
    for mid, material in materials.items():
        cores=[c for c in components if c['material_id']==mid and c['kind']=='core']
        pp=[c for c in components if c['material_id']==mid and c['kind']=='prepreg']
        # Enumerated finite family: single/double identical outer plies; triple Astra
        # also covers its unusually thin catalogue. Centre 1–4 identical plies.
        outer=[(c,n) for c in pp for n in ([1,2,3] if mid=='astra_mt77' else [1,2])]
        for (c,n),cu in product(outer,[35,70]):
            recipes=[]
            for core,centre,nc in product(cores,pp,range(1,5)):
                total=2*cu+4*70+2*n*c['nominal_thickness_um']+2*core['nominal_thickness_um']+nc*centre['nominal_thickness_um']
                if 1550<=total<=1650:
                    recipes.append({'core_id':core['id'],'centre_id':centre['id'],'centre_count':nc,'total_um':total})
            if not recipes:continue
            recipes.sort(key=lambda r:(abs(r['total_um']-1600),r['centre_count'],r['core_id'],r['centre_id']))
            identity=f'{mid}/{c["id"]}/{n}/{cu}'
            candidates.append({'id':'LL-'+hashlib.sha256(identity.encode()).hexdigest()[:10],
                'family':mid,'name':material['name'],'outer_component_id':c['id'], 'outer_count':n,
                'outer_copper_um':cu,'inner_copper_um':70,'outer_h_um':n*c['nominal_thickness_um'],
                'chosen_recipe':recipes[0],'recipe_options':recipes,
                'stack_status':'proposed_unconfirmed','thickness_basis':'sum of manufacturer nominal dielectric thicknesses + requested finished copper; not pressed factory guarantee',
                'jlc_exact_material_and_stack_confirmed':False})
    out={'date':'2026-12-04','materials':materials,'components':components,'stacks':candidates,'sources':sources,
        'scope':'Only JLC as prospective fabricator. Manufacturer dimensions; conditional custom builds. Outer 1/2 identical PP plies (+3 Astra); centre 1–4 identical plies; symmetric same-family cores; 1550–1650 µm nominal sum. Not every mixed-glass/hybrid/lamination sequence.',
        'copper_basis':'70 µm internal requested finished/model value, not substitution for the 61 µm in standard JLC FR4 tables. 35/70 µm exterior scenarios; exact finished copper must be agreed.',
        'pressing_note':'Nominal prepreg thickness is not guaranteed after pressing over patterned 70 µm copper. Actual clearance/fill, resin flow and stack balance need JLC engineering approval.'}
    (R/'lowloss_catalog.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print(f'{len(materials)} families, {len(components)} components, {len(candidates)} outer-profile stack candidates, {sum(len(s["recipe_options"]) for s in candidates)} full nominal recipes')
    return out


if __name__=='__main__':build()
