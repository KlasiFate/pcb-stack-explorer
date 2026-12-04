"""Analysis-only P1-triangle FEM for a symmetric coated microstrip pair.

Coordinates are mm. Odd symmetry: x=0 is zero potential; right trace +1 V,
mirror trace -1 V. Ground below substrate and distant top/right boundary 0 V.
The copper trapezoid is exactly aligned to a transformed structured mesh.
Mask profile: union of a base film and a conformal coat around the trapezoid.
Permittivity at dielectric interfaces is averaged by three triangle samples.
Quasi-static Zdiff=2/(c*sqrt(Codd*Codd_vacuum)). No losses or dispersion.
This is an independent analysis script, not a modification to the calculator.
"""

from dataclasses import dataclass, asdict, replace
import json
import time
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

EPS0 = 8.8541878128e-12
LIGHT_SPEED = 299792458.0


@dataclass(frozen=True)
class Section:
    w: float = 0.16
    s: float = 0.10
    h: float = 0.069
    t: float = 0.035
    er: float = 3.91
    etch: float = 0.01778
    mask_base: float = 0.03048
    mask_coat: float = 0.01524
    mask_er: float = 3.8
    mask: str = 'conformal'
    step: float = 0.002
    extent: float = 12.0
    # (thickness_mm, relative_permittivity), ordered from GND to signal.
    # Empty means a homogeneous substrate with er above.
    dielectric_layers: tuple = ()


def axis(critical, step, max_step):
    points = sorted(set(critical))
    result = []
    for left, right in zip(points[:-1], points[1:]):
        mid = (left + right) / 2
        half = [left]
        spacing = step
        while half[-1] + spacing < mid:
            half.append(half[-1] + spacing)
            spacing = min(spacing * 1.12, max_step)
        if len(half) > 1 and mid - half[-1] < step * 0.25:
            half.pop()
        segment = half + [mid] + [left + right - z for z in reversed(half)]
        result.extend(segment if not result else segment[1:])
    return np.array(result)


def mesh(p):
    a, b = p.s / 2, p.s / 2 + p.w
    xmax, ymax = b + p.extent * p.h, p.h + p.t + p.extent * p.h
    x = axis([0, max(0, a-p.mask_coat), a, b, b+p.mask_coat, xmax], p.step, p.h/4)
    interfaces = []
    height = 0.0
    for thickness, _ in p.dielectric_layers[:-1]:
        height += thickness
        interfaces.append(round(height, 12))
    y = axis([0, *interfaces, p.h, p.h+min(p.t, p.mask_base), p.h+p.t,
              p.h+p.t+p.mask_coat, ymax], p.step, p.h/4)
    xx, yy = np.meshgrid(x, y)
    delta = p.etch / 2 * np.clip((y-p.h)/p.t, 0, 1)
    for row, shift in enumerate(delta):
        xx[row] = np.interp(x, [0, a, b, xmax], [0, a+shift, b-shift, xmax])
    coordinates = np.stack([xx.ravel(), yy.ravel()], axis=1)
    ny, nx = xx.shape
    lower_left = (np.arange(ny-1)[:,None]*nx + np.arange(nx-1)).ravel()
    # Alternating diagonal avoids a persistent directional mesh bias.
    parity = ((np.arange(ny-1)[:,None]+np.arange(nx-1)) % 2).ravel() == 0
    ll = lower_left
    t1 = np.stack([ll, ll+1, ll+nx+1], axis=1)
    t2 = np.stack([ll, ll+nx+1, ll+nx], axis=1)
    t1[~parity] = np.stack([ll[~parity], ll[~parity]+1, ll[~parity]+nx], axis=1)
    t2[~parity] = np.stack([ll[~parity]+1, ll[~parity]+nx+1, ll[~parity]+nx], axis=1)
    triangles = np.concatenate([t1, t2])
    lower = a + p.etch/2 * np.clip((yy-p.h)/p.t,0,1)
    upper = b - p.etch/2 * np.clip((yy-p.h)/p.t,0,1)
    copper = (yy >= p.h-1e-12)&(yy<=p.h+p.t+1e-12)&(xx>=lower-1e-12)&(xx<=upper+1e-12)
    boundary = np.zeros_like(copper)
    boundary[0,:] = boundary[-1,:] = True
    boundary[:,0] = boundary[:,-1] = True
    return coordinates, triangles, copper.ravel(), boundary.ravel()


def permittivity(points, p):
    er = np.ones(points.shape[:-1])
    x, y = points[...,0], points[...,1]
    if p.mask != 'none':
        covered = y <= p.h+p.mask_base
        if p.mask == 'flooded':
            covered = y <= p.h+p.t+p.mask_coat
        elif p.mask == 'conformal':
            a, b, d = p.s/2, p.s/2+p.w, p.etch/2
            vertices = np.array([[a,p.h],[b,p.h],[b-d,p.h+p.t],[a+d,p.h+p.t]])
            distance2 = np.full(x.shape,np.inf)
            for start, end in zip(vertices,np.roll(vertices,-1,axis=0)):
                v = end-start
                fraction = np.clip(np.sum((points-start)*v,axis=-1)/np.dot(v,v),0,1)
                diff = points - (start + fraction[...,None]*v)
                distance2 = np.minimum(distance2,np.sum(diff*diff,axis=-1))
            covered |= distance2 <= p.mask_coat**2
        else:
            raise ValueError(f'Unsupported mask profile {p.mask}')
        er[covered] = p.mask_er
    er[y<p.h] = p.er
    height = 0.0
    for index, (thickness, layer_er) in enumerate(p.dielectric_layers):
        top = p.h if index == len(p.dielectric_layers)-1 else height+thickness
        er[(y >= height) & (y < top)] = layer_er
        height = top
    return er


def solve(p, vacuum_only=False):
    begin = time.monotonic()
    coordinates, triangles, copper, boundary = mesh(p)
    n = len(coordinates)
    xy = coordinates[triangles]
    x, y = xy[:,:,0], xy[:,:,1]
    twice_area = (x[:,1]-x[:,0])*(y[:,2]-y[:,0])-(x[:,2]-x[:,0])*(y[:,1]-y[:,0])
    if np.any(twice_area<=0):
        raise ValueError('Non-positive mesh element area')
    bg = np.stack([y[:,1]-y[:,2],y[:,2]-y[:,0],y[:,0]-y[:,1]],axis=1)
    cg = np.stack([x[:,2]-x[:,1],x[:,0]-x[:,2],x[:,1]-x[:,0]],axis=1)
    local = (bg[:,:,None]*bg[:,None,:]+cg[:,:,None]*cg[:,None,:])/(2*twice_area[:,None,None])
    samples = (xy[:,[0,1,2],:] * 4 + xy[:,[1,2,0],:] + xy[:,[2,0,1],:])/6
    ers = permittivity(samples,p).mean(axis=1)
    rows = np.repeat(triangles,3,axis=1).ravel()
    cols = np.tile(triangles,(1,3)).ravel()
    fixed = copper | boundary
    free = np.flatnonzero(~fixed)
    potential = copper.astype(float)
    caps = []
    residuals = []
    for factor in ([np.ones_like(ers)] if vacuum_only else [ers,np.ones_like(ers)]):
        matrix = coo_matrix(((local*factor[:,None,None]).ravel(),(rows,cols)),shape=(n,n)).tocsr()
        rhs = -(matrix @ potential)[free]
        kfree = matrix[free,:][:,free].tocsc()
        v = potential.copy()
        v[free] = spsolve(kfree,rhs)
        residuals.append(float(np.linalg.norm(kfree@v[free]-rhs)/np.linalg.norm(rhs)))
        caps.append(float(EPS0*(v@(matrix@v))))
    cap, air = (caps[0], caps[0]) if vacuum_only else caps
    return {**asdict(p), 'z_diff': 2/(LIGHT_SPEED*np.sqrt(cap*air)),
            'eps_eff':cap/air,'codd_pf_m':cap*1e12,'cair_pf_m':air*1e12,
            'nodes':n,'elements':len(triangles),'relative_residuals':residuals,
            'elapsed_s':time.monotonic()-begin}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', default='{}')
    args = parser.parse_args()
    print(json.dumps(solve(Section(**json.loads(args.json))),indent=2))
