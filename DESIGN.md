# Coordinated Load and Resource Management Design

Author: Raian Pial

Course: CSC 59866

Selected project : Coordinated Load and Resource Management; based on NSF Award 2542973

Current assignment: 5 — Working path and initial evidence

Commit and presentation: Monday, December 7, 2026 at 6:30 p.m. New York time

Last updated: December 6, 2026

## Progress note

This week I connected the client, coordinator and worker processes over local HTTP. I followed one numerical job from submission to a completed result, then interrupted the acceptance reply after the coordinator had already queued a second job. Looking up its ID recovered its status, and a repeated submission left the original job intact. The [test results](#10-testing-and-verification) also extend the earlier last-slot check to two HTTP clients. The [feedback record](#feedback-responses) links the remaining issues to the current evidence. Both policies finished every benchmark job, but frequent worker transfers gave no consistent waiting-time improvement. My next step is to isolate the effect of transfers under a busier workload.

## Contents

* [1 Problem research and scope](#1-problem-research-and-scope)  
* [2 Requirements and system specification](#2-requirements-and-system-specification)  
* [3 Alternatives and selected solution](#3-alternatives-and-selected-solution)  
* [4 Architectural design](#4-architectural-design)  
* [5 Component design and interfaces](#5-component-design-and-interfaces)  
* [6 Data structure design](#6-data-structure-design)  
* [7 Algorithm design and execution](#7-algorithm-design-and-execution)  
* [8 Failures and security](#8-failures-and-security)  
* [9 Implementation and feasibility](#9-implementation-and-feasibility)  
* [10 Testing and verification](#10-testing-and-verification)  
* [11 Operation, maintenance and future work](#11-operation-maintenance-and-future-work)  
* [12 Revision history and references](#12-revision-history-and-references)

## 1 Problem research and scope

### **Problem and affected people**

I am investigating how to decide how much work a service can accept, assign workers to that work, and use those assignments when routing new requests. These decisions can conflict when they use different information. A busy service may continue receiving jobs while another has idle workers. With jobs of different sizes, dividing the number of requests evenly does not necessarily divide the work evenly.

For this prototype, resources mean worker processes, and capacity is represented by worker availability and a bounded waiting queue. The project focuses on application-level coordination. The initial configuration is two equivalent processing services and four workers. The report uses a university research group as its target use case.

The target users are students and researchers in a university research group who submit data-processing jobs to shared computing resources, along with the developer or administrator who maintains that service. For example, they might submit files for a numerical summary and wait for the results before continuing their analysis. Delays affect their work, while the administrator must investigate queues and adjust worker assignments.

| Stakeholder | Task | Need |
| :---- | :---- | :---- |
| Student or researcher | Submit a processing job and use its result | Predictable waiting time and a clear outcome |
| Service administrator | Manage a limited pool of workers | See where work accumulates and use available workers effectively |
| Application developer | Maintain routing and processing behavior | A simple way to coordinate decisions and compare results |

### Current workflow

The starting workflow is as follows: A researcher submits a job to a service. A dispatcher sends the job to one of two processing services, each with its own queue and assigned worker processes. Workers process jobs and return results. The administrator monitors delays and adjusts assignments when needed. In the simple baseline, routing follows a fixed round-robin order and the worker allocation stays fixed.

The difficulty occurs when jobs take different amounts of time or the effective capacity of a service changes. Giving each service the same number of requests does not necessarily give each the same amount of work. Routing can continue sending jobs to a busy service even when another has capacity available. This workflow provides the baseline for comparison.

### **Concrete scenario**

Consider the following scenario: Two researchers submit a mixture of small and large files. Processing Service A is still handling several large files, while Service B has finished most of its smaller files. The round-robin dispatcher continues alternating requests between A and B. A new small job sent to A waits behind expensive work even though B could finish it sooner. The researcher waits longer, and the administrator sees an uneven backlog.

Normally, the submitted job should reach an available worker, finish, and return its result. The proposed investigation asks whether sharing queue and worker information can improve that sequence: the dispatcher could favor a service with available capacity, and a coordinator could move an idle worker to the busier service. If all workers are occupied, the service would need a clear limit on how much additional work it accepts.

![Researchers submit jobs to a dispatcher and two processing services. An administrator monitors queues and worker assignments.](workflow.png)

Figure 1\. Starting workflow for the research-group use case. Routing and worker allocation are separate decisions. The project investigates sharing information between them. The image shows the system context.

### **Evidence**

The [National Science Foundation (NSF) Award 2542973 abstract](https://www.nsf.gov/awardsearch/showAward?AWD_ID=2542973), titled CAREER: Integrated Load and Resource Management for High-Utilization Datacenters, identifies the separation of resource allocation and load distribution as a source of inefficient resource use and slow responses to changing workloads. It also describes varying request demands, changing bottlenecks, and interference between control mechanisms. This supports the project’s focus on coordinating admission, worker allocation, and routing.

[NGINX's load-balancing documentation](https://nginx.org/en/docs/http/load_balancing.html) describes round-robin routing and least-connected routing. It explains that least-connected routing can help when requests take different amounts of time. This provides an existing approach to study and a reason to test more than equal request distribution.

Princeton Research Computing documents a question its users encounter: a submitted job is still waiting even though processors appear available. The researcher checks the pending reason with the queue command. A job can be held by a resource limit or a reservation, and its start time affects when the researcher can use the output. This gives a documented example of the workflow and delay behind the project. The two-service arithmetic workload and administrator moving workers are local design assumptions. [Princeton queue FAQ](https://researchcomputing.princeton.edu/faq/there-are-plenty-of-proce) · [Job priority](https://researchcomputing.princeton.edu/support/knowledge-base/job-priority)

### **Six-week contribution**

This semester I will investigate one small capability: using shared information about queued work and assigned workers to coordinate where a request is sent and how available workers are assigned. I plan to build a minimal coded prototype with two processing services, a small fixed worker pool, and repeatable short and long processing jobs. The initial working path will accept a job, route it, execute it, and return a result while recording its waiting and completion times.

Within that prototype, I will explore a simple admission limit and reassignment of idle workers between the two services. Running jobs will finish before their workers change assignments. I will compare the coordinated behavior with round-robin routing and fixed worker allocation under the same workload and total worker count. Initial evidence will include completed jobs, waiting or response times, and rejected jobs so that rejecting more work cannot be presented as a performance improvement. Section 2 now defines the initial behavior, correctness rules, and proposed test target. The initial operation computes a numerical summary over generated integer lists.

### **Semester II scope**

The larger goal is a working, evaluated application-level manager that combines request admission, worker allocation, and routing across multiple service instances. Semester II will extend the initial path with more varied workloads, a comparison with an adaptive routing baseline, and tests of delayed status reports and changing capacity. A small chain of services can then be used to investigate backpressure: allowing a busy downstream service to signal upstream components to slow incoming work.

The NSF award's three thrusts concern request-level tracking and admission, integration with operating-system scheduling, and coordination across clusters and microservice chains. My project will explore simplified application-level counterparts: request measurements and limits, worker-process allocation, and routing/backpressure across service instances. It will not reproduce the award's operating-system or hardware research. The initial deployment can use separate communicating processes on one machine, with the shared-machine limitation stated in the results.

### Exclusions

- Kernel changes, hardware modifications, and microsecond-level control guarantees.  
    
- Automatic cloud purchasing, datacenter-scale deployment, and production use.  
    
- Moving or interrupting jobs that are already running.  
    
- Real institutional datasets, real user accounts, and deployment into a university's existing infrastructure.  
    
- Energy-consumption and financial-cost evaluation.  
    
- A full microservice chain, comprehensive recovery system, and polished user interface in the first six-week contribution.

## 2 Requirements and system specification

### Prototype boundary and terms

The initial prototype will use two processing services, A and B, and four worker processes on one machine. Both services perform the same numerical-summary operation. A worker handles one job at a time. A job is **waiting** after acceptance and before execution, **running** during execution, and **completed** after its result is recorded.

Each service may hold at most eight waiting jobs, in addition to its running jobs. The initial allocation is two workers per service; an experimental coordinated approach may change this to three and one. These settings define the initial prototype configuration. The queue limit bounds accepted work but does not guarantee a response deadline.

Inputs are a unique job identifier and a list of 1–100,000 integers, each between −1,000 and 1,000. The operation returns the count, sum, and arithmetic mean. Small and large lists provide repeatable workloads for comparing processing costs. A test client can submit jobs and retrieve their status and result. A graphical interface is not required.

### **Functional requirements**

The prefix FR means functional requirement. These identifiers will stay unchanged if the wording is refined. The acceptance checks describe how each requirement will be evaluated.

| ID | Required behavior | Concrete acceptance check |
| :---- | :---- | :---- |
| FR-01 | Validate each submission before scheduling it. Reject an empty list, non-integer values, out-of-range values, oversized lists, or a job identifier already used in the current run. Return a clear reason and leave queues unchanged. | Submit J1 with \[2, 4, 6\], then submit a second J1 and J2 with an empty list. The first request proceeds to admission; the others return duplicate-identifier and invalid-input outcomes. Neither rejected request creates a queued job. |
| FR-02 | Accept a valid job only when at least one service has a free waiting slot. Return accepted with the job and service identifiers, or rejected-capacity if both waiting queues are full. Check and reserve the slot together so overlapping submissions cannot overfill a queue. | Keep all workers busy, fill both waiting queues to eight, then submit J20. It is rejected-capacity and the queues remain at eight each. When one waiting slot becomes available, submit two valid jobs concurrently: exactly one is accepted into that slot. |
| FR-03 | Route each accepted job to exactly one service with a free waiting slot, execute the numerical summary, and make its status and result retrievable by job identifier. Accepted work must complete in a fault-free run after submissions stop. | With A's waiting queue full and B's queue having space, submit J21 with \[2, 4, 6\]. J21 is assigned only to B and eventually returns count 3, sum 12, and mean 4\. After draining the run, every accepted identifier has one completed result. |
| FR-04 | Support reallocating an idle worker from one service to the other when the receiving service has waiting work, while keeping at least one worker assigned to each service. Never interrupt a running job or increase the four-worker total. | Start with two workers on each service, pending work at A, and an idle worker at B. Request a reassignment: allocations become three at A and one at B. Request moving a busy worker or B's last worker: the request is refused and assignments remain unchanged. The baseline disables automatic reassignment and is expected to lack this adaptive behavior. |
| FR-05 | Record each submission's outcome, service assignment, and acceptance, execution-start, and completion times where applicable. Record worker-allocation changes and report accepted, completed, invalid, and capacity-rejected counts separately. | Submit ten distinct valid jobs: accept eight and reject two for capacity in a controlled fixture. After draining, the report shows ten submitted, eight accepted and completed, and two capacity-rejected. Each completed job has ordered timestamps; rejected jobs have no execution timestamp. |

FR-04 distinguishes the coordinated manager from the fixed baseline. The coordinator checks for a possible transfer after a submission or worker completion.

### Correctness rules

The prefix CR means correctness rule. These rules must hold throughout fault-free tests, including overlapping submissions and worker reassignment.

| ID | Rule | Acceptance check |
| :---- | :---- | :---- |
| CR-01 | A job accepted under a unique identifier belongs to one service and is executed once during the run. Rejected submissions never execute. | Compare submission and execution records after a concurrent test and a full drain. Every accepted identifier has exactly one execution and result; rejected identifiers have none. Duplicate-submission rejection is counted separately from the original accepted job. |
| CR-02 | Each worker is assigned to exactly one service. The total remains four, each service retains at least one, and a running worker cannot change assignment. Each waiting queue remains between zero and eight jobs. | Check these conditions after every admission, execution start, completion, and assignment change. Run the competing-submission check from FR-02 while a reassignment occurs; no event may violate a limit. |

These rules apply within one uninterrupted run. Durable recovery after crashes and exactly-once behavior across restarts are outside the initial prototype.

### Proposed measurable quality target

**QT-01 — Proposed:** At least 95% of valid submissions should receive an accepted or rejected-capacity response within 100 milliseconds, measured at the local test client from submission to receipt of that response. This measures the admission response, not job completion.

The planned check uses the same machine, four workers, and a fixed sequence of 200 valid jobs submitted at ten requests per second. Alternate small lists of 100 integers and large lists of 100,000 integers, with reproducible values. Run each approach five times from an empty system. At least 190 of 200 responses must meet the target in every run. Missing responses count as failures. Record the machine specification and actual submission timing. The threshold is a project-defined target that can be refined after feasibility testing, with the reason recorded in the revision history.

Also compare mean queue waiting time, total completion time for the accepted workload, and accepted, completed, and rejected counts. A faster average among accepted jobs is not enough to claim improvement if the approach rejects more work.

### Ordinary input/output example

Start with empty queues and two workers per service. Submit job J100 with values \[2, 4, 6\]. An acceptable admission response is “accepted, J100, Service A.” Service B is also acceptable if the configured routing rule chooses it. Retrieving J100 after completion returns “completed, count 3, sum 12, mean 4.” The record identifies its service and timestamps. Acceptance means the job has been admitted; it does not mean execution has finished.

### Unsuccessful cases

**Capacity case:** All workers are occupied, and both waiting queues contain eight jobs. Submit valid job J101 with \[5, 10\]. The response is “rejected-capacity, J101.” No job is added and no result is produced. The client may make a new submission with a new identifier later; automatic retries are excluded.

**Invalid-input case:** Submit J102 with an empty list. The response is “invalid-input, J102: at least one integer is required.” Queue sizes and worker assignments do not change.

### Assumptions and constraints

| ID | Type | Statement and consequence |
| :---- | :---- | :---- |
| AS-01 | Assumption | Both services perform the same operation, and every worker can process either service's jobs. This makes routing and idle-worker reassignment possible. |
| AS-02 | Assumption | Generated small and large inputs create enough cost variation to evaluate load management. Measure this first; if the difference is too small, revise and document the workload before making comparisons. |
| AS-03 | Assumption | Workers and local communication remain available during a test, and jobs terminate. Crash recovery and stale-report experiments belong to later work. |
| CO-01 | Constraint | Use two services and four workers on one machine, with no added capacity during a run. Findings are limited to this local setup. |
| CO-02 | Constraint | Use generated data and test identities only. No real lab deployment, kernel changes, cloud scaling, or production guarantees. |
| CO-03 | Constraint | Waiting jobs stay with their assigned service; only idle workers can be reassigned. Each service retains at least one worker. |
| CO-04 | Constraint | Compare approaches using identical inputs, arrival schedules, queue limits, machine settings, and total workers. Reset between runs and record all rejected work. |

## 3 Alternatives and selected solution

### Approach A: Round-robin routing with fixed workers

The simple baseline starts with two workers per service and keeps that allocation. It alternates submissions between A and B, skipping a service when its waiting queue is full. If both are full, it rejects the submission. Input validation, bounded admission, result handling, and measurements are shared with the other candidate.

NGINX documentation describes round-robin as an existing routing method \[2\]. The queue checks and worker settings here are my prototype's additions, not claims about NGINX's implementation.

### Approach B: Coordinated admission, routing, and worker allocation

This candidate shares waiting-job counts, running-job counts, and worker assignments. It first checks for an available waiting slot, then favors the eligible service with the lower number of unfinished jobs per assigned worker. Ties can alternate between services. This ratio is a simple estimate, not a prediction of remaining processing time.

When one service has waiting work and the other has no waiting work and an idle worker to spare, the coordinator can transfer an idle worker while preserving one worker per service. Existing jobs continue running. Admission, routing, and assignment changes must use consistent state so they cannot double-assign a worker or reserve the same queue slot twice. Exact update timing and coordination mechanisms will be designed in Assignment 3\.

The NSF award supports investigating coordination between load distribution and resource allocation \[1\]. This candidate is a limited application-level interpretation; it does not implement the award's operating-system scheduling research.

### Comparison against the same requirements

The table compares each approach’s design against the same requirements.

| Requirement or criterion | Approach A: fixed round-robin baseline | Approach B: coordinated manager |
| :---- | :---- | :---- |
| FR-01: input validation | Same checks and rejection reasons. | Same checks and rejection reasons. |
| FR-02: bounded admission | Enforces the eight-job waiting limit and skips full queues. | Enforces the same limits using state shared with routing and allocation. |
| FR-03: routing and results | Eligible services take turns; does not consider relative backlog below the limit. | Favors fewer unfinished jobs per assigned worker; must return the same correct results. |
| FR-04: worker reallocation | Not satisfied during the run; workers stay two and two. This is an intentional baseline limitation. | Supports idle-worker transfers and must pass the busy-worker and minimum-allocation checks. |
| FR-05: records and reports | Uses the common measurements; no reassignment events are expected. | Uses the same measurements plus reassignment events. |
| CR-01: single execution within a run | Must pass; routing still needs safe queue reservation. | Must pass despite additional concurrent coordination. |
| CR-02: queue and worker limits | Fixed assignments simplify worker accounting; queue limits still need enforcement. | Must preserve limits while assignments change, adding implementation complexity. |
| QT-01: admission response within 100 milliseconds for at least 95% of submissions | Fewer scheduling decisions may reduce overhead. | Shared-state access and coordination may add overhead. |
| Uneven job costs | Equal request counts can leave unequal amounts of unfinished work. | Backlog and worker counts may help, but the estimate cannot distinguish a nearly finished job from a long remaining job. |
| Implementation effort | Smaller and easier to establish as the reference run. | Requires consistent shared state and safe worker reassignment. |

### Selection and decision records

I selected Approach B for the prototype. Both policies can bound admission, route a job and return its result. Only B meets FR-04 by moving a spare worker to queued work. I will run both policies with the same request list, arrival schedule, machine, queue limits and four workers. I will compare accepted, completed and rejected counts alongside waiting times. Any observed difference applies to the combined routing and allocation policy. A future third run using the same backlog-based routing with fixed workers would isolate the added effect of worker movement.

| Decision | Context and options | Choice and reason | Consequence and when to reconsider |
| :---- | :---- | :---- | :---- |
| 1\. Routing and allocation | Jobs vary in size. Fixed round-robin is simple, but a busy queue cannot borrow a worker. | Select B. Among services with space, choose the lowest (waiting \+ running jobs) divided by assigned workers. Alternate ties. Move at most one idle worker per check when the donor has no waiting jobs and retains at least one worker. | The estimate treats long and short jobs equally. Revisit it if a mixed workload shows longer waits or repeated transfers without more completed work. |
| 2\. Ownership of admission | Two handlers may see the last slot at the same time. Options include independent service counters, one coordinator lock, or a database transaction. | Use one coordinator process and one lock. Checking the ID, choosing the queue, appending the job and recording the decision happen before the lock is released. Section 9 tests the reservation step. | A single process serializes short state changes and loses live state on restart. Revisit a transactional store if restart recovery or more than one coordinator becomes necessary. |

Least-connected routing is another established approach described by NGINX \[2\]. It uses active connections, which are not automatically equivalent to queued jobs in this prototype. A future adaptive-routing comparison would help distinguish the benefit of better routing from the benefit of worker reassignment. That extension remains part of the larger Semester II evaluation.

## 4 Architectural design

Figure 1 in Section 1 shows the context. A researcher submits a list and retrieves its numerical summary. An administrator reads the run report. Inside the prototype boundary, one coordinator and four worker processes communicate on one machine through local HTTP requests. Services A and B are logical processing groups. Each has a waiting queue owned by the coordinator and an assignment of worker processes.

![The coordinator manages both queues and assigns workers. Workers claim jobs and report their results.](architecture.png)

*Figure 2\. The coordinator owns the queues and worker assignments. The arrows show how workers request jobs and report results.*

The coordinator keeps the two queues, job records, tie-breaking state, and a map of each worker’s service and current job in memory. All handlers that change these records use the same lock. An idle worker asks for a job. Under the lock, the coordinator looks up its current assignment, removes the oldest waiting job from that queue and marks the job and worker busy. The worker computes outside the lock, then sends its result. Under the lock, completion records the result, frees the worker and checks whether an idle worker can help the other service. A run file saves outcomes, assignments and timestamps for comparison. Live queues last for one run.

**Trace of the last free slot (FR-02).** A has eight waiting jobs, B has seven, and all four workers are busy. Two clients submit different valid jobs, J21 and J22. Suppose J21 obtains the coordinator lock first. Only B has room. Appending J21 reserves its last slot and creates its waiting record. J22 then obtains the lock, sees two full queues and receives a capacity rejection. Either client may win. The result assumes no worker claims another job between decisions. Later a B worker claims J21, computes its summary, and reports completion. The client can then retrieve the result.

I will build the coordinator, worker loop and test client using Python’s standard HTTP, JSON, threading and queue data structures. Generated input lists stand in for research files. The processing and communication path uses real processes on one machine. The Section 9 experiment exercises the admission code directly with controlled queue contents.

**Week 5 deployment.** The driver starts the HTTP server in its own process alongside the client and launches four separate worker processes. All client and worker operations cross localhost HTTP. The run starts with two workers per service. In the normal and lost-reply checks the driver starts workers after lookup to make the waiting state observable.

## 5 Component design and interfaces

| Component | Responsibility | Input | Output or state change |
| :---- | :---- | :---- | :---- |
| Test client | Submit work and retrieve a result by ID | Job ID and integer list | Admission response, then status or numerical summary |
| Coordinator request handler | Parse input and validate list size, type and range | Local HTTP request with JSON body | Validation error or a call to the admission operation |
| Admission and allocation manager | Own the queue slots, job records and worker assignments | Valid submission, worker claim or completion | Enqueue once, reject, assign work or transfer an idle worker |
| Worker process | Carry out one job at a time | Job ID and values returned on a claim | Count, sum and mean sent to coordinator |
| Run recorder | Capture decisions and timestamps under the coordinator lock and export at end of run | Submission, claim, transfer and finish events | Local run file and totals for FR-05 |

**Critical operation — submit a job (FR-01, FR-02, FR-03).** The caller is a local test client. It sends `POST /jobs` with a JSON object containing a nonempty string `job_id` and `values`, a list of 1–100,000 integers from −1,000 to 1,000 inclusive. Example: `{"job_id":"J21","values":[2,4,6]}`.

| Condition | HTTP response and example body | Effect |
| :---- | :---- | :---- |
| Valid fresh ID, B chosen | 202, `{"job_id":"J21","status":"accepted","service":"B"}` | Add once to B and record acceptance time. |
| Valid fresh ID, both queues full | 429, `{"job_id":"J22","status":"rejected-capacity"}` | Record rejection and reserve the ID for this run. Neither queue changes. |
| Previously used ID | 409, `{"job_id":"J21","error":"duplicate-identifier"}` | Preserve the first outcome and record the duplicate attempt. |
| Malformed body, missing field or invalid list | 400, `{"error":"invalid-input"}` | Record invalid attempt. No queue slot or job ID is reserved. |

Within the current run, `GET /jobs/{id}` returns 200 and the recorded status (waiting, running, completed or rejected-capacity), or 404 for an unknown ID. Only a completed job includes a result. A repeated valid POST with a used ID returns 409, even if the payload differs. After a lost reply, query the original ID. A lookup may race ahead of the first POST, so a 404 alone cannot establish that the submission failed. Any manual repeat uses the same ID in the same run.

**Implemented interface.** Workers POST to `/claim` and `/complete`. An idle poll returns an empty object. Lookup returns a snapshot with status and service, adding the worker ID and result when available. A demo-only request header can suppress a successful admission reply in the interruption check.

## 6 Data structure design

The coordinator owns the live records below. Workers receive a copy of the input and send back their result. A single coordinator lock protects changes spanning a job, a queue, a worker, and the event log.

| Record and key | Fields and types | Example |
| :---- | :---- | :---- |
| Run, identified by run ID | ID and policy (strings), next tie winner (A or B), start time (monotonic clock) | run-01, coordinated, A |
| Job, keyed by ID within a run | ID (string), values (integer list while needed), state (enum), service and worker IDs (optional strings), accepted/start/end times (optional), result (optional object) | J21, \[2,4,6\], completed, B, W3, count 3, sum 12, mean 4 |
| Service, keyed by A or B | Ordered queue of job IDs, capacity (integer) | B has seven waiting IDs and capacity eight |
| Worker, keyed by worker ID | Assigned service (A or B), current job ID (optional) | W3, B, J21 while running |
| Event, keyed by run ID and sequence number | Elapsed milliseconds, event kind, job ID and worker/service IDs when applicable, outcome | run-01, event 18, 24 ms, admitted, J21, B |

A waiting ID appears once in its assigned queue. A claim removes it from the front and associates it with one worker. A completion clears the worker and preserves the result for lookup. A capacity rejection reserves the ID without storing its input or adding it to a queue. A duplicate adds an attempt event and preserves the original record. Invalid input adds an event and leaves the ID available. Worker counts are derived from the four assignment records.

Live state lasts until the run ends. Once a job finishes, its input can be released while its ID, result and times remain available. After submissions stop and accepted jobs finish, the coordinator exports the ordered events and totals to a file named by run ID. Completed exports are retained as evidence. A new run starts with empty queues and a fresh ID namespace.

**Storage in this revision.** A Python dictionary identifies each job within the coordinator instance. Two first-in, first-out queues store waiting IDs. Worker assignments and current jobs are separate maps. On claim the input list is transferred to the worker. Times live in an ordered event list. The driver exports benchmark events and client measurements as JSON lines. Separate driver runs use fresh coordinator objects. Explicit persistent run IDs and automatic crash-time exports remain future work.

## 7 Algorithm design and execution

### Submit, claim and complete

```
submit(id, values):
    if ID or integer list fails Section 5 validation:
        log invalid attempt under lock and return 400
    with coordinator lock:
        if id already exists:
            log duplicate attempt and return 409
        eligible = services with fewer than eight waiting jobs
        if eligible is empty:
            record id as rejected-capacity, log decision and return 429
        if policy is fixed:
            choose next eligible service in round-robin order
        else:
            choose lowest (waiting + running jobs) / assigned workers
            among eligible services, alternating tied choices
        append id to chosen queue
        record waiting job, input, service and acceptance time
        log acceptance and check for one idle-worker transfer
    return 202 with id and service

claim(worker), under coordinator lock:
    if worker is busy or its assigned queue is empty: return no new job
    remove oldest ID from that queue
    mark job running; link worker and job; log start
    return ID and values to worker

complete(worker, id, result), under coordinator lock:
    if worker's current job differs from id: refuse update
    store result and completion time; mark job completed
    clear worker's current job; log completion
    check for one idle-worker transfer
```

The worker computes outside the lock. Only the coordinated policy transfers a worker. The receiving queue must have waiting work, the donor queue must be empty, and the donor must retain at least one worker. Only an idle worker moves. Admission checks, claims, completions, and transfers therefore see one consistent assignment map (CR-02). A repeated POST cannot create a second execution (CR-01).

### Normal and interrupted sequences

```mermaid
sequenceDiagram
    participant C as Client
    participant M as Coordinator
    participant W as Worker at B
    C->>M: Submit J21 with [2,4,6]
    M->>M: Reserve last slot at B and record J21
    alt Reply delivered
        M-->>C: 202 accepted at B
    else Reply lost after reservation
        C->>M: Look up J21 after timeout
        M-->>C: 200 with current state
    end
    W->>M: Claim when J21 reaches queue front
    M-->>W: J21 and values
    W->>M: Complete J21 with summary
    C->>M: Look up J21
    M-->>C: Completed, count 3, sum 12, mean 4
```

*Figure 3\. The reply can be lost after J21 enters B's queue. Both paths refer to the same job record.* If J22 competes while A has eight jobs and B has seven, the first handler to reserve B's slot wins. With no intervening claim, the second sees eight at both services and returns 429\. An intervening claim can legitimately free another slot.

The Week 5 implementation follows the locked operations above. Input validation runs inside the same lock as admission in this version, so scanning a long list can delay other handlers. Moving pure validation before the lock is a candidate optimization; ID, capacity and reservation must remain together.

## 8 Failures and security

| Adverse scenario | State and caller-visible outcome | Response |
| :---- | :---- | :---- |
| Acceptance reply lost after reservation | Client times out. Within the live run the coordinator still holds one job record and its current state. | Look up the same ID. A repeat POST receives 409 and leaves the original job intact. |
| Both waiting queues full | Caller receives 429\. The coordinator records the rejection and used ID. No new job enters either queue. | A caller choosing to try again after capacity opens submits a fresh ID. |
| Coordinator stops during a run | The client loses its connection. In-memory jobs, assignments and unfinished results are lost. Files from previous completed runs remain. | Mark this run incomplete, stop its workers and start a fresh run. Keep incomplete trials out of performance comparisons and report their count. |

| Misuse case | Response and state |
| :---- | :---- |
| Caller sends an empty list, a boolean, or a list over 100,000 items | Return 400, count the invalid attempt, and allocate no job or waiting slot. |
| Caller reuses J21 with different valid numbers to replace its result | Return 409, log the attempt and preserve the first job, values or result, and service assignment. |

**Demonstrated interruption.** The test handler closes one connection after recording acceptance and before sending the 202. The client observes a disconnected socket, queries J21 in the same live run, then repeats the POST. Section 10 reports the observed records. The client tolerates a lost reply in this case. Restart recovery and untrusted worker verification remain outside the implemented boundary.

## 9 Implementation and feasibility

### Working path

Run `python3 demo.py check` from the repository root. A client submits an integer list to the coordinator, a separate worker claims and computes the summary, and the client reads the completed record by ID. Both fixed round-robin and coordinated routing use the same endpoints. The coordinated policy also transfers idle workers. Python supplies the HTTP server, process creation, queues and lock. The test driver supplies synthetic data, controlled worker startup and the dropped reply. Persistent live state, deployment on separate machines and the full quality-target evaluation remain open.

[Run instructions](README.md) · [Coordinator and worker](coordinator.py) · [Driver and tests](demo.py)

### Continuous integration

A push of source revision `f851cd5cb41a326dd4642ce9f7a7580934664233` triggered a local Git receiver to extract that revision into an empty directory and execute both the integration driver and the Week 3 admission check with Python 3.12. Both passed. The hosted workflow runs the same two commands after a push to Raian-Pial. Its hosted status is pending publication. [Recorded local CI output](evidence/ci.txt) · [Hosted workflow](.github/workflows/week5.yml)

### Feasibility experiment

Two requests competing for the last waiting slot could overfill a queue if they both saw the slot as free before either reserved it. The experiment checked whether one lock around the coordinator's admission operation prevents that outcome.

The Python program started each trial with eight waiting jobs at Service A and seven at Service B. Two threads reached a barrier and then submitted J21 and J22. No worker removed jobs during the trial, so the requests competed for exactly one slot. The coordinator held the lock while checking capacity, selecting a service, and adding the accepted job to its queue. The program checked both replies, both final queue lengths, and whether each submitted ID appeared in a queue. It repeated the check 100 times with fresh queues.

### Results

| Observation | Recorded result |
| :---- | :---- |
| First trial | J22 was accepted at Service B and J21 received a capacity rejection. |
| Admission outcomes | In all 100 trials, exactly one request was accepted at Service B and one was rejected for capacity. |
| Final queue lengths | Both queues ended with eight waiting jobs in all 100 trials. |
| Job IDs | In every trial, the accepted ID appeared once and the rejected ID was absent from both queues. |

The identity of the accepted request can vary between runs. [Experiment code](admission_check.py) · [Recorded output](evidence/admission_results.txt)

### Design decision

The result supports keeping the capacity check, service selection, and queue insertion inside one lock to meet FR-02. The second request reads the queue state after the first request reserves the slot, so it sees that both queues are full. Worker claims and changes to worker assignments will use the same lock when they update coordinator state. The experiment exercised in-process admission. Section 10 now records this check over HTTP.

## 10 Testing and verification

These are the expected outcomes specified before execution. Each run starts with fresh state and records request outcomes and ordered events.

| Test and requirement | Setup and action | Expected result |
| :---- | :---- | :---- |
| T1 Normal execution (FR-03, CR-01) | Start empty with two workers per service. Submit J100 with \[2,4,6\], drain, then look it up. | One 202 naming the chosen service, one start, one completion, and a 200 lookup returning count 3, sum 12, mean 4\. |
| T2 Last free slot (FR-02, CR-02) | Hold worker claims. Set A to eight waiting and B to seven. Release two clients together with distinct valid IDs. Inspect both decisions before allowing another claim. | One 202 at B, one 429, final queue lengths eight and eight. The accepted ID appears once and the rejected ID zero times in the queues. |
| T3 Lost reply (FR-01, FR-03, CR-01) | Interrupt the response after admission as described in Section 8\. Look up the ID, repeat the same POST and drain the run. | First reply is missing, lookup finds the job, repeat returns 409, final lookup gives the original result. Exactly one admission and execution for this ID. |
| T4 Worker transfer (FR-04, CR-02) | Start at 2/2. A has waiting work, B has no waiting work and an idle worker. Trigger a transfer check, then try to move B's last worker. | Coordinated policy moves one idle worker to A, yielding 3/1. The last worker stays at B. Fixed baseline stays at 2/2. |

### Observed integration results

Tested revision: `f851cd5cb41a326dd4642ce9f7a7580934664233`. Each check used a fresh localhost coordinator. [Raw requests, replies and job events](evidence/integration.jsonl)

| Check | Observation | Finding |
|---|---|---|
| T1 normal, J100 with [2,4,6] | 202 at A, 200 waiting, then completed with count 3, sum 12 and mean 4. One acceptance, start and completion. | Matches FR-03 and CR-01 for this input. |
| T3 lost reply, J21 with [2,4,6] | Client received “Remote end closed connection without response.” Lookup found J21 waiting at A. Repeat returned 409. A worker completed the original job once with the expected summary. | A known ID permits recovery while coordinator memory survives. The client observed a disconnect rather than waiting for a timer to expire. |
| T2 last slot | With worker claims withheld and queues at 8/7, J22 received 202 at B and J21 received 429. Final queue lengths were 8/8. | Extends the [100-trial in-process check](evidence/admission_results.txt) to two HTTP clients. Either ID can win. |
| T4 transfer boundaries | Benchmark events record transfers. The isolated last-worker refusal and busy-worker refusal checks remain planned. | Run controlled assignment cases before making a general FR-04 claim. |

### Initial benchmark

Four fresh runs shared one Linux x86-64 machine (Intel Xeon Platinum 8573C), Python 3.12.16, four worker processes, and an eight-job limit per queue. Each run used 40 IDs scheduled 100 ms apart, alternating 100 and 100,000 integers. The driver timed the entire local POST including encoding, transfer and reply. Queue waiting time used the coordinator's monotonic acceptance and start events. Workers started afresh each run, so initial polling and process startup can affect waiting times. [Raw client timings, events and environment](evidence/benchmark.jsonl)

| Policy in run order | Mean admission time (ms) | Mean queue wait (ms) | Accepted / completed | Capacity rejections / missing replies | Idle transfers |
|---|---:|---:|---|---|---:|
| Fixed, run 1 | 13.526 | 4.167 | 40 / 40 | 0 / 0 | 0 |
| Coordinated, run 2 | 13.360 | 5.741 | 40 / 40 | 0 / 0 | 39 |
| Coordinated, run 3 | 12.082 | 5.913 | 40 / 40 | 0 / 0 | 40 |
| Fixed, run 4 | 12.750 | 6.271 | 40 / 40 | 0 / 0 | 0 |

All 160 decisions arrived within 100 ms. The fixed runs bracketed the coordinated runs on mean queue wait. At this arrival rate both policies kept up, and 79 transfers across the coordinated runs produced no clear waiting-time benefit. These short runs compare the combined policy against fixed routing and fixed allocation. The proposed QT-01 evaluation uses 200 inputs in each of five runs per policy; that larger evaluation remains open.

## 11 Operation, maintenance and future work

| Risk | How to detect it | Maintenance or next action |
| :---- | :---- | :---- |
| Long and short jobs count equally in routing | Compare waits by list size alongside counts and worker transfers. | Keep workload inputs and policy settings with each report. Later add backlog-based routing with fixed workers to isolate reassignment. |
| A changed handler bypasses the coordinator lock | T2 admits two jobs into one slot or a worker appears in two assignments. | Keep queue and assignment updates in coordinator operations. Repeat T2 and T4 whenever scheduling changes. |
| Coordinator restart destroys live state | Client loses contact and the run has no completed export. | Use distinct run IDs and stop associated workers on a failed run. Revisit durable storage if restart recovery becomes a requirement. |

**Startup and recovery.** Start the [check command](README.md) on localhost and look for the T1, T3 and T2 pass records. To reproduce the timings, run the benchmark from the same folder and save stdout to a new file. If an admission reply is lost, use the original ID in the current run and inspect its status. A duplicate POST returns 409. If the coordinator exits, end the run, stop any remaining child workers and restart the driver with a new output filename. Record interrupted trials separately. A prior run’s in-memory IDs cannot resolve jobs after restart.

## 12 Revision history and references

| Revision date | Change to my design | Reason and evidence |
| :---- | :---- | :---- |
| December 6, 2026 | Implemented the HTTP path and recorded T1, T2, T3, CI and benchmark evidence. | Week 5 results and limits appear in Sections 9–11. |
| November 29, 2026 | Defined records, operation sequences, failure responses and planned tests T1–T4. | Assignment 4 traces the one-slot rule through admission, lookup and retry. |
| November 20, 2026 | Selected the coordinated manager, defined its interfaces and ran the one-slot experiment | Week 2 feedback and Assignment 3\. Corrected the workflow link and grounded the user workflow in research computing documentation. |
| November 15, 2026 | Simplified wording throughout the report | Removed repeated status disclaimers while retaining the proposed quality target and acceptance checks |
| November 13, 2026 | Revised Section 1; added requirements, checks, proposed target, examples, and alternative comparison | Assignment 2; clarified the local prototype and used the same criteria for both candidates |
| November 5, 2026 | Initial problem statement, assumed stakeholder workflow, bounded contribution, and context image | Assignment 1; informed by the NSF abstract and NGINX documentation |

| Open question | Why it matters | Next action |
| :---- | :---- | :---- |
| Is unfinished work per assigned worker a useful routing estimate when job costs vary? | Poor estimates could shift work unnecessarily or add overhead without improving waiting time. | Define a mixed short/long workload and compare the shared-information approach with a fixed baseline. |

### Feedback responses

No new instructor or peer feedback was received for Week 4. The earlier comparison and admission issues are revisited with measured evidence in Section 10. The target-user evidence question remains open.

| Source and checkpoint | Issue | Revision | Status and remaining action |
| :---- | :---- | :---- | :---- |
| Instructor, Week 2 written feedback | Evidence for the target user's workflow was limited. | Section 1 cites Princeton's queue guidance and distinguishes documented waiting from the local experiment. | Partial. A specific researcher's need for this coordinator still requires direct evidence. |
| Instructor, Week 2 comparison feedback | Routing and allocation change together. | Sections 3 and 10 limit conclusions to the combined policy and define the common workload and measures. | Addressed for this comparison. A third fixed-worker run could isolate the effect of worker movement. |
| Instructor, Week 2 document feedback | Broken diagram reference, inline export and incorrect filename. | The evolving document uses DESIGN.md and relative links to the figures beside DESIGN.md. | Addressed in the document and repository layout. |
| Instructor, Week 2 presentation feedback | Show where the last slot and worker assignments are recorded and test atomic admission. | Sections 4, 6 and 7 identify the owner and trace the operation. Section 9 records the in-process check. | Admission mechanism checked. Section 10 records the client-level overlap and lost-reply results. |

### References

1. National Science Foundation. CAREER: Integrated Load and Resource Management for High-Utilization Datacenters, Award 2542973, 2026\. Supports the broader coordination problem and the three research thrusts. [Award record](https://www.nsf.gov/awardsearch/showAward?AWD_ID=2542973). [Machine-readable award record](https://api.nsf.gov/services/v1/awards/2542973.json). Accessed November 13, 2026\.  
     
2. NGINX. Using nginx as HTTP load balancer, online documentation, accessed November 13, 2026\. Explains existing round-robin and least-connected routing approaches. [Documentation](https://nginx.org/en/docs/http/load_balancing.html).  
     
3. Princeton Research Computing. [Queue FAQ](https://researchcomputing.princeton.edu/faq/there-are-plenty-of-proce) and [Job Priority](https://researchcomputing.princeton.edu/support/knowledge-base/job-priority). Documents how researchers inspect pending jobs and why available processors may still be unsuitable for a request.  
     
4. CSC 59866\. [Design checkpoints](https://bitbucket.org/ccny_kbrown6/csc59866_fall2026/src/main/design_document/DESIGN_CHECKPOINTS.md). Defines the weekly deliverables and presentation requirements.
