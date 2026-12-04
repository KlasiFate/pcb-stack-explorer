/* Functional smoke checks for generated offline HTML; not a visual browser audit. */
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const file=process.argv[2]||'lowloss-results/review.html';
const html=fs.readFileSync(file,'utf8');
const payload=html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1];
const script=html.match(/<\/script><script>([\s\S]*?)<\/script>/)[1];
const data=JSON.parse(payload),ids=[...new Set([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]))];
const elements=Object.fromEntries(ids.map(id=>[id,{value:'',innerHTML:'',textContent:'',disabled:false,events:{},
 addEventListener(name,fn){this.events[name]=fn},insertAdjacentHTML(position,text){this.innerHTML+=text},scrollIntoView(){}}]));
elements.data.textContent=payload;elements.freq.value='12.9';
const events={},ctx=vm.createContext({document:{getElementById:id=>elements[id],querySelectorAll:()=>[],addEventListener:(n,f)=>events[n]=f,createElement:()=>({click(){}})},console,Blob,URL});
vm.runInContext(script,ctx,{timeout:20000});
assert(!elements.rows.innerHTML.includes('NaN'));assert(!elements.plot.innerHTML.includes('NaN'));
const read=expression=>vm.runInContext(expression,ctx);
const selected=()=>JSON.parse(read('JSON.stringify(current)'));
const countRows=()=>(elements.rows.innerHTML.match(/<tr\b/g)||[]).length;
const set=(id,value)=>{elements[id].value=String(value);elements[id].events.input()};
const identity=r=>r.stack_id+':'+r.s_um+':'+r.w_um;
const sameOrder=expected=>assert.deepEqual(selected().map(identity),expected.map(identity));
const at=(r,f)=>r.losses.find(l=>l.frequency_ghz===f).total_db_m;
const fallback=(a,b)=>a.stack_id.localeCompare(b.stack_id)||a.s_um-b.s_um||a.w_um-b.w_um;
assert.equal(countRows(),data.rows.length,'Every feasible variant must render without a load-more action');
assert.equal(new Set(selected().map(identity)).size,data.rows.length,'No variants lost or duplicated');
assert(!html.includes('id="more"'));
assert(elements.count.textContent.includes(String(data.rows.length)));
assert.equal(elements.sort1.value,'total_round');assert.equal(elements.sort2.value,'width');
assert.equal(elements.dir1.value,'asc');assert.equal(elements.dir2.value,'desc');
assert.equal(elements.sort3.value,'');assert(elements.dir3.disabled);
for(const frequency of [8,10,12.9,16]){
 set('freq',frequency);
 sameOrder([...data.rows].sort((a,b)=>Math.round(at(a,frequency)*10)-Math.round(at(b,frequency)*10)||b.w_um-a.w_um||fallback(a,b)));
 assert.equal(countRows(),data.rows.length);
}
set('freq',12.9);
// Wider line wins inside a rounded loss bucket even if its raw loss is higher.
assert(read(`(()=>{const a={stack_id:'a',w_um:200,s_um:100,losses:[{frequency_ghz:12.9,total_db_m:11.21}]},b={stack_id:'b',w_um:250,s_um:100,losses:[{frequency_ghz:12.9,total_db_m:11.24}]};return compareRows(a,b,sortRules())>0})()`));
// Crossing the 0.05 rounding boundary must take precedence over width.
assert(read(`(()=>{const a={stack_id:'a',w_um:200,s_um:100,losses:[{frequency_ghz:12.9,total_db_m:11.249}]},b={stack_id:'b',w_um:280,s_um:100,losses:[{frequency_ghz:12.9,total_db_m:11.251}]};return compareRows(a,b,sortRules())<0})()`));
set('sort3','gap');set('dir3','desc');
assert(!elements.dir3.disabled);
assert(read(`(()=>{const a={stack_id:'a',w_um:200,s_um:100,losses:[{frequency_ghz:12.9,total_db_m:11.21}]},b={stack_id:'b',w_um:200,s_um:200,losses:[{frequency_ghz:12.9,total_db_m:11.24}]};return compareRows(a,b,sortRules())>0})()`));
set('dir1','desc');set('dir2','asc');
sameOrder([...data.rows].sort((a,b)=>Math.round(at(b,12.9)*10)-Math.round(at(a,12.9)*10)||a.w_um-b.w_um||b.s_um-a.s_um||fallback(a,b)));
set('sort1','total');set('dir1','asc');set('sort2','');set('sort3','');
sameOrder([...data.rows].sort((a,b)=>at(a,12.9)-at(b,12.9)||fallback(a,b)));
assert(elements.dir2.disabled);assert(elements.dir3.disabled);
// Exercise all numeric and text criteria in both directions.
const stack=Object.fromEntries(data.stacks.map(s=>[s.id,s]));
const fields={width:r=>r.w_um,gap:r=>r.s_um,cu:r=>stack[r.stack_id].outer_copper_um,h:r=>stack[r.stack_id].outer_h_um,thickness:r=>stack[r.stack_id].chosen_recipe.total_um,pair_width:r=>r.pair_width_um,z_error:r=>Math.abs(r.z_diff_ohm-85),material:r=>stack[r.stack_id].name,stack:r=>r.stack_id,copper_loss:r=>r.losses.find(l=>l.frequency_ghz===12.9).copper_db_m,dielectric_loss:r=>r.losses.find(l=>l.frequency_ghz===12.9).dielectric_db_m};
for(const [field,value] of Object.entries(fields))for(const direction of ['asc','desc']){
 set('sort1',field);set('dir1',direction);
 sameOrder([...data.rows].sort((a,b)=>{const x=value(a),y=value(b),delta=typeof x==='string'?x.localeCompare(y,'ru'):x-y;return (direction==='asc'?delta:-delta)||fallback(a,b)}));
}
elements['reset-sort'].events.click();
assert.equal(elements.sort1.value,'total_round');assert.equal(elements.sort2.value,'width');
assert.equal(elements.sort3.value,'');assert.equal(elements.dir2.value,'desc');
assert(elements.plot.innerHTML.includes('<circle'));
elements.family.value='astra_mt77';elements.family.events.input();
assert(!elements.rows.innerHTML.includes('Panasonic'));assert(elements.rows.innerHTML.includes('Astra'));
elements.cu.value='70';elements.cu.events.input();elements.freq.value='8';elements.freq.events.input();
assert(!elements.rows.innerHTML.includes('undefined'));
assert(selected().every(r=>stack[r.stack_id].family==='astra_mt77'&&stack[r.stack_id].outer_copper_um===70));
const exported=read('selectionCsv()').split('\r\n').map(line=>line.slice(1,-1).split('","'));
assert.equal(exported.length,selected().length+1);
assert(exported[0].includes('total_rounded_0_1_db_m'));
selected().forEach((row,i)=>{
 const values=Object.fromEntries(exported[0].map((key,j)=>[key,exported[i+1][j]]));
 assert.equal(values.stack_id,row.stack_id);assert.equal(Number(values.s_um),row.s_um);
 assert.equal(Number(values.w_um),row.w_um);assert.equal(Number(values.total_db_m),at(row,8));
 assert.equal(Number(values.total_rounded_0_1_db_m),Math.round(at(row,8)*10)/10);
});
elements.csv.events.click();
const first=data.stacks[0].id;events.click({target:{closest:selector=>selector==='[data-stack]'?({dataset:{stack:first}}):null}});
assert(elements.detail.innerHTML.includes(first));assert(elements.detail.innerHTML.includes('In4.Cu'));
elements.limit.value='0.001';elements.limit.events.input();assert.equal((elements.rows.innerHTML.match(/<tr\b/g)||[]).length,0);
assert(!elements.plot.innerHTML.includes('NaN'));
elements.limit.value='';elements.cu.value='';elements.family.value='';elements.search.value='no-such-material';elements.search.events.input();
assert.equal((elements.rows.innerHTML.match(/<tr\b/g)||[]).length,0);
console.log('PASS low-loss report: all rows, multi-key rounded/exact sorting, directions, tie priority, 4 frequencies, filters, sorted CSV, stack details, SVG; rows=',data.rows.length);
