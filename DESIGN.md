# B05 – Distributed Criminal Case Document Storage, Access, and Failure Recovery

**Student:** Kapil Tamang  
**Project:** B05 – Resilient Case Management Services  
**Last updated:** December 7, 2026  
**Document status:** Assignment 5 – local implementation and recorded evidence

## Progress Note

For Assignment 5, I created a small locally runnable Python HTTP Document Access Service, added persistent SQLite metadata as a temporary substitute for the planned PostgreSQL database, and simulated two storage nodes with local folders.The service can upload an immutable fictional document version, retrieve it with checksum verification, copy the document to Node B, and return a verified replica when Node A is marked unavailable. I implemented the selected adverse scenario AS-02 with deterministic partial-transfer injection. The local tests passed, and raw HTTP response/state evidence and a loopback baseline benchmark are saved in the repository. I also added README startup and recovery instructions, a GitHub Actions workflow, and a locally run CI-equivalent test transcript. Hosted GitHub CI is not verified until this repository is pushed and the Actions job runs. Sections 4–8 identify deviations from the previously planned design. Sections 9–11 record implementation results, test evidence, and operational instructions. Section 12 records the feedback responses and revisions. The main remaining gap is replacing SQLite and local folder simulation with PostgreSQL and independent storage HTTP services, then measuring actual network timeouts and crash recovery.

## Contents

1. [Problem research and scope](#1-problem-research-and-scope)
2. [Requirements and system specification](#2-requirements-and-system-specification)
3. [Alternatives and selected solution](#3-alternatives-and-selected-solution)
4. [Architectural design](#4-architectural-design)
5. [Component design and interfaces](#5-component-design-and-interfaces)
6. [Data structure design](#6-data-structure-design)
7. [Algorithm design and execution](#7-algorithm-design-and-execution)
8. [Failures and security](#8-failures-and-security)
9. [Implementation and feasibility](#9-implementation-and-feasibility)
10. [Testing and verification](#10-testing-and-verification)
11. [Operation, maintenance, and future work](#11-operation-maintenance-and-future-work)
12. [Revision history and references](#12-revision-history-and-references)

## 1. Problem Research and Scope

### Problem and Affected People

I am investigating how criminal case documents can be stored, located, accessed, viewed, and transferred across independent servers. At LADA, prosecutors, case intake clerks, and paralegals need police reports and other case documents for filing preparation, case review, and hearings. They need timely access to the correct document version.

My project focuses on where a document is stored on a server, how its location is recorded, how authorized users retrieve and view it, and how long retrieval and transfer take. I will also investigate how document copies are kept up to date and how a verified copy can be retrieved if the primary storage node fails. Failure recovery is one part of the complete storage-to-viewing workflow.

### Stakeholders and Needs

| Stakeholder | Task | Need |
|---|---|---|
| Prosecutor | Retrieve documents for hearings | Timely access to the correct version |
| Case intake clerk | Store and organize records | Reliable document IDs and storage locations |
| Paralegal | Prepare supporting case materials | Dependable access to required files |
| IT administrator | Maintain document access services | Detect failures and restore access |

### Current Workflow

LADA's official RFP-DA-IT01 describes its Prosecutor Information Management System (PIMS) and supporting tools, including eFolder, SharePoint, Notes/Domino, and eCER. The RFP identifies fragmented applications, duplicate data entry, and limited integration, and calls for a modern, integrated case management system. [1]

A typical task involves identifying a case, finding its document in the appropriate application, retrieving it, and reviewing it. My proposed design examines the full process through independent services: store the PDF on a node, record its ID and location, retrieve it for viewing, measure transfer time, maintain another copy, and recover access if a node becomes unavailable. This is a student design, not a description of LADA's current storage architecture.

### Concrete Scenario

Consider fictional case LADA-DEMO-104. Police report DOC-104-01, version 2, is stored on Storage Node A, with a replicated copy on Storage Node B. In the prototype, the file could be saved under a path such as `cases/LADA-DEMO-104/DOC-104-01/v2.pdf`. A metadata database records its document ID, version, checksum, and storage locations.

A prosecutor requests the report. The Document Access Service checks the simulated user's authorization, locates the document through metadata, retrieves it from Node A, and returns the PDF for viewing. I plan to measure the retrieval time and the time required to copy updates to Node B.

If Node A stops responding, the service tries Node B. When Node B has a complete, verified version 2, the request can succeed. If it has only version 1, the service reports that the required version is unavailable rather than returning an outdated report. This scenario connects storage, location, access, transfer, replication, version correctness, and failure recovery.

### Workflow Image

![Distributed criminal case document workflow showing an authorized user, Document Access Service, metadata database, two storage nodes, replication, and failover.](my-project/assets/arch.png)

*Figure 1. Proposed distributed document workflow. The access service uses metadata to locate the file, retrieves it from Node A during normal operation, and returns it for viewing. Node B stores a replica and can provide a verified copy if Node A is unavailable. This is a student prototype, not LADA's current infrastructure.*

### Evidence and Existing Approach

The LADA RFP identifies problems with fragmented case-management applications and limited system integration. However, it does not specifically document how often storage-node failures affect prosecutors.

My project uses a simulated storage-node failure to investigate how a distributed document storage system could maintain access to case documents. Although the documents and case scenario are fictional, the technical challenges of replication, document consistency, and failure recovery are real distributed systems problems.

The goal is to evaluate whether maintaining a verified copy on a second storage node can improve document availability when the primary node becomes unavailable.


### Six-Week Contribution (Semester I)

I will investigate and design one small document workflow: store a fictional PDF, record its location, retrieve and view the requested version, transfer an updated copy to another node, and handle a primary-node failure. The scope includes one simulated authorized user, a small set of fictional PDFs, one Document Access Service, one metadata database, and two storage services.

I will define expected results for normal retrieval, replica updates, and node failure, and plan measurements for retrieval time, transfer time, replication delay, and version correctness. A small proof of concept may be developed if time permits. The goal is a manageable, testable design, not a complete case-management system.

### Semester II Scope

In Semester II, I plan to implement the Document Access Service and two storage nodes, store and replicate fictional PDFs, and simulate a node failure. I will compare a single-node baseline with the replicated design using different file sizes. I plan to measure retrieval latency, file transfer time, replica-update delay, failover delay, successful retrieval rate, and document-version correctness to evaluate performance and reliability tradeoffs.

### Exclusions

- The project focuses on document storage, location, viewing, retrieval, transfer, replication, and failure recovery rather than a complete case management system.
- The prototype will use fictional PDF documents instead of confidential criminal case records.
- Direct integration with courts, police databases, and government production systems is outside the initial scope.
- Legal decision-making, prosecution workflows, victim notifications, and other administrative functions will not be implemented.
- Large-scale production deployment and advanced disaster recovery are future possibilities, not part of the initial prototype.

## 2. Requirements and System Specification

### System Overview

The proposed system will allow authorized users to store, locate, retrieve, and view criminal case documents across independent storage nodes. The Document Access Service will communicate with a PostgreSQL metadata database to identify document IDs, versions, checksums, and storage locations.

Under normal operation, the system will retrieve documents from Storage Node A. Storage Node B will maintain a replicated copy that can be used when the primary storage node becomes unavailable. The system must verify that the retrieved document matches the requested version before returning it to the user.

The following requirements define the expected behavior of the proposed prototype. All performance targets are proposed and have not yet been measured.

### Functional Requirements

| Requirement ID | Requirement | Acceptance Check |
|---|---|---|
| FR-01 | The system shall store a fictional PDF on Storage Node A and record its document ID, version, checksum, and storage location in the metadata database. An existing document ID and version cannot be overwritten with different content. | Upload `DOC-104-01` version 2 and verify its metadata. Repeat the upload with identical content and confirm no changes. Upload different content using the same ID and version and verify that HTTP 409 Conflict is returned. |
| FR-02 | The system shall allow an authorized user to request a document by ID and version and retrieve it from an available storage node. | Request `DOC-104-01` version 2 while Node A is online. Verify that the requested PDF is returned and can be viewed. |
| FR-03 | The system shall transfer document updates from Storage Node A to Storage Node B and verify that the replicated copy is complete. | Store version 2 on Node A, replicate it to Node B, and compare the document version and SHA-256 checksum on both nodes. |
| FR-04 | The system shall retrieve a verified document from Storage Node B when Storage Node A becomes unavailable. | Stop Node A and request version 2. Verify that Node B supplies the correct document when an identical verified copy exists. |
| FR-05 | The system shall reject unauthorized document requests and report an error when the requested document or correct version is unavailable. | Test an unauthorized user and request version 2 when only version 1 is available. Verify that neither request returns a document. |

### Correctness Rules

**CR-01 – Document Version Correctness**

The system must return only the document version requested by the authorized user. A document is valid for retrieval only when its ID, version, and checksum match the information recorded in the metadata database.

For example, if a prosecutor requests `DOC-104-01` version 2 and Storage Node B contains only version 1, the system must not return version 1 as a replacement. Instead, it must report that the requested version is unavailable.

**CR-02 – Replica Integrity**

A replicated document must match the original document's content before it is marked as verified. The system will use a SHA-256 checksum to compare the original PDF with its replicated copy. If the checksums do not match, the replica must not be returned as a valid document.

**CR-03 – Document Upload Consistency**

Once a document ID and version have been stored, the associated file content must remain unchanged.

If the same document is uploaded again with identical bytes, the system will recognize it as a repeated upload without changing the existing file or metadata.

If different content is uploaded using the same document ID and version, the system must reject the request with HTTP 409 Conflict. A modified document must use a new version number.

This rule prevents accidental overwriting and protects document-version correctness.

### Measurable Quality Targets

The following values are proposed targets for a small prototype running in a controlled local test environment. They are not measured performance results.

All performance tests will use the same 1 MB fictional PDF and 20 attempts per target. Failed requests, incorrect results, and operations that exceed the time limit will count as unsuccessful attempts.

| Quality ID | Quality Target (Proposed) | Measurement and Acceptance Check |
|---|---|---|
| QT-01 | Normal document retrieval should complete within 2 seconds for a 1 MB PDF. | Perform 20 requests while Node A is online. Measure from request submission until the full verified PDF is received. At least 19 requests must succeed within 2 seconds. |
| QT-02 | Replication of a 1 MB PDF should complete within 3 seconds. | Perform 20 replication operations. Measure from the start of the transfer until Node B has a complete copy with a matching checksum. At least 19 operations must succeed within 3 seconds. |
| QT-03 | Retrieval through Node B after Node A becomes unavailable should complete within 5 seconds. | Perform 20 requests with Node A unavailable and a verified copy already on Node B. Include failure detection and retrieval time. At least 19 requests must succeed within 5 seconds. |
| QT-04 | Every successful retrieval must return the requested document version with a matching checksum. | Test normal retrieval, failover retrieval, corrupted files, and outdated replicas. No incorrect document may be reported as successfully retrieved. |

### Performance Test Conditions

All performance tests will use the same local environment, a 1 MB PDF, and the same request sequence when comparing the single-node baseline with the two-node replicated approach.

For QT-01, Node A will remain available. The measurement includes metadata lookup, document retrieval, checksum verification, and delivery of the full PDF.

For QT-02, timing begins when the document transfer starts and ends after Node B has a complete, verified copy. An incomplete transfer or checksum mismatch counts as an unsuccessful attempt.

For QT-03, Node B must already contain the correct verified document before Node A becomes unavailable. The test will include two failure conditions:

1. Ten tests where Node A is stopped and refuses connections immediately.
2. Ten tests where Node A remains unresponsive until the connection attempt times out.

The proposed connection timeout for Node A is 1.5 seconds. The total failover target is 5 seconds, including detecting Node A's failure, retrieving the document from Node B, verifying the checksum, and delivering the PDF.

Every failed, incorrect, or timed-out request counts as a miss. At least 19 out of 20 attempts must successfully meet the time target.

These are proposed test conditions and will be evaluated during implementation.

### Ordinary Input and Output Example

**Normal Operation**

Input:

- User: Authorized Prosecutor
- Case ID: `LADA-DEMO-104`
- Document ID: `DOC-104-01`
- Requested version: 2
- Storage Node A: Available
- Storage Node B: Available

Expected Output:

- Status: Success
- Document: `DOC-104-01` version 2
- Retrieved from: Storage Node A
- Verification: Version and checksum match
- Result: PDF returned for viewing

The Document Access Service authenticates the simulated user, searches the metadata database, identifies the correct storage location, and retrieves the requested document from Node A.

### Unsuccessful Case

Input:

- User: Authorized Prosecutor
- Document ID: `DOC-104-01`
- Requested version: 2
- Storage Node A: Unavailable
- Storage Node B: Contains only version 1

Expected Output:

- Status: Document unavailable
- Reason: Requested version 2 is not available on a verified storage node
- Result: No document returned

The service must not return version 1 because it does not match the requested version. This test checks whether the system preserves document correctness during a storage-node failure.

### Upload Conflict Example

**Repeated Upload with Different Content**

Input:

- Document ID: `DOC-104-01`
- Requested version: 2
- Existing document: Version 2 with checksum A
- New upload: Different PDF content with checksum B

Expected Output:

- Status: HTTP 409 Conflict
- Error: `DOCUMENT_VERSION_CONFLICT`
- Result: Upload rejected
- Existing document: Unchanged

If the same document is uploaded again with identical bytes, the system recognizes it as a repeated upload and preserves the existing file and metadata.

If the uploaded file contains different bytes, the system rejects the request because the document ID and version already exist. The user must provide a new version number, such as version 3, to store updated content.

This example addresses the duplicate-version condition identified in the Assignment 2 feedback.

### Assumptions

The prototype assumes that a small collection of fictional PDF documents will be used for testing. The Document Access Service will communicate with two independently operated storage services over a simulated or local network. PostgreSQL will store document metadata, including document IDs, versions, checksums, and storage locations.

User authorization will be simulated rather than connected to a real government identity system. The initial tests assume that the metadata database and Document Access Service remain available while individual storage-node failures are introduced. Replication will be tested after each document update, and a copy will be considered valid only after verification.

The prototype also assumes that document IDs and versions are unique identifiers for stored file contents. A new version number will be required when the content of an existing document changes.

### Constraints

The system will use one Document Access Service, one PostgreSQL metadata database, and two storage nodes. All documents will be fictional, and no confidential criminal case information will be used.

The project will focus on document storage, retrieval, transfer, replication, version correctness, and recovery from a storage-node failure. It will not implement an entire criminal case management system or integrate directly with government databases.

A failure of the metadata database, simultaneous failure of both storage nodes, automatic conflict resolution for concurrent updates, and large-scale disaster recovery are outside the initial prototype scope.

The proposed PDF replication mechanism will operate separately from PostgreSQL database replication. PostgreSQL will manage metadata, while PDF files will be transferred and verified between storage services.

The performance measurements will depend on the test environment, file sizes, and simulated network conditions. The proposed targets may be revised after initial experiments, with any changes documented before the final comparison.

## 3. Alternatives and Selected Solution

### Overview

This section compares two possible approaches for storing, retrieving, and recovering criminal case documents across storage servers. The first approach uses a single storage node as a simple baseline. The second approach uses two independent storage nodes with replication and failure recovery.

Both approaches are compared against the requirements defined in Section 2, including document storage, retrieval, version correctness, transfer time, and availability during a storage-node failure.

After evaluating both approaches, I selected the two-node replicated storage approach because it supports document availability and recovery when the primary storage node becomes unavailable.

### Approach 1: Single-Node Document Storage (Baseline)

The first approach stores all fictional criminal case documents on one storage node. The Document Access Service uses the PostgreSQL metadata database to locate the requested PDF and retrieve it from that node.

When an authorized prosecutor requests a document, the service checks the metadata database, identifies the correct document version, retrieves the file, verifies its checksum, and returns it for viewing.

This approach is simple to implement because it requires only one storage location. It also avoids the additional work of transferring files between servers and keeping replicated copies synchronized.

However, if the storage node becomes unavailable, the system cannot retrieve the document. Even if the metadata database remains operational, the actual PDF remains inaccessible until the storage node is restored.

This approach provides a useful baseline for measuring normal retrieval performance, but it does not satisfy the replication and failure-recovery requirements.

### Approach 2: Two-Node Replicated Document Storage

The second approach stores the original document on Storage Node A and maintains a replicated copy on Storage Node B.

The Document Access Service retrieves document locations and versions from PostgreSQL. During normal operation, it retrieves the requested PDF from Node A. When a document is updated, the system transfers a copy to Node B and verifies that the replicated content matches the original.

If Node A becomes unavailable, the service attempts to retrieve the requested document from Node B. Before returning the PDF, it verifies that the document ID, version, and checksum match the requested information.

This approach provides an alternative storage location when the primary node fails. It also allows the prototype to measure replication time, document transfer time, and retrieval performance during normal operation and failure recovery.

However, replication introduces additional complexity. Document updates must be transferred correctly, both copies must remain consistent, and the system must avoid returning outdated or incomplete files.

For example, if Node A contains version 2 but Node B contains only version 1, the system must not return version 1 when version 2 is requested. Instead, it must report that the requested version is unavailable.

### Comparison of the Two Approaches

| Evaluation Criteria | Approach 1: Single Node | Approach 2: Two Nodes |
|---|---|---|
| FR-01: Document storage and metadata | Supported | Supported |
| FR-02: Authorized document retrieval | Supported while node is available | Supported while a valid copy is available |
| FR-03: Document replication | Not supported | Supported by design |
| FR-04: Recovery from primary-node failure | Not supported | Supported if Node B has a verified copy |
| FR-05: Invalid and unauthorized request handling | Can be implemented | Can be implemented |
| CR-01: Correct document version | Can be checked | Requires checking primary and replica versions |
| CR-02: Replica integrity | Not applicable | Requires checksum verification |
| QT-01: Normal retrieval within 2 seconds | To be measured | To be measured |
| QT-02: Replication within 3 seconds | Not supported | To be measured |
| QT-03: Failover retrieval within 5 seconds | Not supported | To be measured |
| QT-04: Version and checksum correctness | Can be tested for normal retrieval | Can be tested for normal and failover retrieval |
| Implementation complexity | Lower | Higher |
| Availability during Node A failure | Document unavailable | Document may be available through Node B |

### Evaluation Plan

Both approaches will be tested using the same fictional PDF documents and the same local test environment. Initial tests will use 1 MB PDF files, with additional file sizes considered during Semester II.

For the single-node approach, I will store a document, record its metadata, retrieve the requested version, and measure retrieval time. I will then stop the storage node and attempt to retrieve the document again to observe the failure behavior.

For the two-node approach, I will repeat the normal retrieval test and then transfer the document to Storage Node B. I will verify that both copies contain the same version and matching checksums.

After replication, I will stop Storage Node A and request the document again. The system should retrieve the verified copy from Storage Node B when available.

The experiments will measure document retrieval latency, file transfer time, replication delay, failover retrieval time, and version correctness. These measurements will help determine whether the additional complexity of replication provides sufficient benefits.

### Evidence Supporting the Approaches

The Los Angeles County District Attorney's Office RFP-DA-IT01 describes fragmented applications and the need for a modern integrated case-management system. It provides the real-world motivation for studying dependable document access. However, it does not specifically establish the frequency of storage-node failures or demonstrate that two-node replication is used by LADA. [1]

PostgreSQL's high-availability documentation explains database replication, standby servers, and recovery mechanisms. These concepts provide a technical reference for understanding availability and failure recovery. [2]

However, PostgreSQL database replication is different from replicating PDF files across independent storage services.

In the proposed design, PostgreSQL will store document metadata, including IDs, versions, checksums, and storage locations. The actual PDFs will be stored separately on Storage Nodes A and B.

The proposed PDF replication mechanism will copy the file from Node A to Node B and calculate a SHA-256 checksum after transfer. The replica will be considered verified only when its version and checksum match the expected metadata.

The behavior and performance of this PDF replication mechanism must be established through prototype experiments rather than assumed from PostgreSQL's database replication documentation.

### Selected Solution and Justification

I selected Approach 2: Two-Node Replicated Document Storage for my proposed system.

The main reason for this choice is that the two-node approach supports the functional requirements for document replication (FR-03) and failure recovery (FR-04). Unlike the single-node approach, it provides another storage location when the primary node becomes unavailable.

The proposed design also supports document version correctness (CR-01) and replica integrity (CR-02) by verifying document versions and SHA-256 checksums before returning files.

Although the two-node approach requires additional implementation work, it better supports my project goal of dependable document access.

The single-node approach will remain a baseline for measuring normal retrieval performance and comparing the reliability of the two designs.

### Decision Record DR-01: Storage Architecture and Failure Recovery

**Context:**

Authorized prosecutors and case support staff need access to the correct criminal case documents even when the primary storage node becomes unavailable.

**Options:**

1. Single-node document storage.
2. Two-node document storage with replication and failure recovery.

**Choice:**

I selected two-node replicated document storage, using Storage Node A as the primary node and Storage Node B as the replica.

**Reasons:**

The two-node approach satisfies FR-03 and supports FR-04 by maintaining another document copy that can be retrieved when the primary node fails.

It also allows the system to measure replication time, failover retrieval time, and document availability.

**Consequences:**

This choice requires additional storage space, replication logic, file verification, and failure handling.

The system must also prevent outdated or incomplete replicas from being returned to users.

**Conditions for Reconsideration:**

I will reconsider the design if replication consistently fails the proposed performance targets, if synchronization problems cannot be handled correctly, or if implementation complexity exceeds the project scope.

### Decision Record DR-02: Document Version and Integrity Verification

**Context:**

Storage Node A and Storage Node B may contain different versions of a document because replication takes time or a transfer may fail.

Returning an outdated or corrupted document could create problems for prosecutors preparing case materials.

**Options:**

1. Retrieve any available document copy without additional verification.
2. Verify the requested document version and SHA-256 checksum using PostgreSQL metadata.

**Choice:**

I selected document version and checksum verification using PostgreSQL metadata and SHA-256.

**Reasons:**

This approach supports CR-01 and CR-02 by ensuring that a retrieved document matches the requested version and expected file contents.

For example, if the user requests version 2 but Node B only contains version 1, the service must reject the outdated copy instead of returning it.

**Consequences:**

The Document Access Service must perform metadata lookups and checksum verification before returning a PDF.

This adds processing work but reduces the risk of returning an incorrect document.

**Conditions for Reconsideration:**

If checksum verification causes excessive retrieval delays, I will investigate more efficient verification methods while preserving document correctness.

### Final Design Assessment

The single-node approach is easier to implement and remains useful as a baseline. However, it cannot provide document access when its only storage node fails.

The selected two-node replicated approach provides an alternative retrieval location and better supports the functional requirements for replication, version correctness, and failure recovery.

A verified replica can be returned when Node A becomes unavailable, but the system must report an error if Node B does not contain the requested version.

The final design will use a Document Access Service, PostgreSQL metadata database, Storage Node A, and Storage Node B.

The architecture, component responsibilities, and communication interfaces for this selected solution are described in Sections 4 and 5. The implementation plan and feasibility experiment are described in Section 9.

The proposed retrieval, replication, and failover performance targets have not yet been fully measured.

## 4. Architectural Design

### System Context

The proposed system contains an authorized user, a Document Access Service, a PostgreSQL metadata database, and two independent storage nodes.

An authorized prosecutor requests a criminal case document through the Document Access Service. The service checks authorization, queries PostgreSQL for the document information, and retrieves the requested PDF.

Under normal operation, the document is retrieved from Storage Node A. If Node A becomes unavailable, the system attempts retrieval from Storage Node B.

The retrieved document is verified before being returned to the user.

### System Architecture Diagram

![Figure 2 - System Architecture](my-project/assets/architecture23.png)

*Figure 2. Proposed distributed document storage architecture showing the Document Access Service, PostgreSQL metadata database, Storage Node A, Storage Node B, replication, and failover.*

### Architecture Components

| Component | Responsibility | Stored State | Deployment |
|---|---|---|---|
| Authorized User | Requests and views documents | No permanent document storage | Test client |
| Document Access Service | Handles authorization, retrieval, verification, and failover | Temporary request data and logs | Python application |
| PostgreSQL Database | Stores document IDs, versions, checksums, and storage locations | Persistent metadata | Database service |
| Storage Node A | Stores primary PDF documents | Original PDF files | Storage service A |
| Storage Node B | Stores replicated PDF documents | Replicated PDF files | Storage service B |
| Replication Worker | Copies updates and verifies replicas | Transfer status | Background process in the prototype |

### Communication Between Components

The authorized user sends an HTTP request to the Document Access Service.

The Document Access Service communicates with PostgreSQL using database queries to locate the document and identify its expected version and checksum.

The service communicates with storage nodes to retrieve the requested PDF. The replication process transfers document files from Node A to Node B.

If Node A becomes unavailable, the service attempts to retrieve a verified copy from Node B.

### Document Retrieval and Failover Diagram

![Figure 3 - Document Retrieval and Failover](my-project/assets/retrieval.png)

*Figure 3. Proposed retrieval workflow showing normal document access, failure recovery, and version verification.*

### Document Retrieval Workflow

1. An authorized prosecutor requests document DOC-104-01, version 2.

2. The Document Access Service checks the user's simulated authorization.

3. The service queries PostgreSQL for the document ID, version, checksum, and storage locations.

4. During normal operation, the service retrieves the PDF from Storage Node A.

5. If Node A is unavailable, the service attempts retrieval from Storage Node B.

6. The retrieved document's version and SHA-256 checksum are verified against the metadata record.

7. If verification succeeds, the PDF is returned. Otherwise, an error is reported.

This workflow supports FR-02, FR-04, CR-01, and CR-02.

### Deployment Architecture

The initial prototype will run on a local development computer using separate processes or containers.

The Document Access Service will run as a Python API application. PostgreSQL will run as a database service. Storage Node A and Storage Node B will operate as separate local storage services or directories.

This setup will simulate independent storage-node failures. However, running both storage nodes on one computer does not provide physical fault isolation.

### Build, Reuse, and Simulation

**Components to Build:**

- Document Access Service
- Document storage and retrieval operations
- Replication logic
- Checksum verification
- Failover handling
- Performance tests

**Components to Reuse:**

- PostgreSQL for metadata
- Python libraries for file handling
- SHA-256 hashing
- HTTP communication libraries

**Components to Simulate:**

- Authorized prosecutor
- Fictional criminal case PDF documents
- Primary storage-node failures
- Independent storage nodes in a local environment

### Architecture Limitations

The initial prototype assumes that PostgreSQL and the Document Access Service remain available during storage-node failure tests.

Simultaneous failures of both storage nodes, metadata database recovery, and large-scale disaster recovery are outside the initial scope.

Request timeouts, incomplete transfers, and concurrent document updates will be refined during implementation.

### Implementation Reconciliation (Observed)

The working HTTP path uses a Python `ThreadingHTTPServer` with `B05Service` in [app.py](my-project/src/app.py).

Its metadata database is SQLite, not PostgreSQL, and Nodes A and B are separate local directories rather than independently running storage servers.

The GET and PUT operations use loopback HTTP communication, but storage-node file access uses local Python filesystem operations.

An administration endpoint allows the prototype to simulate Node A becoming unavailable. This is a controlled simulation rather than actual network timeout detection.

The earlier architecture diagrams remain the target design and do not exactly represent the current implementation.

The current prototype demonstrates document upload, retrieval, SHA-256 verification, replication, and simulated failure recovery.

**Evidence:** [Demonstration HTTP trace](my-project/evidence/tests/demonstration.json).

## 5. Component Design and Interfaces

### Component Responsibility Table

| Component | Main Responsibility | Persistent State / Related Requirements |
| --- | --- | --- |
| Document Access Service | Validate authorization, locate documents, retrieve and verify PDFs, handle failover, and coordinate uploads | Request logs; FR-01, FR-02, FR-04, FR-05 |
| PostgreSQL Metadata Database | Store document records, enforce uniqueness, and track replica status | Cases, documents, document versions, and replicas; FR-01, CR-01–CR-03 |
| Storage Node A | Store immutable primary PDF files | Original PDF bytes; FR-01, FR-02 |
| Storage Node B | Store verified replicated PDF files | Replicated PDF bytes; FR-03, FR-04 |
| Replication Worker | Transfer files from Node A to Node B and verify complete copies | Replica verification state; FR-03, CR-02 |
| Test Client | Simulate requests, failures, and collect measurements | Test results and logs; QT-01–QT-04 |

### Critical Operation: Retrieve Document

The critical operation is retrieving a specific document version while ensuring that the correct PDF is returned.

**Endpoint:**

`GET /cases/{case_id}/documents/{document_id}/versions/{version}`

**Related Requirements:** FR-02, FR-04, FR-05, CR-01, CR-02, QT-01, QT-03, and QT-04.

### Input Contract

| Input | Type | Example |
| --- | --- | --- |
| Case ID | String | LADA-DEMO-104 |
| Document ID | String | DOC-104-01 |
| Version | Positive Integer | 2 |
| Authorization | Simulated Bearer Token | Bearer demo-prosecutor |

The service validates the identifiers and checks authorization before attempting retrieval.

PostgreSQL stores the expected document version, SHA-256 checksum, file size, storage location, and replica verification status.

Only documents with an AVAILABLE version record can be retrieved.

### Processing Steps

1. Receive the document request.
2. Validate the input and simulated authorization token.
3. Query PostgreSQL for the requested case ID, document ID, and version.
4. Read the expected checksum, file size, and available replica locations.
5. Attempt to retrieve the document from Storage Node A.
6. If Node A refuses the connection, times out, or returns an invalid file, attempt retrieval from an eligible verified copy on Node B.
7. Verify the retrieved file's size, version, and SHA-256 checksum.
8. Return the complete PDF if verification succeeds.
9. Return an error without a PDF if no verified copy exists.

The system never substitutes an older version for the requested version.

### Output Contract

| Condition | HTTP Status | Response |
| --- | --- | --- |
| Correct PDF retrieved | 200 OK | Verified PDF |
| Invalid document input | 400 Bad Request | INVALID_REQUEST |
| Unauthorized access | 403 Forbidden | ACCESS_DENIED |
| Document does not exist | 404 Not Found | DOCUMENT_NOT_FOUND |
| PostgreSQL unavailable | 503 Service Unavailable | METADATA_UNAVAILABLE |
| No verified copy available | 503 Service Unavailable | VERIFIED_COPY_UNAVAILABLE |

### Normal Operation Example

**Input:**

- Authorized prosecutor
- Case ID: LADA-DEMO-104
- Document ID: DOC-104-01
- Version: 2
- Storage Node A: Available

**Expected Output:**

- HTTP 200 OK
- Source: Storage Node A
- Version: 2
- SHA-256 checksum: Verified
- Complete PDF returned

### Failure Recovery Example

**Input:**

- Authorized prosecutor
- Document ID: DOC-104-01
- Version: 2
- Node A: Unavailable
- Node B: Contains complete verified version 2

**Expected Output:**

- HTTP 200 OK
- Source: Storage Node B
- Verified version 2 PDF returned

### Unsuccessful Example

**Input:**

- Authorized prosecutor
- Document ID: DOC-104-01
- Requested version: 2
- Node A: Unavailable
- Node B: Contains only version 1

**Expected Output:**

- HTTP 503 Service Unavailable
- Error Code: VERIFIED_COPY_UNAVAILABLE
- No PDF returned

The system does not return version 1 because the user requested version 2.

### Upload Interface and Conflict Resolution

**Proposed Endpoint:**

`PUT /cases/{case_id}/documents/{document_id}/versions/{version}`

The upload interface accepts PDF bytes for a specific document ID and version.

| Condition | HTTP Status | State Change |
| --- | --- | --- |
| New document version uploaded successfully | 201 Created | Save PDF on A and mark version AVAILABLE |
| Identical document uploaded again | 200 OK | Existing file and metadata remain unchanged |
| Same ID/version with different content | 409 Conflict | Reject upload; preserve original version |
| Invalid input or PDF | 400 Bad Request | No new version published |
| Unauthorized upload | 403 Forbidden | No document modified |
| Storage or database failure during upload | 503 Service Unavailable | Incomplete version not published |

### Upload Consistency Rules

A document is uniquely identified by its case ID, document ID, and version.

The system calculates the SHA-256 checksum of the incoming PDF.

If the document version already exists and the checksum and byte length match, the request is treated as an identical retry.

If the version exists but the file contents differ, the system returns:

`409 DOCUMENT_VERSION_CONFLICT`

The existing document remains unchanged.

New uploads are written to temporary storage before being published. The final file becomes retrievable only after the complete write succeeds and PostgreSQL marks the version AVAILABLE.

If the upload fails, temporary files or STAGING metadata may remain for cleanup, but incomplete versions cannot be retrieved.

### Storage Node Interface and Timeouts

The prototype will use internal storage operations equivalent to:

`GET /files/{case_id}/{document_id}/{version}`

`PUT /files/{case_id}/{document_id}/{version}`

These endpoints are used by trusted system components. The public client cannot specify arbitrary filesystem paths.

For failure recovery, the proposed Node A connection timeout is 1.5 seconds.

The total failover retrieval target is five seconds, including failure detection, retrieval from Node B, checksum verification, and delivery.

The first prototype will attempt Node A once before trying Node B. It will not repeatedly retry Node A within the same request because this could exceed the failover time target.

### Overlapping Requests and State Changes

Retrieval is read-only and does not change the stored document or authoritative checksum.

Different document versions are immutable. Uploading version 3 does not modify version 2.

If two uploads target the same document ID and version, PostgreSQL's unique constraint and per-key coordination ensure that only one content version is accepted.

Identical retries are permitted. Conflicting uploads are rejected.

Replication uses temporary paths and only marks Node B VERIFIED after the complete checksum comparison succeeds.

### Remaining Implementation Details

The database record structure, uniqueness rules, API responses, timeout targets, and overlapping-request behavior are now defined.

The remaining details are the actual PostgreSQL migrations, authentication implementation, storage-service code, filesystem recovery guarantees, and cleanup schedule.

These will be finalized and tested during implementation.

### Implemented Interface Snapshot

The following interfaces were implemented in the local Python prototype.

| Implemented HTTP Operation | Actual Response or Behavior |
| --- | --- |
| `PUT /cases/{case_id}/documents/{document_id}/versions/{version}` | HTTP 201 for a new document, HTTP 200 for an identical retry, or HTTP 409 for a document-version conflict |
| `GET /cases/{case_id}/documents/{document_id}/versions/{version}` | HTTP 200 with a complete verified PDF, HTTP 404 for an unknown document, or HTTP 503 when no verified copy is available |
| `POST /admin/replicate/cases/.../versions/{version}?interrupt=1` | Test-only interruption resulting in HTTP 503 TRANSFER_INTERRUPTED and Node B state INVALID |
| `POST /admin/node-a?up=0` | Test-only operation that simulates Node A becoming unavailable |
| `POST /admin/node-a?up=1` | Restores simulated Node A availability |
| `GET /admin/state/cases/.../versions/{version}` | Displays the saved document and replica states for testing |

Successful retrieval responses include the `X-Storage-Node` header, identifying whether Node A or Node B supplied the document.

All endpoints use the simulated authorization token:

`Bearer demo-prosecutor`

The proposed 1.5-second real connection timeout is not yet implemented because the storage nodes currently use local directories instead of independent HTTP services.

The PostgreSQL integration, transactional recovery, and actual storage-node network communication remain incomplete.

The current prototype validates the `%PDF-` file header but does not fully validate the PDF structure. The benchmark fixture is synthetic test data rather than a viewable case document.

## 6. Data Structure Design

### Persistent Records, Ownership, and Sample Values

The proposed system stores PDF files on Storage Nodes A and B, while PostgreSQL stores the authoritative document metadata.

The Document Access Service manages document metadata. The Replication Worker manages replica verification states. Each storage node owns its stored PDF files.

| Record | Fields and Types | Sample Values | Persistence and Purpose |
| --- | --- | --- | --- |
| cases | case_id VARCHAR(64), display_label TEXT | LADA-DEMO-104, Demo case 104 | PostgreSQL; identifies a case |
| documents | case_id VARCHAR(64), document_id VARCHAR(64), document_type VARCHAR(40), created_at TIMESTAMPTZ | LADA-DEMO-104, DOC-104-01, police_report | PostgreSQL; identifies a document belonging to a case |
| document_versions | case_id VARCHAR(64), document_id VARCHAR(64), version INTEGER, expected_sha256 CHAR(64), size_bytes BIGINT, mime_type VARCHAR(40), state VARCHAR(12) | DOC-104-01, version 2, 1048576 bytes, AVAILABLE | PostgreSQL; stores the expected identity and content of a document version |
| replicas | case_id, document_id, version, node_id CHAR(1), storage_path TEXT, state VARCHAR(12), verified_sha256 CHAR(64) | Version 2, Node B, VERIFIED | PostgreSQL; tracks complete and verified file copies |
| request_events | event_id UUID, document key, outcome, elapsed_ms INTEGER, recorded_at TIMESTAMPTZ | HTTP 200, Node B, 740 ms | Optional persistent test logs |
| PDF File | Immutable storage path and binary PDF bytes | cases/LADA-DEMO-104/DOC-104-01/v2.pdf | Filesystem on Node A or Node B |

The actual SHA-256 checksum is computed from the fictional PDF during upload. It must contain 64 hexadecimal characters.

### Data Relationships

```mermaid
erDiagram
    CASES ||--o{ DOCUMENTS : contains
    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : has
    DOCUMENT_VERSIONS ||--o{ REPLICAS : stored_on

    CASES {
        varchar case_id PK
    }

    DOCUMENTS {
        varchar case_id PK,FK
        varchar document_id PK
    }

    DOCUMENT_VERSIONS {
        varchar case_id PK,FK
        varchar document_id PK,FK
        int version PK
        char expected_sha256
        bigint size_bytes
        varchar state
    }

    REPLICAS {
        varchar case_id PK,FK
        varchar document_id PK,FK
        int version PK,FK
        char node_id PK
        varchar state
        varchar storage_path
    }
```

One case may contain multiple documents.

One document may contain several versions.

Each document version may have a primary copy on Node A and a replicated copy on Node B.

The version record stores the expected checksum, while replica records track which nodes contain verified copies.

### Uniqueness and Validation Rules

**Rule 1 – Document Uniqueness**

Each document is uniquely identified using:

`PRIMARY KEY (case_id, document_id)`

Document IDs must be unique within the same case.

**Rule 2 – Version Uniqueness**

Each document version uses:

`PRIMARY KEY (case_id, document_id, version)`

The version number must be a positive integer.

Once a version becomes AVAILABLE, its file contents, expected checksum, and size cannot be changed.

This enforces CR-03.

**Rule 3 – Replica Uniqueness**

Each replica uses:

`PRIMARY KEY (case_id, document_id, version, node_id)`

A document version can have one replica record for Node A and one for Node B.

**Rule 4 – Version States**

A document version can be:

- STAGING: Upload is incomplete or not yet published.
- AVAILABLE: The complete primary document has been stored and verified.

Only AVAILABLE versions can be retrieved.

**Rule 5 – Replica States**

A replica can be:

- PENDING: Waiting to be copied.
- COPYING: File transfer is in progress.
- VERIFIED: Complete file matches the expected checksum.
- INVALID: File transfer or verification failed.

Node B can be used for failover only when its replica state is VERIFIED and the retrieved bytes pass verification again.

**Rule 6 – Valid Storage Paths**

Storage paths are created by the service using validated case IDs, document IDs, and version numbers.

Users cannot provide arbitrary file paths.

A new version receives a separate immutable storage path.

### Example Saved State During Node A Failure

| Metadata or File | Before Node A Fails | After Node A Fails |
| --- | --- | --- |
| Document Version 2 | AVAILABLE | Remains AVAILABLE |
| Expected SHA-256 | Stored in PostgreSQL | Unchanged |
| Node A Replica | VERIFIED | File becomes unreachable |
| Node B Replica | VERIFIED | Remains VERIFIED |
| Node A PDF | Complete version 2 | Unavailable for retrieval |
| Node B PDF | Complete version 2 | Available for verified failover |

If Node B only contains version 1, it cannot satisfy a request for version 2.

The system returns HTTP 503 VERIFIED_COPY_UNAVAILABLE instead of returning outdated content.

### Persistence and Recovery

PostgreSQL metadata and PDF files are stored separately.

This means a filesystem operation and a database transaction cannot automatically commit as one operation.

To reduce inconsistency, uploads use temporary files and STAGING states.

A version becomes AVAILABLE only after the primary PDF is completely written and verified.

A replica becomes VERIFIED only after the copied file matches the expected SHA-256 checksum.

If a transfer is interrupted, temporary files may remain, but they cannot be returned to users.

During recovery, the system will identify incomplete uploads, expired copying operations, and orphaned temporary files.

The system may retry or clean these incomplete operations without modifying existing immutable versions.

PostgreSQL backups alone are not sufficient to recover external PDF files, so document storage must also be backed up separately.

### Actual Persistence Versus Target Schema

The local prototype uses SQLite to store persistent metadata.

Two database tables are currently implemented:

**1. Document Versions**

`versions(case_id, document_id, version, sha256, size_bytes, state)`

The combination of case ID, document ID, and version is the primary key.

**2. Replicas**

`replicas(case_id, document_id, version, node, state)`

The primary key includes the document identifiers and storage node.

Node A and Node B store immutable document-version files in separate local directories.

The PostgreSQL tables and additional fields proposed in the original data design, including cases, documents, request events, MIME types, and replica checksum fields, are not yet fully implemented.

The system derives storage paths from validated document identifiers.

### Observed Persistent State

The interrupted replication test demonstrated the following state transitions:

| Operation | Node B State |
| --- | --- |
| Before replication | PENDING |
| Interrupted transfer | INVALID |
| Successful retry | VERIFIED |

An interrupted transfer leaves a partial temporary file, but the service does not treat that file as a verified replica.

The test confirmed that a complete, checksum-matching replica becomes eligible for retrieval after successful replication.

**Evidence:** [Saved-state snapshots](my-project/evidence/tests/demonstration.json).

### Current Limitation

The prototype does not yet guarantee atomic updates across the filesystem and database.

A crash between publishing a file and committing metadata may require cleanup or reconciliation.

This will be addressed when implementing the full PostgreSQL-backed system.

## 7. Algorithm Design and Execution

### Critical Operation: Verified Document Retrieval

The main algorithm retrieves a requested document version from Node A or Node B while enforcing CR-01 and CR-02.

```text
FUNCTION retrieve(case_id, document_id, version, token):

    IF case_id or document_id is invalid:
        RETURN 400 INVALID_REQUEST

    IF version is not a positive integer:
        RETURN 400 INVALID_REQUEST

    IF token is not authorized for case_id:
        RETURN 403 ACCESS_DENIED

    TRY:
        record = DB.find_available_version(
            case_id, document_id, version
        )

        replicas = DB.find_replica_rows(
            case_id, document_id, version
        )

    CATCH DatabaseUnavailable:
        RETURN 503 METADATA_UNAVAILABLE

    IF record does not exist:
        RETURN 404 DOCUMENT_NOT_FOUND

    FOR node IN [A, B]:

        replica = replicas.get(node)

        IF replica does not exist:
            CONTINUE

        IF node == B AND replica.state != VERIFIED:
            CONTINUE

        IF node == B AND
           replica.verified_sha256 != record.expected_sha256:
            CONTINUE

        TRY:
            pdf = node.GET_EXACT_FILE(
                record.key,
                connect_timeout = 1.5 seconds
            )

        CATCH ConnectionRefused, Timeout, FileMissing:
            LOG failure
            CONTINUE

        IF byte_count(pdf) != record.size_bytes:
            LOG invalid_length
            CONTINUE

        IF SHA256(pdf) != record.expected_sha256:
            LOG invalid_checksum
            CONTINUE

        RETURN 200 PDF_BYTES(pdf)

    RETURN 503 VERIFIED_COPY_UNAVAILABLE
```

The system checks the document's identity, version, file size, and checksum before returning it.

An incorrect document is never accepted as a successful retrieval.

For the small 1 MB prototype, the service can buffer the complete PDF before sending HTTP 200.

This prevents incomplete or corrupted files from being sent as successful responses.

### Replica Transfer Algorithm

```text
FUNCTION replicate_to_B(key):

    version_record = DB.find_available_version(key)

    IF version_record does not exist:
        RETURN NOT_READY

    job = DB.claim_replica_job(key, B)

    IF B already has a verified matching copy:
        RETURN ALREADY_DONE

    DB.set_replica_state(key, B, COPYING)

    temp_path = B.create_unique_temporary_path(key)

    TRY:

        pdf = A.GET_EXACT_FILE(key)

        IF byte_count(pdf) != version_record.size_bytes:
            RETURN RETRY_LATER

        IF SHA256(pdf) != version_record.expected_sha256:
            RETURN RETRY_LATER

        B.write_temporary_file(temp_path, pdf)

        copied_pdf = B.read_temporary_file(temp_path)

        IF byte_count(copied_pdf) != version_record.size_bytes:
            RAISE ReplicaMismatch

        IF SHA256(copied_pdf) != version_record.expected_sha256:
            RAISE ReplicaMismatch

        B.publish_complete_file(temp_path, key)

        DB.mark_verified_if_job_current(key, B, job)

        RETURN VERIFIED

    CATCH TransferFailure, Timeout, ReplicaMismatch:

        DB.mark_pending_or_invalid_if_job_current(key, B, job)

        B.cleanup_temporary_file_if_possible(temp_path)

        RETURN RETRY_LATER
```

A replicated file is not available for failover until the complete transfer and checksum verification succeed.

If the worker crashes after publishing the file but before updating PostgreSQL, the next attempt will verify the existing complete file and safely update the replica status.

Separate replication jobs use different temporary files.

### Document Upload and Conflict Algorithm

```text
FUNCTION upload_exact_version(key, pdf_bytes, token):

    VALIDATE key, PDF format, and authorization

    incoming_hash = SHA256(pdf_bytes)
    incoming_size = byte_count(pdf_bytes)

    BEGIN database transaction

        existing = find_version_including_staging(key)

        IF existing.state == AVAILABLE:

            IF existing.expected_sha256 == incoming_hash
               AND existing.size_bytes == incoming_size:

                COMMIT
                RETURN 200 IDENTICAL_RETRY

            ROLLBACK
            RETURN 409 DOCUMENT_VERSION_CONFLICT

        reserve_or_recover_staging_version(
            key, incoming_hash, incoming_size
        )

    COMMIT

    WRITE complete PDF to temporary file on Node A

    VERIFY file size and checksum

    PUBLISH immutable final file

    BEGIN database transaction

        VERIFY reservation and complete primary file

        SET document version AVAILABLE

        SET Node A replica VERIFIED

        QUEUE Node B replica as PENDING

    COMMIT

    RETURN 201 CREATED
```

If an upload fails before the version becomes AVAILABLE, the system does not expose the incomplete file.

Any remaining STAGING reservation must be reconciled before another upload can replace it.

### Normal Retrieval Sequence

```mermaid
sequenceDiagram
    actor P as Prosecutor
    participant S as Document Access Service
    participant DB as PostgreSQL
    participant A as Storage Node A

    P->>S: Request DOC-104-01 version 2
    S->>S: Validate authorization
    S->>DB: Request version and checksum
    DB-->>S: Return version 2 metadata
    S->>A: Retrieve PDF version 2
    A-->>S: Return complete PDF
    S->>S: Verify file size and SHA-256
    S-->>P: HTTP 200 verified PDF
```

During normal operation, PostgreSQL provides the expected metadata, and Node A provides the requested PDF.

The Document Access Service verifies the complete file before returning it.

Retrieval does not modify the authoritative document metadata or PDF bytes.

### Interrupted Retrieval and Failover Sequence

```mermaid
sequenceDiagram
    actor P as Prosecutor
    participant S as Document Access Service
    participant DB as PostgreSQL
    participant A as Storage Node A
    participant B as Storage Node B

    P->>S: Request version 2
    S->>DB: Look up version 2 and replica status
    DB-->>S: Return expected checksum
    S->>A: Request version 2
    A--xS: Connection refused or timeout
    S->>B: Request verified version 2
    B-->>S: Return replica
    S->>S: Verify version, size, checksum

    alt Correct version 2
        S-->>P: HTTP 200 verified PDF
    else Missing or invalid replica
        S-->>P: HTTP 503 no verified copy
    end
```

If Node A becomes unavailable, the service attempts retrieval from Node B.

Node B is accepted only if it contains the exact requested version and matching checksum.

If the replica is corrupted, outdated, or incomplete, the system returns HTTP 503 instead of an incorrect file.

### Interrupted Replication Sequence

```mermaid
sequenceDiagram
    participant W as Replication Worker
    participant DB as PostgreSQL
    participant A as Storage Node A
    participant B as Storage Node B

    W->>DB: Set Node B state COPYING
    W->>A: Request version 2
    A-->>W: Return complete PDF
    W->>B: Begin temporary file transfer
    B--xW: Transfer interrupted
    W->>DB: Set B PENDING or INVALID
    Note over B: Partial file may remain but is not verified
    W->>A: Retry transfer later
    A-->>W: Return version 2
    W->>B: Complete transfer and verify
    W->>DB: Mark Node B VERIFIED
```

An interrupted transfer may leave a temporary file on Node B.

However, this temporary file cannot be used for retrieval because the replica has not been verified.

When the transfer is retried successfully, Node B receives a complete copy and becomes VERIFIED.

### Correctness During Overlapping Operations

The design prevents overlapping requests from changing the identity or contents of an existing document version.

Each version uses a unique combination of case ID, document ID, and version number.

If two users attempt to upload different files using the same identifiers, PostgreSQL's uniqueness rule and upload reservation prevent both files from becoming AVAILABLE.

An identical retry is allowed, while different content returns HTTP 409 Conflict.

When a prosecutor retrieves version 2 while another process uploads version 3, the original version 2 remains unchanged.

Replication jobs use separate temporary paths and job identifiers so an older attempt cannot incorrectly overwrite a newer verification state.

These rules protect:

- CR-01: Document Version Correctness
- CR-02: Replica Integrity
- CR-03: Document Upload Consistency

The system must never return a file unless its requested identity, version, byte length, and SHA-256 checksum are correct.

### Algorithm Reconciliation

The implemented Python prototype in [app.py](my-project/src/app.py) supports:

- Document upload using a fixed document ID and version.
- Detection of identical uploads and conflicting content.
- Document retrieval from Node A.
- SHA-256 checksum and file-size verification.
- Document replication from Node A to Node B.
- Simulated interruption of a file transfer.
- Rejection of incomplete or corrupted replicas.
- Retrieval from a verified Node B replica when Node A is simulated unavailable.

The service buffers the entire 1 MiB test fixture before returning a successful HTTP response.

An in-process reentrant lock coordinates operations within the running Python process.

This does not provide coordination between independent server processes.

### Observed Replication Behavior

During the selected failure test, the Replication Worker copied only part of the file before the interruption was injected.

The system marked Node B as INVALID rather than VERIFIED.

When replication was retried successfully, the complete document was copied, verified using SHA-256, and marked VERIFIED.

The Document Access Service then retrieved the correct file from Node B when Node A was simulated unavailable.

### Remaining Algorithm Gaps

The following parts are still planned:

- Cross-process coordination.
- PostgreSQL transactions.
- Replication job identifiers.
- Real network timeouts.
- Recovery from unexpected storage-service process crashes.
- Automatic stale-job recovery.

The pseudocode developed for Assignment 4 remains the proposed final algorithm.

The current implementation demonstrates a smaller working subset of that design.

**Evidence:** [Raw demonstration results](my-project/evidence/tests/demonstration.json).

## 8. Failures and Security

### Adverse Scenarios and Recovery

| Scenario | What Can Remain Saved | Caller-Visible Result | Recovery or Response |
| --- | --- | --- | --- |
| AS-01: Node A unavailable or unresponsive | PostgreSQL metadata, expected checksum, and complete Node B replica | HTTP 200 from verified Node B, or HTTP 503 if no valid replica exists | Detect Node A failure, attempt verified fallback, and restore Node A later |
| AS-02: Node B replication interrupted | Complete PDF on A, authoritative metadata, B temporary file, and PENDING/COPYING/INVALID state | HTTP 200 from A if available; HTTP 503 if A is also unavailable and B has no verified copy | Retry transfer, verify complete file, clean incomplete files, and mark B VERIFIED |
| AS-03: Node B outdated or corrupted | Metadata expects version 2 while B contains version 1 or incorrect bytes | HTTP 503 VERIFIED_COPY_UNAVAILABLE; no PDF | Reject invalid replica and restore matching version from a verified source |
| AS-04: PostgreSQL unavailable | PDF files may remain on both nodes, but metadata cannot be read | HTTP 503 METADATA_UNAVAILABLE | Restore PostgreSQL before allowing retrieval |
| AS-05: Upload interrupted | STAGING record, partial temporary file, or unreferenced completed file | HTTP 503 or interrupted request; no new document available | Reconcile staged upload, verify content, finish safely or remove incomplete data |

### AS-01: Primary Storage Node Failure

Storage Node A may refuse connections or stop responding during a document request.

The Document Access Service uses a proposed 1.5-second connection timeout.

If Node B has the requested verified document version, the service retrieves the PDF from Node B.

If Node B does not have the correct version, the system returns HTTP 503.

PostgreSQL metadata remains unchanged during the failed request.

The failed node can be restored later without modifying the requested document version.

### AS-02: Interrupted Replication

During replication, the connection between the Replication Worker and Node B may fail before the PDF finishes transferring.

Node B may contain a temporary partial file.

PostgreSQL may still show the replica as COPYING, PENDING, or INVALID.

The system must not return the incomplete PDF.

The Replication Worker will retry the transfer using a new temporary file.

After completing the transfer and verifying the SHA-256 checksum, Node B can be marked VERIFIED.

### AS-03: Outdated or Corrupted Replica

Node B may contain an outdated document version or a damaged file.

For example, a prosecutor requests version 2, but Node B only contains version 1.

The service compares the requested version and checksum with PostgreSQL metadata.

If the version or checksum does not match, the file is rejected.

When Node A is also unavailable, the request returns HTTP 503 VERIFIED_COPY_UNAVAILABLE.

The system will never return an older document as a substitute.

### AS-04: Metadata Database Failure

If PostgreSQL becomes unavailable, the Document Access Service cannot confirm the expected document version, checksum, or replica locations.

Even if PDF files remain on storage nodes, the service will not bypass metadata verification.

The caller receives HTTP 503 METADATA_UNAVAILABLE.

Recovery requires restoring the metadata database and verifying the consistency of the stored document information.

### AS-05: Interrupted Upload

An upload may fail after a temporary file has been written but before PostgreSQL marks the document version AVAILABLE.

A STAGING record or temporary file may remain.

The caller cannot assume the upload succeeded.

During recovery, the system checks the staged operation and either safely completes it or removes the incomplete data.

The original AVAILABLE document versions remain unchanged.

### Plausible Misuse Cases

| Misuse Case | State and Response | Prevention |
| --- | --- | --- |
| MU-01: Unauthorized user guesses a document ID or uses an invalid token | HTTP 403 ACCESS_DENIED; no PDF returned; no authoritative metadata modified | Validate simulated authorization and case permissions before retrieval |
| MU-02: User attempts to overwrite a document version or submit an unsafe storage path | HTTP 409 for conflicting content, or HTTP 400 for invalid identifiers | Enforce unique document keys, immutable versions, and server-generated storage paths |

### Misuse Case 1: Unauthorized Document Access

An unauthorized user might attempt to retrieve a document by guessing its case ID or document ID.

The Document Access Service checks the simulated authorization token before retrieving metadata or files.

If authorization fails, the service returns HTTP 403 ACCESS_DENIED.

The response does not expose the requested PDF.

Denied requests may be recorded in logs without recording document contents.

### Misuse Case 2: Conflicting Upload or Invalid Path

A user might attempt to upload different content using an existing document ID and version.

The system compares the incoming checksum with the stored version.

If the contents differ, the upload returns HTTP 409 DOCUMENT_VERSION_CONFLICT.

A user might also provide invalid identifiers containing path traversal characters such as "../".

These identifiers are rejected with HTTP 400 INVALID_REQUEST.

All storage paths are generated by the service using validated identifiers.

### Selected Adverse Scenario for Demonstration

**Selected Scenario: AS-02 – Interrupted Replication to Storage Node B**

This scenario will be demonstrated in Assignment 5.

**Demonstration Question:**

Can the system prevent incomplete replicated documents from being returned after an interrupted transfer?

**Planned Procedure:**

1. Store DOC-104-01 version 2 as a complete AVAILABLE file on Storage Node A.
2. Set the Node B replica state to PENDING.
3. Start transferring version 2 from Node A to Node B.
4. Interrupt the transfer before the complete PDF is copied.
5. Inspect the temporary file and PostgreSQL replica state.
6. Verify that Node B is not marked VERIFIED.
7. Request version 2 while Node A remains available; expect HTTP 200 from A.
8. Stop Node A and request version 2 again.
9. Verify that the service returns HTTP 503 instead of the incomplete Node B file.
10. Restore Node A and retry replication.
11. Verify Node B's complete file and matching SHA-256 checksum.
12. Stop Node A again and request version 2.
13. Expect HTTP 200 with the verified version 2 PDF from Node B.

**Expected Findings:**

An interrupted transfer must not produce a verified replica.

Incomplete files cannot be returned to users.

After a successful retry and checksum verification, Node B becomes eligible for failover.

**Evidence to Collect:**

- Replication logs
- PostgreSQL replica status
- Temporary file state
- SHA-256 checksum comparisons
- HTTP response codes
- Retrieval and transfer times

The actual demonstration and its measurements have not yet been completed. Evidence will be collected during Assignment 5.

### Security Scope

The prototype uses fictional documents and simulated authorization.

Production authentication, advanced auditing, government security controls, and confidential criminal records are outside the initial project scope.

SHA-256 is used to verify document integrity, but hashing alone does not provide authentication or authorization.

### Observed AS-02: Interrupted Replication

The selected adverse scenario, AS-02, was executed using the local prototype.

**Scenario:** A PDF transfer from Storage Node A to Storage Node B is interrupted before the entire file has been copied.

**Test Setup:**

- Document ID: DOC-104-01
- Requested Version: 2
- Source: Storage Node A
- Destination: Storage Node B
- Test File Size: 1,048,576 bytes
- Injected Interruption: After 524,288 bytes

**Expected Outcome:**

The interrupted replica should not be marked VERIFIED.

When Node A is unavailable, the Document Access Service must return HTTP 503 rather than serving an incomplete PDF.

After successful replication is retried, Node B should become VERIFIED and provide the correct PDF.

**Actual Observation:**

The interrupted transfer left a partial `.part` file containing 524,288 bytes.

The system recorded the Node B replica state as INVALID.

With Node A simulated unavailable, the client received:

`503 VERIFIED_COPY_UNAVAILABLE`

No incomplete PDF was returned.

After restoring Node A and retrying replication, the system copied the complete document and verified its checksum.

Node B then changed to VERIFIED.

With Node A unavailable again, the Document Access Service successfully returned HTTP 200 and the complete PDF from Node B.

**Finding:**

The local experiment demonstrates that the implemented replica verification prevents a deliberately incomplete file from being returned.

It also demonstrates successful recovery after a controlled retry.

**Limitation:**

The interruption was deliberately injected into a local filesystem operation. A real network interruption, operating-system crash, or independent storage-server failure was not tested.

**Evidence:**

- [Raw HTTP and state results](my-project/evidence/tests/demonstration.json)
- [Demonstration console output](my-project/evidence/tests/demo_stdout.txt)
- [Local automated test results](my-project/evidence/tests/local_ci_stdout.txt)

This result supports CR-01 (Document Version Correctness) and CR-02 (Replica Integrity) for the tested local scenario.

## 9. Implementation and Feasibility

### Working End-to-End Path (Assignment 5)

For Assignment 5, I implemented a small Python HTTP prototype that demonstrates document upload, retrieval, replication, and simulated failure recovery.

The implemented workflow begins when a client uploads a fictional 1 MiB document through the Document Access Service.

The service validates the authorization token and document identifiers, calculates the SHA-256 checksum, saves the file on Storage Node A, and records its metadata in SQLite.

When an authorized client requests the document, the service locates the correct version, retrieves the stored bytes, verifies the checksum, and returns HTTP 200 with the complete document.

The response includes the `X-Storage-Node` header identifying the source node.

The Replication Worker can also copy the document from Node A to Node B. Node B becomes VERIFIED only after the complete file passes checksum verification.

When Node A is simulated unavailable, the service can retrieve the correct verified document from Node B.

**Implementation:** [app.py](my-project/src/app.py)

**Evidence:** [Raw demonstration](my-project/evidence/tests/demonstration.json)

### Selected Adverse Path

The selected adverse scenario is AS-02: interrupted replication.

The test interrupts replication after 524,288 bytes of a 1,048,576-byte file have been copied.

Node B remains INVALID, and its incomplete temporary file cannot be used for retrieval.

When Node A is unavailable, the Document Access Service returns HTTP 503 VERIFIED_COPY_UNAVAILABLE.

After restoring Node A and retrying replication, Node B becomes VERIFIED.

The service can then retrieve the complete document from Node B when Node A is unavailable.

This demonstrates the intended correctness behavior for a controlled local interruption.

### Reproducible Startup and CI

Setup and execution instructions are provided in [README.md](README.md).

The prototype uses Python 3.10 or newer and does not require third-party Python packages.

Run the following commands from the repository root:

```bash
python -m unittest discover -s my-project/tests -v
python my-project/scripts/demo.py
python my-project/scripts/benchmark.py
```

The project also includes a GitHub Actions workflow:

[.github/workflows/ci.yml](.github/workflows/ci.yml)

The local CI-equivalent test command was executed successfully.

**Observed Results:**

- Automated Tests: 5
- Passed: 5
- Failed: 0

**Raw Evidence:** [Local CI output](my-project/evidence/tests/local_ci_stdout.txt)

The implementation source files are [`my-project/src/app.py`](my-project/src/app.py) and [`my-project/tests/test_b05.py`](my-project/tests/test_b05.py). The previous source fingerprints referred to an earlier file snapshot and must not be treated as hashes of the GitHub copies. The Git commit SHA identifying the submitted implementation and hosted CI result will be recorded after verification.

The hosted GitHub Actions workflow has not yet been verified. After pushing the repository, I will record the Git commit SHA, workflow result, and Actions run URL.

### Built, Reused, Simulated, and Incomplete Components

| Category | Assignment 5 Status |
| --- | --- |
| Built and tested | Python HTTP upload/retrieval, checksum verification, document replication, interrupted-transfer injection, simulated failover, automated tests, and benchmark |
| Reused | Python standard libraries including http.server, sqlite3, hashlib, unittest, and urllib |
| Simulated | Authorized prosecutor, storage nodes as local directories, Node A outage, forced partial transfer, and SQLite metadata |
| Incomplete | PostgreSQL integration, independent storage HTTP servers, real connection timeouts, actual node crashes, cross-process synchronization, and full crash recovery |

The current implementation is a working local prototype, not yet a fully distributed production system.

### Revised Implementation Path

1. Completed the Python HTTP Document Access Service.
2. Implemented persistent SQLite metadata and local document storage.
3. Implemented version verification and SHA-256 checksum comparison.
4. Implemented replication and a controlled interrupted-transfer scenario.
5. Implemented simulated Node A failure and verified fallback retrieval.
6. Executed automated normal and adverse tests.
7. Recorded benchmark measurements against a single-node baseline.
8. Next, replace SQLite with PostgreSQL.
9. Next, implement independent HTTP services for Storage Nodes A and B.
10. Next, test actual network timeouts, process crashes, and recovery behavior.

The preliminary Assignment 3 feasibility experiment remains background information. The actual implementation evidence for Assignment 5 is recorded in the linked test and benchmark files.

## 10. Testing and Verification

### Test Environment and Source Revision

The Assignment 5 tests were executed on December 7, 2026.

**Test Environment:**

- Operating System: Linux 6.18.64 x86_64
- Python Version: 3.13.5
- Metadata Database: SQLite
- Storage Nodes: Two local directories
- HTTP Client and Server: Localhost (127.0.0.1)
- Test File Size: 1,048,576 bytes (1 MiB)
- Benchmark Workload: 20 measured HTTP requests per scenario, after one warm-up request

The test file contains synthetic data with a PDF header and is used for checking byte transfer and verification rather than PDF viewing.

Raw evidence:

- [Automated Test Output](my-project/evidence/tests/local_ci_stdout.txt)
- [Demonstration Results](my-project/evidence/tests/demonstration.json)

### T-01: Normal Document Retrieval

**Setup:**

Create a fresh SQLite database and empty storage directories.

Upload fictional document DOC-104-01, version 2, for case LADA-DEMO-104.

**Expected Outcome:**

The upload returns HTTP 201 Created.

An authorized retrieval request returns HTTP 200 with the complete file from Node A.

The returned file must match the expected SHA-256 checksum.

**Actual Observation:**

- Upload Response: HTTP 201 Created
- Retrieval Response: HTTP 200 OK
- Source: Storage Node A
- Returned File Size: 1,048,576 bytes
- SHA-256 Comparison: Matched

The normal retrieval test passed.

**Implementation Revision:**

The Python application implements HTTP PUT and GET operations, persistent document-version metadata, checksum verification, and the `X-Storage-Node` response header.

This is the initial implementation of the working path rather than a revision made after a previously observed test failure.

**Raw Evidence:**

[demonstration.json](my-project/evidence/tests/demonstration.json)

[demo_stdout.txt](my-project/evidence/tests/demo_stdout.txt)

### T-03: Interrupted Replication (Selected Adverse Test)

**Setup:**

Node A stores the complete version 2 document.

Node B initially has no verified version 2 replica.

Replication begins and is intentionally interrupted after 524,288 bytes.

**Expected Outcome:**

Node B must not become VERIFIED after an incomplete transfer.

With Node A unavailable, retrieval must return HTTP 503 instead of an incomplete document.

After a successful replication retry, Node B should become VERIFIED and support fallback retrieval.

**Actual Observation:**

1. Replication began from Node A to Node B.
2. The transfer was interrupted after 524,288 bytes.
3. The replication operation returned HTTP 503 TRANSFER_INTERRUPTED.
4. Node B's saved state became INVALID.
5. With Node A unavailable, retrieval returned HTTP 503 VERIFIED_COPY_UNAVAILABLE.
6. Node A was restored and replication was retried.
7. The full file passed SHA-256 verification.
8. Node B changed to VERIFIED.
9. With Node A unavailable again, the service returned HTTP 200 with the correct document from Node B.

**Result:**

The selected adverse test passed in the local simulation.

The incomplete replica was rejected, and the successful retry produced a valid fallback copy.

**Implementation Revision:**

The replication algorithm uses temporary files, intermediate replica states, controlled interruption injection, checksum verification, and cleanup during successful retry.

This was the first implemented version of the mechanism, not a documented correction to a previously failing program.

**Raw Evidence:**

[demonstration.json](my-project/evidence/tests/demonstration.json)

[demo_stdout.txt](my-project/evidence/tests/demo_stdout.txt)

### CI Check

The local CI-equivalent command was executed:

```bash
python -m unittest discover -s my-project/tests -v
```

**Observed Results:**

| Measurement | Result |
| --- | --- |
| Tests Executed | 5 |
| Passed | 5 |
| Failed | 0 |
| Local CI Result | PASS |
| Hosted GitHub Actions Result | Not yet verified |

The GitHub Actions workflow is prepared but its remote execution result must be recorded after pushing the repository.

**Evidence:** [Local CI Output](my-project/evidence/tests/local_ci_stdout.txt)

### Actual Benchmark and Baseline Comparison

The benchmark compared a single-node baseline with the proposed two-node replicated approach.

Both configurations used the same test file, HTTP client, SQLite metadata, local machine, and SHA-256 verification method.

Each scenario used 20 measured requests after one warm-up.

| Scenario | Correct Retrievals | Median Latency | Maximum Latency |
| --- | --- | --- | --- |
| Single node, Node A available | 20/20 | 1.943 ms | 2.641 ms |
| Two nodes, Node A available | 20/20 | 1.882 ms | 22.233 ms |
| Single node, Node A unavailable | 0/20 | N/A | N/A |
| Two nodes, Node A unavailable and B verified | 20/20 | 1.934 ms | 3.690 ms |

### Benchmark Measurement Procedure

The benchmark used a monotonic high-resolution clock through Python's `perf_counter_ns()`.

Timing began immediately before the HTTP request was submitted.

Timing ended after the complete response was received.

Each trial recorded:

- Elapsed time in milliseconds
- HTTP response status
- Storage node used
- Whether the returned bytes matched the expected SHA-256 checksum
- Whether the request succeeded or failed

A request counted as successful only when it returned the correct complete document.

The single-node baseline did not use replication.

When Node A was unavailable, all 20 baseline retrieval requests failed to return a document.

The two-node simulation successfully retrieved the verified copy from Node B in all 20 failover trials.

**Raw Measurements:**

[benchmark.json](my-project/evidence/benchmark/benchmark.json)

**Benchmark Program:**

[benchmark.py](my-project/scripts/benchmark.py)

### Findings

The benchmark demonstrates that the local prototype can retrieve a verified replica when Node A is simulated unavailable.

It also shows that the single-node baseline cannot return the document when its only storage node is unavailable.

The measured retrieval times were approximately two milliseconds in the tested local scenarios.

These numbers are actual observations from a local machine, not predictions of performance on independent servers.

The proposed two-second normal retrieval and five-second failover targets remain future acceptance criteria for the full system.

The three-second replication target has not yet been measured through a repeated benchmark.

### Limitations

The benchmark used loopback HTTP and local directories.

It did not measure:

- Real network transfer delays
- Independent server failures
- PostgreSQL performance
- Concurrent user workloads
- Recovery after unexpected process crashes
- Actual connection timeout behavior
- Repeated replication-completion latency

Therefore, the results demonstrate correctness and timing for the controlled local prototype, not production distributed-system reliability.

### Remaining Work and Recovery Plan

All five automated tests passed in the recorded local run.

However, several requirements from the target architecture remain incomplete.

The next implementation phase will replace SQLite with PostgreSQL and introduce independent HTTP storage servers.

I will then test stopping Node B during transfer, recording partial state, restarting the storage process, and verifying successful replication recovery.

I will also collect the hosted GitHub Actions result after pushing the repository.

These additional tests will help determine whether the complete system satisfies the proposed performance and recovery requirements.

## 11. Operation, Maintenance, and Future Work

### Startup Instructions

The Assignment 5 local prototype requires Python 3.10 or newer.

No external Python packages are required.

From the project repository root, start the Document Access Service:

```bash
python my-project/src/app.py --data-dir my-project/.demo-data --port 8765
```

The service uses `my-project/.demo-data` for persistent SQLite metadata and document storage.

The authorized test client uses the simulated bearer token:

`Bearer demo-prosecutor`

Complete upload and retrieval examples are provided in [README.md](README.md).

To run automated tests:

```bash
python -m unittest discover -s my-project/tests -v
```

To run the complete controlled demonstration:

```bash
python my-project/scripts/demo.py
```

To reproduce the benchmark:

```bash
python my-project/scripts/benchmark.py
```

### Recovery After Interrupted Replication

When replication is interrupted, Node B must not be treated as a verified storage location.

The recovery procedure is:

1. Inspect Node B's replica status using the test-only administration endpoint.
2. Confirm that an incomplete transfer is marked INVALID.
3. Restore Node A availability.
4. Retry replication without injecting an interruption.
5. Verify that the complete file matches the expected SHA-256 checksum.
6. Confirm that Node B becomes VERIFIED.
7. Simulate Node A being unavailable again.
8. Retrieve the document from Node B and confirm HTTP 200 with the correct file.

The incomplete replica must never be manually marked VERIFIED without checking its contents.

**Evidence:** [Recovery Demonstration](my-project/evidence/tests/demonstration.json)

### Shutdown and Persistence

The service can be stopped using Ctrl+C.

SQLite metadata and stored PDF files remain under the configured data directory after shutdown.

The simulated Node A availability flag resets when the application restarts because it is stored in memory.

A new empty data directory should be used when repeating a test from a clean state.

### Maintenance Considerations

The prototype requires monitoring of document availability, replica status, checksum failures, and incomplete transfers.

Temporary `.part` files should be cleaned only when they are not being used by an active transfer.

Automatic cleanup after successful replication retry is implemented.

However, automatic recovery after unexpected process crashes is not yet complete.

The prototype also does not guarantee atomic filesystem and database changes during a crash.

### Security Limitations

The current authorization system uses a fixed demonstration token.

The administration endpoints are intended only for local testing.

The service must not be exposed publicly or used with confidential criminal case information.

Production authentication, secure transport, access auditing, and stronger authorization remain future requirements.

### Remaining Risks

The most important remaining risk is that a local shared-host simulation does not accurately measure real distributed-system failures.

The current implementation has not tested independent storage-node crashes, actual network timeouts, or PostgreSQL recovery.

Future development will address these limitations and evaluate whether verified failover can meet the proposed five-second target.

### Next Action

The next implementation phase will introduce two separate HTTP storage services and PostgreSQL metadata.

I will then repeat the normal retrieval, interrupted transfer, and failover tests using real process failures and measured network communication.

### Question for Feedback

Is the current controlled interrupted-transfer experiment sufficient for this checkpoint, or should the next demonstration prioritize stopping an actual independent storage-server process during replication?

## 12. Revision History and References

### Feedback-Response and Design Updates

| Previous Feedback or Issue | Assignment 5 Revision | Remaining Work |
| --- | --- | --- |
| Storage-node failures were not supported by direct LADA evidence | Continued identifying the failure scenario as a fictional prototype experiment | No evidence of actual LADA storage-failure frequency |
| Duplicate document ID and version behavior was unclear | Implemented HTTP 200 for identical retries and HTTP 409 for conflicting content | Cross-process transactional recovery remains incomplete |
| Performance test setup was unclear | Recorded workload, environment, 20 trials per scenario, timing units, and raw measurements | Real network timeout measurements remain incomplete |
| PostgreSQL replication was confused with PDF replication | Separated SQLite metadata simulation from local PDF file replication | PostgreSQL and independent storage services still required |
| Normal and adverse evidence was previously missing | Implemented and executed normal retrieval and interrupted replication tests | Real storage-service process interruption not tested |
| CI and reproducibility were required | Added README instructions, GitHub Actions configuration, and local CI output | Hosted Actions results must be recorded after pushing |
| Design needed to match the actual implementation | Updated Sections 4–8 with observed implementation status and limitations | Architecture diagrams still represent the target design |
| Documentation required current progress and revisions | Updated the progress note, Sections 9–12, and evidence links | New instructor or peer feedback after Assignment 4 has not been supplied |

### Revision History

| Date | Assignment | Changes |
| --- | --- | --- |
| November 9, 2026 | Assignment 1 | Defined the problem, stakeholders, workflow, and scope |
| November 16, 2026 | Assignment 2 | Defined functional requirements, correctness rules, quality targets, and alternatives |
| November 22, 2026 | Assignment 3 | Selected the two-node design, created architecture and interfaces, and documented feasibility work |
| November 29, 2026 | Assignment 4 | Completed data structures, pseudocode, failure scenarios, and test specifications |
| December 7, 2026 | Assignment 5 | Implemented the local HTTP prototype, executed normal and adverse tests, measured the baseline, added README and CI workflow, and reconciled the design |

### References

[1] Los Angeles County District Attorney's Office. *Case Management System Solution*, RFP-DA-IT01.

https://camisvr.co.la.ca.us/LACoBids/BidLookUp/BidDetail?BidNumber=RFP-DA-IT01

[2] PostgreSQL Global Development Group. *High Availability, Load Balancing, and Replication*.

https://www.postgresql.org/docs/current/high-availability.html

### Scope Note

The LADA RFP provides motivation for researching reliable case-document access.

The storage-node failure scenarios and benchmark measurements belong to the fictional student prototype.

They are not measurements of LADA's production systems.
