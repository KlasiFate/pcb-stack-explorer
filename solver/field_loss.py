"""Исследовательская quasi-TEM модель наружной пары; не код калькулятора.

Использует геометрию FEM от 03.12.2026. Считает импеданс, доли энергии
диэлектриков и потери по поверхностному сопротивлению меди из одного поля.
Геометрия в мм; выходные потери в дБ/м. Пара возбуждается Vp=+1, Vn=-1 В.
Шероховатость — отдельный сценарный множитель Hammerstad, не данные фольги.
"""
from dataclasses import asdict, replace
import math
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

from .cross_section import Section, mesh, permittivity, solve, EPS0, LIGHT_SPEED


def field(p):
    coords, tri, copper, boundary = mesh(p)
    xy = coords[tri]
    x, y = xy[:, :, 0], xy[:, :, 1]
    area2 = (x[:, 1]-x[:, 0])*(y[:, 2]-y[:, 0])-(x[:, 2]-x[:, 0])*(y[:, 1]-y[:, 0])
    if np.any(area2 <= 0):
        raise ValueError('Non-positive mesh triangle area')
    b = np.stack([y[:, 1]-y[:, 2], y[:, 2]-y[:, 0], y[:, 0]-y[:, 1]], axis=1)
    c = np.stack([x[:, 2]-x[:, 1], x[:, 0]-x[:, 2], x[:, 1]-x[:, 0]], axis=1)
    local = (b[:, :, None]*b[:, None, :]+c[:, :, None]*c[:, None, :])/(2*area2[:, None, None])
    samples = (xy[:, [0, 1, 2]]*4 + xy[:, [1, 2, 0]] + xy[:, [2, 0, 1]])/6
    er_samples = permittivity(samples, p)
    er_tri = er_samples.mean(axis=1)
    rows = np.repeat(tri, 3, axis=1).ravel()
    cols = np.tile(tri, (1, 3)).ravel()
    free = np.flatnonzero(~(copper | boundary))
    potentials, caps, residuals = [], [], []
    for factor in [er_tri, np.ones_like(er_tri)]:
        matrix = coo_matrix(((local*factor[:, None, None]).ravel(), (rows, cols)),
                            shape=(len(coords), len(coords))).tocsr()
        v = copper.astype(float)
        rhs = -(matrix @ v)[free]
        k = matrix[free, :][:, free].tocsc()
        v[free] = spsolve(k, rhs)
        residuals.append(float(np.linalg.norm(k@v[free]-rhs)/np.linalg.norm(rhs)))
        potentials.append(v)
        caps.append(float(EPS0*(v @ (matrix @ v))))

    cap, cair = caps
    z = 2/(LIGHT_SPEED*np.sqrt(cap*cair))
    grads = []
    for v in potentials:
        grads.append(np.stack([(v[tri]*b).sum(axis=1), (v[tri]*c).sum(axis=1)], axis=1)/area2[:, None])
    energy = EPS0 * area2/2 * (grads[0]**2).sum(axis=1)
    substrate = samples[:, :, 1] < p.h
    mask = (~substrate) & np.isclose(er_samples, p.mask_er) if p.mask != 'none' else np.zeros_like(substrate)
    air = ~(substrate | mask)
    fractions = {name: float(np.sum(energy*(er_samples*selector).mean(axis=1))/cap)
                 for name, selector in [('substrate', substrate), ('mask', mask), ('air', air)]}
    layer_fractions = []
    bottom = 0.0
    for index, (thickness, _) in enumerate(p.dielectric_layers or ((p.h, p.er),)):
        top = p.h if index == len(p.dielectric_layers or ((p.h, p.er),))-1 else bottom+thickness
        selector = (samples[:, :, 1] >= bottom) & (samples[:, :, 1] < top)
        layer_fractions.append(float(np.sum(energy*(er_samples*selector).mean(axis=1))/cap))
        bottom = top

    # Vacuum electric field gives the normalized quasi-TEM surface current:
    # K/I = eps0/Cair * E_air,n. Only physical copper and the ground are integrated.
    # The odd-symmetry boundary x=0 is NOT a metal return conductor.
    surface = {'trace': 0., 'ground': 0.}
    signal_flux = 0.
    for i, j, other in [(0, 1, 2), (1, 2, 0), (2, 0, 1)]:
        signal_edge = copper[tri[:, i]] & copper[tri[:, j]] & ~copper[tri[:, other]]
        ground_edge = np.isclose(y[:, i], 0) & np.isclose(y[:, j], 0) & (y[:, other] > 0)
        edge = xy[:, j]-xy[:, i]
        length = np.linalg.norm(edge, axis=1)
        normal = np.stack([-edge[:, 1], edge[:, 0]], axis=1)/length[:, None]
        en = np.abs((grads[1]*normal).sum(axis=1))
        for name, selector in [('trace', signal_edge), ('ground', ground_edge)]:
            surface[name] += float(np.sum(en[selector]**2 * length[selector])*1000)
        signal_flux += float(np.sum(en[signal_edge]*length[signal_edge]))
    factors = {name: value*(EPS0/cair)**2 for name, value in surface.items()}
    return {'section': asdict(p), 'z_diff': float(z), 'eps_eff': cap/cair,
            'codd_f_m': cap, 'cair_f_m': cair, 'energy_fractions': fractions,
            'dielectric_energy_fractions': layer_fractions,
            'current_geometry_per_m': factors, 'flux_to_energy_charge': signal_flux*EPS0/cair,
            'relative_residuals': residuals, 'nodes': len(coords), 'elements': len(tri)}


def loss(result, frequency_ghz, substrate_df, mask_df=.02, rough_um=0., temperature_c=20.):
    f = frequency_ghz*1e9
    rho = 1.724e-8*(1+.00393*(temperature_c-20))
    rs = math.sqrt(math.pi*f*4*math.pi*1e-7*rho)
    skin = rho/rs
    kr = 1+2/math.pi*math.atan(1.4*(rough_um*1e-6/skin)**2)
    db = 20/math.log(10)
    ac = {name: db*rs*kr*factor/result['z_diff'] for name, factor in result['current_geometry_per_m'].items()}
    beta = 2*math.pi*f/LIGHT_SPEED*math.sqrt(result['eps_eff'])
    ad = db*beta/2*result['energy_fractions']['substrate']*substrate_df
    am = db*beta/2*result['energy_fractions']['mask']*mask_df
    return {'frequency_ghz': frequency_ghz, 'substrate_df': substrate_df,
            'mask_df_assumed': mask_df, 'roughness_rms_um_assumed': rough_um,
            'temperature_c': temperature_c, 'skin_um': skin*1e6,
            'copper_trace_db_m': ac['trace'], 'copper_ground_db_m': ac['ground'],
            'copper_db_m': sum(ac.values()), 'substrate_db_m': ad, 'mask_db_m': am,
            'total_db_m': sum(ac.values())+ad+am}


def wheeler(result, recession_mm=.0001):
    """Потери меди через производную L при отступе всех физических поверхностей.

    Центральная разность +/- 0,1 мкм. Два проводника сжимаются по нормалям,
    земля отступает вниз. Ldiff=2/(c²*Cair_odd); Rdiff=Rs/mu0*dLdiff/dn.
    Это та же quasi-TEM модель. Производная энергии сходится быстрее, чем
    непосредственный интеграл квадрата поля около острых углов трапеции.
    """
    p = Section(**result['section'])
    slope = p.etch/(2*p.t)
    dw = 2*recession_mm*(slope+math.sqrt(1+slope*slope))
    inductances = []
    for sign in [-1, 1]:
        q = replace(p, w=p.w-sign*dw, s=p.s+sign*dw,
                    h=p.h+2*sign*recession_mm, t=p.t-2*sign*recession_mm,
                    etch=p.etch-4*slope*sign*recession_mm)
        r = solve(q, vacuum_only=True)
        inductances.append(2/(LIGHT_SPEED**2*r['cair_pf_m']*1e-12))
    derivative = (inductances[1]-inductances[0])/(2*recession_mm*.001)
    total_factor = derivative/(2*4*math.pi*1e-7)
    ground = result['current_geometry_per_m']['ground']
    if total_factor <= ground:
        raise ValueError('Non-physical inductance derivative')
    return {**result, 'surface_integral_geometry_per_m': result['current_geometry_per_m'],
            'current_geometry_per_m': {'trace': total_factor-ground, 'ground': ground},
            'copper_method': 'FEM Wheeler inductance derivative; ground split from direct surface integral',
            'dLdiff_dn_h_per_m2': derivative, 'recession_mm': recession_mm}
