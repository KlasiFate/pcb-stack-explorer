#!/usr/bin/env python3
"""Extract outer Cu/dielectric-pack/Cu contexts of seven thinner factory stacks.

Run this script with Python 3; paths resolve relative to the script. It reads
jlc-api-20261204.raw.json and writes only additional_factory_components.json.
It neither imports nor writes factory_catalog.json.
"""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
raw_path = root / 'jlc-api-20261204.raw.json'
raw = json.loads(raw_path.read_text())
names = {
    'JLC061212-1080', 'JLC061222-1080', 'JLC061212-1080A',
    'JLC061212-2313', 'JLC061222-2313', 'JLC061022-1080A',
    'JLC061012-1080B',
}
api_url = 'https://cart.jlcpcb.com/api/overseas-shop-cart/v1/shoppingCart/getImpedanceTemplateSettings'
dk_url = 'https://rs.jlcpcb.com/static/image/blog/pcb/nan-ya-plastics-np-155f.png'
rule_url = 'https://jlcpcb.com/blog/how-to-avoid-pitfalls-in-pcb-design'
pp_dk = {'1080': 3.91, '3313': 4.1, '2313': 4.1, '2116': 4.16, '7628': 4.4}

def thickness_um(text):
    return round(float(text.removesuffix('mm')) * 1000, 7)

stacks = []
components = []
for row in raw['data']:
    if row['templateName'] not in names or row['showName'] == 'No requirement':
        continue
    assert row['enableFlag'] and row['stencilLayer'] == 6 and row['insideCuprumThickness'] == 2
    sequence = []
    for block in sorted(row['iaminationList'], key=lambda item: item['sort']):
        content = json.loads(block['content'])
        source = {'source_content_key': block['contentKey'], 'source_sort': block['sort']}
        if block['iaminationType'] == 1:
            sequence.append(dict(kind='copper', name=content['LineLayer'],
                material='Copper', thickness_um=thickness_um(content['LineThickness']), **source))
        elif block['iaminationType'] == 2:
            material = content['preMaterialType']
            sequence.append(dict(kind='prepreg', name='Prepreg', material=material,
                thickness_um=thickness_um(content['preThickness']), dk=pp_dk.get(material.split('*')[0]),
                df=None, frequency_ghz=None, dk_source_url=dk_url if material.split('*')[0] in pp_dk else None,
                dk_note='JLC reference Dk; frequency unspecified' if material.split('*')[0] in pp_dk else 'No Dk value for this glass style in retrieved JLC impedance reference', **source))
        elif block['iaminationType'] == 3:
            for i in range(1, 4):
                sequence.append(dict(kind='core' if i == 2 else 'copper',
                    name=content[f'coreBoardLayer{i}'], material='FR-4 core' if i == 2 else 'Copper',
                    thickness_um=thickness_um(content[f'coreBoardThickness{i}']),
                    remark=content['coreBoardRemark'], **source))
        else:
            raise ValueError(f"Unsupported layer type: {block['iaminationType']}")
    copper_indices = [i for i, layer in enumerate(sequence) if layer['kind'] == 'copper']
    copper = [sequence[i]['thickness_um'] for i in copper_indices]
    assert len(copper) == 6 and copper[1:5] == [61]*4
    total_mm = round(sum(layer['thickness_um'] for layer in sequence)/1000, 9)
    assert abs(total_mm - row['compressionThickness']) < 1e-8
    outer_packages = []
    for side, left, right, gap_index in [
        ('top', copper_indices[0], copper_indices[1], 1),
        ('bottom', copper_indices[-2], copper_indices[-1], 5),
    ]:
        ordered = sequence[left:right+1]
        if side == 'bottom':
            ordered = list(reversed(ordered))
        # Every component is explicitly ordered from outer foil toward inner foil.
        dielectric_layers = ordered[1:-1]
        h_um = round(sum(layer['thickness_um'] for layer in dielectric_layers), 7)
        component = dict(
            id=f"{row['templateName']}-{side}-outer-pack", status='confirmed_component',
            kind='observed_outer_copper_dielectric_pack_inner_copper',
            source_url=api_url, source_snapshot=raw_path.name,
            source_stack_id=row['templateName'], source_record_id=row['impedanceTemplateCode'],
            source_stack_nominal_board_mm=row['stencilPly'], source_enable_flag=row['enableFlag'],
            source_stack_pressed_sum_mm=total_mm, source_gap_index=gap_index, side=side,
            order='outer copper -> dielectric sublayers -> inner copper',
            outer_copper_um=ordered[0]['thickness_um'], inner_copper_um=ordered[-1]['thickness_um'],
            bounding_copper_um=[ordered[0]['thickness_um'], ordered[-1]['thickness_um']],
            pressed_thickness_um=h_um, thinner_than_137_5_um=h_um < 137.5,
            layers=ordered, dielectric_layers=dielectric_layers,
            all_sublayer_dk_known=all(layer['dk'] is not None for layer in dielectric_layers),
            df=None, frequency_ghz=None, material_family='FR-4', low_loss_confirmed=False,
            outer_min_width_um=160 if row['cuprumThickness'] == 2 else 90,
            outer_min_gap_um=200 if row['cuprumThickness'] == 2 else 90,
            outer_rules_source_url=rule_url,
            custom_1_6_stack_status='proposed_unconfirmed',
            availability_scope='Confirmed only in the identified factory stack and original copper/lamination context. Transfer to a different core or 1.6 mm whole stack requires factory pressing and material confirmation.',
        )
        components.append(component)
        outer_packages.append(component['id'])
    stacks.append(dict(id=row['templateName'], status='confirmed_stack',
        enableFlag=row['enableFlag'], source_record_id=row['impedanceTemplateCode'], source_url=api_url,
        nominal_board_mm=row['stencilPly'], pressed_sum_mm=total_mm,
        api_compression_thickness_mm=row['compressionThickness'],
        copper_um=copper, outer_copper_oz=row['cuprumThickness'], inner_copper_oz=row['insideCuprumThickness'],
        outer_component_ids=outer_packages, layers=sequence))
assert {row['id'] for row in stacks} == names
assert len(components) == 14
assert all(component['inner_copper_um'] == 61 for component in components)
minima = {str(cu): min(c['pressed_thickness_um'] for c in components if c['outer_copper_um'] == cu)
          for cu in [35, 70]}
assert minima == {'35': 137.5, '70': 105.5}
out = dict(
    schema_version=1, date='2026-12-04', source_url=api_url,
    source_snapshot=raw_path.name, source_sha256=hashlib.sha256(raw_path.read_bytes()).hexdigest(),
    scope='Seven additional enabled 6-layer nominal 1.0/1.2 mm factory stacks with inner 2 oz (61 um). This file does not extend or modify factory_catalog.json.',
    summary=dict(stack_count=7, outer_component_observation_count=14,
        minimum_h_um_by_outer_copper_um=minima,
        newly_thinner_context='70 um Cu / 1080 86 um / 106 19.5 um / 61 um Cu; H=105.5 um, from JLC061022-1080A',
        new_context_dk_complete=False,
        no_thinner_cu35_context=True,
        confirmed_complete_1_6_mm_custom_stacks=0),
    notes=[
        'A component is the complete outer-Cu/pressed dielectric pack/inner-Cu context; individual plies are not free interchangeable factory components.',
        '106 has no Dk or Df value in the retrieved JLC NP-155F impedance reference, so dk is null. Do not assign 1080 Dk to 106 or claim a complete validated loss model for this new pack.',
        'The raw 2313 material identifier is retained. The JLC calculator guide states that 3313 replaces 2313 with the same thickness and Dk; Dk=4.1 is reference only and frequency unspecified.',
        'Actual inner copper is 61 um, not 70 um. Every candidate made by moving an observed package to a new 1.6 mm build is proposed_unconfirmed as a complete stack.',
    ],
    source_stacks=sorted(stacks, key=lambda row: row['id']),
    components=sorted(components, key=lambda row: row['id']),
)
(root/'additional_factory_components.json').write_text(json.dumps(out, ensure_ascii=False, indent=2)+'\n')
print(json.dumps(out['summary'], ensure_ascii=False))
