# CSC-SP1-Group-6

**Senior Project I – Peer Review Group 6**

### Group Members
- Kapil Tamang
- Raian Pial
- Hirwa Divin Iradukunda

<<<<<<< Kapil-Tamang
**Instructor:** Kurt Brown

---

# B05 – Distributed Criminal Case Document Storage, Access, and Failure Recovery

**Student:** Kapil Tamang  
**Course:** Senior Project I  
**Project:** B05 – Resilient Case Management Services  
**Status:** Assignment 6 – Final Design and Continuation Plan  
**Last Updated:** December 14, 2026

## 1. Project Overview

This project investigates how criminal case documents can be stored,
retrieved, replicated, and recovered when a primary storage node
becomes unavailable.

The prototype allows an authorized test user to upload a fictional
document, retrieve the correct version, and copy it from Storage
Node A to Storage Node B.

If Node A becomes unavailable, the system attempts to retrieve the
document from Node B. Before returning any document, the system
verifies its version, file size, and SHA-256 checksum.

The goal is to demonstrate reliable document retrieval and protect
against returning outdated, corrupted, or incomplete documents.

The current implementation is a **local Python prototype**.
It uses SQLite for metadata and two local directories to simulate
independent storage nodes.

PostgreSQL and independent HTTP storage services are planned
for Semester II.

For the complete architecture, requirements, testing, and future
development plan, see [DESIGN.md](DESIGN.md).

## 2. Implemented Features

The Semester I prototype supports:

- Document upload with unique document IDs and versions.
- Document retrieval using HTTP requests.
- Simulated authorization using a bearer token.
- SHA-256 checksum and file-size verification.
- Document replication from Node A to Node B.
- Rejection of conflicting document uploads.
- Simulated primary storage-node failure.
- Retrieval from a verified Node B replica.
- Detection of interrupted or incomplete replication.
- Retry of failed replication operations.
- Startup reconciliation of incomplete replication states.
- Automated testing and performance benchmarking.

The system does not return a replica unless its contents match
the expected metadata.

## 3. Repository Structure

```text
CSC-SP1-Group-6/
├── .github/
│   └── workflows/
│       └── ci.yml
├── DESIGN.md
├── README.md
├── candidateproblem.md
├── seniorproject.md
└── my-project/
    ├── assets/
    │   ├── arch.png
    │   ├── architecture23.png
    │   └── retrieval.png
    ├── src/
    │   └── app.py
    ├── tests/
    │   └── test_b05.py
    ├── scripts/
    │   ├── demo.py
    │   ├── restart_demo.py
    │   ├── benchmark.py
    │   └── revision_manifest.py
    └── evidence/
        ├── tests/
        │   ├── demonstration.json
        │   ├── demo_stdout.txt
        │   ├── local_ci_stdout.txt
        │   ├── restart_reconciliation.json
        │   └── restart_stdout.txt
        ├── benchmark/
        │   ├── benchmark.json
        │   └── benchmark_stdout.txt
        └── revision_manifest.json
```

### Main Files

| File | Purpose |
|---|---|
| `DESIGN.md` | Complete system design, evidence, and Semester II plan |
| `my-project/src/app.py` | Main Document Access Service |
| `my-project/tests/test_b05.py` | Eight automated tests |
| `my-project/scripts/demo.py` | Normal operation and interrupted replication |
| `my-project/scripts/restart_demo.py` | Restart-recovery demonstration |
| `my-project/scripts/benchmark.py` | Single-node and two-node performance comparison |
| `my-project/scripts/revision_manifest.py` | Records source hashes and revision information |
| `.github/workflows/ci.yml` | GitHub Actions automated testing workflow |

## 4. Requirements

Before running the application, make sure you have:

- Python 3.11 or newer.
- A terminal or command-line environment.
- Git for version control.
- No additional Python packages are required.

All commands below should be executed from the
**root directory of the repository**.

The application uses the local address `127.0.0.1`
and does not require an external database server.

## 5. Running the Application

### Step 1 – Start the Document Access Service

Open a terminal in the repository root and run:

```bash
python my-project/src/app.py --data-dir my-project/.demo-data --port 8765
```

The application starts at:

`http://127.0.0.1:8765`

Keep this terminal running while performing HTTP requests.

For a fresh demonstration, use a new empty data directory.
If the existing `.demo-data` contains the same document version,
repeating the upload may return HTTP 200 instead of HTTP 201.

### Step 2 – Create a Synthetic Test Document

Open a second terminal and run:

```bash
python -c "from pathlib import Path; Path('my-project/demo.pdf').write_bytes(b'%PDF-1.4\n'+b'X'*(1024*1024-9))"
```

This creates a 1 MiB synthetic file for testing.

The file begins with a PDF header but is not a complete,
viewable PDF document. It is used only to test document
storage, retrieval, transfer, and checksum verification.

No real criminal case documents are used.

### Step 3 – Upload the Document

Run:

```bash
curl -X PUT \
  -H "Authorization: Bearer demo-prosecutor" \
  --data-binary @my-project/demo.pdf \
  http://127.0.0.1:8765/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2
```

**Expected Result:**

- HTTP 201 for a new document version.
- The file is saved on Storage Node A.
- SQLite stores the document metadata and SHA-256 checksum.

Uploading identical content again returns HTTP 200.

Uploading different content with the same document ID and version
returns HTTP 409 `DOCUMENT_VERSION_CONFLICT`.

### Step 4 – Retrieve the Document

Run:

```bash
curl -H "Authorization: Bearer demo-prosecutor" \
  -D - \
  -o my-project/retrieved.pdf \
  http://127.0.0.1:8765/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2
```

**Expected Result:**

- HTTP 200 OK.
- Header: `X-Storage-Node: A`.
- The requested document version is returned.
- The file size and SHA-256 checksum match the stored metadata.

The downloaded bytes are saved in `my-project/retrieved.pdf`.

## 6. Simulating Interrupted Replication

### Step 1 – Interrupt the Transfer

Start copying the document from Node A to Node B, but deliberately
interrupt the operation before the entire file has been copied.

```bash
curl -X POST \
  -H "Authorization: Bearer demo-prosecutor" \
  "http://127.0.0.1:8765/admin/replicate/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2?interrupt=1"
```

**Expected Result:**

- HTTP 503 `TRANSFER_INTERRUPTED`.
- Node B is marked `INVALID`.
- The incomplete document is not available for retrieval.

### Step 2 – Simulate Node A Failure

```bash
curl -X POST \
  -H "Authorization: Bearer demo-prosecutor" \
  "http://127.0.0.1:8765/admin/node-a?up=0"
```

Attempt to retrieve the document again.

**Expected Result:**

HTTP 503 `VERIFIED_COPY_UNAVAILABLE`.

The system refuses to return the incomplete Node B copy.

### Step 3 – Restore Node A

```bash
curl -X POST \
  -H "Authorization: Bearer demo-prosecutor" \
  "http://127.0.0.1:8765/admin/node-a?up=1"
```

### Step 4 – Retry Replication

```bash
curl -X POST \
  -H "Authorization: Bearer demo-prosecutor" \
  "http://127.0.0.1:8765/admin/replicate/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2"
```

**Expected Result:**

Node B receives the complete file and becomes `VERIFIED`
after passing the checksum comparison.

### Step 5 – Verify Failover

Disable Node A again:

```bash
curl -X POST \
  -H "Authorization: Bearer demo-prosecutor" \
  "http://127.0.0.1:8765/admin/node-a?up=0"
```

Retrieve the document:

```bash
curl -H "Authorization: Bearer demo-prosecutor" \
  -D - \
  -o my-project/retrieved-from-b.pdf \
  http://127.0.0.1:8765/cases/LADA-DEMO-104/documents/DOC-104-01/versions/2
```

**Expected Result:**

- HTTP 200 OK.
- Header: `X-Storage-Node: B`.
- The correct document is returned from the verified replica.

This demonstrates that the system can maintain document
availability during a simulated primary-node failure.

## 7. Assignment 6 – Restart Recovery

Assignment 6 improves the previous prototype by adding
startup reconciliation of incomplete replication states.

If a replication operation is interrupted while Node B
is marked `COPYING`, the application checks the saved
replica when the service restarts.

The recovery process:

1. Reads the saved document metadata.
2. Checks whether Node B contains a complete file.
3. Verifies the file size and SHA-256 checksum.
4. Marks a complete matching copy as `VERIFIED`.
5. Marks an incomplete or mismatched copy as `INVALID`.

The application does not return an incomplete document.

### Run the Restart Demonstration

```bash
python my-project/scripts/restart_demo.py
```

This script demonstrates both incomplete and complete replica
reconciliation across controlled service restarts.

Evidence is saved to:

`my-project/evidence/tests/restart_reconciliation.json`

The `/health` endpoint also reports startup recovery results,
including promoted, invalidated, and unchanged replica counts.

## 8. Automated Testing

The prototype includes eight automated tests covering
normal operations, document correctness, failure recovery,
and restart behavior.

Run:

```bash
python -m unittest discover -s my-project/tests -v
```

**Recorded Local Results:**

| Test Result | Count |
|---|---:|
| Total tests | 8 |
| Passed | 8 |
| Failed | 0 |

These results are from a local execution of the Assignment 6
prototype. They do not establish production-level reliability.

### Run the Normal and Failure Demonstration

```bash
python my-project/scripts/demo.py
```

Evidence:

`my-project/evidence/tests/demonstration.json`

### Run the Restart-Recovery Demonstration

```bash
python my-project/scripts/restart_demo.py
```

Evidence:

`my-project/evidence/tests/restart_reconciliation.json`

## 9. Benchmark and Performance Results

The benchmark compares the single-node baseline with the
two-node replicated system.

Each retrieval scenario uses 20 requests and the same
1 MiB synthetic document.

Run:

```bash
python my-project/scripts/benchmark.py
```

### Recorded Assignment 6 Benchmark

| Scenario | Successful Requests | Median Latency |
|---|---:|---:|
| Single node, normal | 20/20 | 2.909 ms |
| Two nodes, normal | 20/20 | 2.750 ms |
| Single node, Node A unavailable | 0/20 | N/A |
| Two nodes, Node A unavailable | 20/20 | 2.859 ms |

The single-node system could not retrieve documents when
its only storage node was unavailable.

The two-node simulation successfully returned the
verified document from Node B in all 20 failover requests.

These measurements were collected using local loopback HTTP.
They do not represent actual network transfer or
independent server failure performance.

The benchmark also records one replication measurement.
A complete 20-trial replication benchmark remains future work.

Full results:

`my-project/evidence/benchmark/benchmark.json`

## 10. GitHub Actions – Continuous Integration

The project includes the workflow:

`.github/workflows/ci.yml`

The **B05 Semester I Final Checks** workflow runs
automatically on GitHub pushes and pull requests.

It performs:

- Eight automated tests.
- Normal and interrupted-replication demonstrations.
- Restart-recovery demonstration.
- Single-node and two-node benchmarking.
- Source revision and checksum recording.
- Upload of test and benchmark evidence.

After committing the final project, open the repository's
**Actions** tab and verify the workflow result.

The local tests have passed, but the hosted GitHub Actions
result must be checked separately.

## 11. Troubleshooting and Recovery

| Problem | Possible Cause | Recommended Action |
|---|---|---|
| HTTP 403 | Missing or incorrect authorization token | Use the demo bearer token |
| HTTP 404 | Document or version does not exist | Check the document identifiers |
| HTTP 409 | Conflicting upload | Use a new version number |
| HTTP 503 during retrieval | No verified document copy is available | Restore Node A and retry replication |
| Interrupted replication | Transfer stopped before completion | Retry replication without interruption |
| Node B remains INVALID | Partial or corrupted file | Verify Node A and repeat the transfer |
| Node B remains COPYING | Previously interrupted operation | Restart the service to run reconciliation |

To stop the application, press `Ctrl+C` in the server terminal.

The service stores its SQLite database and local document copies
under the configured data directory.

Before manually changing or repairing stored data, preserve
a backup of the database and both storage directories.

Do not manually mark an incomplete replica as `VERIFIED`.

## 12. Limitations

This project is a student prototype rather than a production-ready
criminal case document management system.

Current limitations include:

- SQLite is used instead of PostgreSQL.
- Storage Nodes A and B are local directories.
- Node failures are simulated.
- Real network timeout detection is not implemented.
- Authentication uses a fixed demonstration token.
- The test PDF is synthetic and is not fully parsed.
- Physical server failure and multi-process synchronization remain untested.
- Full database and filesystem crash recovery remains incomplete.

Only fictional documents are used.

The prototype should not be exposed publicly or used to
store confidential criminal case information.

## 13. Semester II Continuation Plan

The next stage of the project will extend the prototype
into a more realistic distributed document storage system.

The main planned improvements are:

1. **PostgreSQL Integration:** Replace SQLite with PostgreSQL
   and implement the complete metadata schema.

2. **Independent Storage Services:** Run Storage Nodes A and B
   as separate HTTP services rather than local directories.

3. **Real Failure Detection:** Implement network connection
   timeouts and test actual storage-service interruptions.

4. **Reliable Replication:** Improve replication coordination,
   retries, and recovery after unexpected process failures.

5. **Expanded Testing:** Test multiple document sizes,
   network failures, concurrent requests, and replication timing.

6. **Final Evaluation:** Compare the single-node baseline
   against the distributed implementation and evaluate
   availability, latency, and document correctness.

Each milestone's dependencies, completion criteria, and
technical risks are documented in [DESIGN.md](DESIGN.md).

## 14. Project Documentation

For additional details, refer to:

- [DESIGN.md](DESIGN.md) – Final design and continuation plan.
- [Source Code](my-project/src/app.py) – Document Access Service.
- [Automated Tests](my-project/tests/test_b05.py) – Test implementations.
- [Demonstration Evidence](my-project/evidence/tests/demonstration.json) – Normal and adverse results.
- [Restart Evidence](my-project/evidence/tests/restart_reconciliation.json) – Startup reconciliation results.
- [Benchmark Evidence](my-project/evidence/benchmark/benchmark.json) – Measured performance.
- [CI Workflow](.github/workflows/ci.yml) – Automated verification configuration.

---

**Semester I Final Status:** A working local document storage
and recovery prototype has been implemented and tested.

The prototype demonstrates correct document-version retrieval,
checksum verification, safe handling of incomplete replicas,
and successful failover to a verified replica under simulated
conditions.

The remaining implementation and evaluation work is
documented for continuation in Semester II.
=======
Instructor:
Kurt Brown

## Project Submissions

- [Raian Pial](Raian-Pial/)
- [Hirwa Divin Iradukunda](Hirwa-Divin-Iradukunda/)
>>>>>>> main
