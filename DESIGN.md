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

## 9. Implementation and Feasibility

### Refined Minimal Implementation Path

The goal is to build the smallest working prototype that supports document storage, retrieval, replication, and failure recovery.

| Step | Implementation Task | Dependency | Related Requirements |
| --- | --- | --- | --- |
| 1 | Create the PostgreSQL schema, constraints, and fictional PDF fixtures | None | FR-01, CR-03 |
| 2 | Implement document upload, immutable file storage, and duplicate upload handling | Step 1 | FR-01, CR-03 |
| 3 | Implement authorized retrieval from Node A with checksum verification | Steps 1–2 | FR-02, FR-05, CR-01 |
| 4 | Implement replication from A to B using temporary files and verification states | Steps 1–3 | FR-03, CR-02 |
| 5 | Implement failure detection, timeouts, and fallback retrieval from Node B | Step 4 | FR-04, CR-01 |
| 6 | Automate tests, failure injection, and performance measurements | Steps 1–5 | QT-01–QT-04 |

### Implementation Step 1: Database and Files

Create fictional PDF documents and define PostgreSQL tables for cases, documents, document versions, and replicas.

Implement the unique keys and validation rules specified in Section 6.

### Implementation Step 2: Upload Operation

Implement the proposed PUT endpoint.

The upload process writes a complete PDF to Node A, calculates its SHA-256 checksum, and publishes the corresponding AVAILABLE metadata.

Identical retries are accepted, while uploads of different content using the same document version are rejected with HTTP 409 Conflict.

### Implementation Step 3: Document Retrieval

Implement the GET endpoint.

The service validates authorization, queries PostgreSQL, and retrieves the requested PDF from Node A.

The returned document must match the expected version, size, and checksum.

### Implementation Step 4: Replication

Implement the Replication Worker.

The worker transfers a PDF from Node A to a temporary location on Node B.

It verifies the complete file and marks Node B VERIFIED only after the checksums match.

### Implementation Step 5: Failure Recovery

Implement the proposed 1.5-second Node A connection timeout.

When Node A fails, the service attempts retrieval from a verified Node B copy.

If no verified copy exists, the service returns HTTP 503.

### Implementation Step 6: Automated Testing

Run the normal retrieval, correctness, interrupted replication, upload consistency, and failover tests specified in Section 10.

Compare the single-node baseline with the two-node replicated design using identical fictional PDFs.

### Feasibility Experiment FE-01

**Question:**

Can a verified replica be selected when Node A becomes unavailable without returning an outdated or corrupted document?

**Procedure:**

The preliminary Assignment 3 experiment used two local directories to simulate Nodes A and B.

A sample PDF was copied between the directories, and SHA-256 checksums were used to compare file contents.

The experiment considered normal retrieval, fallback retrieval, corrupted data, and outdated versions.

**Reported Evidence:**

The previous draft reported four successful local checks:

1. Normal retrieval from Node A.
2. Fallback retrieval from Node B.
3. Rejection of corrupted file contents.
4. Rejection of an outdated document version.

The original test script and transcript still need to be included in the repository to make these observations reproducible.

**Finding:**

The preliminary local simulation supports using checksum verification to identify valid replicas.

However, it does not establish performance or reliability across independent HTTP storage services.

**Decision:**

Continue with the two-node architecture and require complete file verification before a replica is used.

### Current Implementation Status

| Item | Status |
| --- | --- |
| Local directory copy and checksum checks | Preliminary simulation described |
| SQL schema and data rules | Designed |
| Interface contracts | Designed |
| Retrieval and replication pseudocode | Designed |
| Integrated PostgreSQL and HTTP storage services | Planned |
| Interrupted replication demonstration | Planned for Assignment 5 |
| Performance measurements | Not yet completed |

### Next Steps and Evidence

The next implementation step is to connect the Document Access Service, PostgreSQL, Node A, and Node B.

The project will then run the planned tests using identical 1 MB fictional PDFs.

Test scripts, logs, database snapshots, checksum results, and timing measurements will be saved under:

`evidence/tests/`

The preliminary feasibility experiment should be documented under:

`evidence/feasibility/`

Only actual recorded observations will be reported as completed results.

## 10. Testing and Verification

### Test Specifications

The following tests are planned to verify normal operation, document correctness, adverse conditions, and upload consistency.

Expected results are defined before test execution.

| Test ID | Setup and Input | Expected Result | Related Requirements |
| --- | --- | --- | --- |
| T-01: Normal Retrieval | Store DOC-104-01 version 2 on Node A; authorized prosecutor requests version 2 | HTTP 200, correct PDF from A, matching checksum, no metadata changes | FR-02, CR-01, QT-01 |
| T-02: Outdated Replica | Node A unavailable; Node B contains only version 1; request version 2 | HTTP 503 VERIFIED_COPY_UNAVAILABLE; no PDF returned | FR-04, FR-05, CR-01 |
| T-03: Interrupted Replication | Interrupt copying version 2 from A to B before completion | Node B remains unverified; incomplete file rejected; successful retry restores valid replica | FR-03, CR-02 |
| T-04: Duplicate Upload | Upload the same document version twice, then attempt different content using the same version | Identical retry returns 200; conflicting upload returns 409; original file unchanged | FR-01, CR-03 |
| T-05: Failure Recovery | Node A unavailable; Node B contains verified version 2 | HTTP 200 from B with matching checksum; within five seconds for at least 19 of 20 trials | FR-04, QT-03 |
| T-06: Unauthorized Access | Invalid token requests an existing document | HTTP 403 ACCESS_DENIED; no PDF or metadata change | FR-05 |

### T-01: Normal Retrieval

**Setup:**

Store a fictional 1 MB PDF as DOC-104-01 version 2 on Node A.

Create its AVAILABLE metadata record in PostgreSQL.

**Input:**

An authorized prosecutor requests version 2 through the GET endpoint.

**Expected Result:**

The system returns HTTP 200 and the complete PDF from Node A.

The file size and SHA-256 checksum match the metadata.

The retrieval should complete within two seconds in at least 19 of 20 measured attempts.

### T-02: Document Version Correctness

**Setup:**

Node A is unavailable.

Node B contains version 1 but does not contain verified version 2.

**Input:**

An authorized prosecutor requests version 2.

**Expected Result:**

The system returns HTTP 503 VERIFIED_COPY_UNAVAILABLE.

No PDF is returned.

The system must never substitute version 1 for version 2.

### T-03: Interrupted Replication

**Setup:**

Node A contains the complete version 2 document.

Node B begins with a PENDING replica record.

**Input:**

Start replication and interrupt the transfer before completion.

**Expected Result:**

Node B remains PENDING, COPYING, or INVALID rather than VERIFIED.

A partial temporary file may remain.

If Node A is unavailable, retrieval returns HTTP 503 instead of the partial file.

After replication is retried successfully and the checksum matches, Node B becomes VERIFIED.

A later request with Node A unavailable should return HTTP 200 from Node B.

### T-04: Duplicate Upload Consistency

**Setup:**

Prepare two PDFs with different contents but the same case ID, document ID, and version.

**Input:**

Upload the first PDF, retry the identical upload, and then upload different contents using the same version.

**Expected Result:**

The first successful upload returns HTTP 201 Created.

The identical retry returns HTTP 200 OK.

The conflicting upload returns HTTP 409 DOCUMENT_VERSION_CONFLICT.

The original PDF and metadata remain unchanged.

Overlapping uploads must not create two conflicting AVAILABLE versions.

### T-05: Node A Failure Recovery

**Setup:**

Node A and Node B both contain verified version 2.

Stop Node A or make it unresponsive.

**Input:**

Send an authorized retrieval request for version 2.

**Expected Result:**

The service retrieves the verified document from Node B.

The response contains HTTP 200 and the correct PDF.

At least 19 out of 20 trials must complete within five seconds.

Ten trials will use immediate connection refusal.

Ten trials will use an unresponsive Node A.

Failures, incorrect responses, and timeouts count as misses.

### T-06: Unauthorized Access

**Setup:**

Store a valid document in the system.

**Input:**

Request the document using an invalid or unauthorized simulated token.

**Expected Result:**

The service returns HTTP 403 ACCESS_DENIED.

No PDF is returned.

The request does not modify any document data.

### Baseline for Comparison

The baseline uses a single storage node.

It uses the same Document Access Service, PostgreSQL metadata, document fixture, test client, and checksum verification as the two-node design.

The only difference is that replication and fallback retrieval are disabled.

During normal operation, the baseline retrieves and verifies documents from Node A.

When Node A fails, the baseline cannot retrieve the document and should return HTTP 503.

The two-node design should continue retrieving the requested version when Node B has a verified replica.

This comparison will help determine the additional availability provided by replication and its performance cost.

### Test Workload

The initial workload uses a fixed fictional PDF of 1 MiB, equal to 1,048,576 bytes.

The same file contents will be used in both designs.

All tests will run in the same controlled local environment.

The testing setup will record:

- Computer hardware and operating system
- Python and PostgreSQL versions
- Storage configuration
- Connection timeout settings
- Expected document checksum
- Whether filesystem caches are warm
- Node availability and failure conditions

### Measurement Method

A monotonic clock will be used to record elapsed time.

For normal and failover retrieval, measurement starts immediately before the HTTP request is sent.

Measurement ends after the complete verified PDF response is received.

For replication, measurement starts when the transfer begins and ends after Node B contains a complete verified copy and its replica record becomes VERIFIED.

Each measured attempt will record:

| Measurement | Unit |
| --- | --- |
| Retrieval time | Milliseconds |
| Replication time | Milliseconds |
| Failover retrieval time | Milliseconds |
| HTTP status | Status code |
| Returned source | Node A or Node B |
| Verification result | Pass or Fail |
| Overall result | Pass or Fail |

### Acceptance Criteria

The performance targets remain the proposed values from Section 2.

| Quality Target | Requirement | Acceptance |
| --- | --- | --- |
| QT-01 | Normal retrieval within 2 seconds | At least 19/20 successful attempts |
| QT-02 | Replication within 3 seconds | At least 19/20 successful attempts |
| QT-03 | Failover retrieval within 5 seconds | At least 19/20 successful attempts |
| QT-04 | Correct version and checksum | Zero incorrect successful retrievals |

The success percentage is calculated using:

`Pass Rate = Successful Attempts / Total Attempts × 100`

For example, 19 successful attempts out of 20 would produce a 95% pass rate.

Any failed request, incorrect document, incomplete transfer, checksum mismatch, or result exceeding the time limit is counted as unsuccessful.

The final measurements will report median and maximum latency, success rate, and failure categories.

### Requirement-to-Test Traceability

| Requirement or Rule | Main Interface or Algorithm | Related Tests |
| --- | --- | --- |
| FR-01, CR-03 | Document upload and uniqueness | T-04 |
| FR-02, FR-05 | Authorized document retrieval | T-01, T-06 |
| FR-03, CR-02 | Verified PDF replication | T-03 |
| FR-04, CR-01 | Failure recovery and exact version | T-02, T-05 |
| QT-01–QT-04 | Performance and correctness measurements | T-01, T-02, T-03, T-05 |

### Test Execution Status

These are planned test specifications.

The expected outcomes have been defined before execution.

The integrated service tests, interrupted-transfer demonstration, and full performance measurements have not yet been completed.

Actual results, logs, database snapshots, and timing files will be collected during implementation and later assignments.

## 11. Operation, Maintenance, and Future Work

### Main Design Risks

| Risk | Consequence | Planned Mitigation |
| --- | --- | --- |
| Node A becomes unresponsive | Failover may exceed the five-second target | Apply a 1.5-second connection timeout and measure the complete response time |
| Node B contains an incomplete replica | A corrupted or partial document could be returned | Use temporary files, replica verification states, and SHA-256 checks |
| PostgreSQL and filesystem updates are not atomic together | Metadata and stored files may become inconsistent | Use STAGING states, immutable paths, and reconciliation |
| Both storage nodes run on one physical computer | A host failure could affect both nodes | Clearly identify local tests as simulation; consider separate hosts later |
| PostgreSQL becomes unavailable | Document metadata cannot be retrieved | Monitor database health and maintain backups |
| Replication retries overlap or become stuck | Incorrect replica status or incomplete transfers may remain | Use job identifiers, retry coordination, and temporary-file cleanup |

### Routine Operation and Maintenance

The proposed system will require monitoring of the Document Access Service, PostgreSQL metadata database, and both storage nodes.

An administrator should monitor:

- Storage-node availability
- Document retrieval failures
- Replication queue status
- Age of pending replica operations
- SHA-256 checksum mismatches
- Request latency and timeout frequency
- Database and storage capacity

During startup, the system should inspect incomplete STAGING uploads and unfinished replica transfers.

Old temporary files and failed replication jobs should be reconciled or removed.

If a replica becomes corrupted or outdated, it must not be returned to users.

The recovery process should copy the same immutable document version from a known verified source.

It must never relabel version 1 as version 2.

### Backup and Recovery

PostgreSQL metadata and PDF files must be backed up separately.

Restoring PostgreSQL alone does not restore PDF files stored on Nodes A and B.

After restoration, recovered files must be checked against their expected document versions and SHA-256 checksums.

Only complete matching files can be marked VERIFIED.

The prototype should also document repeatable startup, shutdown, failure-injection, and cleanup procedures.

### Main Remaining Risk

The most important unresolved risk is whether the proposed system can complete failure detection, fallback retrieval, checksum verification, and delivery within the five-second failover target.

The additional replica-verification process may also increase normal retrieval and replication time.

These tradeoffs will be evaluated through repeated measurements.

### Future Work

Future work may include:

- Replication recovery after process crashes
- Handling concurrent updates from multiple writers
- Simultaneous failure of both storage nodes
- Metadata database failover
- Independent physical storage hosts
- Production authentication and authorization
- Stronger auditing and confidentiality controls
- Large-scale disaster recovery

These features are outside the initial prototype scope.

The immediate next priority is to implement the integrated document workflow and demonstrate interrupted replication recovery.

## 12. Revision History and References

### Feedback-Response Record

| Feedback or Issue | Revision Made | Affected Sections |
| --- | --- | --- |
| Storage-node failure scenario lacked direct evidence | Clarified that the LADA RFP provides case-management motivation, while storage-node failure is a fictional experimental scenario | Sections 1–2 |
| Duplicate document ID/version behavior was undefined | Added identical retry handling, HTTP 409 conflicts, immutable versions, and database uniqueness rules | Sections 2, 5–7, 10 |
| Performance measurement conditions were unclear | Defined file size, timeout behavior, trial counts, baseline, timing boundaries, and failed-attempt rules | Sections 2, 5, 10 |
| PostgreSQL replication was confused with PDF replication | Distinguished metadata storage from separate PDF file transfer and verification | Sections 3, 5–9 |
| Data design needed persistent records and relationships | Added PostgreSQL records, field types, sample values, ownership, keys, and relationships | Section 6 |
| Algorithms and overlapping operations needed explanation | Added retrieval, upload, and replication pseudocode, sequence diagrams, and retry rules | Section 7 |
| Failure outcomes and misuse cases needed definition | Added five adverse scenarios, two misuse cases, and a selected demonstration plan | Section 8 |
| Testing needed expected outcomes before execution | Added six test specifications, baseline comparison, workload, and measurement procedure | Section 10 |
| Implementation dependencies and maintenance risks needed clarification | Refined the implementation sequence and added risks, recovery procedures, and maintenance considerations | Sections 9 and 11 |
| Project documentation needed updating | Updated the header, progress note, section structure, and revision history | Document header, progress note, Section 12 |

### Outstanding Questions for Oral Review

1. Will a 1.5-second Node A connection timeout allow the system to meet the five-second failover target when Node A becomes unresponsive?

2. How should the prototype recover safely if a filesystem write succeeds but the PostgreSQL transaction fails before completion?

3. After confirming correctness in the local environment, should the prototype be extended to use separate physical storage hosts?

### Revision History

| Date | Assignment | Changes |
| --- | --- | --- |
| November 9, 2026 | Assignment 1 | Defined the problem, stakeholders, initial workflow, and project scope |
| November 16, 2026 | Assignment 2 | Defined functional requirements, correctness rules, quality targets, and alternatives |
| November 22, 2026 | Assignment 3 | Selected the two-node design, defined architecture and interfaces, and documented preliminary feasibility work |
| November 22, 2026 | Feedback Revision | Clarified upload conflicts, source limitations, timing conditions, and PDF replication |
| November 29, 2026 | Assignment 4 Draft | Completed data structures, algorithms, failure scenarios, test planning, implementation refinements, and maintenance risks |

### References

[1] Los Angeles County District Attorney's Office. *Case Management System Solution*, RFP-DA-IT01.

https://camisvr.co.la.ca.us/LACoBids/BidLookUp/BidDetail?BidNumber=RFP-DA-IT01

[2] PostgreSQL Global Development Group. *High Availability, Load Balancing, and Replication*.

https://www.postgresql.org/docs/current/high-availability.html

**Scope Note:** The references provide background for the project. They do not establish that the proposed student prototype is deployed at LADA or that its performance targets have already been achieved.
