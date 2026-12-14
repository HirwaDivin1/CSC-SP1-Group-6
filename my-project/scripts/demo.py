"""Produce labeled raw normal/interrupted/recovery evidence over HTTP."""
import hashlib
import json
import sys
import tempfile
import threading
from datetime import datetime,timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request,urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'src'))
from app import make_server
PDF=b'%PDF-1.4\n' + b'X'*(1024*1024-9)
KEY='/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2'
OUT=Path(__file__).resolve().parents[1]/'evidence'/'tests'/'demonstration.json'

def main():
    with tempfile.TemporaryDirectory() as directory:
        s=make_server(directory); t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
        base=f'http://127.0.0.1:{s.server_address[1]}'
        def call(name,method,path=KEY,data=None):
            req=Request(base+path,method=method,data=data,headers={'Authorization':'Bearer demo-prosecutor'})
            try:
                with urlopen(req,timeout=5) as resp: code,head,body=resp.status,dict(resp.headers),resp.read()
            except HTTPError as e:
                code,head,body=e.code,dict(e.headers),e.read()
            record={'step':name,'method':method,'path':path,'status':code,'source':head.get('X-Storage-Node'),'response_bytes':len(body)}
            if head.get('Content-Type')=='application/pdf':
                record['returned_sha256']=hashlib.sha256(body).hexdigest()
                record['matches_expected_sha256']=body==PDF
            else: record['response']=json.loads(body)
            events.append(record)
            return record
        events=[]
        try:
            call('upload','PUT',data=PDF)
            call('normal_get','GET')
            call('interrupt_replication','POST','/admin/replicate'+KEY+'?interrupt=1')
            call('saved_state_after_interrupt','GET','/admin/state'+KEY)
            call('node_a_down','POST','/admin/node-a?up=0')
            call('adverse_get_no_verified_replica','GET')
            call('node_a_restore','POST','/admin/node-a?up=1')
            call('retry_replication','POST','/admin/replicate'+KEY)
            call('saved_state_after_retry','GET','/admin/state'+KEY)
            call('node_a_down_again','POST','/admin/node-a?up=0')
            call('recovered_get_from_b','GET')
            observed = {e['step']: e for e in events}
            assert observed['upload']['status'] == 201
            assert observed['normal_get']['status'] == 200 and observed['normal_get']['source'] == 'A'
            assert observed['normal_get']['matches_expected_sha256']
            assert observed['interrupt_replication']['status'] == 503
            assert observed['saved_state_after_interrupt']['response']['node_b_state'] == 'INVALID'
            assert observed['adverse_get_no_verified_replica']['status'] == 503
            assert observed['retry_replication']['status'] == 200
            assert observed['saved_state_after_retry']['response']['node_b_state'] == 'VERIFIED'
            assert observed['recovered_get_from_b']['status'] == 200
            assert observed['recovered_get_from_b']['source'] == 'B'
            assert observed['recovered_get_from_b']['matches_expected_sha256']
            result={'run_utc':datetime.now(timezone.utc).isoformat(),'workload_bytes':len(PDF),'expected_sha256':hashlib.sha256(PDF).hexdigest(),'backend':'SQLite metadata and local directories (simulation)','result':'PASS','events':events}
            OUT.parent.mkdir(parents=True,exist_ok=True);OUT.write_text(json.dumps(result,indent=2)+'\n')
            for event in events: print(event['step'],event['status'],event['source'] or '-',event.get('response',{}))
            print('PASS: normal, interrupted and recovered retrieval matched expectations')
            print('Evidence:',OUT.relative_to(Path(__file__).resolve().parents[1]))
        finally:
            s.shutdown();s.server_close();t.join()
if __name__=='__main__':main()

