"""Convergence and geometry sensitivity on the actual winning sections."""
from dataclasses import replace
from pathlib import Path
import json

from sweep import ROOT, load_json, write_json, loss_rows
from solver.cross_section import Section
from solver.field_loss import field, wheeler


def main(results_path=ROOT/"results/results.json"):
    data = load_json(results_path)
    output = Path(results_path).parent
    results = []
    for key, profile in data["profiles"].items():
        valid = [r for r in profile["rows"] if r["status"] == "ok"]
        if not valid:
            continue
        best = min(valid, key=lambda x:x["losses"][0]["copper_db_m"])
        p = Section(**best["field"]["section"])
        cases = [("original", p, .0001),
                 ("half_mesh_step", replace(p, step=p.step/2), .0001),
                 ("double_domain", replace(p, extent=p.extent*2), .0001),
                 ("half_recession", p, .00005),
                 ("rectangular_copper_sensitivity", replace(p, etch=0), .0001)]
        for name, section, recession in cases:
            f = best["field"] if name == "original" else wheeler(field(section), recession)
            losses = loss_rows(f, profile["profile"], data["config"])
            results.append({"profile_id": key, "case": name, "w_um": p.w*1000,
                            "s_um": p.s*1000, "cu_um": p.t*1000,
                            "h_um": p.h*1000, "mesh_um": section.step*1000,
                            "extent_h": section.extent, "z_ohm": f["z_diff"],
                            "losses": losses, "nodes": f["nodes"],
                            "max_residual": max(f["relative_residuals"]),
                            "energy_sum": sum(f["energy_fractions"].values())})
            print(key, name, round(f["z_diff"],4), round(losses[0]["copper_db_m"],4), flush=True)
    write_json(output/"validation.json", results)
    lines = ["# Численная проверка", "", "Исходная сетка 1 мкм у границ, расчётная область 16H. W/S фиксированы; при проверке сходимости заново не подбирались.", "",
             "| Cu/H, мкм | W/S, мкм | Проверка | Z, Ω | Медь на 8 ГГц, дБ/м | Kdf на 8 ГГц |",
             "|---|---:|---|---:|---:|---:|"]
    for r in results:
        lines.append(f"| {r['cu_um']:g}/{r['h_um']:g} | {r['w_um']:.2f}/{r['s_um']:g} | {r['case']} | {r['z_ohm']:.4f} | {r['losses'][0]['copper_db_m']:.4f} | {r['losses'][0]['k_df_db_m']:.2f} |")
    dz, dc, dk = [], [], []
    for key in {r["profile_id"] for r in results}:
        group = [r for r in results if r["profile_id"] == key]
        base = next(r for r in group if r["case"] == "original")
        for r in group:
            if r["case"] in ("half_mesh_step", "double_domain", "half_recession"):
                dz.append(abs(r["z_ohm"]-base["z_ohm"]))
                dc.append(abs(r["losses"][0]["copper_db_m"]/base["losses"][0]["copper_db_m"]-1)*100)
                dk.append(abs(r["losses"][0]["k_df_db_m"]/base["losses"][0]["k_df_db_m"]-1)*100)
    lines += ["", f"На {len({r['profile_id'] for r in results})} выбранных сечениях максимальные изменения при перечисленных численных проверках: Z {max(dz):.3f} Ω; потери меди {max(dc):.2f}%; Kdf {max(dk):.2f}%.", "",
              "Строка прямоугольной меди — отдельная чувствительность к форме проводника, не проверка сходимости. Эта форма не подтверждена производством. Численная сходимость не задаёт точность физических свойств материала, Dk/Df и травления."]
    (output/"VALIDATION.md").write_text("\n".join(lines)+"\n")
    if max(dz) > .5 or max(dc) > 3 or max(dk) > 2:
        raise ValueError("Convergence needs review: see results/VALIDATION.md")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT/"results/results.json")
    args = parser.parse_args()
    main(args.results)
