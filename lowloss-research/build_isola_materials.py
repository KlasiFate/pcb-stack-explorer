#!/usr/bin/env python3
"""Rebuild sourced Isola nominal material records; no network or solver changes."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
urls = {
    'astra_dkdf': 'https://www.isola-group.com/wp-content/uploads/data-sheets/astra-mt77-laminate-and-prepreg__Dk_Df_Tables.pdf',
    'astra_datasheet': 'https://www.isola-group.com/wp-content/uploads/data-sheets/astra-mt77-laminate-and-prepreg.pdf',
    'astra_processing': 'https://www.isola-group.com/wp-content/uploads/data-sheets/astra-mt77-laminate-and-prepreg_Processing_Guide_new.pdf',
    'itera_dkdf': 'https://www.isola-group.com/wp-content/uploads/data-sheets/i-tera-mt40__Dk_Df_Tables.pdf',
    'itera_datasheet': 'https://www.isola-group.com/wp-content/uploads/data-sheets/i-tera-mt40.pdf',
}
files = {
    'astra_dkdf': 'astra-mt77-dkdf.pdf', 'astra_datasheet': 'astra-mt77-datasheet.pdf',
    'astra_processing': 'astra-mt77-processing-guide.pdf',
    'itera_dkdf': 'itera-mt40-dkdf.pdf', 'itera_datasheet': 'itera-mt40-datasheet.pdf',
}
freqs = [2, 5, 10, 15, 20]
materials = {
    'astra_mt77': dict(name='Isola Astra MT77', manufacturer='Isola',
        manufacturer_status='Laminate and same-family prepreg catalogue confirmed',
        manufacturer_copper_oz=[0.5, 1, 2], manufacturer_copper_um=[18, 35, 70],
        manufacturer_copper_source=urls['astra_datasheet'], manufacturer_copper_source_page=1,
        manufacturer_foil_types=['HVLP (VLP2)', 'embedded resistor foil'],
        hvlp_family_rz_jis_max_um=2.5,
        copper_combination_note='Datasheet separately lists foil types and weights. Exact core thickness/construction/RC with 2 oz HVLP foil is not a published cross-matrix and must be specified and confirmed when ordering.',
        jlc_supply_status='unconfirmed', jlc_full_6l_stack_status='proposed_unconfirmed',
        prepreg_compatibility='Own Astra MT77 prepreg is explicitly offered and its processing guide covers bonding multilayer boards; no third-party bondply substitution is required or assumed.',
        core_glass_style_rc_note='Astra thickness-specific core table does not disclose glass construction or resin content; leave null.',
        dk_method_family_datasheet='IPC-TM-650 2.5.5.5', df_method_family_datasheet='Bereskin Stripline',
        construction_table_revision='D, 2024-05-21', datasheet_footer_date='2026-11-18'),
    'itera_mt40': dict(name='Isola I-Tera MT40', manufacturer='Isola',
        manufacturer_status='Laminate and same-family prepreg catalogue confirmed',
        manufacturer_copper_oz=[0.5, 1, 2], manufacturer_copper_um=[18, 35, 70],
        manufacturer_copper_source=urls['itera_datasheet'], manufacturer_copper_source_page=1,
        manufacturer_foil_types=['HVLP (VLP2)', 'RTF (Reverse Treat Foil)', 'embedded resistor foil'],
        hvlp_family_rz_jis_max_um=2.5,
        copper_combination_note='Datasheet separately lists foil types and weights. Exact core thickness/construction/RC with 2 oz HVLP foil must be specified and confirmed when ordering.',
        jlc_supply_status='unconfirmed', jlc_full_6l_stack_status='proposed_unconfirmed',
        prepreg_compatibility='Own I-Tera MT40 prepreg is explicitly offered for multilayer and hybrid designs. No different resin family is assumed.',
        glass_weave_note='Construction table revision L states all I-Tera MT40 glass is spread weave in both directions.',
        dk_method_family_datasheet='IPC-TM-650 2.5.5.5', df_method_family_datasheet='Bereskin Stripline',
        construction_table_revision='L, 2025-10-24', datasheet_footer_date='2026-11-13'),
}
components = []

def add(material, kind, construction, rc, inch, mm, dk, df, page, source_key, *, availability='manufacturer_catalogued', df_2ghz=None):
    ident = f"{material}-{kind}-{construction or 'core'}-rc{str(rc).replace('.', '_')}-{inch*1000:g}mil"
    row = dict(id=ident, material_id=material, kind=kind,
        status='confirmed_material_nominal', manufacturer_availability=availability,
        jlc_supply_status='unconfirmed', jlc_pressed_geometry_status='unconfirmed',
        construction=construction, glass_style=construction if kind == 'prepreg' else None,
        resin_content_percent=rc, datasheet_thickness_inch=inch, datasheet_thickness_mm=mm,
        nominal_thickness_um=round(mm*1000, 7), exact_inch_conversion_um=round(inch*25400, 7),
        thickness_source_label='Thickness (inch), Thickness (mm)',
        core_thickness_copper_inclusion='not explicitly specified in construction-table heading' if kind=='core' else None,
        thickness_basis='Manufacturer construction-table nominal; printed inch and metric values retained independently. Not a guaranteed JLC pressed ply thickness.',
        confirmed_pressed_thickness_um=None,
        press_test_copper_fill_percent=None, press_test_pressure_psi=None,
        press_test_temperature_c=None, press_test_copper_weight_oz=None,
        dk_at_10ghz=dk, df_at_10ghz=df,
        frequency_ghz=10,
        frequency_data=[dict(frequency_ghz=f, dk=dk, df=df_2ghz if f==2 and df_2ghz is not None else df) for f in freqs],
        electrical_values_basis='Typical manufacturer construction values, not maximum losses or a JLC lot guarantee.',
        source_url=urls[source_key], source_snapshot=files[source_key], source_page=page,
        manufacturer_copper_oz_at_family_level=materials[material]['manufacturer_copper_oz'],
        exact_construction_copper_matrix_confirmed=False,
        outer_range_3_5_to_8mil_nominal=(kind=='prepreg' and 3.5 <= inch*1000 <= 8),
        core_range_300_to_500um=(kind=='core' and 300 <= mm*1000 <= 500))
    if material == 'astra_mt77' and kind == 'core':
        row['glass_style'] = None
        row['construction_note'] = 'Core table gives standard thickness only; glass style and resin content not specified.'
    if material == 'astra_mt77' and kind == 'core' and inch == .020:
        row['metric_rounding_note'] = 'Dk/Df table prints 0.508 mm; product offering summary rounds 20 mil to 0.510 mm. Preserve 0.508 for this construction row.'
    components.append(row)
    return row

# Astra Rev D: selected cores near the requested 300-500 um range.
for inch,mm in [(.0125,.318),(.015,.381),(.020,.508)]:
    add('astra_mt77','core',None,None,inch,mm,3.,.0017,1,'astra_dkdf',availability='Standard; commonly available with best availability per table note')
for glass,rc,inch,mm,dk,df in [
    ('1035',73.,.0025,.064,2.97,.0019), ('1067',72.,.0025,.064,2.98,.0019),
    ('1067',77.,.0032,.081,2.91,.0018), ('1078',70.,.0036,.091,3.01,.0019),
    ('1078',74.,.0042,.107,2.95,.0019),
]: add('astra_mt77','prepreg',glass,rc,inch,mm,dk,df,2,'astra_dkdf')
# I-Tera Rev L: 12, 14, 16, 18 mil cores with exact listed glass construction.
for construction,rc,inch,mm,dk,df,page in [
    ('3x3313',55.,.012,.305,3.55,.0033,1),
    ('2x2116/3313',55.6,.014,.356,3.54,.0032,1),
    ('3x2116',57.,.016,.406,3.50,.0031,1),
    ('2x3313/2x2116',55.7,.018,.457,3.54,.0032,2),
]: add('itera_mt40','core',construction,rc,inch,mm,dk,df,page,'itera_dkdf')
# All 18 currently tabulated I-Tera prepregs; do not revive removed Rev J styles.
for glass,rc,inch,mm,dk,df in [
    ('1067',65.5,.0020,.051,3.30,.0026), ('1035',67.,.0022,.056,3.26,.0025),
    ('1067',69.,.0024,.061,3.22,.0024), ('1067',72.,.0026,.066,3.15,.0022),
    ('1035',73.,.0027,.069,3.12,.0022), ('1067',76.,.0032,.081,3.05,.0020),
    ('1086',65.,.0035,.089,3.31,.0027), ('1080',70.,.0037,.094,3.19,.0024),
    ('1086',68.,.0039,.099,3.24,.0025), ('3313',57.,.0043,.109,3.50,.0031),
    ('1078',73.,.0043,.109,3.12,.0022), ('1086',71.,.0044,.112,3.16,.0023),
    ('1080',75.,.0046,.117,3.08,.0021), ('1078',75.,.0047,.119,3.08,.0021),
    ('3313',61.,.0048,.122,3.41,.0029), ('3313',64.,.0053,.135,3.34,.0027),
    ('2116',59.,.0057,.145,3.45,.0030), ('2116',62.,.0063,.160,3.38,.0029),
]: add('itera_mt40','prepreg',glass,rc,inch,mm,dk,df,3,'itera_dkdf',df_2ghz=.0028 if glass=='2116' and rc==62. else None)

def find(material, kind, thickness, rc=None):
    matches=[r for r in components if r['material_id']==material and r['kind']==kind and r['nominal_thickness_um']==thickness and (rc is None or r['resin_content_percent']==rc)]
    assert len(matches)==1, matches
    return matches[0]

recipes=[]
def recipe(ident, material, outer_pp, core_um, center_pp, outer_cu=35):
    outer=[find(material,'prepreg',h,rc) for h,rc in outer_pp]
    center=[find(material,'prepreg',h,rc) for h,rc in center_pp]
    core=find(material,'core',core_um)
    outer_h=sum(r['nominal_thickness_um'] for r in outer)
    center_h=sum(r['nominal_thickness_um'] for r in center)
    copper=[outer_cu,70,70,70,70,outer_cu]
    total_um=sum(copper)+2*outer_h+2*core_um+center_h
    assert 88.9 <= outer_h <= 203.2
    recipes.append(dict(id=ident,status='proposed_unconfirmed',manufacturer_materials_confirmed=True,
        jlc_supply_status='unconfirmed',jlc_complete_6l_stack_status='unconfirmed',
        material_id=material,copper_um=copper,
        outer_prepreg_component_ids=[r['id']for r in outer],core_component_id=core['id'],
        central_prepreg_component_ids=[r['id']for r in center],
        outer_nominal_sum_um=outer_h,central_nominal_sum_um=center_h,
        nominal_total_mm_excluding_mask=round(total_um/1000,9),
        confirmed_pressed_outer_um=None,confirmed_finished_board_mm=None,
        nominal_sequence='Cu / outer PP recipe / Cu / core / Cu / central PP recipe / Cu / core / Cu / reversed outer PP recipe / Cu',
        note='Core catalogue thicknesses are assumed to describe dielectric in this nominal arithmetic; confirm copper inclusion with material supplier. Arithmetic illustration from catalogue nominals, not an approved stack or guaranteed pressed thickness. Nominal 70 um starting foil is not a finished minimum; no automatic JLC FR4 61 um substitution.'))
recipe('astra-h107-core381-cu35','astra_mt77',[(107,74)],381,[(91,70)]*3)
recipe('astra-h128-core381-cu35','astra_mt77',[(64,73)]*2,381,[(64,73),(81,77),(64,73)])
recipe('astra-h162-core381-cu35','astra_mt77',[(81,77)]*2,381,[(81,77)]*2)
recipe('astra-h192-core318-cu35','astra_mt77',[(64,73)]*3,318,[(107,74)]*2)
recipe('astra-h192-core318-cu70','astra_mt77',[(64,73)]*3,318,[(64,73)]*2,outer_cu=70)
recipe('itera-h119-core457-cu35','itera_mt40',[(119,75)],457,[(99,68)])
recipe('itera-h160-core356-cu35','itera_mt40',[(160,62)],356,[(109,73)]*2)
recipe('itera-h119-core406-cu70','itera_mt40',[(119,75)],406,[(135,64)],outer_cu=70)

sources=[]
for key,url in urls.items():
    path=root/files[key]
    sources.append(dict(id=key,url=url,snapshot=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),retrieved_date='2026-12-04'))
out=dict(schema_version=1,date='2026-12-04',
    purpose='Manufacturer-confirmed low-loss laminate/prepreg nominal components for conditional six-layer ~1.6 mm custom proposals; separate from JLC standard FR4 factory catalogue.',
    status_definitions={'confirmed_material_nominal':'Confirmed in Isola construction/product offering, with quoted electrical frequency. No JLC procurement or pressed-geometry confirmation.','proposed_unconfirmed':'Whole-stack nominal arithmetic or ply combination proposed for engineering review.'},
    sources=sources,materials=materials,components=components,nominal_illustrations=recipes,
    jlc_basis=dict(source_url='https://jlcpcb.com/blog/low-df-materials-high-speed-pcb',
        source_additional_url='https://jlcpcb.com/resources/pcb-design',
        claim='JLC marketing names Isola and Astra MT77 and describes custom dielectric materials.',
        supply_status='unconfirmed',
        missing=['Exact Isola SKU and lot availability','Core/glass/RC and nominal Cu70 combination','Prepreg final pressed thickness for board copper fill','Foil type and roughness for selected copper weight','Full 6-layer stack approval and quotation']),
    processing_limitations=dict(
        prepreg_table_heading='Thickness (inch), Thickness (mm)',
        prepreg_table_pressed_label_present=False,
        prepreg_table_press_conditions_present=False,
        prepreg_copper_fill_condition=None,
        meaning='Table nominals retained exactly; cannot infer final bond-line thickness from free arithmetic or convert manufacturer stock nominal into a JLC pressed guarantee.',
        astra_processing_source_url=urls['astra_processing'],astra_processing_source_page=3,
        astra_pressure_table_rows=[{'condition_as_printed':'<=1 oz, <=18 layers','pressure_psi':[325,375]},{'condition_as_printed':'>1 oz copper, >18 layers','pressure_psi':[350,400]}],
        astra_cure_options=[{'temperature_c':190,'minutes':70},{'temperature_c':200,'minutes':60}],
        astra_resin_flow_window_c=[100,140],astra_heat_ramp_c_per_min=[3,5],
        note='Isola guide gives starting conditions and makes fabricator responsible for adjustments; these conditions are not tied to individual thickness rows or specified copper retention.'),
    global_notes=[
        'Astra own prepreg exists; external bondply compatibility is not needed to form a same-family conditional proposal.',
        'At 8, 12.9, and 16 GHz there is no exact tabulated point. Construction tables show 2/5/10/15/20 GHz; an interpolation or nearest-point use must be labelled as a modelling assumption.',
        'Rz JIS <=2.5 um is a foil family roughness specification, not RMS. It must not be inserted directly as RMS into a conductor-loss correction.',
        'Copper35/70 availability is manufacturer family offering only. No particular construction/RC/foil-weight matrix, JLC stock, pressed thickness, or full stack quote is established.',
        'Printed inch/mm rounding is preserved. Core508um is near but outside the requested strict 300-500um window; do not silently make it 500um.',
        'The solver and factory_catalog.json were not changed by this research.',
    ])
assert len(components)==30
assert len([r for r in components if r['kind']=='core'])==7
assert len([r for r in components if r['kind']=='prepreg'])==23
assert all(r['confirmed_pressed_thickness_um'] is None for r in components)
(root/'isola_materials.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print('Wrote',len(components),'material components and',len(recipes),'conditional nominal illustrations.')
for row in recipes:print(row['id'],row['nominal_total_mm_excluding_mask'])
