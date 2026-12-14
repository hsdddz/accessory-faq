const fs=require('fs'),vm=require('vm'),assert=require('assert');
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.style={};this.value='';this.textContent='';this.disabled=false;this.hidden=false;this.scrollHeight=100;}
 append(...items){for(const item of items){item.parent=this;this.children.push(item)}}
 replaceChildren(...items){this.children=[];this.append(...items)}
 setAttribute(){} addEventListener(){} focus(){}
 remove(){if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this)}
}
(async()=>{
 const elements={},all=()=>Object.values(elements).flatMap(walk);
 function walk(e){return [e,...e.children.flatMap(walk)]}
 const document={getElementById:id=>elements[id]??=new Element(id),createElement:t=>new Element(t),querySelectorAll:selector=>all().filter(n=>n.tag==='button')};
 const kb=JSON.parse(fs.readFileSync('data/single_adaptation_v1/knowledge_base.json','utf8'));const groups=Object.entries(Object.groupBy(kb,r=>r.category)).map(([category,questions])=>({category,questions}));const calls=[];
 const fixture={session:'s1',action:'clarify',message:'请选择抬头',answer:null,answers:[],candidates:[{faq_id:'personal',question:'个人抬头'},{faq_id:'company',question:'企业抬头'}],top_ids:[]};
 const fetch=async(path,options)=>{let data;if(path==='/api/status')data={mode:'customer'};else if(path==='/api/guide')data=groups;else{const request=JSON.parse(options.body);calls.push(request);data=request.text==='帮助'?{session:'s1',action:'message',message:'问题导引',guide:groups}:request.guide_id?{session:'s1',action:'answer',answer:kb.find(r=>r.faq_id===request.guide_id)}:request.choice?{session:'s1',action:'answer',answer:kb.find(r=>r.faq_id=== (request.choice==='personal'?'invoice_010':'invoice_002'))}:fixture}return {ok:true,json:async()=>data}};
 const context=vm.createContext({document,fetch,requestAnimationFrame:f=>f()});vm.runInContext(fs.readFileSync('web/customer.html','utf8').split('<script>')[1].split('</script>')[0],context);await new Promise(resolve=>setImmediate(resolve));
 const guide=all().find(n=>n.className==='guide');assert(guide);const guideButtons=walk(guide).filter(n=>n.tag==='button');assert.equal(guideButtons.length,80);assert(guideButtons.every(b=>!b.disabled));
 const search=walk(guide).find(n=>n.tag==='input');search.value='发票';search.oninput();assert(guideButtons.some(b=>b.hidden));assert(guideButtons.some(b=>!b.hidden));search.value='';search.oninput();assert(guideButtons.every(b=>!b.hidden));
 await guideButtons[0].onclick();await guideButtons[0].onclick();assert.equal(calls.at(-1).guide_id,groups[0].questions[0].faq_id);assert(!guideButtons[0].disabled);
 await vm.runInContext("send('发票要填什么')",context);const options=all().find(n=>n.className==='options').children;
 await options[0].onclick();await options[1].onclick();await options[0].onclick();assert.deepEqual(calls.slice(-3).map(r=>r.choice),['personal','company','personal']);assert(options.every(b=>!b.disabled));
 await vm.runInContext("send('帮助')",context);assert.equal(all().filter(n=>n.className==='guide').length,2);
 console.log('PASS: initial 80-question guide, filtering, help guide and repeated guide/clarification clicks in actual page script.');
})().catch(e=>{console.error(e);process.exitCode=1});
