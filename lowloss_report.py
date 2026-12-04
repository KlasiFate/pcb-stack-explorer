"""Offline HTML/CSV/Markdown report for calculated low-loss custom candidates."""
import csv
import json
from pathlib import Path
from lowloss_catalog import electrical

TEMPLATE = r'''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>JLC: low-loss, 6 слоёв — 85 Ω</title><style>
:root{color-scheme:dark;font:15px/1.5 system-ui;background:#101821;color:#e5edf5}body{max-width:1550px;margin:auto;padding:28px}h1{font-size:30px;margin:6px 0}h2{font-size:21px;margin-top:30px}a{color:#7ed9f4}small,.muted{color:#aab8c7}.box{padding:18px;border:1px solid #354658;border-radius:10px;background:#172330;margin:18px 0}.notice{border-left:4px solid #e8b764}.controls{display:flex;flex-wrap:wrap;gap:14px;align-items:end}label{display:flex;flex-direction:column;gap:5px}input,select,button{background:#203143;border:1px solid #52687d;color:inherit;padding:9px;border-radius:5px}button{cursor:pointer}table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}th,td{text-align:right;border-bottom:1px solid #344250;padding:8px;white-space:nowrap}th:first-child,td:first-child{text-align:left}th{background:#1b2b3a;position:sticky;top:0}tr:hover{background:#243444}.scroll{overflow:auto;max-height:620px}.excellent{color:#92dcff}.good{color:#7ee6ad}.fair{color:#ffd27f}.poor{color:#ff9797}.pill{padding:3px 8px;border:1px solid currentColor;border-radius:10px;margin-right:8px}.metrics{display:flex;gap:25px;flex-wrap:wrap}.metrics strong{font-size:25px;display:block}svg{width:100%;height:auto;background:#111e2a}code{color:#a9deee}#detail{scroll-margin-top:15px}p{max-width:1200px}.sources{font-size:13px;overflow-wrap:anywhere}summary{cursor:pointer}td button{padding:3px 7px;font-size:12px}.wrap{white-space:normal;text-align:left}a:focus,button:focus,input:focus,select:focus{outline:2px solid #7ed9f4}
.sort-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.sort-level{display:flex;flex-direction:column;gap:8px}.sort-level select{width:100%;min-width:0}.sort-title{display:flex;align-items:center;justify-content:space-between;gap:15px;margin-bottom:16px}.sort-title h2{margin:0}.sort-round{background:#21384a}#variants{scroll-margin-top:15px}#sort-status{margin-bottom:0}th button{border:0;background:transparent;padding:4px;color:#c3eaff;font:inherit;font-weight:650}th button:hover{background:#36536c;color:white}th button.active{color:#7ee6ad}th button span{display:inline-block;min-width:22px;margin-left:4px}.sort-hint{color:#aab8c7;font-weight:400}.variant-row{cursor:pointer}.variant-row.selected{background:#234e61;box-shadow:inset 4px 0 #7ed9f4}.variant-row:focus{outline:2px solid #7ed9f4;outline-offset:-2px}svg circle{cursor:pointer}svg circle:hover{opacity:1;stroke:white;stroke-width:2}#detail[hidden]{display:none}.table-tools{display:flex;gap:16px;flex-wrap:wrap;align-items:center}.table-tools p{margin:4px 0}#main-scroll{max-height:72vh}#table-status{color:#7ee6ad}.runtime-warning{padding:15px;border:1px solid #e8b764;background:#302819;border-radius:8px}@media(max-width:850px){.sort-grid{grid-template-columns:1fr}.sort-title{align-items:flex-start}body{padding:16px}}
</style><h1>Low-loss стеки для JLCPCB</h1><p>6 слоёв · около 1,6 мм · внутренняя медь 70 мкм · наружная 35/70 мкм · дифференциальная пара 85 Ω</p>
<div class="box notice"><b>Это кандидаты для согласования кастомного заказа JLC, а не утверждённые заводом стеки.</b> Материалы, дискретные толщины и Dk/Df взяты у производителей. JLC упоминает эти семейства; закупка конкретных марок, медь и прессованная толщина каждой сборки пока не подтверждены. Препреги не заменены обычным FR-4. Ценник на такую сборку — по запросу, подтверждённой котировки нет.</div>
<div class="metrics" id="metrics"></div>
<p>Идеальная гладкость меди, без маски. Скин-эффект и конечная проводимость включены. Цвет сравнивает <b>погонные потери однородной линии</b> с ориентиром 12 дБ/м; это не критерий прохождения PCIe/NVLink.</p>
<div><span class="pill excellent">≤10 отлично</span><span class="pill good">≤12 цель</span><span class="pill fair">≤16 выше цели</span><span class="pill poor">&gt;16 далеко</span></div>
<p id="startup" class="runtime-warning">Загрузка интерактивной таблицы… Если сообщение остаётся, открой этот HTML-файл в обычном браузере Chrome или Edge: предпросмотр может блокировать JavaScript.</p><noscript><p class="runtime-warning">JavaScript отключён. Открой HTML-файл в браузере с разрешённым JavaScript.</p></noscript>
<div class="box controls"><label>Частота, ГГц<select id="freq"><option>8</option><option>10</option><option selected>12.9</option><option>16</option></select></label><label>Материал<select id="family"><option value="">Все</option></select></label><label>Наружная медь, мкм<select id="cu"><option value="">Любая</option><option>35</option><option>70</option></select></label><label>Потери ≤, дБ/м<input id="limit" type="number" step="0.5" placeholder="Без ограничения"></label><label>Стек / конструкция<input id="search" placeholder="Astra, 1078, LL-…"></label><button id="csv">CSV выбранных строк</button><a href="#variants">Ко всем вариантам ↓</a></div>
<div class="box"><div class="sort-title"><h2>Порядок строк в полной таблице</h2><button id="reset-sort">Потери → ширина</button></div><div class="sort-grid">
<div class="sort-level"><label>1. Сначала по<select id="sort1"></select></label><label>Направление<select id="dir1"><option value="asc">По возрастанию ↑</option><option value="desc">По убыванию ↓</option></select></label></div>
<div class="sort-level"><label>2. При равенстве — по<select id="sort2"></select></label><label>Направление<select id="dir2"><option value="asc">По возрастанию ↑</option><option value="desc">По убыванию ↓</option></select></label></div>
<div class="sort-level"><label>3. При равенстве первых двух — по<select id="sort3"></select></label><label>Направление<select id="dir3"><option value="asc">По возрастанию ↑</option><option value="desc">По убыванию ↓</option></select></label></div>
</div><p class="muted">«Потери Σ до 0,1 дБ/м» объединяет, например, 11,21 и 11,24 в группу 11,2. Внутри неё действует следующий критерий. Для сравнения без округления выбери «Потери Σ без округления». CSV сохраняет выбранный порядок и исходные значения.</p><p id="sort-status" aria-live="polite"></p></div>
<h2 id="variants">Все рассчитанные варианты около 85 Ω</h2><p><b>Клик по заголовку — сортировать; повторный клик — сменить направление. Shift+клик — добавить следующий критерий.</b> Нажми строку, чтобы раскрыть геометрию и слои стека.</p><div class="table-tools"><p id="table-status" aria-live="polite"></p><button id="table-reset">Сброс: потери ↑ → W ↓</button><button id="table-csv">Скачать CSV</button></div><p id="count" aria-live="polite"></p><div id="main-scroll" class="scroll"><table id="variants-table"><thead><tr id="column-headings"></tr></thead><tbody id="rows"></tbody></table></div>
<div id="detail" class="box" hidden></div>
<details class="box"><summary>Лучший результат каждого семейства при выбранной частоте</summary><div class="scroll"><table><thead><tr><th>Материал</th><th>Cu / H, мкм</th><th>W / S, мкм</th><th>Медь</th><th>Диэлектрик</th><th>Всего, дБ/м</th><th>Толщина, мм</th><th>Сборка</th></tr></thead><tbody id="best"></tbody></table></div></details>
<h2>Геометрия и потери</h2><p class="muted">Нажми точку для геометрии и слоёв стека. Частотная модель: поле при Dk на 12,9 ГГц, Df интерполируется по таблице производителя; для Rogers вне 10 ГГц Df удерживается равным значению на 10 ГГц — это явно обозначенное допущение.</p><svg id="plot" viewBox="0 0 1200 350" role="img" aria-label="Ширина дорожки и погонные потери"></svg>
<details class="box"><summary>Наружные пакеты без решения 85 Ω в заданных границах</summary><p>Они сохранены в каталоге, но не попадают в таблицу подходящих пар. Проверялся весь диапазон S; точные статусы каждой строки есть в all_variants.csv.</p><div class="scroll"><table><thead><tr><th>Стек / материал</th><th>Cu</th><th>H</th><th>Причины</th></tr></thead><tbody id="excluded"></tbody></table></div></details>
<h2>Метод и пределы расчёта</h2><p>2D FEM нечётной моды пары; W — нижняя ширина вытравленной трапеции. S — зазор между нижними основаниями. Верх уже на 17,78 мкм на каждые 35 мкм Cu: допущение формы, не заводской замер. W=100…280 мкм, S от 100 мкм с шагом 10 мкм, 2W+S≤950 мкм. Для Cu70 применено W≥160 / S≥200 мкм по консервативной таблице JLC. Найденные десятые доли мкм — результат решения, не точность изготовления.</p>
<p><code>Zdiff=2/(c√(Codd·Codd,air))</code>. Медь: Wheeler, <code>αCu=8,686·Rdiff/(2Zdiff)</code>, <code>Rdiff=(Rs/μ₀)·dLdiff/dn</code>, <code>Rs=√(πfμ₀ρ)</code>, ρ=1,724·10⁻⁸ Ω·м при 20 °C. Диэлектрик: <code>αd=8,686·β·Σ(qiDfi)/2</code>. Два проводника уже учтены; удваивать потери повторно не нужно.</p>
<p>Перебор ограничен сохранённым набором конструкций из каталогов производителей: снаружи 1/2 одинаковых листа PP (для тонких Astra также 3), в центре 1–4 одинаковых листа, одинаковые core симметрично. Сумма 1,55–1,65 мм — окно отбора номиналов, не допуск завода. Полный каталог сохраняет другие центральные пакеты для каждого наружного профиля. При смене core за сплошной GND наружный локальный импеданс в этой модели не меняется. Равные слои одного PP электрически объединены, физическое число листов сохранено в рецепте.</p>
<p>Публичные правила JLC для Cu70 расходятся: <a href="https://jlcpcb.com/capabilities/pcb-capabilities">capabilities</a> допускает 150/150 мкм для multilayer, а <a href="https://jlcpcb.com/pcb-fabrication/fr4-pcb">страница услуги</a> указывает 160/200 мкм. Здесь принят более строгий профиль 160/200. Меньший зазор для конкретного low-loss заказа требует уточнения; эта таблица не доказывает абсолютный минимум при любом процессе JLC.</p>
<p>Поле не учитывает маску, шероховатость, излучение, частотную геометрическую дисперсию, стеклоткань как отдельные волокна, переходы и разъёмы. Типичные Dk/Df не являются максимальными значениями. Численная сходимость проверяется отдельно; реальный канал требует согласованного стека и анализа неоднородностей.</p>
<p><a href="VALIDATION.md">Численная проверка</a> · <a href="SUMMARY.md">Выводы</a> · <a href="stackups.md">Таблицы слоёв</a> · <a href="feasible.csv">Все подходящие пары, CSV</a> · <a href="stack_recipes.csv">Все номинальные рецепты, CSV</a> · <a href="../lowloss-research/MATERIALS.md">Dk/Df материалов</a> · <a href="../results/review.html">Предыдущее сравнение FR4</a></p>
<details><summary>Первичные источники</summary><ul id="sources" class="sources"></ul></details>
<script id="data" type="application/json">__DATA__</script><script>
const D=JSON.parse(document.getElementById('data').textContent), $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(x,n=2)=>Number(x).toFixed(n), grade=x=>x<=10?'excellent':x<=12?'good':x<=16?'fair':'poor';
const SM=Object.fromEntries(D.stacks.map(s=>[s.id,s])), CM=Object.fromEntries(D.components.map(c=>[c.id,c]));
let current=[],selectedVariant='';
const rowKey=r=>r.stack_id+':'+r.s_um;
const RM=new Map(D.rows.map(r=>[rowKey(r),r]));
for(const [id,m] of Object.entries(D.materials)) $('family').insertAdjacentHTML('beforeend',`<option value="${esc(id)}">${esc(m.name)}</option>`);
$('metrics').innerHTML=`<div><strong>${D.stacks.length}</strong>наружных вариантов</div><div><strong>${D.recipe_count}</strong>номинальных сборок</div><div><strong>${D.rows.length}</strong>сочетаний W/S</div><div><strong>12,9 ГГц</strong>частота подбора 85 Ω</div>`;
$('sources').innerHTML=[...new Set(D.sources.map(s=>s.url||s.source_url).filter(Boolean))].map(u=>`<li><a href="${esc(u)}">${esc(u)}</a></li>`).join('');
const lossAt=r=>r.losses.find(l=>l.frequency_ghz===Number($('freq').value));
const roundedLoss=r=>Math.round(lossAt(r).total_db_m*10);
const SORT_FIELDS={
 total_round:{label:'Потери Σ до 0,1 дБ/м',value:roundedLoss},
 total:{label:'Потери Σ без округления',value:r=>lossAt(r).total_db_m},
 width:{label:'Ширина W',value:r=>r.w_um},
 gap:{label:'Зазор S',value:r=>r.s_um},
 copper_loss:{label:'Потери в меди',value:r=>lossAt(r).copper_db_m},
 dielectric_loss:{label:'Потери в диэлектрике',value:r=>lossAt(r).dielectric_db_m},
 cu:{label:'Толщина наружной меди',value:r=>SM[r.stack_id].outer_copper_um},
 h:{label:'Высота диэлектрика H',value:r=>SM[r.stack_id].outer_h_um},
 thickness:{label:'Полная толщина стека',value:r=>SM[r.stack_id].chosen_recipe.total_um},
 pair_width:{label:'Ширина пары 2W+S',value:r=>r.pair_width_um},
 z_error:{label:'Отклонение от 85 Ω',value:r=>Math.abs(r.z_diff_ohm-85)},
 z:{label:'Импеданс Zdiff',value:r=>r.z_diff_ohm},
 dk:{label:'Dk',value:r=>lossAt(r).field_dk},
 df:{label:'Df',value:r=>lossAt(r).df},
 df_status:{label:'Источник Df',value:r=>lossAt(r).df_status},
 material:{label:'Материал',value:r=>SM[r.stack_id].name},
 stack:{label:'Идентификатор стека',value:r=>r.stack_id}
};
for(const i of [1,2,3]) $('sort'+i).innerHTML=(i>1?'<option value="">Не использовать</option>':'')+Object.entries(SORT_FIELDS).map(([key,f])=>`<option value="${key}">${esc(f.label)}</option>`).join('');
function defaultSort(){for(const [i,key,dir] of [[1,'total_round','asc'],[2,'width','desc'],[3,'','asc']]){$('sort'+i).value=key;$('dir'+i).value=dir}}
defaultSort();
function sortRules(){return [1,2,3].map(i=>({key:$('sort'+i).value,dir:$('dir'+i).value})).filter(rule=>rule.key)}
function compareRows(a,b,rules){
 for(const rule of rules){const value=SORT_FIELDS[rule.key].value,x=value(a),y=value(b),delta=typeof x==='string'?x.localeCompare(y,'ru'):x-y;if(delta)return rule.dir==='desc'?-delta:delta}
 return a.stack_id.localeCompare(b.stack_id)||a.s_um-b.s_um||a.w_um-b.w_um;
}
const COLUMNS=[['material','Стек / материал'],['thickness','Стек, мм'],['cu','Cu'],['h','H'],['width','W'],['gap','S'],['pair_width','2W+S'],['z','Zdiff, Ω'],['dk','Dk @12,9'],['df','Df'],['copper_loss','Медь'],['dielectric_loss','Диэл.'],['total_round','Σ до 0,1'],['total','Σ дБ/м'],['df_status','Данные Df']];
function setSortRules(rules){for(const i of [1,2,3]){const r=rules[i-1];$('sort'+i).value=r?r.key:'';$('dir'+i).value=r?r.dir:'asc'}}
function headerSort(key,append){
 const rules=sortRules(),index=rules.findIndex(r=>r.key===key),defaultDir=key==='width'?'desc':'asc';
 if(!append){setSortRules([{key,dir:index===0?(rules[0].dir==='asc'?'desc':'asc'):defaultDir}])}
 else {if(index>=0)rules[index].dir=rules[index].dir==='asc'?'desc':'asc';else {if(rules.length===3)rules.pop();rules.push({key,dir:defaultDir})}setSortRules(rules)}
 render();
}
function renderHeadings(rules){
 $('column-headings').innerHTML=COLUMNS.map(([key,label])=>{const rank=rules.findIndex(r=>r.key===key),active=rank>=0,arrow=active?(rules[rank].dir==='asc'?'↑':'↓')+(rank+1):'↕',aria=rank===0?(rules[rank].dir==='asc'?'ascending':'descending'):'none';return `<th aria-sort="${aria}" class="${key==='total_round'?'sort-round':''}"><button type="button" data-sort-key="${key}" class="${active?'active':''}" title="Сортировать: ${esc(SORT_FIELDS[key].label)}. Shift+клик — следующий критерий.">${esc(label)}<span aria-hidden="true">${arrow}</span></button></th>`}).join('');
}
const btn=id=>`<button data-stack="${esc(id)}">${esc(id)}</button>`;
$('excluded').innerHTML=D.excluded.map(e=>{const s=SM[e.stack_id];return `<tr><td>${btn(s.id)} ${esc(s.name)}</td><td>${s.outer_copper_um}</td><td>${s.outer_h_um}</td><td class="wrap">${esc(e.reasons.join(', '))}</td></tr>`}).join('');
function render(){const q=$('search').value.toLowerCase(),family=$('family').value,cu=$('cu').value,limit=$('limit').value;
 current=D.rows.filter(r=>{const s=SM[r.stack_id];return (!family||s.family===family)&&(!cu||s.outer_copper_um===Number(cu))&&(!limit||lossAt(r).total_db_m<=Number(limit))&&(!q||[s.id,s.name,CM[s.outer_component_id].construction].join(' ').toLowerCase().includes(q))});
 const rules=sortRules();current.sort((a,b)=>compareRows(a,b,rules));
 for(const i of [2,3])$('dir'+i).disabled=!$('sort'+i).value;
 $('sort-status').textContent='Порядок: '+rules.map(rule=>SORT_FIELDS[rule.key].label+(rule.dir==='desc'?' ↓':' ↑')).join(' → ');
 $('table-status').textContent=$('sort-status').textContent;renderHeadings(rules);
 $('rows').innerHTML=current.map(r=>{const s=SM[r.stack_id],l=lossAt(r);return `<tr class="variant-row ${selectedVariant===rowKey(r)?'selected':''}" tabindex="0" data-variant="${rowKey(r)}" aria-label="${esc(s.name)}, W ${fmt(r.w_um,1)}, S ${r.s_um}; раскрыть стек"><td>${btn(s.id)}<br><small>${esc(s.name)}</small></td><td>${fmt(s.chosen_recipe.total_um/1000,3)}</td><td>${s.outer_copper_um}</td><td>${fmt(s.outer_h_um,0)}</td><td>${fmt(r.w_um,1)}</td><td>${r.s_um}</td><td>${fmt(r.pair_width_um,1)}</td><td>${fmt(r.z_diff_ohm,3)}</td><td>${fmt(l.field_dk,3)}</td><td>${fmt(l.df,5)}</td><td>${fmt(l.copper_db_m)}</td><td>${fmt(l.dielectric_db_m)}</td><td class="sort-round ${grade(l.total_db_m)}"><b>${fmt(roundedLoss(r)/10,1)}</b></td><td class="${grade(l.total_db_m)}">${fmt(l.total_db_m)}</td><td>${esc(l.df_status)}</td></tr>`}).join('');
 $('count').textContent=`Показаны все ${current.length} строк после фильтров из ${D.rows.length} рассчитанных подходящих сочетаний стека и W/S. Потери в дБ/м, размеры в мкм; толщина стека в мм. Каждый наружный профиль раскрывает все его номинальные рецепты по кнопке стека.`;
 const best={};for(const r of current){const f=SM[r.stack_id].family;if(!best[f]||lossAt(r).total_db_m<lossAt(best[f]).total_db_m)best[f]=r}
 $('best').innerHTML=Object.values(best).sort((a,b)=>lossAt(a).total_db_m-lossAt(b).total_db_m).map(r=>{const s=SM[r.stack_id],l=lossAt(r);return `<tr><td>${esc(s.name)}</td><td>${s.outer_copper_um} / ${fmt(s.outer_h_um,0)}</td><td>${fmt(r.w_um,1)} / ${r.s_um}</td><td>${fmt(l.copper_db_m)}</td><td>${fmt(l.dielectric_db_m)}</td><td class="${grade(l.total_db_m)}">${fmt(l.total_db_m)}</td><td>${fmt(s.chosen_recipe.total_um/1000,3)}</td><td>${btn(s.id)}</td></tr>`}).join('');draw();}
function draw(){const width=1200,height=350,pad=55,max=Math.max(16,...current.map(r=>lossAt(r).total_db_m))*1.08,x=w=>pad+(w-100)/180*(width-2*pad),y=a=>height-pad-a/max*(height-2*pad);let svg='';for(let a=0;a<max;a+=4)svg+=`<line x1="${pad}" x2="${width-pad}" y1="${y(a)}" y2="${y(a)}" stroke="#344657"/><text x="8" y="${y(a)+5}" fill="#afbdca">${a}</text>`;svg+=`<line x1="${pad}" x2="${width-pad}" y1="${y(12)}" y2="${y(12)}" stroke="#7ee6ad" stroke-dasharray="6 4"/><text x="${width-150}" y="${y(12)-7}" fill="#7ee6ad">12 дБ/м</text>`;const colors=['#81c9fa','#d3acff','#6be1af','#ffcc7b','#f68e9d','#c1ccda'];const families=Object.keys(D.materials);for(const r of current){const s=SM[r.stack_id],l=lossAt(r);svg+=`<circle data-variant="${rowKey(r)}" cx="${x(r.w_um)}" cy="${y(l.total_db_m)}" r="3" opacity=".65" fill="${colors[families.indexOf(s.family)%colors.length]}"><title>${esc(s.name)}; W ${fmt(r.w_um,1)} / S ${r.s_um}; ${fmt(l.total_db_m)} дБ/м</title></circle>`}for(let w=100;w<=280;w+=20)svg+=`<text x="${x(w)-12}" y="${height-28}" fill="#afbdca">${w}</text>`;$('plot').innerHTML=svg+`<text x="540" y="345" fill="#d5e0eb">W, мкм</text><text x="7" y="18" fill="#d5e0eb">дБ/м</text>`;}
function showStack(id,row=null){const s=SM[id],p=s.chosen_recipe,outer=CM[s.outer_component_id],core=CM[p.core_id],center=CM[p.centre_id];let layers=[['F.Cu · signal',s.outer_copper_um,'Cu'],['PP ×'+s.outer_count,s.outer_h_um,outer.construction||outer.id],['In1.Cu · GND',70,'Cu'],['Core',core.nominal_thickness_um,core.construction||core.id],['In2.Cu · power',70,'Cu'],['PP ×'+p.centre_count,center.nominal_thickness_um*p.centre_count,center.construction||center.id],['In3.Cu · power',70,'Cu'],['Core',core.nominal_thickness_um,core.construction||core.id],['In4.Cu · GND',70,'Cu'],['PP ×'+s.outer_count,s.outer_h_um,outer.construction||outer.id],['B.Cu · signal',s.outer_copper_um,'Cu']];
 $('detail').hidden=false;const l=row?lossAt(row):null;
 $('detail').innerHTML=`<div class="table-tools"><a href="#variants">↑ К таблице</a><button type="button" data-close-detail>Закрыть</button></div><h2>${esc(s.name)} · ${esc(id)}</h2>${row?`<p><b>W ${fmt(row.w_um,1)} мкм · S ${row.s_um} мкм · Z ${fmt(row.z_diff_ohm,3)} Ω</b><br>На ${l.frequency_ghz} ГГц: медь ${fmt(l.copper_db_m)} + диэлектрик ${fmt(l.dielectric_db_m)} = <b>${fmt(l.total_db_m)} дБ/м</b>.</p>`:''}<p>Номинальная сумма <b>${fmt(p.total_um/1000,3)} мм</b>. Это выбранная ближайшая к 1,6 мм сборка. Других центральных пакетов / core: ${s.recipe_options.length-1}. Наружный профиль и локальные потери у них одинаковы.</p><div class="scroll"><table><thead><tr><th>Слой</th><th>Толщина, мкм</th><th>Материал</th></tr></thead><tbody>${layers.map(a=>`<tr><td>${esc(a[0])}</td><td>${fmt(a[1],0)}</td><td class="wrap">${esc(a[2])}</td></tr>`).join('')}</tbody></table></div><p><a href="${esc(outer.source_url)}">Источник наружного диэлектрика</a> · <a href="${esc(core.source_url)}">Источник core</a></p><p><b>70 мкм внутренних слоёв — заданная величина для согласования.</b> Для Isola такая масса фольги есть в предложении семейства; конкретная комбинация с core требует подтверждения. У Rogers/Panasonic рассматриваемая Cu70-конструкция не подтверждена использованными таблицами.</p><details><summary>Все номинальные рецепты этого наружного профиля</summary><div class="scroll"><table><thead><tr><th>Core</th><th>Центральный PP</th><th>Сумма, мм</th></tr></thead><tbody>${s.recipe_options.map(a=>`<tr><td>${esc(a.core_id)}</td><td>${a.centre_count} × ${esc(a.centre_id)}</td><td>${fmt(a.total_um/1000,3)}</td></tr>`).join('')}</tbody></table></div></details>`;$('detail').scrollIntoView({behavior:'smooth'});}
for(const id of ['freq','family','cu','limit','search','sort1','dir1','sort2','dir2','sort3','dir3'])$(id).addEventListener('input',render);
for(const id of ['reset-sort','table-reset'])$(id).addEventListener('click',()=>{defaultSort();render()});
function showVariant(key){const r=RM.get(key);selectedVariant=key;for(const tr of document.querySelectorAll('#rows tr[data-variant]'))tr.classList.toggle('selected',tr.dataset.variant===key);showStack(r.stack_id,r)}
document.addEventListener('click',e=>{
 const heading=e.target.closest('[data-sort-key]');if(heading){headerSort(heading.dataset.sortKey,e.shiftKey);return}
 if(e.target.closest('[data-close-detail]')){$('detail').hidden=true;$('variants').scrollIntoView();return}
 const variant=e.target.closest('[data-variant]');if(variant){showVariant(variant.dataset.variant);return}
 const b=e.target.closest('[data-stack]');if(b)showStack(b.dataset.stack);
});
document.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches('tr[data-variant]')){e.preventDefault();showVariant(e.target.dataset.variant)}});
function selectionCsv(){
 const fields=['stack_id','material','total_thickness_mm','cu_um','h_um','w_um','s_um','z_ohm','f_ghz','dk_field','df','copper_db_m','dielectric_db_m','total_rounded_0_1_db_m','total_db_m','df_status'];
 const data=current.map(r=>{const s=SM[r.stack_id],l=lossAt(r);return [s.id,s.name,s.chosen_recipe.total_um/1000,s.outer_copper_um,s.outer_h_um,r.w_um,r.s_um,r.z_diff_ohm,l.frequency_ghz,l.field_dk,l.df,l.copper_db_m,l.dielectric_db_m,fmt(roundedLoss(r)/10,1),l.total_db_m,l.df_status]});
 const quote=v=>'"'+String(v).replaceAll('"','""')+'"';return [fields,...data].map(a=>a.map(quote).join(',')).join('\r\n');
}
function downloadCsv(){const u=URL.createObjectURL(new Blob(['\ufeff'+selectionCsv()],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download='lowloss-selected.csv';a.click();URL.revokeObjectURL(u)}
for(const id of ['csv','table-csv'])$(id).addEventListener('click',downloadCsv);
render();$('startup').hidden=true;
</script></html>'''


def flatten(data):
    rows=[]
    for b in data['bindings']:
        for r in data['profiles'][b['profile_id']]['rows']:
            if r['status']=='ok':
                rows.append({**{k:r[k] for k in ['w_um','s_um','pair_width_um','z_diff_ohm','losses']},'stack_id':b['stack_id']})
    return rows


def component_label(component):
    label=component.get('construction') or component['id']
    rc=component.get('resin_content_percent')
    if rc is not None and 'RC' not in label:label+=f' · RC {rc:g}%'
    return label


def layers(stack, components):
    r=stack['chosen_recipe'];o=components[stack['outer_component_id']];c=components[r['core_id']];m=components[r['centre_id']]
    copper=lambda name,t:{'name':name,'thickness':t,'material':'Cu','dk':'—','df':'—','source':''}
    def dielectric(name,component,count):
        dk,df,status=electrical(component,12.9)
        return {'name':name,'thickness':count*component['nominal_thickness_um'],'material':component_label(component),'dk':f'{dk:.4f}','df':f'{df:.5f} ({status})','source':component['source_url']}
    return [copper('F.Cu signal',stack['outer_copper_um']),dielectric(f'PP ×{stack["outer_count"]}',o,stack['outer_count']),copper('In1.Cu GND',70),dielectric('Core',c,1),copper('In2.Cu power',70),dielectric(f'PP ×{r["centre_count"]}',m,r['centre_count']),copper('In3.Cu power',70),dielectric('Core',c,1),copper('In4.Cu GND',70),dielectric(f'PP ×{stack["outer_count"]}',o,stack['outer_count']),copper('B.Cu signal',stack['outer_copper_um'])]


def generate(data,output):
    output=Path(output);cat=data['catalog'];rows=flatten(data);sm={s['id']:s for s in data['stacks']}
    excluded=[]
    for b in data['bindings']:
        rr=data['profiles'][b['profile_id']]['rows']
        if not any(r['status']=='ok' for r in rr):
            excluded.append({'stack_id':b['stack_id'],'reasons':sorted(set(r['status'] for r in rr))})
    compact={k:cat[k] for k in ['materials','components','sources']};compact.update(stacks=data['stacks'],rows=rows,excluded=excluded,recipe_count=sum(len(s['recipe_options']) for s in data['stacks']))
    compact['components']=[{**c,'construction':component_label(c)} for c in cat['components']]
    html=TEMPLATE.replace('__DATA__',json.dumps(compact,ensure_ascii=False,separators=(',',':')).replace('</','<\\/'))
    (output/'review.html').write_text(html,encoding='utf-8')
    with (output/'feasible.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.writer(f);writer.writerow(['stack_id','family','cu_um','h_um','total_stack_um','w_um','s_um','pair_width_um','z_diff_ohm','frequency_ghz','dk_field','df','alpha_cu_db_m','alpha_dielectric_db_m','alpha_total_db_m','df_status'])
        for row in rows:
            s=sm[row['stack_id']]
            for l in row['losses']:writer.writerow([s['id'],s['family'],s['outer_copper_um'],s['outer_h_um'],s['chosen_recipe']['total_um'],row['w_um'],row['s_um'],row['pair_width_um'],row['z_diff_ohm'],l['frequency_ghz'],l['field_dk'],l['df'],l['copper_db_m'],l['dielectric_db_m'],l['total_db_m'],l['df_status']])
    with (output/'all_variants.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.writer(f);writer.writerow(['stack_id','s_um','status','w_um'])
        for b in data['bindings']:
            for row in data['profiles'][b['profile_id']]['rows']:writer.writerow([b['stack_id'],row['s_um'],row['status'],row.get('w_um','')])
    with (output/'stack_recipes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.writer(f);writer.writerow(['outer_profile_stack_id','recipe_number','family','outer_cu_um','inner_cu_um','outer_component','outer_count','outer_h_um','core_component','centre_component','centre_count','total_um','jlc_status'])
        for s in data['stacks']:
            for i,r in enumerate(s['recipe_options'],1):writer.writerow([s['id'],i,s['family'],s['outer_copper_um'],70,s['outer_component_id'],s['outer_count'],s['outer_h_um'],r['core_id'],r['centre_id'],r['centre_count'],r['total_um'],'proposed_unconfirmed'])
    summary=['# Low-loss / JLC: итоги расчёта','',f'{len(data["stacks"])} наружных вариантов, {compact["recipe_count"]} номинальных сборок; {len(rows)} подходящих сочетаний W/S.','',
        '**Все полные стеки условные и требуют согласования JLC.** Номинальные материалы производителя подтверждены источниками; поставка, прессование и Cu70 конкретного стека не подтверждены. Модель без маски/шероховатости.','',
        'Подбор 85 Ω при Dk на 12,9 ГГц. Для Isola/Panasonic используется линейная интерполяция табличных свойств. Для Rogers Df на 12,9/16 ГГц — явно принято постоянным от 10 ГГц. Это расчёт типичной однородной линии, не измерение изделия.','',
        '| Семейство | Стек | Cu / H, мкм | W / S, мкм | αCu | αd | Σ дБ/м @12,9 ГГц | Толщина, мм |','|---|---|---:|---:|---:|---:|---:|---:|']
    best={}
    for r in rows:
        s=sm[r['stack_id']];l=next(l for l in r['losses'] if l['frequency_ghz']==12.9)
        if s['family'] not in best or l['total_db_m']<best[s['family']][1]['total_db_m']:best[s['family']]=(r,l)
    for r,l in sorted(best.values(),key=lambda x:x[1]['total_db_m']):
        s=sm[r['stack_id']];summary.append(f'| {s["name"]} | {s["id"]} | {s["outer_copper_um"]} / {s["outer_h_um"]:g} | {r["w_um"]:.1f} / {r["s_um"]} | {l["copper_db_m"]:.2f} | {l["dielectric_db_m"]:.2f} | **{l["total_db_m"]:.2f}** | {s["chosen_recipe"]["total_um"]/1000:.3f} |')
    summary+=['','## Наружная медь 35 против 70 мкм','','Минимум внутри каждого семейства и толщины меди, дБ/м на 12,9 ГГц. Для обоих случаев заново подбирается геометрия, поэтому сравнение включает W/S и H.','','| Семейство | Cu35 | Cu70 |','|---|---:|---:|']
    for family,material in cat['materials'].items():
        values=[]
        for cu in [35,70]:
            candidates=[next(l for l in r['losses'] if l['frequency_ghz']==12.9)['total_db_m'] for r in rows if sm[r['stack_id']]['family']==family and sm[r['stack_id']]['outer_copper_um']==cu]
            values.append(f'{min(candidates):.2f}' if candidates else 'нет 85 Ω в границах')
        summary.append(f'| {material["name"]} | {values[0]} | {values[1]} |')
    summary+=['','Rogers с наружной фольгой: свойства области поля задаёт RO4450T. Поэтому при одинаковых H/Cu варианты с core RO4003C и RO4350B имеют одинаковые локальные потери.','',
        'Исходные конструкционные данные, допустимые номинальные комбинации и причины отказа отдельных S сохранены в JSON/CSV. Количество сборок не означает количество подтверждённых производством предложений. `stack_recipes.csv` связывается с `feasible.csv` по идентификатору наружного профиля: варианты core/центрального PP за сплошной GND имеют одну и ту же локальную модель линии.','',
        'Для Cu70 использованы W≥160/S≥200 мкм. Точный предел фабрики, требуемые 70 мкм внутри, вид фольги, окончательные H и контрольный импеданс должны быть согласованы. Цена кастомной сборки в публичных данных не определена.']
    (output/'SUMMARY.md').write_text('\n'.join(summary)+'\n')
    cm={c['id']:c for c in cat['components']};md=['# Номинальные шестислойные сборки','', 'Толщины диэлектриков из каталогов производителей. Не гарантия прессованных толщин JLC. Dk/Df ниже приведены для расчётных 12,9 ГГц с обозначением интерполяции/допущения.','']
    for s in data['stacks']:
        md += [f'## {s["id"]} — {s["name"]}', '', f'Сумма {s["chosen_recipe"]["total_um"]/1000:.3f} мм; {len(s["recipe_options"])} номинальных рецептов с этим наружным пакетом. Полная сборка: **proposed_unconfirmed**.','', '| Слой | Толщина, мкм | Материал | Dk | Df |','|---|---:|---|---:|---|']
        for l in layers(s,cm):md.append(f'| {l["name"]} | {l["thickness"]:g} | {l["material"]} | {l["dk"]} | {l["df"]} |')
        md+=['']
    (output/'stackups.md').write_text('\n'.join(md)+'\n')
    print(f'Report: {len(rows)} feasible stack/geometry rows',flush=True)


if __name__=='__main__':
    import sys
    p=Path(sys.argv[1] if len(sys.argv)>1 else 'lowloss-results/results.json')
    generate(json.loads(p.read_text()),p.parent)
