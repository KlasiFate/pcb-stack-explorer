#!/usr/bin/env python3
"""Rebuild factory_catalog.json from the saved public JLC API response.

Run: python3 hardware/pcie-caster/analysis/jlc-stack-sweep-20261204/research/import_factory_catalog.py
Paths resolve relative to this script. Uses only Python's standard library;
no network requests and no changes to PCB files.

The capture date and supplemental published property references describe the
2026-12-04 snapshot. For a later capture, update these metadata and verify the
material references and manufacturing rules before using the output.
"""
import json, hashlib, collections
CAPTURED_AT_UTC = '2026-12-04T06:20:57.749549+00:00'
from pathlib import Path
root=Path(__file__).resolve().parent
raw=root/'jlc-api-20261204.raw.json'
j=json.loads(raw.read_text())
API='https://cart.jlcpcb.com/api/overseas-shop-cart/v1/shoppingCart/getImpedanceTemplateSettings'
IMP='https://jlcpcb.com/impedance'
DK='https://rs.jlcpcb.com/static/image/blog/pcb/nan-ya-plastics-np-155f.png'
GUIDE='https://jlcpcb.com/help/article/user-guide-to-the-jlcpcb-impedance-calculator'
RULE='https://jlcpcb.com/blog/how-to-avoid-pitfalls-in-pcb-design'
CU='https://jlcpcb.com/help/article/jlcpcb-copper-weight'
HF='https://jlcpcb.com/pcb-fabrication/high-frequency-pcb'
core_dk={80:3.99,100:4.36,130:4.17,150:4.36,200:4.36,250:4.23,300:4.41,350:4.36,400:4.36,450:4.36,500:4.48,550:4.41,600:4.36,650:4.36,700:4.53}
pp_dk={'1080':3.91,'3313':4.1,'2313':4.1,'2116':4.16,'7628':4.4}

def um(s):
 return round(float(s.lower().replace('mm','').strip())*1000,7)

def layer(kind,name,mat,t,content_key,remark=None):
 dk = pp_dk.get(mat.split('*')[0]) if kind=='prepreg' else (core_dk.get(t,4.43 if t>700 else None) if kind=='core' else None)
 return dict(kind=kind,name=name,material=mat,thickness_um=t,dk=dk,df=None,frequency_ghz=None,
  dk_basis='JLC NP-155F impedance reference, frequency unspecified; exact material must be selected when ordering' if kind!='copper' else None,
  dk_source_url=DK if kind!='copper' else None,source_content_key=content_key,remark=remark)

stacks=[]
for r in j['data']:
 if not(r['enableFlag'] and r['stencilLayer']==6 and r['showName']!='No requirement' and (r['stencilPly']==1.6 or (r['stencilPly']==2 and r['insideCuprumThickness']==2))): continue
 layers=[]
 for b in sorted(r['iaminationList'],key=lambda x:x['sort']):
  c=json.loads(b['content']); k=b['contentKey'];typ=b['iaminationType']
  if typ==1: layers.append(layer('copper',c['LineLayer'],'Copper',um(c['LineThickness']),k))
  elif typ==2: layers.append(layer('prepreg','Prepreg',c['preMaterialType'],um(c['preThickness']),k))
  elif typ==3:
   for n in range(1,4):
    layers.append(layer('core' if n==2 else 'copper',c[f'coreBoardLayer{n}'],'FR-4 core' if n==2 else 'Copper',um(c[f'coreBoardThickness{n}']),k,c['coreBoardRemark']))
  elif typ==9: layers.append(layer('core',c['lightPlateLayer'],'FR-4 unclad core',um(c['lightPlateThickness']),k,c['lightPlateRemark']))
  else: raise ValueError(f'Unsupported type {typ}')
 copper=[x['thickness_um'] for x in layers if x['kind']=='copper']
 assert len(copper)==6
 gaps=[];s=0
 for l in layers:
  if l['kind']=='copper':
   if s:gaps.append(round(s,7));s=0
  else:s+=l['thickness_um']
 assert len(gaps)==5
 total=round(sum(x['thickness_um'] for x in layers)/1000,9)
 flags=[]
 if abs(total-r['compressionThickness'])>0.00001:flags.append('API compressionThickness disagrees with sum of layer table; preserve both and require clarification')
 if r['stencilPly']!=1.6:flags.append('Reference only: nominal board thickness is not 1.6 mm')
 if total<1.44 and r['stencilPly']==1.6:flags.append('Table sum below nominal 1.6 mm minus 10 percent; mask unspecified; special construction requires thickness confirmation')
 if abs(total-r['stencilPly'])>r['stencilPly']*.1:flags.append('Table sum differs from nominal by more than ten percent; do not silently relabel nominal')
 is70=r['cuprumThickness']==2
 stacks.append(dict(id=r['templateName'],status='confirmed_stack',confirmation_scope='Enabled standard factory construction in public JLC API; no project-specific quotation or material lot guarantee',
  source_url=API,source_page_url=IMP,source_record_id=r['impedanceTemplateCode'],source_snapshot=raw.name,observed_at_utc=CAPTURED_AT_UTC,
  enable_flag=r['enableFlag'],enableFlag=r['enableFlag'],actual_inner_70um=all(x==70 for x in copper[1:5]),excluded_from_main_sweep=r['insideCuprumThickness']!=2,layer_count=6,nominal_board_mm=r['stencilPly'],pressed_sum_mm=total,api_compression_thickness_mm=r['compressionThickness'],
  thickness_basis='Sum of individual copper and dielectric rows, excludes soldermask; not finished-board tolerance guarantee',
  outer_copper_oz=r['cuprumThickness'],inner_copper_oz=r['insideCuprumThickness'],copper_um=copper,dielectric_gaps_um=gaps,
  outer_min_width_um=160 if is70 else 90,outer_min_gap_um=200 if is70 else 90,
  outer_rules_source_url=RULE,outer_rules_conflict='Generic copper guide says 160/160 for all 2 oz FR4; more specific multilayer rule says 160/200, used here conservatively' if is70 else None,
  outer_rules_alternative_source_url=CU if is70 else None,
  material_family='FR-4',material_model='Nan Ya NP-155F impedance reference; not factory material guarantee',low_loss_confirmed=False,
  material_dkdf_frequency_ghz=None,df=None,
  generic_jlc_core_dk=4.6,
  unsupported_plate_brand_tags=r.get('unsupportedPlateBrandTagList',[]),lamination_type=r['laminationType'],layers=layers,flags=flags))
stacks.sort(key=lambda r:(r['nominal_board_mm'],r['inner_copper_oz'],r['outer_copper_oz'],r['id']))
components={}
for stack in stacks:
 layers=stack['layers']; ci=[i for i,l in enumerate(layers) if l['kind']=='copper']
 for gap in range(5):
  left,right=ci[gap],ci[gap+1];seq=layers[left+1:right]
  key=json.dumps([stack['copper_um'][gap:gap+2],[(l['kind'],l['material'],l['thickness_um'])for l in seq]])
  cid='jlc-pack-'+hashlib.sha256(key.encode()).hexdigest()[:12]
  if cid not in components:
   components[cid]=dict(id=cid,status='confirmed_component',kind='dielectric_pack_in_observed_copper_context',material_family='FR-4',
    source_url=API,pressed_thickness_um=round(sum(l['thickness_um']for l in seq),7),bounding_copper_um=stack['copper_um'][gap:gap+2],
    layers=[{k:v for k,v in l.items() if k not in ['source_content_key']} for l in seq],df=None,frequency_ghz=None,
    availability_scope='Observed only in listed factory stacks and copper contexts. Any recombination is proposed_unconfirmed; pressed thickness depends on retained copper and lamination.',observations=[])
  components[cid]['observations'].append(dict(stack_id=stack['id'],record_id=stack['source_record_id'],gap=gap+1,source_content_keys=[l['source_content_key']for l in seq]))
rf=[]
for mat,dk,df in [('RO4350B',3.48,.0037),('ZYF255DA',2.55,.0018),('ZYF265D',2.65,.0019),('ZYF300CA-C',2.94,.0016),('ZYF300CA-P',3.0,.0018)]:
 rf.append(dict(id='jlc-rf-service-'+mat,status='confirmed_component',kind='restricted_two_layer_board_service',material=mat,
  source_url=HF,layer_count=2,copper_oz=1,copper_um=[35,35],pressed_thickness_um=None,
  finished_board_thickness_mm_options=[.65,.9,1.65],thickness_note='Current service page table: finished thickness options, not a confirmed dielectric core thickness or complete multilayer stack. Material-specific combinations must be checked in order UI.',
  dk=dk,df=df,frequency_ghz=10 if mat=='RO4350B' else None,frequency_note='JLC service explicitly specifies Dk at 10 GHz for RO4350B; Df frequency not explicit there. Rogers data sheet establishes RO4350B Df=0.0037 at 10 GHz.' if mat=='RO4350B' else 'JLC does not state property test frequency in the service table.',
  outer_min_width_um=100,outer_min_gap_um=100,multilayer_6l_confirmed=False,inner_2oz_confirmed=False))
rf[0]['df_manufacturer_source_url']='https://www.rogerscorp.com/-/media/project/rogerscorp/documents/advanced-electronics-solutions/english/data-sheets/ro4000-laminates-ro4003c-and-ro4350b---data-sheet.pdf'
proposed=[dict(id='JLC-low-loss-six-layer-enquiry',status='proposed_unconfirmed',kind='requirements_only_not_a_sweepable_stack',
 source_url='https://jlcpcb.com/blog/low-df-materials-high-speed-pcb',source_additional_url='https://jlcpcb.com/resources/pcb-design',
 layer_count=6,target_board_mm=1.6,requested_copper_um=[35,70,70,70,70,35],layers=None,pressed_thickness_um=None,dk=None,df=None,frequency_ghz=None,
 note='JLC marketing pages mention low-Df Shengyi/Panasonic/Rogers/Isola and custom dielectric materials, but no exact low-loss 6-layer construction with internal 2 oz or 70 um, JLC pressed ply schedule or available foil is published in the retrieved factory catalog. Treat as engineering enquiry only; no eligibility for confirmed sweep.')]
out=dict(schema_version=1,date='2026-12-04',scope='All enabled named 6-layer nominal 1.6 mm factory stacks, plus all named nominal 2.0 mm stacks with internal 2 oz for reference.',
 status_definitions={'confirmed_stack':'Complete enabled JLC factory layer sequence from fresh API, without project-specific order approval','confirmed_component':'Observed factory dielectric pack in stated copper context, or a separately restricted factory service; does not confirm recombination','proposed_unconfirmed':'Engineering proposal or requirements with no confirmed factory stack'},
 api_request={'url':API,'method':'POST','body':{},'response_code':j.get('code'),'row_count_all':len(j['data']),'snapshot':raw.name,'sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),'retrieved_date':'2026-12-04'},
 counts={'stacks':len(stacks),'nominal_1_6':sum(s['nominal_board_mm']==1.6 for s in stacks),'inner_2oz_nominal_1_6':sum(s['nominal_board_mm']==1.6 and s['inner_copper_oz']==2 for s in stacks),'nominal_2_inner_2oz_reference':sum(s['nominal_board_mm']==2 for s in stacks),'confirmed_low_loss_6l_inner2oz':0},
 global_notes=['Inner 2 oz is a service designation; use exact API layer thickness 61 um in geometry, not 70 um. Inner 1 oz is 30 um; outer 1 oz is 35 um and outer 2 oz is 70 um.',
 'Factory prepreg values are JLC stackup geometry values, not generic unpressed glass thickness. Recombination changes resin consumption and needs factory confirmation.',
 'Df at 8, 12.9, or 16 GHz is not confirmed for any FR4 stack. All corresponding df fields intentionally null; do not replace with 0.02 as though measured.',
 'NP-155F construction-specific Dk comes from the JLC reference image. Frequency unspecified; generic JLC impedance page core Dk=4.6 is retained separately. Selecting another resin grade does not preserve these values.',
 'The high-frequency service is explicitly 2-layer and 1 oz. Generic multilayer feasibility FAQs or low-Df marketing material do not establish a purchasable 6-layer low-loss 2 oz stack.',
 'Soldermask is not included in raw stack rows. JLC calculator reference uses 15.24 um above copper and 30.48 um above dielectric/in gaps; Dk=3.8, Df and frequency unspecified.',
 'Outer 30 um is not present in the selected factory API. Inner 30 um must not be used as evidence for outer 30 um.'],
 property_references=[dict(material='NP-155F',source_url='https://www.npc.com.tw/j2npc_ext/public/userfiles/prodnews/file/20201016-TPCA_show-poster.pdf',page=4,dk=3.9,df=.013,frequency_ghz=1,resin_content_percent=74,scope='Manufacturer reference only, RC74%. JLC 1080 reference RC67% and 3313 RC57%; cannot assign this Df to those specific pressed packs or extrapolate to 8/12.9/16 GHz.'),dict(material='NP-155FR / NP-155FTL',source_url='https://www.npc.com.tw/j2npc/enus/proddoc/Lead%20Free%20Tg%20155%E2%84%83%20Rigid/NP-155F_Datasheet?docid=F000002126&pdid=F00000212',source_snapshot='nan-ya-np155f-datasheet.pdf',verification='Downloaded official PDF and extracted pages 1 and 2',frequency_ghz=1,df_ranges=[{'variant':'NP-155FR','df_min':.014,'df_max':.016,'sample':'0.062 inch 1/1'},{'variant':'NP-155FTL','df_min':.012,'df_max':.014,'sample':'0.020 inch 1/1','frequency_note':'Original PDF prints Loss Tangent 1GMHz, apparently a typographical error for 1 GHz; do not treat as exact verified GHz data without manufacturer clarification'}],scope='Manufacturer variant/sample reference, not a guarantee of JLC material selection, individual prepreg ply, or GHz extrapolation.')],
 stacks=stacks,components=list(components.values())+rf,proposals=proposed)
for stack in stacks:
 assert len(stack['copper_um']) == 6
 assert len(stack['dielectric_gaps_um']) == 5
 assert abs(stack['pressed_sum_mm']-stack['api_compression_thickness_mm']) < 1e-8
 assert all(row['df'] is None for row in stack['layers'])
 if stack['inner_copper_oz'] == 2:
  assert stack['copper_um'][1:5] == [61]*4
 if stack['outer_copper_oz'] == 2:
  assert stack['outer_min_gap_um'] == 200
(root/'factory_catalog.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(out['counts'], ensure_ascii=False))
print(f"Wrote {root / 'factory_catalog.json'}; geometry and null Df checks passed.")
