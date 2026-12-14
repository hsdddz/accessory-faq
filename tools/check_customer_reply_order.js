// DOM contract check for the actual page script; no browser visual claim.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.style={};this.value='';this.textContent='';this.scrollHeight=100;}
  append(...nodes){for(const n of nodes){n.parent=this;this.children.push(n);}}
  replaceChildren(...nodes){this.children=[];this.append(...nodes);}
  setAttribute(){} addEventListener(){} focus(){}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this);}
}
(async()=>{
  const elements={};
  const doc={getElementById:id=>elements[id]??=(new Element(id)),createElement:t=>new Element(t),querySelectorAll:()=>[]};
  const fixture={session:'test',action:'clarify',route:'multi_request',message:'请问购买的是现货还是预售商品？',answer:null,
    answers:[{faq_id:'payment_001',question:'店铺支持哪些支付方式？',answer:'支持微信支付和支付宝。',conditions:'咨询支付渠道'}],
    candidates:[{faq_id:'option1',question:'普通现货'},{faq_id:'option2',question:'预售商品'}],top_ids:[]};
  const context=vm.createContext({document:doc,requestAnimationFrame:f=>f(),fetch:async(path)=>({ok:true,json:async()=>path==='/api/status'?{mode:'customer'}:path==='/api/guide'?[{category:'支付',questions:[{faq_id:'payment_001',question:'店铺支持哪些支付方式？',conditions:'咨询支付渠道'}]}]:fixture})});
  const source=fs.readFileSync('web/customer.html','utf8').split('<script>')[1].split('</script>')[0];
  vm.runInContext(source,context);
  await new Promise(resolve=>setImmediate(resolve));
  await vm.runInContext("send('可以怎么付款？付款完之后什么时候发货')",context);
  const message=elements.messages.children.at(-1),body=message.children[1];
  const answerAt=body.children.findIndex(n=>n.textContent==='支持微信支付和支付宝。');
  const questionAt=body.children.findIndex(n=>n.textContent===fixture.message);
  const optionsAt=body.children.findIndex(n=>n.className==='options');
  assert(answerAt>=0&&answerAt<questionAt&&questionAt<optionsAt,'Known answer must precede question and buttons');
  assert.equal(body.children[optionsAt].children.length,2);
  console.log('PASS: actual page script renders payment answer, shipping question, then two condition buttons.');
})().catch(error=>{console.error(error);process.exitCode=1;});
