const fs=require('fs'),vm=require('vm'),assert=require('assert');
for(const file of process.argv.slice(2)){
 const html=fs.readFileSync(file,'utf8'),payload=html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1],data=JSON.parse(payload),script=html.match(/<script>\n([\s\S]*?)<\/script>/)[1];
 const ids=['freq','thickness','stack','side','df','invalid','head','body','count','bestCu','bestCuLabel','bestTotal','bestTotalLabel','plot','download','data'];
 const elements=Object.fromEntries(ids.map(id=>[id,{value:'',checked:false,innerHTML:'',textContent:'',events:{},options:[],add(o){this.options.push(o);if(this.options.length===1&&!this.value)this.value=String(o.value)},addEventListener(e,fn){this.events[e]=fn}}]));
 Object.assign(elements.data,{textContent:payload});elements.thickness.value='1.6';elements.side.value='F.Cu';elements.stack.value='all';
 const context=vm.createContext({document:{getElementById:id=>elements[id],createElement:()=>({click(){}})},Option:class{constructor(t,v){this.text=t;this.value=v}},console,Blob,URL});
 vm.runInContext(script,context,{timeout:10000});
 let expected=data.rows.filter(r=>r.status==='ok'&&r.nominal_mm===1.6&&r.side==='F.Cu'&&r.frequency_ghz===12.9).length;
 assert.equal((elements.body.innerHTML.match(/<tr /g)||[]).length,expected);
 assert(!elements.body.innerHTML.includes('NaN'));assert(!elements.plot.innerHTML.includes('NaN'));
 assert(elements.plot.innerHTML.includes('<circle'));
 elements.invalid.checked=true;elements.invalid.events.change();
 assert((elements.body.innerHTML.match(/<tr /g)||[]).length>expected);
 elements.stack.value=data.stacks[0];elements.stack.events.change();
 assert.equal((elements.body.innerHTML.match(/<tr /g)||[]).length,66);
 elements.head.events.click({target:{dataset:{key:'w_um'}}});
 assert(!elements.body.innerHTML.includes('undefined'));
 elements.df.value='.01';elements.df.events.change();
 elements.download.events.click();
 console.log('PASS report filters/sort/scenario/CSV/SVG:',file, 'initial feasible=',expected);
}
