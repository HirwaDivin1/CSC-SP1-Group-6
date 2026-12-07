

import hashlib
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from app import make_server

URL = "/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2"
PDF = b"%PDF-1.4\n" + b"X" * (1024 * 1024 - 9)


class B05Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = make_server(self.tmp.name)
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            daemon=True
        )
        self.thread.start()
        self.base = (
            "http://127.0.0.1:"
            + str(self.server.server_address[1])
        )

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()

    def call(
        self, method, path=URL,
        data=None, token="demo-prosecutor"
    ):
        headers = {
            "Authorization": "Bearer " + token
        }

        if data is not None:
            headers["Content-Type"] = "application/pdf"

        req = Request(
            self.base + path,
            data=data,
            headers=headers,
            method=method
        )

        try:
            with urlopen(req, timeout=4) as response:
                return (
                    response.status,
                    dict(response.headers),
                    response.read()
                )
        except HTTPError as error:
            return (
                error.code,
                dict(error.headers),
                error.read()
            )

    def upload(self):
        return self.call("PUT", data=PDF)

    def test_normal_upload_retrieval_and_sha256(self):
        self.assertEqual(self.upload()[0], 201)

        status, headers, payload = self.call("GET")

        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Storage-Node"], "A")
        self.assertEqual(
            hashlib.sha256(payload).hexdigest(),
            hashlib.sha256(PDF).hexdigest()
        )

    def test_interrupted_replication_reject_then_retry(self):
        self.upload()

        status, _, body = self.call(
            "POST",
            "/admin/replicate" + URL + "?interrupt=1"
        )

        self.assertEqual(status, 503)
        self.assertEqual(
            json.loads(body)["error"],
            "TRANSFER_INTERRUPTED"
        )

        state = json.loads(
            self.call("GET", "/admin/state" + URL)[2]
        )

        self.assertEqual(
            state["node_b_state"], "INVALID"
        )
        self.assertEqual(
            state["partial_files"][0]["bytes"],
            len(PDF) // 2
        )

        # Node A is still available.
        self.assertEqual(self.call("GET")[0], 200)

        # Stop Node A and confirm partial B is rejected.
        self.call(
            "POST", "/admin/node-a?up=0"
        )

        status, _, body = self.call("GET")
        self.assertEqual(status, 503)
        self.assertEqual(
            json.loads(body)["error"],
            "VERIFIED_COPY_UNAVAILABLE"
        )

        # Restore A and retry the transfer.
        self.call(
            "POST", "/admin/node-a?up=1"
        )
        self.assertEqual(
            self.call(
                "POST", "/admin/replicate" + URL
            )[0],
            200
        )

        # Stop A again; a verified B copy should work.
        self.call(
            "POST", "/admin/node-a?up=0"
        )

        status, headers, body = self.call("GET")
        self.assertEqual(status, 200)
        self.assertEqual(
            headers["X-Storage-Node"], "B"
        )
        self.assertEqual(body, PDF)

    def test_duplicate_upload_and_conflict(self):
        self.assertEqual(self.upload()[0], 201)
        self.assertEqual(self.upload()[0], 200)

        self.assertEqual(
            self.call(
                "PUT",
                data=PDF + b"different"
            )[0],
            409
        )

        self.assertEqual(
            self.call("GET")[2], PDF
        )

    def test_access_control_and_bad_version(self):
        self.upload()

        self.assertEqual(
            self.call("GET", token="wrong")[0],
            403
        )

        self.assertEqual(
            self.call(
                "GET",
                path=URL.replace("/2", "/0")
            )[0],
            400
        )

    def test_corrupted_replica_never_served(self):
        self.upload()

        self.assertEqual(
            self.call(
                "POST", "/admin/replicate" + URL
            )[0],
            200
        )

        key = (
            "LADA-DEMO-104",
            "DOC-104-01",
            2
        )

        self.server.service._file(
            "B", key
        ).write_bytes(b"%PDF-corrupt")

        self.call(
            "POST", "/admin/node-a?up=0"
        )

        self.assertEqual(
            self.call("GET")[0], 503
        )


if __name__ == "__main__":
    unittest.main()
