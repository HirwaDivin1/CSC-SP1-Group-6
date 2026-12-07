
"""B05 Assignment 5 local HTTP prototype.

SQLite and local folders simulate the target PostgreSQL
metadata database and independent storage nodes.
"""

import hashlib
import json
import os
import re
import sqlite3
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

TOKEN = "demo-prosecutor"
VALID_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
PATH_RE = re.compile(
    r"^/cases/([^/]+)/documents/([^/]+)/versions/([^/]+)$"
)


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


class B05Service:
    def __init__(self, root, replica_enabled=True):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.a = self.root / "node_a"
        self.b = self.root / "node_b"
        self.a.mkdir(exist_ok=True)
        self.b.mkdir(exist_ok=True)
        self.db_path = self.root / "metadata.sqlite3"
        self.lock = threading.RLock()
        self.node_a_up = True
        self.replica_enabled = replica_enabled

        with self._db() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS versions (
                    case_id TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    state TEXT NOT NULL
                        CHECK(state IN ('AVAILABLE')),
                    PRIMARY KEY(case_id, document_id, version)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS replicas (
                    case_id TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    node TEXT NOT NULL
                        CHECK(node IN ('A','B')),
                    state TEXT NOT NULL
                        CHECK(state IN (
                            'VERIFIED','PENDING','COPYING','INVALID'
                        )),
                    PRIMARY KEY(case_id, document_id, version, node)
                )
            """)

    def _db(self):
        return sqlite3.connect(self.db_path, timeout=5)

    def _file(self, node, key):
        case, doc, ver = key
        base = self.a if node == "A" else self.b
        return base / case / doc / f"v{ver}.pdf"

    def _record(self, db, key):
        return db.execute(
            """SELECT sha256, size_bytes FROM versions
               WHERE case_id=? AND document_id=? AND version=?""",
            key
        ).fetchone()

    def _state(self, db, key, node):
        row = db.execute(
            """SELECT state FROM replicas
               WHERE case_id=? AND document_id=?
               AND version=? AND node=?""",
            (*key, node)
        ).fetchone()
        return row[0] if row else None

    def _set_state(self, db, key, node, state):
        db.execute(
            """INSERT INTO replicas VALUES(?,?,?,?,?)
               ON CONFLICT(case_id,document_id,version,node)
               DO UPDATE SET state=excluded.state""",
            (*key, node, state)
        )

    def _atomic_write(self, dest, data):
        dest.parent.mkdir(parents=True, exist_ok=True)
        temp = dest.parent / ("." + uuid.uuid4().hex + ".part")
        try:
            with temp.open("wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, dest)
        finally:
            temp.unlink(missing_ok=True)

    def upload(self, key, data):
        if not data.startswith(b"%PDF-"):
            return 400, {"error": "INVALID_PDF"}

        sha = hash_bytes(data)

        with self.lock, self._db() as db:
            prior = self._record(db, key)

            if prior is not None:
                if prior == (sha, len(data)):
                    return 200, {
                        "result": "IDENTICAL_RETRY",
                        "sha256": sha
                    }
                return 409, {
                    "error": "DOCUMENT_VERSION_CONFLICT"
                }

            if not self.node_a_up:
                return 503, {"error": "PRIMARY_UNAVAILABLE"}

            dest = self._file("A", key)
            self._atomic_write(dest, data)

            if hash_bytes(dest.read_bytes()) != sha:
                return 503, {
                    "error": "PRIMARY_VERIFICATION_FAILED"
                }

            db.execute(
                "INSERT INTO versions VALUES(?,?,?,?,?,?)",
                (*key, sha, len(data), "AVAILABLE")
            )
            self._set_state(db, key, "A", "VERIFIED")

            if self.replica_enabled:
                self._set_state(db, key, "B", "PENDING")

            db.commit()
            return 201, {
                "result": "CREATED",
                "sha256": sha,
                "bytes": len(data)
            }

    def retrieve(self, key):
        with self.lock, self._db() as db:
            record = self._record(db, key)

            if record is None:
                return 404, {
                    "error": "DOCUMENT_NOT_FOUND"
                }, None, None

            sha, size = record

            for node in ("A", "B"):
                if node == "A" and not self.node_a_up:
                    continue

                if node == "B":
                    if not self.replica_enabled:
                        continue
                    if self._state(db, key, "B") != "VERIFIED":
                        continue

                path = self._file(node, key)

                try:
                    data = path.read_bytes()
                except OSError:
                    continue

                if len(data) == size and hash_bytes(data) == sha:
                    return 200, None, data, node

            return 503, {
                "error": "VERIFIED_COPY_UNAVAILABLE"
            }, None, None

    def replicate(self, key, interrupt=False):
        with self.lock, self._db() as db:
            record = self._record(db, key)

            if record is None:
                return 404, {"error": "DOCUMENT_NOT_FOUND"}

            if not self.replica_enabled:
                return 409, {"error": "REPLICATION_DISABLED"}

            if not self.node_a_up:
                return 503, {"error": "PRIMARY_UNAVAILABLE"}

            data = self._file("A", key).read_bytes()
            sha, size = record

            if len(data) != size or hash_bytes(data) != sha:
                self._set_state(db, key, "B", "INVALID")
                db.commit()
                return 503, {
                    "error": "PRIMARY_VERIFICATION_FAILED"
                }

            self._set_state(db, key, "B", "COPYING")
            db.commit()

            dest = self._file("B", key)
            dest.parent.mkdir(parents=True, exist_ok=True)
            temp = dest.parent / (
                "." + uuid.uuid4().hex + ".part"
            )

            try:
                if interrupt:
                    with temp.open("wb") as stream:
                        stream.write(
                            data[:max(1, len(data) // 2)]
                        )

                    self._set_state(db, key, "B", "INVALID")
                    db.commit()

                    return 503, {
                        "error": "TRANSFER_INTERRUPTED",
                        "partial_bytes": temp.stat().st_size,
                        "replica_state": "INVALID"
                    }

                self._atomic_write(dest, data)
                stored = dest.read_bytes()

                if (
                    len(stored) != size
                    or hash_bytes(stored) != sha
                ):
                    self._set_state(db, key, "B", "INVALID")
                    db.commit()
                    return 503, {
                        "error": "REPLICA_VERIFICATION_FAILED"
                    }

                self._set_state(db, key, "B", "VERIFIED")
                db.commit()

                for leftover in dest.parent.glob(".*.part"):
                    leftover.unlink(missing_ok=True)

                return 200, {
                    "result": "VERIFIED",
                    "sha256": sha,
                    "bytes": size
                }

            finally:
                if not interrupt:
                    temp.unlink(missing_ok=True)

    def state(self, key):
        with self.lock, self._db() as db:
            record = self._record(db, key)

            if record is None:
                return {"exists": False}

            parent = self._file("B", key).parent

            partial = []
            if parent.exists():
                partial = [
                    {
                        "name": p.name,
                        "bytes": p.stat().st_size
                    }
                    for p in parent.glob(".*.part")
                ]

            return {
                "exists": True,
                "sha256": record[0],
                "size_bytes": record[1],
                "node_a_up": self.node_a_up,
                "node_a_state": self._state(db, key, "A"),
                "node_b_state": self._state(db, key, "B"),
                "partial_files": partial
            }


class Handler(BaseHTTPRequestHandler):
    server_version = "B05Demo/1.0"

    def log_message(self, fmt, *args):
        return

    def respond(self, code, data, raw=False, source=None):
        if raw:
            payload = data
        else:
            payload = json.dumps(data, sort_keys=True).encode()

        self.send_response(code)
        self.send_header(
            "Content-Type",
            "application/pdf" if raw else "application/json"
        )
        self.send_header("Content-Length", str(len(payload)))

        if source:
            self.send_header("X-Storage-Node", source)

        self.end_headers()
        self.wfile.write(payload)

    def _key(self, path):
        match = PATH_RE.fullmatch(path)

        if match is None:
            return None

        case, doc, version = match.groups()

        if (
            not VALID_ID.fullmatch(case)
            or not VALID_ID.fullmatch(doc)
            or not version.isdecimal()
            or int(version) < 1
        ):
            return None

        return case, doc, int(version)

    def _authorized(self):
        return (
            self.headers.get("Authorization")
            == "Bearer " + TOKEN
        )

    def do_GET(self):
        parsed = urlparse(self.path)

        if not self._authorized():
            return self.respond(
                403, {"error": "ACCESS_DENIED"}
            )

        if parsed.path == "/health":
            return self.respond(200, {
                "status": "ok",
                "metadata_backend": "sqlite-simulation"
            })

        if parsed.path.startswith("/admin/state/"):
            key = self._key(
                parsed.path[len("/admin/state"):]
            )

            if key:
                return self.respond(
                    200, self.server.service.state(key)
                )

            return self.respond(
                400, {"error": "INVALID_REQUEST"}
            )

        key = self._key(parsed.path)

        if key is None:
            return self.respond(
                400, {"error": "INVALID_REQUEST"}
            )

        code, problem, payload, source = (
            self.server.service.retrieve(key)
        )

        if code == 200:
            return self.respond(
                code, payload, raw=True, source=source
            )

        return self.respond(code, problem)

    def do_PUT(self):
        if not self._authorized():
            return self.respond(
                403, {"error": "ACCESS_DENIED"}
            )

        key = self._key(urlparse(self.path).path)

        if key is None:
            return self.respond(
                400, {"error": "INVALID_REQUEST"}
            )

        try:
            size = int(
                self.headers.get("Content-Length", "0")
            )
        except ValueError:
            return self.respond(
                400, {"error": "INVALID_SIZE"}
            )

        if size < 1 or size > 5 * 1024 * 1024:
            return self.respond(
                400, {"error": "INVALID_SIZE"}
            )

        code, payload = self.server.service.upload(
            key, self.rfile.read(size)
        )

        return self.respond(code, payload)

    def do_POST(self):
        if not self._authorized():
            return self.respond(
                403, {"error": "ACCESS_DENIED"}
            )

        parsed = urlparse(self.path)

        if parsed.path == "/admin/node-a":
            up = parse_qs(parsed.query).get("up", [""])[0]

            if up not in ("0", "1"):
                return self.respond(
                    400, {"error": "INVALID_REQUEST"}
                )

            self.server.service.node_a_up = up == "1"

            return self.respond(200, {
                "node_a_up": self.server.service.node_a_up
            })

        if parsed.path.startswith("/admin/replicate"):
            key = self._key(
                parsed.path[len("/admin/replicate"):]
            )

            if key is None:
                return self.respond(
                    400, {"error": "INVALID_REQUEST"}
                )

            interrupt = (
                parse_qs(parsed.query).get(
                    "interrupt", ["0"]
                )[0] == "1"
            )

            code, payload = self.server.service.replicate(
                key, interrupt=interrupt
            )

            return self.respond(code, payload)

        return self.respond(
            404, {"error": "NOT_FOUND"}
        )


def make_server(root, port=0, replica_enabled=True):
    server = ThreadingHTTPServer(
        ("127.0.0.1", port), Handler
    )
    server.service = B05Service(
        root, replica_enabled=replica_enabled
    )
    return server


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data-dir", default=".demo-data"
    )
    parser.add_argument(
        "--port", type=int, default=8765
    )
    parser.add_argument(
        "--single-node", action="store_true"
    )

    args = parser.parse_args()

    server = make_server(
        args.data_dir,
        args.port,
        not args.single_node
    )

    print(
        f"B05 ready http://127.0.0.1:"
        f"{server.server_address[1]}",
        flush=True
    )

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

