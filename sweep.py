#!/usr/bin/env python3
"""Sweep factory outer-layer differential pairs; units in input/output are µm.

CLI: python sweep.py --workers 3 --resume
Factory data is read-only. Nothing in a KiCad project is changed.
"""
from __future__ import annotations

import os
for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_name, "1")

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import math
import multiprocessing
from pathlib import Path
import time

from scipy.optimize import brentq
from solver.cross_section import Section, solve, LIGHT_SPEED
from solver.field_loss import field, wheeler, loss

ROOT = Path(__file__).resolve().parent
MODEL_VERSION = "layered-odd-fem-wheeler-1"


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot load JSON: {path}") from error


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def gap_values(config):
    maximum = math.floor(config["pair_width_max_um"] - 2*config["width_min_um"])
    return range(config["gap_min_um"], maximum + 1, config["gap_step_um"])


def bounds(config, profile, gap):
    if gap < max(config["gap_min_um"], profile["min_gap_um"]):
        return None, "factory_gap"
    lo = max(config["width_min_um"], profile["min_width_um"])
    hi = min(config["width_max_um"], (config["pair_width_max_um"] - gap)/2)
    if hi < lo:
        return None, "pair_envelope"
    return (lo, hi), "candidate"


def outer_profile(stack, side):
    """Return the dielectric sequence GND → trace, preserving individual plies."""
    layers = stack["layers"]
    indices = [i for i, layer in enumerate(layers) if layer["kind"] == "copper"]
    if len(indices) != 6:
        raise ValueError(f"{stack['id']}: expected six copper layers")
    if side == "F.Cu":
        plies = list(reversed(layers[indices[0]+1:indices[1]]))
        copper = layers[indices[0]]["thickness_um"]
    elif side == "B.Cu":
        plies = layers[indices[-2]+1:indices[-1]]
        copper = layers[indices[-1]]["thickness_um"]
    else:
        raise ValueError(f"Unsupported layer {side}")
    for ply in plies:
        if ply["dk"] is None or ply["thickness_um"] <= 0:
            raise ValueError(f"{stack['id']}: dielectric parameters missing")
    return {
        "copper_um": copper,
        "dielectrics": [{key: p.get(key) for key in ("thickness_um", "dk", "df", "frequency_ghz")} for p in plies],
        "min_width_um": stack["outer_min_width_um"],
        "min_gap_um": stack["outer_min_gap_um"],
    }


def select_stacks(catalog, config, requested=(), allow_proposed=False):
    chosen, excluded = [], []
    for stack in catalog["stacks"]:
        reasons = []
        if requested and stack["id"] not in requested:
            continue
        allowed = ("confirmed_stack", "confirmed_custom_stack")
        if allow_proposed:
            allowed += ("proposed_from_factory_packages",)
        if stack["status"] not in allowed:
            reasons.append("not_factory_confirmed")
        if stack["layer_count"] != 6:
            reasons.append("not_six_layers")
        if stack["inner_copper_oz"] < config["inner_copper_min_oz"]:
            reasons.append("inner_copper_below_2oz")
        if any(c not in config["allowed_outer_copper_um"] for c in (stack["copper_um"][0], stack["copper_um"][-1])):
            reasons.append("outer_copper_not_requested")
        thickness = stack["nominal_board_mm"]
        if thickness != config["nominal_board_mm"] and not (config["include_2mm_reference"] and thickness == 2.0):
            reasons.append("board_thickness_not_requested")
        if reasons:
            excluded.append({"stack_id": stack["id"], "reasons": reasons})
        elif any(layer.get("dk") is None for side in ("F.Cu", "B.Cu")
                 for layer in exterior_dielectrics(stack, side)):
            excluded.append({"stack_id": stack["id"], "reasons": ["outer_dielectric_dk_missing"]})
        else:
            chosen.append(stack)
    if requested:
        missing = set(requested) - {s["id"] for s in catalog["stacks"]}
        if missing:
            raise ValueError(f"Unknown stack IDs: {sorted(missing)}")
    return chosen, excluded


def exterior_dielectrics(stack, side):
    layers = stack["layers"]
    indices = [i for i, layer in enumerate(layers) if layer["kind"] == "copper"]
    lo, hi = (indices[0], indices[1]) if side == "F.Cu" else (indices[-2], indices[-1])
    return layers[lo+1:hi]


def section_for(profile, config, width_um, gap_um):
    plies = tuple((p["thickness_um"]/1000, p["dk"]) for p in profile["dielectrics"])
    return Section(w=width_um/1000, s=gap_um/1000,
                   h=sum(p[0] for p in plies), t=profile["copper_um"]/1000,
                   er=plies[0][1], dielectric_layers=plies,
                   etch=config["etch_top_narrowing_per_35um_copper_um"]*profile["copper_um"]/35/1000,
                   mask="none", step=config["mesh_step_um"]/1000,
                   extent=config["mesh_extent_h"])


def loss_rows(result, profile, config):
    """Unknown Df stays unknown; sensitivity totals are never actual totals."""
    rows = []
    for frequency in config["frequencies_ghz"]:
        metal = loss(result, frequency, 0, mask_df=0, rough_um=0,
                     temperature_c=config["temperature_c"])
        beta = 2*math.pi*frequency*1e9/LIGHT_SPEED*math.sqrt(result["eps_eff"])
        coeff = [20/math.log(10)*beta/2*q for q in result["dielectric_energy_fractions"]]
        known = all(p["df"] is not None and p["frequency_ghz"] == frequency for p in profile["dielectrics"])
        dielectric = sum(k*p["df"] for k, p in zip(coeff, profile["dielectrics"])) if known else None
        copper = metal["copper_db_m"]
        rows.append({
            "frequency_ghz": frequency, "copper_db_m": copper,
            "dielectric_db_m": dielectric,
            "total_db_m": copper+dielectric if known else None,
            "df_status": "source_frequency_match" if known else "unknown_at_frequency",
            "k_df_db_m": sum(coeff), "layer_k_df_db_m": coeff,
            "skin_um": metal["skin_um"],
            "sensitivity": [{"assumed_df_all_plies": df, "dielectric_db_m": sum(coeff)*df,
                             "total_db_m": copper+sum(coeff)*df} for df in config["scenario_df"]],
        })
    return rows


def solve_profile(profile, config, cache_path, resume):
    """Sweep every requested S. Finished rows are checkpointed for resumption."""
    start = time.monotonic()
    old = load_json(cache_path) if resume and Path(cache_path).exists() else {"rows": []}
    completed = {r["s_um"]: r for r in old["rows"]}
    rows = []
    target = config["target_ohm"]
    high_bound = None
    for gap in gap_values(config):
        if gap in completed:
            rows.append(completed[gap])
            if completed[gap]["status"] == "impedance_too_high":
                high_bound = completed[gap].get("minimum_proof", high_bound)
            continue
        row = {"s_um": gap}
        limits, status = bounds(config, profile, gap)
        row["status"] = status
        if limits is not None:
            lo, hi = limits
            row.update(w_lo_um=lo, w_hi_um=hi)
            memory = {}

            def at(width):
                if width not in memory:
                    memory[width] = solve(section_for(profile, config, width, gap))["z_diff"]
                return memory[width]

            if high_bound is not None:
                # Increasing S and never increasing Wmax raises odd-mode Z.
                # This is a feasibility bound, not a computed Z for this row.
                row.update(status="impedance_too_high", minimum_proof=high_bound)
                rows.append(row)
                write_json(cache_path, {"profile": profile, "rows": rows, "complete": False})
                continue
            zlo, zhi = at(lo), at(hi)
            row.update(z_at_wlo_ohm=zlo, z_at_whi_ohm=zhi)
            if target < min(zlo, zhi):
                row["status"] = "impedance_too_high"
                high_bound = {"s_um": gap, "w_um": hi, "z_lower_bound_ohm": zhi,
                              "basis": "Zodd rises with increasing S and decreasing W in this fixed cross-section"}
                row["minimum_proof"] = high_bound
            elif target > max(zlo, zhi):
                row["status"] = "impedance_too_low"
            else:
                width = lo if hi == lo else brentq(lambda w: at(w)-target, lo, hi, xtol=0.005)
                result = wheeler(field(section_for(profile, config, width, gap)))
                if abs(result["z_diff"]-target) > config["impedance_fit_tolerance_ohm"]:
                    raise ValueError(f"Root missed target at S={gap}: Z={result['z_diff']}")
                row.update(status="ok", w_um=width, pair_width_um=2*width+gap,
                           z_diff_ohm=result["z_diff"], field=result,
                           losses=loss_rows(result, profile, config))
        rows.append(row)
        write_json(cache_path, {"profile": profile, "rows": rows, "complete": False})
    output = {"profile": profile, "rows": rows, "complete": True,
              "elapsed_this_run_s": time.monotonic()-start}
    write_json(cache_path, output)
    return output


def fingerprint(profile, config):
    code = "".join(p.read_text() for p in (ROOT/"sweep.py", ROOT/"solver/cross_section.py", ROOT/"solver/field_loss.py"))
    payload = json.dumps([MODEL_VERSION, profile, config, code], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:20]


def run(args):
    config, catalog = load_json(args.config), load_json(args.catalog)
    if config["gap_step_um"] <= 0 or config["roughness_um"] != 0 or config["mask"] != "none":
        raise ValueError("Positive S step, smooth copper and no mask required for this study")
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    stacks, excluded = select_stacks(catalog, config, args.stack, args.allow_proposed)
    profiles, bindings = {}, []
    for stack in stacks:
        for side in ("F.Cu", "B.Cu"):
            profile = outer_profile(stack, side)
            key = fingerprint(profile, config)
            profiles[key] = profile
            bindings.append({"stack_id": stack["id"], "side": side, "profile_id": key})
    print(f"{len(stacks)} stacks, {len(profiles)} distinct sections, {len(list(gap_values(config)))} S values", flush=True)
    results = {}
    context = multiprocessing.get_context("fork" if os.name == "posix" else "spawn")
    with ProcessPoolExecutor(max_workers=args.workers, mp_context=context) as pool:
        cache = Path(args.cache_dir) if args.cache_dir else output/"cache"
        jobs = {pool.submit(solve_profile, p, config, cache/(key+".json"), args.resume): key
                for key, p in profiles.items()}
        for job in as_completed(jobs):
            key = jobs[job]
            try:
                result = job.result()
            except Exception as error:
                raise RuntimeError(f"Profile failed: {key}") from error
            results[key] = result
            valid = sum(r["status"] == "ok" for r in result["rows"])
            print(f"{len(results)}/{len(profiles)}: Cu={profiles[key]['copper_um']} H={sum(p['thickness_um'] for p in profiles[key]['dielectrics']):g} µm, {valid} valid rows", flush=True)
    data = {"model_version": MODEL_VERSION, "generated_utc": datetime.now(timezone.utc).isoformat(),
            "study_kind": "proposed_custom" if args.allow_proposed else "factory",
            "config": config, "catalog_path": str(Path(args.catalog).resolve()),
            "catalog_sha256": hashlib.sha256(Path(args.catalog).read_bytes()).hexdigest(),
            "stacks": stacks, "excluded": excluded, "bindings": bindings, "profiles": results}
    write_json(output/"results.json", data)
    from report import generate
    generate(data, output)
    print(f"Done: {output/'review.html'}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default=str(ROOT/"research/factory_catalog.json"))
    parser.add_argument("--config", default=str(ROOT/"config.json"))
    parser.add_argument("--output", default=str(ROOT/"results"))
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--cache-dir", help="Share solved cross-sections between factory and proposed studies")
    parser.add_argument("--allow-proposed", action="store_true", help="Explicitly include unconfirmed assemblies from observed factory packages")
    parser.add_argument("--stack", action="append", default=[])
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    run(args)


if __name__ == "__main__":
    main()
