import hashlib
from contextlib import closing
import sqlite3
import json
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from app import make_server

URL = '/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2'
PDF = b'%PDF-1.4\n' + b'X'*(1024*1024-9)

class B05Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = make_server(self.tmp.name)
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.base = 'http://127.0.0.1:'+str(self.server.server_address[1])

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()

    def call(self, method, path=URL, data=None, token='demo-prosecutor'):
        headers={'Authorization':'Bearer '+token}
        if data is not None: headers['Content-Type']='application/pdf'
        req=Request(self.base+path,data=data,headers=headers,method=method)
        try:
            with urlopen(req,timeout=4) as r:
                return r.status,dict(r.headers),r.read()
        except HTTPError as e:
            return e.code,dict(e.headers),e.read()

    def upload(self):
        return self.call('PUT',data=PDF)

    def test_normal_upload_retrieval_and_sha256(self):
        self.assertEqual(self.upload()[0],201)
        status, hdr, payload=self.call('GET')
        self.assertEqual(status,200)
        self.assertEqual(hdr['X-Storage-Node'],'A')
        self.assertEqual(hashlib.sha256(payload).hexdigest(),hashlib.sha256(PDF).hexdigest())

    def test_interrupted_replication_reject_then_retry(self):
        self.upload()
        st,_,body=self.call('POST','/admin/replicate'+URL+'?interrupt=1')
        self.assertEqual(st,503)
        self.assertEqual(json.loads(body)['error'],'TRANSFER_INTERRUPTED')
        state=json.loads(self.call('GET','/admin/state'+URL)[2])
        self.assertEqual(state['node_b_state'],'INVALID')
        self.assertEqual(state['partial_files'][0]['bytes'],len(PDF)//2)
        self.assertEqual(self.call('GET')[0],200)  # A still available
        self.call('POST','/admin/node-a?up=0')
        st,_,body=self.call('GET')
        self.assertEqual(st,503)
        self.assertEqual(json.loads(body)['error'],'VERIFIED_COPY_UNAVAILABLE')
        self.call('POST','/admin/node-a?up=1')
        self.assertEqual(self.call('POST','/admin/replicate'+URL)[0],200)
        self.call('POST','/admin/node-a?up=0')
        st,hdr,body=self.call('GET')
        self.assertEqual(st,200)
        self.assertEqual(hdr['X-Storage-Node'],'B')
        self.assertEqual(body,PDF)

    def test_duplicate_upload_and_conflict(self):
        self.assertEqual(self.upload()[0],201)
        self.assertEqual(self.upload()[0],200)
        self.assertEqual(self.call('PUT',data=PDF+b'different')[0],409)
        self.assertEqual(self.call('GET')[2],PDF)

    def test_access_control_and_bad_version(self):
        self.upload()
        self.assertEqual(self.call('GET',token='wrong')[0],403)
        self.assertEqual(self.call('GET',path=URL.replace('/2','/0'))[0],400)

    def test_corrupted_replica_never_served(self):
        self.upload()
        self.assertEqual(self.call('POST','/admin/replicate'+URL)[0],200)
        key=('LADA-DEMO-104','DOC-104-01',2)
        self.server.service._file('B',key).write_bytes(b'%PDF-corrupt')
        self.call('POST','/admin/node-a?up=0')
        self.assertEqual(self.call('GET')[0],503)

    def restart_server(self):
        """Simulate a restart using the same persistent files and SQLite DB."""
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.server = make_server(self.tmp.name)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = 'http://127.0.0.1:' + str(self.server.server_address[1])

    def test_restart_rejects_incomplete_copying_replica(self):
        self.upload()
        self.assertEqual(self.call('POST', '/admin/replicate'+URL+'?interrupt=1')[0], 503)
        # Simulate a crash before the previous worker committed INVALID.
        with closing(sqlite3.connect(self.server.service.db_path)) as db:
            db.execute("UPDATE replicas SET state='COPYING' WHERE node='B'")
            db.commit()
        self.restart_server()
        state = json.loads(self.call('GET', '/admin/state'+URL)[2])
        self.assertEqual(state['node_b_state'], 'INVALID')
        self.assertEqual(state['partial_files'][0]['bytes'], len(PDF)//2)
        self.assertEqual(self.server.service.startup_recovery['invalidated'], 1)
        self.call('POST', '/admin/node-a?up=0')
        self.assertEqual(self.call('GET')[0], 503)

    def test_restart_promotes_complete_copying_replica(self):
        self.upload()
        self.assertEqual(self.call('POST', '/admin/replicate'+URL)[0], 200)
        # Simulate crash between completed file publication and metadata update.
        with closing(sqlite3.connect(self.server.service.db_path)) as db:
            db.execute("UPDATE replicas SET state='COPYING' WHERE node='B'")
            db.commit()
        self.restart_server()
        state = json.loads(self.call('GET', '/admin/state'+URL)[2])
        self.assertEqual(state['node_b_state'], 'VERIFIED')
        self.assertEqual(self.server.service.startup_recovery['promoted'], 1)
        self.call('POST', '/admin/node-a?up=0')
        status, headers, body = self.call('GET')
        self.assertEqual(status, 200)
        self.assertEqual(headers['X-Storage-Node'], 'B')
        self.assertEqual(body, PDF)

    def test_replication_missing_primary_returns_http_503(self):
        self.upload()
        self.server.service._file('A', ('LADA-DEMO-104','DOC-104-01',2)).unlink()
        status, _, body = self.call('POST','/admin/replicate'+URL)
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(body)['error'], 'PRIMARY_UNAVAILABLE')
        self.assertEqual(self.call('GET')[0], 503)

if __name__ == '__main__': unittest.main()

