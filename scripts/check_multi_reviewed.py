"""HTTP replay of user-approved multi-question contracts; no gold state injection."""
import argparse,hashlib,json,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def call(url,payload=None):
    req=urllib.request.Request(url,data=json.dumps(payload,ensure_ascii=False).encode() if payload else None,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=30) as f:return json.load(f)
def answers(r):return [a['faq_id'] for a in (r.get('answers') or ([r['answer']] if r.get('answer') else []))]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--url',default='http://127.0.0.1:8766');parser.add_argument('--output',default='runs/http_check.json');args=parser.parse_args()
    out=ROOT/args.output
    out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists():raise ValueError('Preserve prior checks: use a new --output')
    path=ROOT/'data/evaluation/dialogues/cases.jsonl';rows=[json.loads(x) for x in path.read_text().splitlines()]
    expected={21:[(['payment_001'],'clarify'),(['shipping_001'],'answer')],22:[(['payment_001','returns_004'],'clarify')],23:[(['shipping_001'],'clarify'),(['order_003'],'answer')],24:[(['payment_001','shipping_002'],'answer_multiple')],25:[(['invoice_010'],'answer')],26:[([],'clarify'),(['shipping_001'],'clarify'),(['refund_002'],'answer')],27:[([],'clarify'),([],'clarify'),(['shipping_001'],'answer')],28:[(['invoice_004'],'answer')],29:[(['order_002'],'answer')],30:[(['payment_001','invoice_010','returns_004','warranty_001'],'answer_multiple')]}
    result={'status':call(args.url+'/api/status'),'case_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'cases':[],'failures':[],'independent_test':False}
    assert result['status']['version']=='v0.3.7-rules'
    guide=call(args.url+'/api/guide');questions=[q for g in guide for q in g['questions']]
    assert len(guide)==8 and len(questions)==80 and len({q['faq_id'] for q in questions})==80
    for q in questions:
        r=call(args.url+'/api/ask',{'text':q['question'],'guide_id':q['faq_id']})
        assert r['answer']['faq_id']==q['faq_id'] and r['route']=='guide_selection'
    r=call(args.url+'/api/ask',{'text':'发票要填什么信息'});sid=r['session'];tokens=[c['faq_id'] for c in r['candidates']]
    help_reply=call(args.url+'/api/ask',{'text':'帮助','session':sid});assert len(help_reply['guide'])==8
    for token,fid in [(tokens[0],'invoice_010'),(tokens[1],'invoice_002'),(tokens[0],'invoice_010')]:
        r=call(args.url+'/api/ask',{'text':'选择抬头','choice':token,'session':sid});assert r['answer']['faq_id']==fid
    for fid in ['payment_001','payment_001','invoice_010']:
        r=call(args.url+'/api/ask',{'text':'从导引选择问题','guide_id':fid,'session':sid});assert r['answer']['faq_id']==fid
    result['guide_checks']={'categories':8,'questions_selected':80,'help_preserves_prompt':True,'repeated_clarification_choices':3,'repeated_guide_choices':3}
    for index,row in enumerate(rows,1):
        assert row['human_reviewed'];sid=None;turns=[];checks=[]
        for text in [row['text']]+[t['user'] for t in row['followups']]:
            start=time.perf_counter();r=call(args.url+'/api/ask',{'text':text,'session':sid});sid=r['session'];turns.append({'user':text,'response':r,'elapsed_ms':round((time.perf_counter()-start)*1000,2)})
        targets=expected.get(index,[(row['expected_faq_ids'],'answer_multiple')])
        checks.append(len(turns)==len(targets))
        checks.extend(answers(t['response'])==ids and t['response']['action']==action for t,(ids,action) in zip(turns,targets))
        if index==21:checks.append(not turns[-1]['response']['candidates'])
        if index==23:checks.append('B订单' in turns[0]['response']['message'])
        if index==25:checks.append('没有收录' in turns[0]['response']['message'])
        if index==26:checks.append('关于退款' in turns[1]['response']['message'])
        if index==27:checks.append(not turns[-1]['response']['candidates'] and '退款' not in turns[-1]['response']['message'])
        passed=all(checks)
        result['cases'].append({'id':row['sample_id'],'passed':passed,'turns':turns})
        if not passed:result['failures'].append(row['sample_id'])
    result['passed']=len(rows)-len(result['failures']);result['total']=len(rows)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='cases'},ensure_ascii=False,indent=2))
    if result['failures']:raise SystemExit(1)
if __name__=='__main__':main()
