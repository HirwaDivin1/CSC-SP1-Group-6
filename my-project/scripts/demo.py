
"""Normal retrieval, interrupted replication, and recovery evidence."""

import hashlib
import json
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from app import make_server

PDF = b"%PDF-1.4\n" + b"X" * (1024 * 1024 - 9)

KEY = (
    "/cases/LADA-DEMO-104"
    "/documents/DOC-104-01/versions/2"
)

OUT = (
    Path(__file__).resolve().parents[1]
    / "evidence" / "tests" / "demonstration.json"
)


def main():
    with tempfile.TemporaryDirectory() as directory:
        server = make_server(directory)
        thread = threading.Thread(
            target=server.serve_forever,
            daemon=True
        )
        thread.start()

        base = (
            "http://127.0.0.1:"
            + str(server.server_address[1])
        )
        events = []

        def call(name, method, path=KEY, data=None):
            req = Request(
                base + path,
                method=method,
                data=data,
                headers={
                    "Authorization":
                        "Bearer demo-prosecutor"
                }
            )

            try:
                with urlopen(req, timeout=5) as resp:
                    code = resp.status
                    headers = dict(resp.headers)
                    body = resp.read()

            except HTTPError as error:
                code = error.code
                headers = dict(error.headers)
                body = error.read()

            record = {
                "step": name,
                "method": method,
                "path": path,
                "status": code,
                "source": headers.get("X-Storage-Node"),
                "response_bytes": len(body)
            }

            if headers.get("Content-Type") == "application/pdf":
                record["returned_sha256"] = (
                    hashlib.sha256(body).hexdigest()
                )
                record["matches_expected_sha256"] = (
                    body == PDF
                )
            else:
                record["response"] = json.loads(body)

            events.append(record)
            return record

        try:
            call("upload", "PUT", data=PDF)
            call("normal_get", "GET")

            call(
                "interrupt_replication",
                "POST",
                "/admin/replicate" + KEY + "?interrupt=1"
            )

            call(
                "saved_state_after_interrupt",
                "GET",
                "/admin/state" + KEY
            )

            call(
                "node_a_down",
                "POST",
                "/admin/node-a?up=0"
            )

            call(
                "adverse_get_no_verified_replica",
                "GET"
            )

            call(
                "node_a_restore",
                "POST",
                "/admin/node-a?up=1"
            )

            call(
                "retry_replication",
                "POST",
                "/admin/replicate" + KEY
            )

            call(
                "saved_state_after_retry",
                "GET",
                "/admin/state" + KEY
            )

            call(
                "node_a_down_again",
                "POST",
                "/admin/node-a?up=0"
            )

            call(
                "recovered_get_from_b",
                "GET"
            )

            result = {
                "run_utc": datetime.now(
                    timezone.utc
                ).isoformat(),
                "workload_bytes": len(PDF),
                "expected_sha256":
                    hashlib.sha256(PDF).hexdigest(),
                "backend":
                    "SQLite and local directory simulation",
                "events": events
            }

            OUT.parent.mkdir(
                parents=True, exist_ok=True
            )
            OUT.write_text(
                json.dumps(result, indent=2) + "\n"
            )

            for event in events:
                print(
                    event["step"],
                    event["status"],
                    event["source"] or "-",
                    event.get("response", {})
                )

            print("Evidence:", OUT)

        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    main()

