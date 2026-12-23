"""Actual loopback HTTP measurement and single-node comparison."""
import hashlib
import json
import platform
import statistics
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'src'))
from app import make_server

PATH='/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2'
PDF=b'%PDF-1.4\n' + b'X'*(1024*1024-9)
OUT=Path(__file__).resolve().parents[1]/'evidence'/'benchmark'/'benchmark.json'


def scenario(root, replica_enabled):
    server=make_server(root,replica_enabled=replica_enabled)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    base='http://127.0.0.1:'+str(server.server_address[1])
    def call(method,path=PATH,payload=None):
        headers={'Authorization':'Bearer demo-prosecutor'}
        request=Request(base+path,method=method,data=payload,headers=headers)
        start=time.perf_counter_ns()
        try:
            with urlopen(request,timeout=4) as r:
                status,headers,body=r.status,dict(r.headers),r.read()
        except HTTPError as e:
            status,headers,body=e.code,dict(e.headers),e.read()
        elapsed_ms=(time.perf_counter_ns()-start)/1_000_000
        return {'status':status,'source':headers.get('X-Storage-Node'),'elapsed_ms':round(elapsed_ms,3),'correct':status==200 and hashlib.sha256(body).digest()==hashlib.sha256(PDF).digest()}
    try:
        upload=call('PUT',payload=PDF)
        if replica_enabled: replica=call('POST',path='/admin/replicate'+PATH)
        else: replica=None
        warmup=call('GET')
        normal=[call('GET') for i in range(20)]
        call('POST',path='/admin/node-a?up=0')
        failover=[call('GET') for i in range(20)]
        return {'upload':upload,'replication':replica,'warmup':warmup,'normal_trials':normal,'node_a_unavailable_trials':failover}
    finally:
        server.shutdown(); server.server_close(); thread.join()


def summary(trials,threshold):
    valid=[x['elapsed_ms'] for x in trials if x['correct']]
    return {'count':len(trials),'successful_correct':len(valid),'meets_target':sum(1 for x in trials if x['correct'] and x['elapsed_ms']<=threshold),'target_ms':threshold,'median_success_ms':round(statistics.median(valid),3) if valid else None,'max_success_ms':max(valid) if valid else None,'failures':sum(not x['correct'] for x in trials)}

def main():
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        baseline=scenario(a,False)
        replicated=scenario(b,True)
    result={'utc_run_time':datetime.now(timezone.utc).isoformat(),'environment':{'python':platform.python_version(),'platform':platform.platform(),'machine':platform.machine(),'protocol':'127.0.0.1 HTTP','metadata':'SQLite (not PostgreSQL)','storage':'two local directories on same host','workload_bytes':len(PDF),'warmup_count':1,'trial_count':20},'baseline_single_node':baseline,'two_node_simulation':replicated,'summary':{'baseline_normal':summary(baseline['normal_trials'],2000),'replicated_normal':summary(replicated['normal_trials'],2000),'baseline_node_a_unavailable':summary(baseline['node_a_unavailable_trials'],5000),'replicated_node_a_unavailable':summary(replicated['node_a_unavailable_trials'],5000), 'replication_one_trial':{'status':replicated['replication']['status'], 'elapsed_ms':replicated['replication']['elapsed_ms'], 'success_http':replicated['replication']['status']==200, 'scope':'one HTTP-triggered local file copy with checksum verification, not 20-replication QT-02 acceptance'}}}
    # A benchmark result should not be marked complete if required baseline
    # correctness is broken. Timing targets are observations, not hard CI gates.
    sm = result['summary']
    assert sm['baseline_normal']['successful_correct'] == 20
    assert sm['replicated_normal']['successful_correct'] == 20
    assert sm['baseline_node_a_unavailable']['successful_correct'] == 0
    assert sm['replicated_node_a_unavailable']['successful_correct'] == 20
    assert sm['replication_one_trial']['success_http']
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result['summary'],indent=2))
    print('PASS: baseline and replicated scenarios produced expected correctness outcomes')
    print('Evidence:',OUT.relative_to(Path(__file__).resolve().parents[1]))

if __name__=='__main__': main()


