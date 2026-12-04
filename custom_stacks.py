"""Enumerate symmetric candidate assemblies from observed factory packages.

The COMPLETE pressed outer pack and central pack are retained together with
their copper context. No arbitrary ply thickness, resin replacement or mixing
of copper weights. Full assemblies still require JLC engineering confirmation.
"""
from copy import deepcopy
import hashlib
import itertools
import json

from sweep import ROOT, load_json, write_json


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:10]


def geometry(layers):
    return [(x["kind"], x["material"], x["thickness_um"]) for x in layers]


def packages(stacks):
    packs = {"outer": {}, "core": {}, "center": {}}
    for stack in stacks:
        if stack["inner_copper_oz"] != 2 or stack["copper_um"][1:-1] != [61]*4:
            continue
        layers = stack["layers"]
        c = [i for i,l in enumerate(layers) if l["kind"] == "copper"]
        for kind, a, b in (("outer",c[0],c[1]), ("core",c[1],c[2]), ("center",c[2],c[3])):
            block = deepcopy(layers[a+1:b])
            cu = (layers[a]["thickness_um"], layers[b]["thickness_um"])
            key = digest([cu, geometry(block)])
            if key not in packs[kind]:
                packs[kind][key] = {"id": key, "layers": block, "bounding_copper_um": cu,
                                    "thickness_um": sum(x["thickness_um"] for x in block), "sources": []}
            packs[kind][key]["sources"].append(stack["id"])
    return packs


def main():
    factory = load_json(ROOT/"research/factory_catalog.json")
    additional = load_json(ROOT/"research/additional_factory_components.json")
    stacks = factory["stacks"] + additional["source_stacks"]
    packs = packages(stacks)
    existing = {str(geometry(s["layers"])):s["id"] for s in stacks}
    candidates = []
    for outer, core, center in itertools.product(*(packs[k].values() for k in ("outer", "core", "center"))):
        cu = outer["bounding_copper_um"][0]
        total = 2*cu + 4*61 + 2*outer["thickness_um"] + 2*core["thickness_um"] + center["thickness_um"]
        # A design search window, not a quoted factory manufacturing tolerance.
        if not 1550 <= total <= 1650:
            continue
        layers = []
        def copper(thickness):
            layers.append({"kind":"copper", "name":f"L{1+sum(l['kind']=='copper' for l in layers)}",
                           "material":"Copper", "thickness_um":thickness, "dk":None, "df":None,
                           "frequency_ghz":None})
        copper(cu)
        layers.extend(deepcopy(outer["layers"]))
        copper(61)
        layers.extend(deepcopy(core["layers"]))
        copper(61)
        layers.extend(deepcopy(center["layers"]))
        copper(61)
        layers.extend(deepcopy(list(reversed(core["layers"]))))
        copper(61)
        layers.extend(deepcopy(list(reversed(outer["layers"]))))
        copper(cu)
        if str(geometry(layers)) in existing:
            continue
        for layer in layers:
            for name in ("dk", "df", "frequency_ghz"):
                layer.setdefault(name, None)
        name = "CUSTOM-"+digest([outer["id"],core["id"],center["id"]]).upper()
        candidates.append({
            "id":name, "status":"proposed_from_factory_packages", "layer_count":6,
            "nominal_board_mm":1.6, "pressed_sum_mm":total/1000,
            "outer_copper_oz":cu/35, "inner_copper_oz":2,
            "copper_um":[cu,61,61,61,61,cu], "actual_inner_70um":False,
            "dielectric_gaps_um":[outer["thickness_um"],core["thickness_um"],center["thickness_um"],core["thickness_um"],outer["thickness_um"]],
            "outer_min_width_um":160 if cu==70 else 90,
            "outer_min_gap_um":200 if cu==70 else 90,
            "layers":layers, "material_family":"FR-4", "low_loss_confirmed":False,
            "source_url":factory["stacks"][0]["source_url"],
            "source_record_id":"COMBINATION_NOT_FACTORY_RECORD",
            "component_evidence":{"outer":outer, "core":core, "center":center},
            "flags":["Complete stack unconfirmed; pressed thickness transferred from observed packages, must be checked by JLC",
                     "1.55–1.65 mm is a design search window, not a quoted factory tolerance",
                     "Unknown core Dk does not affect the modeled outer pair shielded by the adjacent solid GND"],
        })
    candidates.sort(key=lambda s:(s["copper_um"][0],s["dielectric_gaps_um"][0],s["pressed_sum_mm"],s["id"]))
    output = {"schema_version":1, "date":"2026-12-04", "study_kind":"proposed_custom",
              "scope":"New symmetric FR4 assemblies from entire observed packages; NOT factory-confirmed complete stacks",
              "search_window_mm":[1.55,1.65], "stacks":candidates, "packages":packs}
    write_json(ROOT/"research/custom_candidates.json",output)
    lines=["# Кастомные кандидаты из заводских пакетов", "",
           "**Полные сборки не подтверждены JLC.** Это варианты для инженерного согласования, а не готовые заводские стеки. Сохраняются целиком наблюдавшиеся пакеты препрега и медь по обе стороны. Прессованная толщина в новой сборке пока предполагается равной исходной.", "",
           "Перебраны все комбинации: одинаковый наружный пакет сверху/снизу + два одинаковых core с Cu61 + один наблюдавшийся центральный пакет между Cu61. Окно суммы 1,55–1,65 мм задано для поиска, не является обещанием допуска завода. Уже существующие полные стеки исключены.", "",
           f"Получено {len(candidates)} новых кандидатов. Low-loss материалов среди подтверждённых пакетов нет. Пакеты с неизвестным наружным Dk попадут в отсев расчёта.", "",
           "| ID | Cu нар., мкм | H, мкм | Core × 2, мкм | Центр, мкм | Сумма, мм | Источник наружного пакета |", "|---|---:|---:|---:|---:|---:|---|"]
    for s in candidates:
        gaps=s["dielectric_gaps_um"]
        lines.append(f"| {s['id']} | {s['copper_um'][0]:g} | {gaps[0]:g} | {gaps[1]:g} | {gaps[2]:g} | {s['pressed_sum_mm']:.3f} | {', '.join(s['component_evidence']['outer']['sources'])} |")
    (ROOT/"research/custom_candidates.md").write_text("\n".join(lines)+"\n")
    print(f"{len(candidates)} unconfirmed custom assemblies; {len(packs['outer'])} outer, {len(packs['core'])} core, {len(packs['center'])} central observed packages")


if __name__ == "__main__":
    main()
