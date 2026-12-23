"""B05 Semester I final: small standard-library-only HTTP prototype.

SQLite metadata and local folders simulate the proposed PostgreSQL and
independent storage services. Recovery reconciles replica status at startup.
Use only synthetic inputs; local testing only, not production deployment.
"""
import hashlib
from contextlib import contextmanager
import json
import os
import re
import sqlite3
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

TOKEN = 'demo-prosecutor'
VALID_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$')
PATH_RE = re.compile(r'^/cases/([^/]+)/documents/([^/]+)/versions/([^/]+)$')


def hash_bytes(b):
    return hashlib.sha256(b).hexdigest()


class B05Service:
    def __init__(self, root, replica_enabled=True):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.a = self.root / 'node_a'
        self.b = self.root / 'node_b'
        self.a.mkdir(exist_ok=True)
        self.b.mkdir(exist_ok=True)
        self.db_path = self.root / 'metadata.sqlite3'
        self.lock = threading.RLock()
        self.node_a_up = True
        self.replica_enabled = replica_enabled
        with self._db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS versions (
                case_id TEXT NOT NULL, document_id TEXT NOT NULL, version INTEGER NOT NULL,
                sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('AVAILABLE')),
                PRIMARY KEY(case_id,document_id,version))''')
            db.execute('''CREATE TABLE IF NOT EXISTS replicas (
                case_id TEXT NOT NULL, document_id TEXT NOT NULL, version INTEGER NOT NULL,
                node TEXT NOT NULL CHECK(node IN ('A','B')),
                state TEXT NOT NULL CHECK(state IN ('VERIFIED','PENDING','COPYING','INVALID')),
                PRIMARY KEY(case_id,document_id,version,node))''')
            self.startup_recovery = self._recover_replica_states(db)

    def _recover_replica_states(self, db):
        """Conservatively reconcile Node B after a simulated process restart.

        A COPYING state can mean that the previous process stopped between
        writing bytes and committing VERIFIED. A complete file with the
        authoritative hash can be promoted; all other COPY/VERIFIED states
        become INVALID. Never promote partial .part files.
        """
        summary = {'promoted': 0, 'invalidated': 0, 'unchanged': 0}
        rows = db.execute(
            """SELECT r.case_id,r.document_id,r.version,r.state,
                      v.sha256,v.size_bytes FROM replicas AS r
                      JOIN versions AS v ON
                      r.case_id=v.case_id AND
                      r.document_id=v.document_id AND
                      r.version=v.version
                      WHERE r.node='B' AND r.state IN ('COPYING','VERIFIED')"""
        ).fetchall()
        for case, doc, ver, old_state, sha, size in rows:
            key = (case, doc, ver)
            try:
                data = self._file('B', key).read_bytes()
                valid = len(data) == size and hash_bytes(data) == sha
            except OSError:
                valid = False
            new_state = 'VERIFIED' if valid else 'INVALID'
            if old_state == new_state:
                summary['unchanged'] += 1
            else:
                self._set_state(db, key, 'B', new_state)
                summary['promoted' if valid else 'invalidated'] += 1
        db.commit()
        return summary

    @contextmanager
    def _db(self):
        connection = sqlite3.connect(self.db_path, timeout=5)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _file(self, node, key):
        case, doc, ver = key
        return (self.a if node == 'A' else self.b) / case / doc / f'v{ver}.pdf'

    def _record(self, db, key):
        return db.execute('SELECT sha256,size_bytes FROM versions WHERE case_id=? AND document_id=? AND version=?', key).fetchone()

    def _state(self, db, key, node):
        r = db.execute('SELECT state FROM replicas WHERE case_id=? AND document_id=? AND version=? AND node=?', (*key, node)).fetchone()
        return r[0] if r else None

    def _set_state(self, db, key, node, state):
        db.execute('INSERT INTO replicas VALUES(?,?,?,?,?) ON CONFLICT(case_id,document_id,version,node) DO UPDATE SET state=excluded.state', (*key, node, state))

    def _atomic_write(self, dest, data):
        dest.parent.mkdir(parents=True, exist_ok=True)
        temp = dest.parent / ('.' + uuid.uuid4().hex + '.part')
        try:
            with temp.open('wb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, dest)
        finally:
            temp.unlink(missing_ok=True)

    def upload(self, key, data):
        if not data.startswith(b'%PDF-'):
            return 400, {'error': 'INVALID_PDF'}
        sha = hash_bytes(data)
        with self.lock, self._db() as db:
            prior = self._record(db, key)
            if prior is not None:
                if prior == (sha, len(data)):
                    return 200, {'result': 'IDENTICAL_RETRY', 'sha256': sha}
                return 409, {'error': 'DOCUMENT_VERSION_CONFLICT'}
            if not self.node_a_up:
                return 503, {'error': 'PRIMARY_UNAVAILABLE'}
            dest = self._file('A', key)
            self._atomic_write(dest, data)
            if hash_bytes(dest.read_bytes()) != sha:
                return 503, {'error': 'PRIMARY_VERIFICATION_FAILED'}
            db.execute('INSERT INTO versions VALUES(?,?,?,?,?,?)', (*key, sha, len(data), 'AVAILABLE'))
            self._set_state(db, key, 'A', 'VERIFIED')
            if self.replica_enabled:
                self._set_state(db, key, 'B', 'PENDING')
            db.commit()
            return 201, {'result': 'CREATED', 'sha256': sha, 'bytes': len(data)}

    def retrieve(self, key):
        with self.lock, self._db() as db:
            rec = self._record(db, key)
            if rec is None:
                return 404, {'error': 'DOCUMENT_NOT_FOUND'}, None, None
            sha, size = rec
            for node in ('A','B'):
                if node == 'A' and not self.node_a_up:
                    continue
                if node == 'B' and (not self.replica_enabled or self._state(db,key,'B') != 'VERIFIED'):
                    continue
                path = self._file(node,key)
                try:
                    data = path.read_bytes()
                except OSError:
                    continue
                if len(data) == size and hash_bytes(data) == sha:
                    return 200, None, data, node
            return 503, {'error': 'VERIFIED_COPY_UNAVAILABLE'}, None, None

    def replicate(self, key, interrupt=False):
        with self.lock, self._db() as db:
            rec = self._record(db, key)
            if rec is None:
                return 404, {'error': 'DOCUMENT_NOT_FOUND'}
            if not self.replica_enabled:
                return 409, {'error': 'REPLICATION_DISABLED'}
            if not self.node_a_up:
                return 503, {'error': 'PRIMARY_UNAVAILABLE'}
            try:
                data = self._file('A',key).read_bytes()
            except OSError:
                return 503, {'error': 'PRIMARY_UNAVAILABLE'}
            sha, size = rec
            if len(data) != size or hash_bytes(data) != sha:
                self._set_state(db,key,'B','INVALID')
                db.commit()
                return 503, {'error': 'PRIMARY_VERIFICATION_FAILED'}
            self._set_state(db,key,'B','COPYING')
            db.commit()
            dest = self._file('B',key)
            dest.parent.mkdir(parents=True,exist_ok=True)
            tmp = dest.parent / ('.' + uuid.uuid4().hex + '.part')
            try:
                if interrupt:
                    with tmp.open('wb') as out:
                        out.write(data[:max(1,len(data)//2)])
                    self._set_state(db,key,'B','INVALID')
                    db.commit()
                    # Keep the temporary file so the evidence shows the partial state.
                    return 503, {'error':'TRANSFER_INTERRUPTED','partial_bytes':tmp.stat().st_size,'replica_state':'INVALID'}
                self._atomic_write(dest,data)
                stored = dest.read_bytes()
                if len(stored) != size or hash_bytes(stored) != sha:
                    self._set_state(db,key,'B','INVALID')
                    db.commit()
                    return 503, {'error':'REPLICA_VERIFICATION_FAILED'}
                self._set_state(db,key,'B','VERIFIED')
                db.commit()
                for leftover in dest.parent.glob('.*.part'):
                    leftover.unlink(missing_ok=True)
                return 200, {'result':'VERIFIED','sha256':sha,'bytes':size}
            finally:
                if not interrupt:
                    tmp.unlink(missing_ok=True)

    def state(self, key):
        with self.lock, self._db() as db:
            rec = self._record(db,key)
            if rec is None:
                return {'exists':False}
            parent = self._file('B',key).parent
            return {'exists':True,'sha256':rec[0],'size_bytes':rec[1],
                    'node_a_up':self.node_a_up,'node_a_state':self._state(db,key,'A'),
                    'node_b_state':self._state(db,key,'B'),
                    'partial_files':[{'name':p.name,'bytes':p.stat().st_size} for p in parent.glob('.*.part')] if parent.exists() else []}


class Handler(BaseHTTPRequestHandler):
    server_version = 'B05Demo/1.0'
    def log_message(self, fmt, *args):
        return

    def respond(self, code, data, raw=False, source=None):
        payload = data if raw else json.dumps(data, sort_keys=True).encode()
        self.send_response(code)
        self.send_header('Content-Type','application/pdf' if raw else 'application/json')
        self.send_header('Content-Length',str(len(payload)))
        if source:
            self.send_header('X-Storage-Node',source)
        self.end_headers()
        self.wfile.write(payload)

    def _key(self, path):
        m = PATH_RE.fullmatch(path)
        if m is None:
            return None
        case, doc, version = m.groups()
        if not VALID_ID.fullmatch(case) or not VALID_ID.fullmatch(doc) or not version.isdecimal() or int(version) < 1:
            return None
        return case,doc,int(version)

    def _authorized(self):
        return self.headers.get('Authorization') == 'Bearer ' + TOKEN

    def do_GET(self):
        parsed = urlparse(self.path)
        if not self._authorized():
            return self.respond(403,{'error':'ACCESS_DENIED'})
        if parsed.path == '/health':
            return self.respond(200,{'status':'ok','metadata_backend':'sqlite-simulation', 'startup_recovery': self.server.service.startup_recovery})
        if parsed.path.startswith('/admin/state/'):
            key = self._key(parsed.path[len('/admin/state'):])
            return self.respond(200,self.server.service.state(key)) if key else self.respond(400,{'error':'INVALID_REQUEST'})
        key = self._key(parsed.path)
        if key is None:
            return self.respond(400,{'error':'INVALID_REQUEST'})
        code, problem, payload, source = self.server.service.retrieve(key)
        return self.respond(code,payload,raw=True,source=source) if code==200 else self.respond(code,problem)

    def do_PUT(self):
        if not self._authorized():
            return self.respond(403,{'error':'ACCESS_DENIED'})
        key = self._key(urlparse(self.path).path)
        if key is None:
            return self.respond(400,{'error':'INVALID_REQUEST'})
        try:
            size = int(self.headers.get('Content-Length','0'))
        except ValueError:
            return self.respond(400, {'error': 'INVALID_SIZE'})
        if size < 1 or size > 5*1024*1024:
            return self.respond(400,{'error':'INVALID_SIZE'})
        code, payload = self.server.service.upload(key,self.rfile.read(size))
        return self.respond(code,payload)

    def do_POST(self):
        if not self._authorized():
            return self.respond(403,{'error':'ACCESS_DENIED'})
        parsed = urlparse(self.path)
        if parsed.path == '/admin/node-a':
            up = parse_qs(parsed.query).get('up',[''])[0]
            if up not in ('0','1'):
                return self.respond(400,{'error':'INVALID_REQUEST'})
            self.server.service.node_a_up = up == '1'
            return self.respond(200,{'node_a_up':self.server.service.node_a_up})
        if parsed.path.startswith('/admin/replicate'):
            key = self._key(parsed.path[len('/admin/replicate'):])
            if key is None:
                return self.respond(400,{'error':'INVALID_REQUEST'})
            interruption = parse_qs(parsed.query).get('interrupt',['0'])[0] == '1'
            code, payload = self.server.service.replicate(key,interrupt=interruption)
            return self.respond(code,payload)
        return self.respond(404,{'error':'NOT_FOUND'})


def make_server(root, port=0, replica_enabled=True):
    server = ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.service = B05Service(root,replica_enabled=replica_enabled)
    return server


if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--data-dir',default='.demo-data')
    ap.add_argument('--port',type=int,default=8765)
    ap.add_argument('--single-node',action='store_true')
    args=ap.parse_args()
    srv=make_server(args.data_dir,args.port,not args.single_node)
    print(f'B05 ready http://127.0.0.1:{srv.server_address[1]}',flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


