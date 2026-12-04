"""Portable CSV, Markdown and offline HTML report for the factory sweep."""
import csv
import html
import json
from pathlib import Path

STATUS = {
    "ok": "85 Ω найдено", "factory_gap": "Зазор меньше заводского",
    "pair_envelope": "Не помещается в 950 мкм",
    "impedance_too_high": "Z выше 85 Ω даже при Wmax",
    "impedance_too_low": "Z ниже 85 Ω даже при Wmin",
}


def flatten(data):
    stacks = {s["id"]: s for s in data["stacks"]}
    rows = []
    for binding in data["bindings"]:
        stack = stacks[binding["stack_id"]]
        profile = data["profiles"][binding["profile_id"]]
        p = profile["profile"]
        for geometry in profile["rows"]:
            base = {
                "stack": stack["id"], "side": binding["side"],
                "nominal_mm": stack["nominal_board_mm"], "sum_mm": stack["pressed_sum_mm"],
                "cu_outer_um": p["copper_um"], "cu_inner_um": min(stack["copper_um"][1:-1]),
                "actual_inner_70um": min(stack["copper_um"][1:-1]) >= data["config"]["inner_finished_target_um"],
                "h_um": sum(x["thickness_um"] for x in p["dielectrics"]),
                "plies_gnd_to_trace": " + ".join(f"{x['thickness_um']:g} µm / Dk {x['dk']:g}" for x in p["dielectrics"]),
                "w_um": geometry.get("w_um"), "s_um": geometry["s_um"],
                "pair_um": geometry.get("pair_width_um"), "z_ohm": geometry.get("z_diff_ohm"),
                "status": geometry["status"], "profile_id": binding["profile_id"],
            }
            if geometry["status"] == "ok":
                for loss in geometry["losses"]:
                    row = {**base, **{k: loss[k] for k in ("frequency_ghz", "copper_db_m", "dielectric_db_m", "total_db_m", "k_df_db_m", "df_status")}}
                    for scenario in loss["sensitivity"]:
                        df = scenario["assumed_df_all_plies"]
                        row[f"scenario_df_{df:g}_dielectric_db_m"] = scenario["dielectric_db_m"]
                        row[f"scenario_df_{df:g}_total_db_m"] = scenario["total_db_m"]
                    rows.append(row)
            else:
                rows.append(base)
    return rows


def write_csv(path, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def num(value, digits=2):
    return "—" if value is None else f"{value:.{digits}f}"


def summary_markdown(data, rows):
    valid = [r for r in rows if r["status"] == "ok"]
    config = data["config"]
    output = ["# Заводские стеки JLCPCB: 85 Ω и потери", "",
              f"Снимок источников: 2026-12-04. Посчитано {len(data['stacks'])} стеков, {len(data['profiles'])} различных наружных сечений.", "",
              "**Ни один найденный стек не подтверждает одновременно low-loss материал и внутренние ровно 70 мкм.** Ниже — доступные FR-4 услуги inner 2 oz с табличной медью **61 мкм**. Класс 2 мм — отдельная справка, не замена требуемым 1,6 мм.", "",
              "**Df на рабочих частотах неизвестен. Реальные суммарные потери не определены.** Числа для Df=0,010/0,015/0,020 — чувствительность модели при предположении одинакового Df всех наружных препрегов, не свойства этих стеков и не гарантированный диапазон.", "",
              "[Полная интерактивная таблица](review.html) · [Все варианты CSV](all_variants.csv) · [Только найденные 85 Ω](feasible.csv) · [Сырые результаты и поля](results.json) · [Источники](../research/sources.md)", "",
              "W/S указаны по нижнему основанию трапеции после травления. S перебирается через 10 мкм, W подбирается численно; доли микрометра в CSV отражают решение модели, не точность изготовления.", "",
              "| Стек | Класс / сумма, мм | Cu наруж./внутр., мкм | H, мкм | Найденные S, мкм | Пар W/S на сторону |",
              "|---|---:|---:|---:|---:|---:|"]
    for stack in data["stacks"]:
        r = [x for x in valid if x["stack"] == stack["id"] and x["side"] == "F.Cu" and x["frequency_ghz"] == config["frequencies_ghz"][0]]
        srange = f"{min(x['s_um'] for x in r)}–{max(x['s_um'] for x in r)}" if r else "нет"
        output.append(f"| {stack['id']} | {stack['nominal_board_mm']:g} / {stack['pressed_sum_mm']:.3f} | {stack['copper_um'][0]:g} / {min(stack['copper_um'][1:-1]):g} | {stack['dielectric_gaps_um'][0]:g} | {srange} | {len(r)} |")
    for frequency in config["frequencies_ghz"]:
        output += ["", f"## Лучшие варианты по потерям меди на {frequency:g} ГГц", "",
                   "В таблице минимум потерь меди для каждого стека. Минимум полной суммы при выбранном Df может соответствовать другой геометрии; все варианты доступны в HTML/CSV.", "",
                   "| Стек | W/S, мкм | Cu, дБ/м | Kdf, дБ/м на единицу Df | Диэл. при Df=0,015, дБ/м | Сумма при Df=0,015, дБ/м |",
                   "|---|---:|---:|---:|---:|---:|"]
        for stack in data["stacks"]:
            group = [r for r in valid if r["stack"] == stack["id"] and r["side"] == "F.Cu" and r["frequency_ghz"] == frequency]
            if group:
                best = min(group, key=lambda x: x["copper_db_m"])
                output.append(f"| {stack['id']} | {best['w_um']:.1f} / {best['s_um']} | {best['copper_db_m']:.2f} | {best['k_df_db_m']:.1f} | {best['k_df_db_m']*.015:.2f} | {best['copper_db_m']+best['k_df_db_m']*.015:.2f} |")
    output += ["", "## Что входит в модель", "",
               "Наружная симметричная микрополосковая пара над непрерывной ближайшей GND-плоскостью. Для F.Cu это In1.Cu, для B.Cu — In4.Cu. Каждый наружный диэлектрический подслой имеет собственный Dk. Остальные слои экранированы этой GND-плоскостью и не участвуют в локальной 2D-модели.", "",
               "Медь гладкая с конечной проводимостью при 20 °C; skin effect включён. Маски, разъёмов, переходных отверстий, изгибов, неоднородностей и излучения нет. Потери относятся к согласованной однородной линии длиной 1 м; это не полный канал.", "",
               "Dk — справочная модель NP-155F от JLC без указанной частоты. Quasi-TEM решение не учитывает частотную дисперсию Dk и геометрическую дисперсию микрополоски. Сходимость сетки не является верификацией реального материала или производства.", "",
               "Полная послойная структура каждого стека находится в [stackups.md](stackups.md). Отсев остальных сборок — [excluded_stacks.csv](excluded_stacks.csv). Неутверждённые low-loss предложения хранятся отдельно в каталоге и не подменяют заводские варианты."]
    text = "\n".join(output)+"\n"
    if data.get("study_kind") == "proposed_custom":
        text = text.replace("# Заводские стеки JLCPCB: 85 Ω и потери", "# Кастомные кандидаты из пакетов JLCPCB: 85 Ω и потери")
        text = text.replace("\n\nСнимок источников:", "\n\n**ЭТИ ПОЛНЫЕ СБОРКИ НЕ ПОДТВЕРЖДЕНЫ JLC.** Перенесены целые заводские пакеты и core с сохранением контекста меди. Итоговое прессование требует подтверждения. `CUSTOM-…` — наши ID, не коды завода.\n\nСнимок источников:")
        text = text.replace("[Источники](../research/sources.md)", "[Источники](../research/sources.md) · [Составление кандидатов](../research/custom_candidates.md)")
    return text


def stackups_markdown(data):
    output = ["# Полные заводские стеки", "", "Толщины числовых строк меди и диэлектриков из API JLC, без маски. Частота справочных Dk JLC не указана. Df неизвестен."]
    for stack in data["stacks"]:
        output += ["", f"## {stack['id']}", "", f"Класс заказа {stack['nominal_board_mm']:g} мм; сумма {stack['pressed_sum_mm']:.3f} мм. Наружная/внутренняя услуга {stack['outer_copper_oz']:g}/{stack['inner_copper_oz']:g} oz.", "",
                   "| Слой сверху вниз | Материал | Толщина, мкм | Dk | Df |", "|---|---|---:|---:|---:|"]
        for layer in stack["layers"]:
            output.append(f"| {layer['name']} | {layer['material']} | {layer['thickness_um']:g} | {num(layer['dk'])} | — |")
        output += ["", f"[API источник]({stack['source_url']}); код записи `{stack['source_record_id']}`. Снимок и исходные ключи слоёв сохранены в каталоге."]
        if stack["flags"]:
            output += ["", "Примечания: "+"; ".join(map(str, stack["flags"]))]
    text = "\n".join(output)+"\n"
    if data.get("study_kind") == "proposed_custom":
        text = text.replace("# Полные заводские стеки", "# Послойные кастомные кандидаты — полные сборки не подтверждены")
        text = text.replace("Класс заказа ", "Целевой класс ")
        text = text.replace("Толщины числовых строк меди и диэлектриков из API JLC, без маски.", "Толщины перенесены из исходных заводских пакетов. Их сохранение при новой комбинации не подтверждено. Точные исходные стеки и пакеты указаны в research/custom_candidates.json → component_evidence.")
    return text


HTML = r'''<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>JLCPCB · 85 Ω · заводские стеки</title>
<style>
:root{font:15px system-ui;color:#17283b;background:#f3f5f8}body{max-width:1800px;margin:32px auto;padding:0 24px}h1{font-size:30px;margin-bottom:8px}p{line-height:1.55;max-width:1200px}.warning{background:#fff1cf;border-left:5px solid #d79115;padding:16px 20px}.card{background:white;border:1px solid #dce2e9;border-radius:10px;padding:20px;margin:20px 0}.controls{display:flex;flex-wrap:wrap;gap:16px;align-items:end}label{display:grid;gap:5px}select,input{font:inherit;padding:7px;border:1px solid #adbaca;border-radius:5px}a{color:#145c94}.scroll{overflow:auto;max-height:70vh}table{border-collapse:collapse;font-size:13px;width:100%;white-space:nowrap}th,td{text-align:right;padding:8px 10px;border-bottom:1px solid #e0e5eb}th:first-child,td:first-child{text-align:left}th{position:sticky;top:0;background:#e8eef5;cursor:pointer;z-index:1}tbody tr:hover{background:#f1f7fc}.good{color:#087144;background:#e8f6ef}.mid{color:#8b5a06;background:#fff2d5}.bad{color:#923326;background:#ffede9}.muted{color:#617286}.small{font-size:13px}#count{font-weight:600;margin:14px 0}details{margin:14px 0}summary{cursor:pointer}svg{width:100%;height:auto}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}.cards .card{margin:0}.big{font-size:26px;font-weight:650}button{padding:9px 14px;border:0;border-radius:5px;background:#1a507b;color:white;cursor:pointer}footer{margin:30px 0;color:#617286}
</style>
<h1>JLCPCB: геометрия 85 Ω и потери</h1>
<p>Заводские шестислойные сборки · S через 10 мкм · W 100–280 мкм · 2W+S ≤ 950 мкм. Наружная микрополосковая пара над ближайшей сплошной землёй. Без маски и шероховатости.</p>
<div class="warning"><strong>Подтверждённого low-loss 6L/2 oz стека не найдено.</strong> Здесь FR-4 со справочным Dk JLC; внутренняя услуга 2 oz имеет табличную медь <b>61 мкм</b>. Это не выполнение строгого требования 70 мкм.<br><br><strong>Df на 8–16 ГГц неизвестен.</strong> Сумма в цветной колонке — только выбранный сценарий Df. Не характеристика материала и не гарантированный диапазон потерь.</div>
<p class="small"><a href="SUMMARY.md">Выводы</a> · <a href="stackups.md">Полные стеки</a> · <a href="all_variants.csv">CSV</a> · <a href="results.json">JSON и расчётные поля</a> · <a href="../research/sources.md">Источники</a> · <a href="../README.md">Методика и запуск</a></p>
<div class="card controls">
<label>Частота, ГГц<select id="freq"></select></label>
<label>Толщина класса<select id="thickness"><option value="1.6">1,6 мм — основной подбор</option><option value="2">2,0 мм — только сравнение</option><option value="all">Все</option></select></label>
<label>Стек<select id="stack"><option value="all">Все</option></select></label>
<label>Сторона<select id="side"><option>F.Cu</option><option>B.Cu</option><option value="all">Обе</option></select></label>
<label>Df — только чувствительность<select id="df"></select></label>
<label><span>Отсев</span><span><input type="checkbox" id="invalid"> Показывать неподходящие S</span></label>
<button id="download">Скачать выбранные строки CSV</button>
</div>
<div class="cards"><div class="card"><div class="muted">Минимум потерь меди в выборе</div><div class="big" id="bestCu">—</div><div class="small" id="bestCuLabel"></div></div><div class="card"><div class="muted">Минимум суммы при выбранном Df</div><div class="big" id="bestTotal">—</div><div class="small" id="bestTotalLabel"></div></div><div class="card"><div class="muted">Фактические суммарные потери</div><div class="big">Не определены</div><div class="small">Нужны Df точного материала и частотные данные.</div></div></div>
<div class="card"><div id="count"></div><p class="small">Клик по заголовку сортирует. Kdf — коэффициент: αдиэл = Kdf × Df. Цвет суммы: ≤12 / 12–20 / &gt;20 дБ/м, только визуальное сравнение с ориентиром 12 дБ/м, без оценки соответствия PCIe/NVLink.</p><div class="scroll"><table><thead><tr id="head"></tr></thead><tbody id="body"></tbody></table></div></div>
<div class="card"><h2>Потери меди и сценарий диэлектрика</h2><p class="small">Каждая точка — допустимая пара W/S выбранных стеков. Ось X — ширина W. Синий: медь; оранжевый: медь + выбранный Df. Масштаб Y начинается с нуля.</p><svg id="plot" viewBox="0 0 1100 360" role="img" aria-label="Потери в зависимости от ширины дорожки"></svg></div>
<details class="card"><summary>Ограничения и смысл расчёта</summary>
<p>2D FEM в нечётном режиме даёт Codd и Codd,air. Zdiff=2/(c√(Codd·Codd,air)). Медь: поверхностное сопротивление с skin effect и метод приращения индуктивности Wheeler. Диэлектрик: доля электрической энергии каждого препрега × его Df. Частотная дисперсия не моделируется.</p>
<p>У наружной Cu70 применены консервативные заводские ограничения W≥160 и S≥200 мкм. S=100–190 сохранены как отсев. Указанная точность подбора Z не является допуском изготовления. Толщина строки — сумма без маски, она может отличаться от класса заказа.</p>
<p>Модель трапеции предполагает сужение верха на 17,78 мкм на каждые 35 мкм меди. Это допущение модели, не подтверждённое сечение конкретного заказа JLC. Ширина W измеряется по низу. Нет разъёмов, переходных отверстий, изгибов, маски, шероховатости, потерь излучения или преобразования мод.</p>
<p>Разные стеки могут иметь одинаковые наружные сечения — их локальный импеданс и потери совпадают. Внутренние слои за непрерывной ближайшей землёй здесь не меняют результат. Все послойные данные и исходные ответы завода сохранены рядом с программой.</p></details>
<footer>Исследовательская модель для сравнения конструкций. Дата источников 2026-12-04. Плата KiCad и существующий калькулятор не изменялись.</footer>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent), $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(x,n=2)=>x==null?'—':Number(x).toFixed(n);
for(const f of D.frequencies){let o=new Option(f,f);$('freq').add(o)}$('freq').value=D.frequencies.includes(12.9)?'12.9':String(D.frequencies[0]);
for(const s of D.stacks)$('stack').add(new Option(s,s));
for(const f of D.scenario_df)$('df').add(new Option(f.toFixed(3),f));$('df').value=String(D.scenario_df.includes(.015)?.015:D.scenario_df[0]);
let sortKey='total_scenario',direction=1,selected=[];
const columns=[['stack','Стек'],['side','Слой'],['sum_mm','Сумма, мм'],['cu_outer_um','Cu, мкм'],['h_um','H, мкм'],['w_um','W, мкм'],['s_um','S, мкм'],['pair_um','2W+S, мкм'],['z_ohm','Zdiff, Ω'],['copper_db_m','Cu, дБ/м'],['k_df_db_m','Kdf'],['dielectric_scenario','Диэл.*, дБ/м'],['total_scenario','Сумма*, дБ/м'],['status','Статус']];
$('head').innerHTML=columns.map(([k,t])=>`<th data-key="${k}">${t}</th>`).join('');
$('head').addEventListener('click',e=>{let k=e.target.dataset.key;if(!k)return;direction=k===sortKey?-direction:1;sortKey=k;render()});
function render(){const freq=+$('freq').value,df=+$('df').value;
 selected=D.rows.filter(r=>($('stack').value==='all'||r.stack===$('stack').value)&&($('side').value==='all'||r.side===$('side').value)&&($('thickness').value==='all'||r.nominal_mm===+$('thickness').value)&&(r.status==='ok'?r.frequency_ghz===freq:$('invalid').checked)).map(r=>({...r,dielectric_scenario:r.k_df_db_m==null?null:r.k_df_db_m*df,total_scenario:r.k_df_db_m==null?null:r.copper_db_m+r.k_df_db_m*df}));
 selected.sort((a,b)=>{let x=a[sortKey],y=b[sortKey];if(x==null)return y==null?0:1;if(y==null)return -1;return direction*(typeof x==='number'?x-y:String(x).localeCompare(String(y)))});
 const valid=selected.filter(r=>r.status==='ok');$('count').textContent=`${valid.length} допустимых геометрий · ${selected.length-valid.length} строк отсева · ${freq} ГГц · Df=${df}`;
 $('body').innerHTML=selected.map(r=>`<tr title="${esc(r.plies_gnd_to_trace)}">`+columns.map(([k])=>{let v=r[k];if(k==='status')v=D.status[v];else if(typeof v==='number')v=fmt(v,['sum_mm'].includes(k)?3:['w_um','s_um','pair_um','h_um','k_df_db_m'].includes(k)?1:2);return `<td class="${k==='total_scenario'&&r[k]!=null?(r[k]<=12?'good':r[k]<=20?'mid':'bad'):''}">${v==null?'—':esc(v)}</td>`}).join('')+'</tr>').join('');
 for(const [key,id,label] of [['copper_db_m','bestCu','bestCuLabel'],['total_scenario','bestTotal','bestTotalLabel']]){let best=valid.reduce((a,b)=>!a||b[key]<a[key]?b:a,null);$(id).textContent=best?fmt(best[key])+' дБ/м':'Нет решений';$(label).textContent=best?`${best.stack} · W/S ${fmt(best.w_um,1)}/${best.s_um} мкм`:''}
 draw(valid);
}
function draw(rows){const w=1100,h=360,l=70,r=25,t=20,b=50,x=v=>l+(v-100)/180*(w-l-r),max=Math.max(10,...rows.map(v=>v.total_scenario))*1.12,y=v=>h-b-v/max*(h-t-b);let s='';
 for(let i=0;i<=5;i++){let v=i*max/5;s+=`<line x1="${l}" x2="${w-r}" y1="${y(v)}" y2="${y(v)}" stroke="#dce4ec"/><text x="${l-10}" y="${y(v)+4}" text-anchor="end" font-size="12">${v.toFixed(1)}</text>`}
 for(let v=100;v<=280;v+=20)s+=`<text x="${x(v)}" y="${h-b+22}" text-anchor="middle" font-size="12">${v}</text>`;
 s+=`<text x="${w/2}" y="${h-5}" text-anchor="middle">W, мкм</text><text x="15" y="20">дБ/м</text>`;
 for(const row of rows)for(const [k,c] of [['copper_db_m','#166aab'],['total_scenario','#d36a13']])s+=`<circle cx="${x(row.w_um)}" cy="${y(row[k])}" r="3" opacity=".55" fill="${c}"><title>${esc(row.stack)} W/S=${fmt(row.w_um,1)}/${row.s_um}, ${fmt(row[k])} дБ/м</title></circle>`;
 $('plot').innerHTML=s;
}
for(const id of ['freq','thickness','stack','side','df','invalid'])$(id).addEventListener('change',render);
$('download').addEventListener('click',()=>{let cols=[...new Set(selected.flatMap(Object.keys))],q=x=>'"'+String(x??'').replaceAll('"','""')+'"',csv='\ufeff'+[cols.map(q).join(','),...selected.map(r=>cols.map(k=>q(r[k])).join(','))].join('\r\n'),url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='jlc-selected-variants.csv';a.click();URL.revokeObjectURL(url)});
render();
</script></html>'''


def generate(data, output):
    output = Path(output)
    rows = flatten(data)
    write_csv(output/"all_variants.csv", rows)
    write_csv(output/"feasible.csv", [r for r in rows if r["status"] == "ok"])
    write_csv(output/"excluded_stacks.csv", data["excluded"])
    (output/"SUMMARY.md").write_text(summary_markdown(data, rows), encoding="utf-8")
    (output/"stackups.md").write_text(stackups_markdown(data), encoding="utf-8")
    payload = {"rows": rows, "stacks": [s["id"] for s in data["stacks"]],
               "frequencies": data["config"]["frequencies_ghz"],
               "scenario_df": data["config"]["scenario_df"], "status": STATUS}
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    page = HTML.replace("__DATA__", encoded)
    if data.get("study_kind") == "proposed_custom":
        page = page.replace("JLCPCB: геометрия 85 Ω и потери", "Кастомные кандидаты: геометрия 85 Ω и потери")
        page = page.replace("Заводские шестислойные сборки", "НЕПОДТВЕРЖДЁННЫЕ полные сборки из заводских пакетов")
        page = page.replace('<div class="warning">', '<div class="warning"><strong>CUSTOM-… — наши кандидаты, не заводские коды. Полная сборка и итоговое прессование требуют подтверждения JLC.</strong> Сохранены исходные Cu/пакет/Cu и заводские core. <a href="../research/custom_candidates.md">Составление кандидатов</a>.<br><br>', 1)
    (output/"review.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    generate(json.loads(args.results.read_text()), args.results.parent)
