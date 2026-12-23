"""Alternative text-only live demo; starts a real local HTTP API automatically.

Run: python finals/src/demo_cli.py
This is intended for recording if a browser dashboard is not desired.
"""
import hashlib
import tempfile
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from app import make_server

PDF = (Path(__file__).resolve().parent / 'sample' / 'fictional-report.pdf').read_bytes()
DOCUMENT = '/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2'
TOKEN = 'Bearer demo-prosecutor'


def main():
    with tempfile.TemporaryDirectory(prefix='b05-finals-') as tmp:
        server = make_server(tmp)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = 'http://127.0.0.1:' + str(server.server_address[1])
        expected_sha = hashlib.sha256(PDF).hexdigest()

        def call(method, path=DOCUMENT, data=None):
            request = Request(base + path, data=data, method=method,
                              headers={'Authorization': TOKEN,
                                       **({'Content-Type': 'application/pdf'} if data else {})})
            try:
                with urlopen(request, timeout=6) as response:
                    return response.status, dict(response.headers), response.read()
            except HTTPError as problem:
                return problem.code, dict(problem.headers), problem.read()

        def show(n, name, method, path=DOCUMENT, data=None, code=None, source=None):
            status, headers, body = call(method, path, data)
            node = headers.get('X-Storage-Node', '-')
            print(f'{n}. {name}\n   HTTP {status} | Storage Node {node}')
            if headers.get('Content-Type') == 'application/pdf':
                print(f'   Returned {len(body):,} bytes | SHA-256 match: {hashlib.sha256(body).hexdigest() == expected_sha}')
                assert hashlib.sha256(body).hexdigest() == expected_sha
            else:
                print('   Result:', body.decode()[:220])
            if code is not None: assert status == code, (name,status,code)
            if source is not None: assert node == source, (name,node,source)
            print()
            return status,headers,body

        print('=' * 69)
        print('B05 FINAL: LIVE DOCUMENT STORAGE & FAILURE RECOVERY')
        print('Input: LADA-DEMO-104 / DOC-104-01 / version 2')
        print('Nodes A and B are local folders; Node A outage is simulated.')
        print('The requests and responses below come from a running HTTP server.')
        print('=' * 69)
        try:
            show(1,'Upload fictional document to A','PUT',data=PDF,code=201)
            show(2,'Retrieve normal copy from A','GET',code=200,source='A')
            show(3,'Interrupt transfer to Node B','POST','/admin/replicate'+DOCUMENT+'?interrupt=1',code=503)
            show(4,'Inspect B state: incomplete replica','GET','/admin/state'+DOCUMENT,code=200)
            show(5,'Simulate Node A unavailable','POST','/admin/node-a?up=0',code=200)
            show(6,'Retrieval fails safely; no verified B','GET',code=503)
            show(7,'Restore Node A','POST','/admin/node-a?up=1',code=200)
            show(8,'Retry complete replication to B','POST','/admin/replicate'+DOCUMENT,code=200)
            show(9,'Simulate A failure again','POST','/admin/node-a?up=0',code=200)
            show(10,'Retrieve verified copy from B','GET',code=200,source='B')
            print('PASS: primary retrieval, partial-copy rejection, and verified failover.')
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__ == '__main__':
    main()
