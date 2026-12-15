"""Verify idle browser connections do not prevent serving the page or API."""
import json,socket,urllib.request
from pathlib import Path
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
root='http://127.0.0.1:8766'
def get(path,payload=None):
 req=urllib.request.Request(root+path,data=json.dumps(payload).encode() if payload else None,headers={'Content-Type':'application/json'})
 with opener.open(req,timeout=5) as r:return r.status,r.read()
idle=socket.create_connection(('127.0.0.1',8766),timeout=5)
partial=socket.create_connection(('127.0.0.1',8766),timeout=5)
try:
 partial.sendall(b'GET / HTTP/1.1\r\nHost: localhost\r\n')
 code,html=get('/');assert code==200 and '配件小站' in html.decode()
 code,status=get('/api/status');status=json.loads(status);assert code==200
 code,reply=get('/api/ask',{'text':'怎么付款？付款后什么时候发货'});reply=json.loads(reply)
 assert code==200 and reply['action']=='clarify' and reply['answers'][0]['faq_id']=='payment_001'
 code,second=get('/api/ask',{'text':'预售','session':reply['session']});second=json.loads(second)
 assert code==200 and second['answer']['faq_id']=='shipping_002'
 report={'idle_socket_and_partial_header_held_open':True,'page_status':200,'api_status':status,'multi_question_followup_passed':True}
 Path('runs').mkdir(exist_ok=True)
 Path('runs/transport_check.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False,indent=2))
finally:idle.close();partial.close()
