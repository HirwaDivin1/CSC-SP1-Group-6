"""Recorded, deterministic crash-window simulation and startup reconciliation.

The database state injection simulates an interrupted worker; no real process
crash or network failure is claimed. Uses the persistent SQLite/data directory
across HTTP service restarts. Saves auditable raw responses and saved states.
"""
import hashlib
import json
import sqlite3
import sys
import tempfile
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from app import make_server

PDF = b'%PDF-1.4\n' + b'X' * (1024 * 1024 - 9)
KEY = '/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2'
OUT = Path(__file__).resolve().parents[1] / 'evidence' / 'tests' / 'restart_reconciliation.json'


def main():
    with tempfile.TemporaryDirectory() as directory:
        server = None
        thread = None
        base = ''
        events = []

        def start():
            nonlocal server, thread, base
            server = make_server(directory)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = 'http://127.0.0.1:' + str(server.server_address[1])

        def stop():
            if server is not None:
                server.shutdown()
                server.server_close()
                thread.join()

        def call(label, method, path, data=None):
            req = Request(base + path, data=data, method=method,
                          headers={'Authorization': 'Bearer demo-prosecutor'})
            try:
                with urlopen(req, timeout=5) as r:
                    status, headers, body = r.status, dict(r.headers), r.read()
            except HTTPError as e:
                status, headers, body = e.code, dict(e.headers), e.read()
            event = {'step': label, 'http_status': status,
                     'source': headers.get('X-Storage-Node'), 'response_bytes': len(body)}
            if headers.get('Content-Type') == 'application/pdf':
                event['content_matches'] = body == PDF
                event['sha256'] = hashlib.sha256(body).hexdigest()
            else:
                event['response'] = json.loads(body)
            events.append(event)
            return event

        def inject_copying():
            # Simulate a crash after COPYING was committed but before final status.
            with closing(sqlite3.connect(server.service.db_path)) as db:
                db.execute("UPDATE replicas SET state='COPYING' WHERE node='B'")
                db.commit()

        try:
            start()
            assert call('upload', 'PUT', KEY, PDF)['http_status'] == 201
            assert call('interrupt_half', 'POST', '/admin/replicate' + KEY + '?interrupt=1')['http_status'] == 503
            inject_copying()
            stop()
            start()
            health = call('restart_with_partial_b', 'GET', '/health')
            assert health['response']['startup_recovery']['invalidated'] == 1
            state = call('state_after_partial_restart', 'GET', '/admin/state' + KEY)
            assert state['response']['node_b_state'] == 'INVALID'
            call('disable_a', 'POST', '/admin/node-a?up=0')
            assert call('reject_partial_b', 'GET', KEY)['http_status'] == 503
            call('restore_a', 'POST', '/admin/node-a?up=1')
            assert call('retry_replication', 'POST', '/admin/replicate' + KEY)['http_status'] == 200
            inject_copying()
            stop()
            start()
            health = call('restart_with_complete_b', 'GET', '/health')
            assert health['response']['startup_recovery']['promoted'] == 1
            state = call('state_after_completed_restart', 'GET', '/admin/state' + KEY)
            assert state['response']['node_b_state'] == 'VERIFIED'
            call('disable_a_again', 'POST', '/admin/node-a?up=0')
            final = call('retrieve_verified_b', 'GET', KEY)
            assert final['http_status'] == 200 and final['source'] == 'B' and final['content_matches']

            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_text(json.dumps({
                'run_utc': datetime.now(timezone.utc).isoformat(),
                'method': 'simulated COPY state fault injection and restart, not physical crash',
                'file_size_bytes': len(PDF),
                'result': 'PASS', 'events': events
            }, indent=2) + '\n')
            for event in events:
                print(f"{event['step']}: HTTP {event['http_status']} source={event['source'] or '-'}")
            print('PASS: startup reconciliation protects partial bytes and promotes only verified complete bytes')
            print('Evidence:', OUT.relative_to(Path(__file__).resolve().parents[1]))
        finally:
            stop()


if __name__ == '__main__':
    main()
