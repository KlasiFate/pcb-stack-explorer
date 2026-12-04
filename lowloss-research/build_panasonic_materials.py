#!/usr/bin/env python3
"""Build MEGTRON6N/7N nominal material records from verified Panasonic tables.

Offline, standard-library only. Paths resolve relative to this script. Only
panasonic_materials.json is written; no factory catalogue or solver changes.
PP merged glass-style cells were visually checked against PDF pages 5 and 6;
rendered primary tables are saved alongside the original PDFs.
"""
import collections
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
sources = {
    'megtron7n': dict(url='https://industrial.panasonic.com/content/data/EM/PDF/ipcdatasheet_R-5785(N).pdf',
        snapshot='megtron7n.pdf', title='Laminate R-5785(N), Prepreg R-5680(N)',
        document_number='21063027', document_date='2021-06',
        frequency_ghz=[1, 6, 12, 18, 23]),
    'megtron6n': dict(url='https://industrial.panasonic.com/content/data/EM/PDF/CDS_MEGTRON6_R-5775(N)_220401.pdf',
        snapshot='megtron6n.pdf', title='Laminate R-5775(N), Prepreg R-5670(N)',
        document_number='22040130', document_date='2022-04',
        frequency_ghz=[1, 13, 24]),
}
materials = {}
for material_id, name, laminate, prepreg in [
    ('megtron7n', 'Panasonic MEGTRON7(N), Low-Dk glass', 'R-5785(N)', 'R-5680(N)'),
    ('megtron6n', 'Panasonic MEGTRON6(N), Low-Dk glass', 'R-5775(N)', 'R-5670(N)'),
]:
    materials[material_id] = dict(name=name, manufacturer='Panasonic',
        laminate_part=laminate, prepreg_part=prepreg,
        manufacturer_status='Construction-specific nominal thickness and typical electrical tables confirmed',
        source_url=sources[material_id]['url'],
        manufacturer_copper_oz=None, manufacturer_copper_um=None,
        manufacturer_copper_70um_confirmed=False,
        copper_combination_note='The datasheet only reports a peel-strength test with 1 oz H-VLP copper on a 0.750 mm sample. This is not a standard copper offering or proof of 2 oz/70 um availability for any listed construction.',
        copper_test_reference=dict(source_page=2, copper_oz=1, foil_type='H-VLP', sample_thickness_um=750, role='peel strength test condition only'),
        jlc_supply_status='unconfirmed', jlc_full_6l_stack_status='proposed_unconfirmed',
        exact_construction_copper_matrix_confirmed=False,
        same_family_prepreg=True,
        family_version_note='Only the explicitly named N laminate/prepreg pair in this PDF is represented. No K, G, E or newer product-name substitution is assumed.')

components = []

def add(material_id, kind, glass, rc, thickness, dk_values, df_values, *, plies=None, core_type=None, actual_mil=None):
    source = sources[material_id]
    freq = source['frequency_ghz']
    assert len(freq) == len(dk_values) == len(df_values)
    pages = {'dk': 5, 'df': 6} if kind == 'prepreg' else {'dk': 3, 'df': 4}
    component_id = f"{material_id}-{kind}-{glass}-rc{rc:g}-{thickness:g}um"
    row = dict(id=component_id, material_id=material_id, kind=kind,
        part_number=materials[material_id]['prepreg_part' if kind=='prepreg' else 'laminate_part'],
        status='confirmed_material_nominal',
        construction=f'{glass} RC{rc:g}%' if kind=='prepreg' else f'{plies}x{glass}',
        glass_style=glass, glass_plies=plies, resin_content_percent=rc,
        nominal_thickness_um=thickness,
        datasheet_thickness_mm=thickness/1000 if kind=='core' else None,
        datasheet_actual_thickness_mil=actual_mil,
        datasheet_core_type=core_type,
        thickness_source_label='Typical Thickness (um)' if kind=='prepreg' else 'Actual Thickness (mil, mm)',
        thickness_basis='Manufacturer table nominal/typical geometry. No JLC copper-pattern-dependent pressed geometry or finished-board guarantee.',
        confirmed_pressed_thickness_um=None,
        press_test_copper_fill_percent=None, press_test_pressure_psi=None,
        press_test_temperature_c=None, press_test_copper_weight_oz=None,
        frequency_data=[dict(frequency_ghz=f, dk=dk, df=df,
            method='IPC-TM-650 2.5.5.9' if f==1 else ('Balanced-type Circular Disk Resonance Method [IEC 63185 (2020)]' if material_id=='megtron6n' else 'Balanced-Type Circular Disk Resonance Method'))
            for f,dk,df in zip(freq,dk_values,df_values)],
        electrical_values_basis='Typical values; Panasonic expressly states these are not guaranteed values.',
        source_url=source['url'], source_snapshot=source['snapshot'],
        source_page=pages['dk'], source_pages=pages,
        source_page_numbering='PDF page, one-based. Printed folio is PDF page minus one.',
        jlc_supply_status='unconfirmed', jlc_pressed_geometry_status='unconfirmed',
        manufacturer_copper_oz_at_family_level=None,
        manufacturer_copper_70um_confirmed=False,
        exact_construction_copper_matrix_confirmed=False,
        outer_range_3_5_to_8mil_nominal=(kind=='prepreg' and 88.9 <= thickness <= 203.2),
        core_range_300_to_500um=(kind=='core' and 300 <= thickness <= 500),
        core_range_250_to_500um=(kind=='core' and 250 <= thickness <= 500))
    if kind=='prepreg':
        row['glass_group_screenshot_files'] = [f'{material_id}-p5.png', f'{material_id}-p6.png']
    components.append(row)

# MEGTRON7N PP: all 15 rows, exactly retaining the merged glass-style groups.
pp7 = [
    ('1027',77,49,[3.09,3.09,3.08,3.08,3.08]),
    ('1035',72,60,[3.15,3.14,3.14,3.14,3.14]),
    ('1035',75,68,[3.11,3.11,3.11,3.10,3.10]),
    ('1035',77,74,[3.09,3.09,3.09,3.09,3.08]),
    ('1080',66,77,[3.23,3.22,3.21,3.21,3.21]),
    ('1080',70,87,[3.18,3.17,3.16,3.16,3.16]),
    ('1080',74,102,[3.12,3.12,3.12,3.11,3.11]),
    ('1080',77,115,[3.09,3.09,3.08,3.08,3.08]),
    ('1078',66,77,[3.23,3.22,3.21,3.21,3.21]),
    ('1078',70,89,[3.18,3.17,3.16,3.16,3.16]),
    ('1078',74,104,[3.12,3.12,3.12,3.11,3.11]),
    ('1078',77,118,[3.09,3.09,3.08,3.08,3.08]),
    ('3313',56,98,[3.37,3.35,3.35,3.34,3.34]),
    ('3313',59,106,[3.32,3.31,3.30,3.30,3.30]),
    ('2116',58,132,[3.33,3.33,3.33,3.33,3.32]),
]
for glass,rc,t,dk in pp7:
    add('megtron7n','prepreg',glass,rc,t,dk,
        [.001,.002,.002,.002,.003 if glass=='3313' and rc==56 else .002])
for t,glass,plies,core_type,mil in [
    (250,'2116',2,10,9.8),(300,'3313',3,12,11.8),
    (400,'3313',4,16,15.7),(500,'2116',4,20,19.7),
]:
    add('megtron7n','core',glass,55,t,[3.37,3.35,3.35,3.34,3.34],
        [.001,.002,.002,.002,.003],plies=plies,core_type=core_type,actual_mil=mil)
# MEGTRON6N PP: all 11 rows. 2013 is distinct from 3313 used by 7N.
pp6 = [
    ('1035',72,60,[3.20,3.13,3.13]),
    ('1035',75,68,[3.16,3.10,3.10]),
    ('1035',77,74,[3.13,3.08,3.08]),
    ('1078',66,77,[3.26,3.20,3.20]),
    ('1078',70,89,[3.22,3.16,3.16]),
    ('1078',74,104,[3.17,3.11,3.11]),
    ('1078',77,118,[3.13,3.08,3.08]),
    ('2013',56,98,[3.40,3.34,3.34]),
    ('2013',59,106,[3.37,3.29,3.29]),
    ('2116',56,125,[3.40,3.34,3.34]),
    ('2116',58,132,[3.37,3.31,3.31]),
]
for glass,rc,t,dk in pp6:
    add('megtron6n','prepreg',glass,rc,t,dk,[.002,.0037,.0040])
for t,glass,plies,core_type,mil in [
    (250,'2116',2,10,9.8),(300,'2013',3,12,11.8),
    (400,'2013',4,16,15.7),(500,'2116',4,20,19.7),
]:
    add('megtron6n','core',glass,56,t,[3.40,3.34,3.34],[.002,.0037,.0040],
        plies=plies,core_type=core_type,actual_mil=mil)

# These checks catch dropped merged cells, glass swaps and accidental constant-Df use.
assert len(components)==34
assert len({r['id'] for r in components})==34
assert collections.Counter(r['glass_style']for r in components if r['material_id']=='megtron7n' and r['kind']=='prepreg') == {'1027':1,'1035':3,'1080':4,'1078':4,'3313':2,'2116':1}
assert collections.Counter(r['glass_style']for r in components if r['material_id']=='megtron6n' and r['kind']=='prepreg') == {'1035':3,'1078':4,'2013':2,'2116':2}
assert all([p['frequency_ghz'] for p in r['frequency_data']]==sources[r['material_id']]['frequency_ghz'] for r in components)
assert all(r['confirmed_pressed_thickness_um'] is None and r['manufacturer_copper_70um_confirmed'] is False for r in components)
source_rows=[]
for source_id, source in sources.items():
    source_rows.append(dict(id=source_id,**source,
        sha256=hashlib.sha256((root/source['snapshot']).read_bytes()).hexdigest(),
        verified_date='2026-12-04',
        table_pages={'core_dk':3,'core_df':4,'prepreg_dk':5,'prepreg_df':6},
        screenshot_verified_pages=[5,6],
        screenshot_files=[f'{source_id}-p5.png',f'{source_id}-p6.png']))
out=dict(schema_version=1,date='2026-12-04',
    purpose='Construction-specific low-loss N-version Panasonic materials, conditional for copper70 and JLC supply.',
    sources=source_rows,materials=materials,components=components,
    counts={'megtron7n_prepregs':15,'megtron6n_prepregs':11,'core_rows_per_material':4,'all_components':34},
    nominal_illustrations=[],
    status_definitions={'confirmed_material_nominal':'Nominal/typical laminate manufacturer table and frequency-specific values confirmed. No full-stack, selected-foil or JLC availability guarantee.'},
    global_notes=[
        'Physical PDF pages 5 and 6 give all 15 MEGTRON7N and 11 MEGTRON6N prepreg rows. Merged glass-style boundaries were checked visually on both Dk and Df pages.',
        'MEGTRON7N prepreg 1080 RC70 is 87 um; 1078 RC70 is 89 um. Do not merge these distinct cloth styles.',
        'MEGTRON7N prepreg 3313 RC56 Df rises to 0.003 at 23 GHz; all other listed PP remain 0.002 at 23 GHz. Selected 7N core Df also rises to 0.003 at 23 GHz.',
        'MEGTRON6N Df is 0.002 at 1 GHz, 0.0037 at 13 GHz and 0.0040 at 24 GHz for all included core/PP rows. Holding 13 GHz Df constant at 16 GHz is not the tabulated model.',
        'Neither PDF gives a 10 GHz point. Do not create dk_at_10ghz or df_at_10ghz as though tabulated. Any interpolation to 8, 10, 12.9 or 16 GHz is a modelling assumption.',
        'The 1 GHz point uses IPC-TM-650 2.5.5.9; higher-frequency points use a different circular-disk resonance method. Interpolation across methods is not a measured continuous dispersion curve.',
        'Prepreg thickness is labelled Typical Thickness. No copper coverage, foil weight, pressure or temperature is associated with each thickness row; final pressed thickness remains unconfirmed.',
        'Copper peel testing at 1 oz H-VLP is not a copper-weight availability table. These PDFs do not confirm selected 70 um/2 oz foil, foil roughness or a full 6-layer copper70 build.',
        'The existing JLC factory catalogue, Isola material file and solver are not modified.',
    ])
(root/'panasonic_materials.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(out['counts']))
