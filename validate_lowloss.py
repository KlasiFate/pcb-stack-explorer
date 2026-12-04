"""Validate complete sweep and independently refine the best profile of each family."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import json
import hashlib
import multiprocessing
from pathlib import Path
import os
for _key in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']:os.environ[_key]='1'
from lowloss_sweep import losses
from lowloss_report import flatten
from solver.cross_section import Section
from solver.field_loss import field,wheeler

ROOT=Path(__file__).resolve().parent


def refine(args):
    row,profile,config,family=args
    key=hashlib.sha256(json.dumps([row['field']['section'],profile,config,Path(__file__).read_text()],sort_keys=True).encode()).hexdigest()[:20]
    cache=ROOT/'lowloss-results/validation-cache'/f'{key}.json'
    if cache.exists():return {**json.loads(cache.read_text()),'family':family}
    p=Section(**row['field']['section']);base=next(l for l in row['losses'] if l['frequency_ghz']==12.9)
    outputs=[]
    for label,q,recession in [('mesh_1um',replace(p,step=.001),.0001),
                              ('mesh_0_5um',replace(p,step=.0005),.0001),
                              ('domain_32H',replace(p,step=.001,extent=32),.0001),
                              ('recession_0_05um',replace(p,step=.001),.00005),
                              ('rectangular_copper_sensitivity',replace(p,step=.001,etch=0),.0001)]:
        f=wheeler(field(q),recession_mm=recession)
        l=next(l for l in losses(f,profile,config) if l['frequency_ghz']==12.9)
        outputs.append({'variant':label,'z_ohm':f['z_diff'],'delta_z_ohm':f['z_diff']-row['z_diff_ohm'],
                        **l,'delta_total_percent':100*(l['total_db_m']/base['total_db_m']-1)})
    out={'family':family,'w_um':row['w_um'],'s_um':row['s_um'],'base_z':row['z_diff_ohm'],'base_loss':base,'checks':outputs}
    cache.parent.mkdir(parents=True,exist_ok=True)
    cache.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    return out


def run():
    path=ROOT/'lowloss-results';data=json.loads((path/'results.json').read_text());config=data['config']
    sm={s['id']:s for s in data['stacks']};best={};checked=0
    for b in data['bindings']:
        s=sm[b['stack_id']];p=data['profiles'][b['profile_id']]['profile']
        for row in data['profiles'][b['profile_id']]['rows']:
            if row['status']!='ok':continue
            checked+=1
            assert 100<=row['w_um']<=280 and row['s_um']%10==0
            assert row['pair_width_um']<=950.00001
            assert abs(row['z_diff_ohm']-85)<.025
            if s['outer_copper_um']==70:assert row['w_um']>=160 and row['s_um']>=200
            l=next(l for l in row['losses'] if l['frequency_ghz']==12.9)
            if s['family'] not in best or l['total_db_m']<best[s['family']][4]:best[s['family']]=(row,p,config,s['family'],l['total_db_m'])
    context=multiprocessing.get_context('fork' if os.name=='posix' else 'spawn')
    with ProcessPoolExecutor(max_workers=3,mp_context=context) as pool:checks=list(pool.map(refine,[v[:4] for v in best.values()]))
    result={'checked_feasible_stack_geometries':checked,'checks':checks,'interpretation':'Numerical convergence at fixed nominal geometry only; manufacturing/material accuracy is independent.'}
    (path/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    md=['# Проверка low-loss расчёта','',f'Проверены ограничения и попадание в 85 Ω для {checked} сочетаний стек/геометрия.','',
        'В таблице геометрия W/S фиксирована: уточнение сетки не сопровождается повторным подбором ширины. Прямоугольная медь — чувствительность к допущению формы, не проверка сходимости.','',
        '| Семейство | Изменение модели | Z, Ω | ΔZ, Ω | αCu | αd | Σ дБ/м | ΔΣ, % |','|---|---|---:|---:|---:|---:|---:|---:|']
    for c in checks:
        for r in c['checks']:md.append(f'| {c["family"]} | {r["variant"]} | {r["z_ohm"]:.4f} | {r["delta_z_ohm"]:+.4f} | {r["copper_db_m"]:.4f} | {r["dielectric_db_m"]:.4f} | {r["total_db_m"]:.4f} | {r["delta_total_percent"]:+.3f} |')
    md+=['','Модель: quasi-TEM, гладкая медь 20 °C, без маски. Dk/Df типичные; частотная интерполяция и номинальные прессуемые толщины не являются гарантией фабрики. Сходимость FEM не подтверждает доступность стека у JLC.']
    (path/'VALIDATION.md').write_text('\n'.join(md)+'\n');print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':run()
