# CSC-SP1-Group-6
Senior Project I Peer Review Group 6

Members:
- Kapil Tamang
- Raian Pial
- Hirwa Divin Iradukunda

Instructor:
Kurt Brown

## B05 – Assignment 5 Working Prototype

**Student:** Kapil Tamang  
**Project:** Distributed Criminal Case Document Storage, Access, and Failure Recovery

### Overview

This Assignment 5 prototype demonstrates how an authorized user can upload and retrieve a fictional case document, replicate it to a second storage node, and retrieve a verified copy when the primary node becomes unavailable.

The implementation uses Python, SQLite metadata, and two local storage folders. PostgreSQL and independent network storage services are planned for future implementation.

### Requirements

- Python 3.11 or newer
- No third-party Python packages
- A terminal

### Main Project Files

- `my-project/src/app.py` – Document Access Service
- `my-project/tests/test_b05.py` – Automated tests
- `my-project/scripts/demo.py` – Normal and interrupted-replication demonstration
- `my-project/scripts/benchmark.py` – Baseline and performance measurements
- `my-project/evidence/` – Raw test and benchmark evidence
- `DESIGN.md` – System architecture, design, and experiment findings

### Start the Application

From the repository root:

```bash
python my-project/src/app.py --data-dir my-project/.demo-data --port 8765
```

The HTTP application listens at:

`http://127.0.0.1:8765`

### Create a Synthetic Test PDF

Open a separate terminal in the repository root:

```bash
python -c "from pathlib import Path; Path('my-project/demo.pdf').write_bytes(b'%PDF-1.4\n'+b'X'*(1024*1024-9))"
```

This creates a 1 MiB synthetic test file containing a PDF header. It is used for file-transfer verification rather than actual PDF viewing.

### Upload a Document

```bash
curl -X PUT \
  -H "Authorization: Bearer demo-prosecutor" \
  --data-binary @my-project/demo.pdf \
  http://127.0.0.1:8765/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2
```

Expected: HTTP 201 for a newly created document version.

### Retrieve a Document

```bash
curl -H "Authorization: Bearer demo-prosecutor" \
  -o my-project/retrieved.pdf \
  http://127.0.0.1:8765/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2
```

Expected: HTTP 200 with the verified document from Storage Node A.

### Simulate Interrupted Replication

```bash
curl -X POST \
  -H "Authorization: Bearer demo-prosecutor" \
  "http://127.0.0.1:8765/admin/replicate/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2?interrupt=1"
```

Expected: HTTP 503 TRANSFER_INTERRUPTED. Node B remains INVALID.

### Simulate Node A Being Unavailable

```bash
curl -X POST \
  -H "Authorization: Bearer demo-prosecutor" \
  "http://127.0.0.1:8765/admin/node-a?up=0"
```

Now request the document again.

Expected: HTTP 503 VERIFIED_COPY_UNAVAILABLE because Node B does not have a verified copy.

### Restore Node A

```bash
curl -X POST \
  -H "Authorization: Bearer demo-prosecutor" \
  "http://127.0.0.1:8765/admin/node-a?up=1"
```

### Retry Replication

```bash
curl -X POST \
  -H "Authorization: Bearer demo-prosecutor" \
  "http://127.0.0.1:8765/admin/replicate/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2"
```

Expected: Node B becomes VERIFIED.

Now Node B can return the verified PDF when Node A is simulated unavailable.

### Run Automated Tests

```bash
python -m unittest discover -s my-project/tests -v
```

### Run Demonstration

```bash
python my-project/scripts/demo.py
```

Output:

`my-project/evidence/tests/demonstration.json`

### Run Benchmark

```bash
python my-project/scripts/benchmark.py
```

Output:

`my-project/evidence/benchmark/benchmark.json`

The benchmark compares single-node and two-node retrieval using the same file and local testing environment.

### GitHub Actions

The automated workflow is in:

`.github/workflows/ci.yml`

It runs the tests, demonstration, and benchmark on pushes and pull requests.

The hosted CI result must be verified in GitHub Actions after committing the code.

### Limitations

This is a local student prototype. It does not use actual criminal case records, PostgreSQL, or independent physical storage servers.

Node A outages and interrupted transfers are simulated. Real network timeouts and process-crash recovery remain future work.
