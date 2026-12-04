"""Low-loss nominal custom-stack sweep. python lowloss_sweep.py --workers 3 --resume"""
import os
for _key in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']:
    os.environ[_key]='1'
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import math
import multiprocessing
from pathlib import Path
import time

from scipy.optimize import brentq
from lowloss_catalog import electrical
from sweep import load_json, write_json, gap_values, bounds, section_for
from solver.cross_section import solve, LIGHT_SPEED
from solver.field_loss import field, wheeler, loss

ROOT=Path(__file__).resolve().parent


def profile_for(stack, lookup, frequency):
    component=lookup[stack['outer_component_id']]
    dk,df,status=electrical(component,frequency)
    cu=stack['outer_copper_um']
    return {'copper_um':cu,'min_width_um':160 if cu==70 else 100,
        'min_gap_um':200 if cu==70 else 100,
        'dielectrics':[{'thickness_um':stack['outer_h_um'],'dk':dk,'df':df,
                       'frequency_ghz':frequency}],
        'electrical_reference_ghz':frequency,'reference_status':status,
        'frequency_data':component['frequency_data'],
        'nominal_h_um':stack['outer_h_um']}


def losses(result,profile,config):
    rows=[]
    for f in config['frequencies_ghz']:
        dk,df,status=electrical(profile,f)
        metal=loss(result,f,df,mask_df=0,rough_um=0,temperature_c=config['temperature_c'])
        rows.append({'frequency_ghz':f,'copper_db_m':metal['copper_db_m'],
            'dielectric_db_m':metal['substrate_db_m'],'total_db_m':metal['total_db_m'],
            'df':df,'source_dk_at_frequency':dk,'df_status':status,
            'field_dk':profile['dielectrics'][0]['dk'],
            'field_basis':'quasi-TEM field fixed at 12.9 GHz interpolated/reference Dk; Df evaluated at each frequency',
            'skin_um':metal['skin_um']})
    return rows


def job(profile,config,path,resume):
    if resume and Path(path).exists():
        old=load_json(path)
        if old.get('complete'):return old
    else:old={'rows':[]}
    done={r['s_um']:r for r in old['rows']}
    rows=[];past=[];cutoff=None;start=time.monotonic()
    target=config['target_ohm']
    # Global maximum-Z corner can reject all excessively thin sections at once.
    minw=max(config['width_min_um'],profile['min_width_um'])
    maxgap=config['pair_width_max_um']-2*minw
    global_max=solve(section_for(profile,config,minw,maxgap))['z_diff']
    for gap in gap_values(config):
        if gap in done:
            row=done[gap];rows.append(row)
            if row['status']=='ok':past.append(row)
            if row.get('minimum_proof'):cutoff=row['minimum_proof']
            continue
        limits,status=bounds(config,profile,gap)
        row={'s_um':gap,'status':status}
        if limits:
            lo,hi=limits;row.update(w_lo_um=lo,w_hi_um=hi)
            if global_max<target:
                row.update(status='impedance_too_low',maximum_proof={'w_um':minw,'s_um':maxgap,'z_ohm':global_max})
            elif cutoff:
                row.update(status='impedance_too_high',minimum_proof=cutoff)
            else:
                memo={}
                def at(w):
                    if w not in memo:memo[w]=solve(section_for(profile,config,w,gap))['z_diff']
                    return memo[w]
                # Continuation accelerates roots; bracketed solver remains fallback.
                width=None
                if past:
                    last=past[-1]; prediction=last['w_um']
                    if len(past)>1:
                        previous=past[-2]
                        prediction+=(gap-last['s_um'])*(last['w_um']-previous['w_um'])/(last['s_um']-previous['s_um'])
                    x=max(lo,min(hi,prediction))
                    for _ in range(3):
                        z=at(x)
                        if abs(z-target)<.008:
                            width=x;break
                        # Local derivative from previous width neighbourhood, never outside bounds.
                        x2=min(hi,x+1) if x+1<=hi else max(lo,x-1)
                        if x2==x:break
                        derivative=(at(x2)-z)/(x2-x)
                        if derivative>=0:break
                        xn=x-(z-target)/derivative
                        if not lo<=xn<=hi:break
                        x=xn
                if width is None:
                    zhi=at(hi);row['z_at_whi_ohm']=zhi
                    if zhi>target:
                        cutoff={'s_um':gap,'w_um':hi,'z_lower_bound_ohm':zhi,
                                'basis':'For fixed cross-section, increasing gap and not increasing Wmax raises odd-mode impedance.'}
                        row.update(status='impedance_too_high',minimum_proof=cutoff)
                    else:
                        zlo=at(lo);row['z_at_wlo_ohm']=zlo
                        if zlo<target:row['status']='impedance_too_low'
                        else:width=brentq(lambda w:at(w)-target,lo,hi,xtol=.01)
                if width is not None:
                    result=wheeler(field(section_for(profile,config,width,gap)))
                    if abs(result['z_diff']-target)>.025:raise ValueError(f'Root target mismatch: {gap}, {result["z_diff"]}')
                    row.update(status='ok',w_um=width,pair_width_um=2*width+gap,z_diff_ohm=result['z_diff'],
                               field=result,losses=losses(result,profile,config))
                    past.append(row)
        rows.append(row)
        write_json(path,{'profile':profile,'rows':rows,'complete':False})
    result={'profile':profile,'rows':rows,'complete':True,'elapsed_s':time.monotonic()-start}
    write_json(path,result);return result


def run(args):
    catalog=load_json(ROOT/'lowloss-research/lowloss_catalog.json')
    config=load_json(ROOT/'lowloss_config.json')
    lookup={c['id']:c for c in catalog['components']}
    stacks=[s for s in catalog['stacks'] if not args.family or s['family'] in args.family]
    profiles={};bindings=[]
    code=''.join((ROOT/p).read_text() for p in ['lowloss_sweep.py','lowloss_catalog.py','solver/cross_section.py','solver/field_loss.py','sweep.py'])
    for stack in stacks:
        p=profile_for(stack,lookup,12.9)
        key=hashlib.sha256(json.dumps([p,config,code],sort_keys=True).encode()).hexdigest()[:20]
        profiles[key]=p;bindings.append({'stack_id':stack['id'],'profile_id':key})
    output=ROOT/args.output;output.mkdir(parents=True,exist_ok=True)
    print(f'{len(stacks)} candidates, {len(profiles)} distinct field profiles',flush=True)
    results={}
    context=multiprocessing.get_context('fork' if os.name=='posix' else 'spawn')
    with ProcessPoolExecutor(max_workers=args.workers,mp_context=context) as pool:
        jobs={pool.submit(job,p,config,output/'cache'/f'{key}.json',args.resume):key for key,p in profiles.items()}
        for future in as_completed(jobs):
            key=jobs[future]
            try:results[key]=future.result()
            except Exception as error:raise RuntimeError(f'Profile {key} failed') from error
            p=profiles[key];valid=sum(r['status']=='ok' for r in results[key]['rows'])
            print(f'{len(results)}/{len(profiles)} H={p["nominal_h_um"]:g} Cu={p["copper_um"]}: {valid} pairs',flush=True)
    data={'generated_utc':datetime.now(timezone.utc).isoformat(),'config':config,'catalog':catalog,
          'stacks':stacks,'bindings':bindings,'profiles':results}
    write_json(output/'results.json',data)
    from lowloss_report import generate
    generate(data,output)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=3);p.add_argument('--resume',action='store_true')
    p.add_argument('--family',action='append',default=[]);p.add_argument('--output',default='lowloss-results')
    run(p.parse_args())
