# Distributed SSH Blocklist for Research Campuses

**Author:** Hirwa Divin Iradukunda  
**Course:** CSC 59866  
**Selected project and option:** Distributed SSH blocklist across independent research campuses (motivated by National Science Foundation (NSF) award 2613277)  
**Current assignment:** 6 (final design and continuation plan)  
**Commit deadline:** December 14, 2026, at 6:30 p.m. New York time  
**Monday presentation:** December 14, 2026, at 6:30 p.m. New York time  
**Last updated:** December 14, 2026  
**Document status:** Final for Semester I. The working path is implemented and every planned test has been observed in the container lab; behavior is labeled proposed, implemented, observed, blocked or deferred where it matters (key in Section 9)

## Progress note

> - **What changed:** Confirmed the cause of the 2-second hook stall in `fail2ban` 1.0.2 and fixed it by having `POST /local-ban` reply `202 accepted` before recording in a background thread (Sections 4, 5, 7); ran all remaining container tests (T2, T4–T7, S2) and reran T1, T3, and the benchmark (Section 10); finalized Section 11 (recovery, signed reports, Semester II milestones, responsible design).
> - **What I learned:** `fail2ban` uses one module-wide lock (`_cmd_lock`) across all jails' action commands, so decoupling the HTTP reply from `banip` dropped hook-to-ban median latency from 2.213s to 0.273s.
> - **Main open issues:** Shared container clocks (deferring Q1's clock-offset check and real-campus clock tolerance), unsigned reports (misuse case M1), and untested edge cases (10,000-report cap, full disk S5).
> - **Next step:** Semester II Milestone 1—run T4 and T7 with separate clocks (VMs with `chrony` or per-container offsets).
> - **Feedback:** [Section 12 response record](#12-revision-history-and-references); Assignment 3–5 feedback was unposted as of December 13.

## Contents

- [1 Problem research and scope](#1-problem-research-and-scope)
- [2 Requirements and system specification](#2-requirements-and-system-specification)
- [3 Alternatives and selected solution](#3-alternatives-and-selected-solution)
- [4 Architectural design](#4-architectural-design)
- [5 Component design and interfaces](#5-component-design-and-interfaces)
- [6 Data structure design](#6-data-structure-design)
- [7 Algorithm design and execution](#7-algorithm-design-and-execution)
- [8 Failures and security](#8-failures-and-security)
- [9 Implementation and feasibility](#9-implementation-and-feasibility)
- [10 Testing and verification](#10-testing-and-verification)
- [11 Operation maintenance and future work](#11-operation-maintenance-and-future-work)
- [12 Revision history and references](#12-revision-history-and-references)

## 1 Problem research and scope

**Problem and affected people:**

For a system administrator protecting a research campus's SSH (Secure Shell) login servers, password-guessing attempts arrive all day, and scientific institutions face advanced cyber attacks with limited cybersecurity expertise and resources [1]. Each campus blocks attackers with its own tools, such as fail2ban [8], so an address that one campus has already caught must start over at the next campus before it is banned there too; guessing spread across many attacking addresses is also hard to spot by looking at one address at a time [3], and attackers have moved between high-performance computing (HPC) sites using stolen SSH credentials [2]. The consequence is attacker attempts reaching servers that another campus had already stopped. Sharing bans through one central hub would fix that, but a single mistake or compromise at the hub, or at one member, could then lock researchers out at every campus at once. Requiring several campuses to agree before a ban is safer, but it bans fewer attackers. My project will investigate that trade-off by building a distributed blocklist with no central operator, in which a ban applies once k of n campuses report the same address, and by measuring how much protection it keeps compared with local bans and a central hub.

| Stakeholder | What they do today | What they need from a shared blocklist |
|---|---|---|
| Campus security or HPC system administrator (for example at the City University of New York (CUNY) High Performance Computing Center (HPCC)) | Runs local tools such as fail2ban on SSH login servers | Fewer attempts reaching servers, and control over which other sites' reports are trusted |
| Researchers and students who log in over SSH | Log in with a password, for example through CUNY HPCC's gateway (Documented: see Evidence) | Not to be locked out because another campus made a mistake |
| A participating campus as an organization | Decides what security data it can share | To share block decisions without giving raw logs to a single outside operator |
| Regional network or consortium (for example NYSERNet, the New York State Education and Research Network) | Connects member campuses (Documented: CUNY is a member) | A sharing scheme that does not need it to run and defend a central service (Assumed) |

Table 1. Stakeholders and needs. CUNY's HPC center and NYSERNet are an illustrative use case; the project does not involve them, so their needs here are assumptions.

**Current workflow:**

1. An attacker's address sends failed SSH logins to Campus A's login server.
2. Campus A's detector (for example fail2ban) reads the authentication log and bans the address after a threshold, such as 5 failures in an hour.
3. Campus B and Campus C learn nothing, so the same address must reach their thresholds again before they ban it there too.
4. If campuses share through a central hub instead, every member applies whatever the hub sends, including mistakes.

The difficulty occurs at step 3 (no sharing) or step 4 (sharing that depends on one operator).

**Concrete scenario (illustrative):**

| Time | Event | Local bans only | Central hub | k-of-n, k = 2 |
|---|---|---|---|---|
| 09:00 | 203.0.113.7 fails 5 logins at Campus A | A bans it | A bans it and reports to hub; hub tells B and C | A bans it and sends a report to B and C; 1 of 2 needed reports |
| 09:20 | Same address tries Campus B | B receives the attempts until its own threshold | Already blocked at B | B receives the attempts until its own threshold, then reports; with 2 reports, A, B and C all ban it |
| 09:40 | Same address tries Campus C | C receives the attempts until its own threshold | Already blocked at C | Already blocked at C |
| 10:00 | Campus C misconfigures its detector and reports 198.51.100.20, a shared address used by many researchers | Only C blocks those users | Hub pushes the ban to everyone: users locked out at A, B and C | One report is not enough, so only C blocks them |

Table 2. The same events under three sharing approaches. Addresses use reserved documentation ranges.

![With k = 2. An attacker sends failed SSH logins to Campus A; A's detector bans the address and A's node reports it to the nodes at B and C. Later the attacker fails logins at Campus B; B's detector bans it and B's node reports it to C. With reports from two campuses, C's node bans the address, so the attacker's later attempt at Campus C is blocked before it starts.](assets/blocklist_workflow.png)

Figure 1. Proposed workflow with k = 2 of n = 3 (the normal case). Each campus keeps its own detector and adds a blocklist node. Nodes exchange reports directly, with no central server; a single report is not enough, so C bans the address only after both A and B have reported it. For readability, B's report to A is not drawn. Editable source: [assets/blocklist_workflow.dot](assets/blocklist_workflow.dot).

**Evidence:**

| Claim | Label | Source |
|---|---|---|
| Scientific institutions face advanced cyber attacks with limited cybersecurity expertise and resources | Documented | NSF award 2613277 abstract [1] |
| Attackers moved between HPC sites using compromised SSH credentials in 2020 | Documented | The computer security incident response team (CSIRT) of EGI, a European federation of research computing centers [2] |
| Distributed SSH password guessing spread over many sources is real and hard to see from one source | Documented | Javed and Paxson [3] |
| Sharing bans between honeypot nodes cut attempts reaching SSH by 27.7–37.7% at k = 1, but only 9.0–19.4% at k = 2 (all 33 nodes); on 5 nodes outside the main sensor pool, 7.0–12.2% at k = 1 and 1.3% at k = 2; ranges cover three fail2ban-style thresholds (5 per hour, 10 and 30 per 24 hours) | Observed | Pilot replay of CyberLab data [4]; [evidence/pilot](evidence/pilot/README.md) |
| Delaying shared bans by one hour changed the k = 1 result by at most one percentage point | Observed | Same pilot replay |
| CUNY is a NYSERNet member | Documented | NYSERNet membership page [5] |
| CUNY's High Performance Computing Center (HPCC) users off the College of Staten Island (CSI) campus log in to one gateway with a password; the page does not mention multi-factor authentication | Documented (page last edited January 3, 2025) | CUNY HPCC wiki [6] |
| Campuses would prefer a shared blocklist with no central operator | Assumed | Part of the illustrative use case; not studied in this project |
| Mistaken or poisoned shared bans are a real concern | Documented (vendor) | CrowdSec describes defenses against false positives and data poisoning [7] |

Table 3. Evidence for the problem. The pilot used honeypot data: attackers only, six days, one operator, and 88% of events from one sensor pool, so it cannot measure wrongly blocked users. See [evidence/pilot/README.md](evidence/pilot/README.md) for limits.

**Six-week contribution:** One working path on 3 campus machines (Docker containers on one laptop since Assignment 5; Section 9), one node per simulated campus, plus 1 test machine that plays the attacker: a node turns a local fail2ban ban into a report to the other nodes, each node applies the ban once k of n campuses have current reports for the same address, and it lifts the ban when fewer than k current reports remain because reports expire. fail2ban is reused rather than built.

- Normal case: with k = 2, an address caught at two campuses is banned at the third before it arrives there.
- Adverse case: one campus wrongly reports a shared address (the 10:00 row of Table 2); with k = 2, no other campus bans it.
- Expiry case: each report counts for a fixed lifetime (24 hours, provisional); when a report expires and fewer than k current reports remain, every node lifts the shared ban (F5 in Section 2).
- Baseline: the same inputs with local bans only.
- Supporting checks: an operator can list each shared ban with the campuses behind it (F3 in Section 2), reports from non-members are ignored (F4), and local bans keep working when other nodes are unreachable (C2 in Section 2).
- One timing measurement for the proposed quality target (Q1 in Section 2).

**Status at the end of Semester I (December 13, 2026):** every item above is implemented and observed in the container lab: the normal case (T1), the adverse case (T2), expiry (T4), the supporting checks (T1, T5, T6), the baseline comparison (benchmark) and the timing measurement (T7, on one shared clock). Section 10 links each to its evidence, and the list after Table 14 gives what is still unsupported.

**Semester II scope:**

- Signed reports and withdrawal of a report.
- Recovery after network splits: a cut-off node ends up with the same shared list as the others after it reconnects.
- A central-hub baseline, so all three approaches run on the same inputs.
- A replay of public honeypot data on 3–5 nodes, with measurements of attempts stopped, how many legitimate users one bad or mistaken site can lock out (using synthetic legitimate logins from the shared address in Table 2, kept separate from the attack-only results), the time until a wrongly banned address can log in again, and network and resource overhead, at different values of k.
- Ways to reduce the cost of agreement, such as per-site trust or shorter expiry, if time allows.

**Exclusions:**

- Logins with stolen but valid passwords: they can succeed on the first try, so no ban is triggered.
- Attackers that rotate to a new address for every attempt.
- Working with or deploying on CUNY, NYSERNet or any real campus network; they are an illustrative use case, and all testing uses virtual machines or containers on one laptop and replayed public data.
- Private matching of addresses (for example secure multiparty computation, as in SEPIA [9]); reports name the address in the clear among members.
- Open membership: the set of member campuses and their network addresses is fixed in advance.
- Building a new attack detector.

> **Open question:** Can k-of-n agreement keep enough of the benefit of sharing to be worth its safety, or does a simpler approach (local bans or a hub) perform as well? See Section 12.

## 2 Requirements and system specification

This section specifies the six-week working path from Section 1. A **campus** is one participant; in the prototype each campus is one machine (a Docker container in the lab of Assignments 5 and 6; Section 9) running SSH (Secure Shell, the remote login service), fail2ban and a blocklist **node**. **n** is the number of member campuses (3 in the prototype) and **k** is how many different campuses must report an address before every node bans it (k = 2 unless stated). A **report** says "campus X banned address Y at time T"; it is **current** for a fixed lifetime after T, the expiry interval (24 hours unless stated; see F5). A **ban** means the campus refuses SSH connections from that address. There are two kinds of ban. A **local ban** is a detection: fail2ban's own `sshd` jail at that campus caught the address (a jail is one fail2ban rule set: which log to watch, what counts as a failure and how to ban). A **shared ban** is enforcement: a node installed it because it holds reports from k campuses. Only local bans become reports and count toward k. A shared ban is never reported, so it can never be counted as another independent detection. In the C1 and Q1 checks, a test command at a node stands in for that campus's local ban.

| ID | Required behavior and conditions | Acceptance check | Design and test reference |
|---|---|---|---|
| F1 | When fail2ban on a campus bans an address, that campus's node sends a report to every other member node | Make failed logins from a test address at Campus A until fail2ban bans it; check that the nodes at B and C each record a report from A for that address | **Observed:** passed in T1 on December 6 and again on December 13, 2026 (Section 10); ban hook and report sender in Table 7, steps 1–2 of the Section 4 trace |
| F2 | When a node holds current reports for the same address from at least k different campuses, counting its own campus's local ban as one of them, it bans that address | With k = 2, cause bans at A and then B; check that C refuses an SSH connection from the address before the address has tried C, and that A and B receive no report from C for it | **Observed:** passed in T1 and T3 (December 6 and 13), T2(b) and T7 (December 13, 2026); `receive_report` in Section 5 (`banned` outcome, example 1) |
| F3 | An operator can list the shared bans a node has applied, with the campuses whose reports caused each one | After the F2 check, the list on C shows the address with A and B | **Observed:** passed in T1 (December 6 and 13, 2026); list command in Table 7 |
| F4 | A node ignores reports from senders that are not configured members, and records that it ignored them | Send a report from the test machine, which is not a member; check that no node counts it and that each node's log shows it was ignored | **Observed:** passed in T5 on December 13, 2026; `not_member` outcome in Table 8, example 3 |
| F5 | When fewer than k campuses hold current reports for an address, every node that applied a shared ban for it lifts that ban; a node's own fail2ban bans are not affected | With the report lifetime set to 60 seconds for the test and k = 2, cause bans at A and, 20 seconds later, at B; check that C bans the address, that C lifts the ban within 5 seconds after A's report expires (60 seconds after it was made), and that the test machine reaches C's SSH password check again, while A's and B's own local bans for the address remain | **Observed:** passed in T4 on December 13, 2026 (lift 1.01 seconds after expiry), on one shared clock; expiry under clock differences not tested; expiry timer in Table 7, example 4 in Section 5, rules D5 and D6 in Section 6 |
| C1 | With k of 2 or more, no node bans an address because of reports from fewer than k different campuses; repeated reports from one campus count once, and only local bans are reported | Use a test command at C's node to send the same report for 198.51.100.20 three times; check that A and B do not ban it (adverse case in Section 1) | **Observed:** passed in T2 on December 13, 2026, including 20 overlapping pairs; `duplicate` outcome in Table 8, example 2, rule D1 in Section 6, overlapping calls in Section 7 |
| C2 | Losing contact with other nodes never removes a campus's own fail2ban bans or stops it from adding new ones | Stop the nodes at B and C; check that A's existing bans remain, then make failed logins from a test address at A and check that fail2ban at A bans it | **Observed:** passed in T6 on December 13, 2026 (local bans continued with B and C stopped and with A's own node stopped; the hook exited in 0.065 seconds); hook time limit in Decision 2, step 5 of the Section 9 path |
| Q1 | Proposed target: at least 95 of 100 test addresses reported by k campuses are banned at every running node within 5 seconds after the k-th report is sent, with one new address every 2 seconds, its k reports sent by a test command at k campus nodes (each sending node counts its test report as its own campus's report), on the 3 campus virtual machines in one local virtual network | Record when each k-th report is sent and when each node adds the ban. Before and after the run, record each machine's clock offset (the "System time" line of `chronyc tracking`). Two machines can differ by the sum of their offsets, so an address banned within 5 seconds plus or minus the sum of the two largest recorded offsets is uncertain. Uncertain addresses are measured once more; any still uncertain count as misses, so clock error cannot make the target pass. An address never banned counts as a miss | **Observed on one shared clock:** T7 on December 13, 2026 banned 100 of 100 addresses at every node within 5 seconds (slowest node: median 0.40, max 0.54 seconds), in containers rather than virtual machines. **Deferred:** the clock-offset part of the check, which needs separate clocks (Semester II) |

Table 4. Requirements. F = functional requirement, C = correctness rule, Q = quality target. Every acceptance check has now passed in the container lab except Q1's clock-offset part, which is deferred (Section 10; traceability in Table 14). The limits are stated in the last column: one shared clock, so Q1's clock rule and expiry under clock differences are not exercised.

C1 alone could be met by a node that never bans anything, so F2 is needed to show useful progress. Together they set the six-week targets for wrong and missed bans: no shared ban caused by one campus's reports (C1), and no more than 5 of 100 addresses reported by k campuses left unbanned or late (Q1). How many legitimate logins a mistaken ban blocks needs synthetic legitimate traffic and is measured in Semester II. fail2ban counts matching log lines rather than login attempts (Section 9), so the checks say "until fail2ban bans it" instead of giving a number of logins. The 5-second value in Q1 is a provisional choice: in the pilot, delaying shared bans by a whole hour changed the result by at most one percentage point (Table 3, measured at k = 1 only), so a few seconds leaves a wide margin. The target mainly checks that the prototype's sharing works promptly and reliably; it may be revised after the first measurement. The 24-hour report lifetime in F5 is also provisional and a judgment: it matches the longest window among the pilot's thresholds (10 or 30 failures per 24 hours), so a report keeps counting while an attacker moves between campuses, and a mistaken report stops counting within a day. The Semester II replay will compare other lifetimes.

**Inputs and outputs:**

| Case | Input | Expected output |
|---|---|---|
| Ordinary (normal case) | k = 2, n = 3. 09:00: fail2ban at A bans 203.0.113.7. 09:20: fail2ban at B bans the same address | After B's report, C bans 203.0.113.7; C's list shows it with reports from A and B; an SSH attempt from it at C is refused |
| Unsuccessful (adverse case) | k = 2, n = 3. C's detector is misconfigured and C reports 198.51.100.20, a shared address, three times | A and B record one report from C, which is fewer than 2, and do not ban; researchers using that address can still log in at A and B |
| Ordinary (report expiry) | Continuing the ordinary case with a 24-hour lifetime: at 09:00 the next day, A's report expires | Each node now holds one current report (B's), fewer than 2, so A, B and C lift their shared bans for 203.0.113.7; fail2ban's own local bans are unaffected |
| Unsuccessful (non-member) | A fourth machine (the test machine), not in the member list, reports 203.0.113.99 | No node counts the report; each node logs that it ignored a report from a non-member |

All addresses come from ranges reserved for documentation (T7 also uses 198.18.0.0/15, reserved for network benchmarking), so no real host is involved.

**Assumptions:**

| Assumption | Label | How to check |
|---|---|---|
| fail2ban can run a custom command each time it bans an address, receiving that address | Documented [10]; Observed in the feasibility experiment (Section 9) | Checked in a container on November 17; observed again in the Assignment 5 container lab (T1) |
| The three campus machines and the test machine can reach each other over the local virtual network | Observed in the container lab (T1), over Docker networks | Connect from each machine to the others' SSH and node ports before building further |
| An attacker uses the same address at every campus during an attack | Assumed (the pilot made the same assumption about pseudonymized addresses) | Accepted without a direct check. Consistent with the pilot: at a 5-per-hour threshold, 4,439 of 6,316 detected attacking addresses were seen at two or more nodes [evidence/pilot](evidence/pilot/README.md). Attackers that change address on every attempt are excluded in Section 1 |
| Each machine's clock is within 100 milliseconds of a common time source (kept by chrony, a standard clock-synchronization service) (provisional tolerance), so any two machines differ by at most 200 milliseconds, close enough to time Q1 and the F5 check and to expire reports | Assumed | Each virtual machine synchronizes its clock with chrony from the same source; record each machine's offset with `chronyc tracking` before and after every timing check, and repeat the check if any offset is over 100 milliseconds. Not exercised in Assignments 5 and 6: the containers share the laptop's clock (Section 9); deferred to Semester II |
| The test machine can send traffic from a range of documentation addresses (such as 203.0.113.0 to 203.0.113.255) on the virtual network | Observed in the container lab: each added address appears as the source in the campus SSH logs (benchmark, Section 10); T2 also routed 198.51.100.20 through the test machine | Assign several such addresses to the test machine and confirm a campus machine's SSH log shows each as the source |

**Constraints:**

- Six weeks of part-time work by one student.
- One laptop running 4 machines: 3 campus machines and 1 test machine that sends the test logins and the non-member report. They were planned as virtual machines; Assignments 5 and 6 run them as Docker containers (Section 9).
- Only public or synthetic data and documentation-range test addresses; no real campus systems or user accounts.
- fail2ban is reused as the detector; no new detector is built.
- Reports are not signed in the six-week prototype; membership is checked against a fixed list of member addresses. Until signing is added in Semester II, a machine on the network that fakes a member's address could send false reports; F4 only shows that honest non-members are ignored.
- The node is written in Python 3 using only its standard library, and nodes send reports to each other as JSON (JavaScript Object Notation, a plain-text data format) over HTTP (Hypertext Transfer Protocol, the protocol web servers use) (Section 4). A compiled language such as Go is a possible later improvement.

## 3 Alternatives and selected solution

| Approach and source | Useful behavior | Limitation | Evidence or assumption |
|---|---|---|---|
| Local bans only (simple baseline): each campus runs fail2ban alone [8] | Nothing to build or trust beyond the campus's own detector | Every campus must detect the same attacker again | Documented: fail2ban bans addresses that cause repeated authentication errors [8]. Observed: the pilot measured this baseline (Table 3) |
| Central hub: every campus sends reports to one server, which forwards them to all members; a hub service such as CrowdSec also filters reports by consensus [7] | One detection protects every member quickly | The hub's operator must be trusted by everyone; a hub that forwards every report spreads one campus's mistake to all | Documented: CrowdSec describes central consensus and defenses against false positives [7]. Assumed: the forward-everything behavior describes the simple hub in Table 2. A hub can instead apply the same k-of-n rule; Table 6 compares both hubs |
| k-of-n with no central operator: each node counts reports from different campuses and bans once k agree | No single operator; one mistaken campus cannot ban an address everywhere when k is 2 or more | Bans fewer attackers; every node must keep its own count and member list | Observed: the pilot's k = 2 result (Table 3), and C1 in the container lab (T2, December 13, 2026) |

Table 5. Approaches considered.

| Criterion (requirement) | Local bans only | Hub forwarding every report | Hub requiring k = 2 | k-of-n, no central operator (k = 2) |
|---|---|---|---|---|
| Attacker caught at one campus is blocked at the others (F1, F2; judgment) | No | Yes, after the first report | Only after k campuses report it | Only after k campuses report it |
| One campus's mistaken report affects other campuses (C1; judgment) | No | Yes | No, if the hub operator follows the rule | No |
| Local bans continue when other campuses are unreachable (C2; judgment) | Yes | Yes | Yes | Yes |
| If the party that decides shared bans fails (judgment) | Not applicable: nothing is shared | The hub is that party: all sharing stops | The hub is that party: all sharing stops | Each node decides for itself: sharing continues among any k nodes that can still reach each other |
| An operator can see which campuses caused each ban (F3; judgment) | Only the campus's own bans | The hub knows who reported; members see what it forwards | The hub knows who reported; members see only its decision unless it sends the reports too | Each node keeps the reports behind its own bans |
| A shared ban ends when agreement disappears (F5; judgment) | Not applicable: nothing is shared | The hub must track and expire reports for every member | The hub must track and expire reports for every member | Each node expires its own reports and lifts its shared ban when fewer than k remain |
| Reports from non-members are ignored (F4; judgment) | Not applicable: nothing is shared | The hub checks membership once for everyone | The hub checks membership once for everyone | Every node checks the member list itself |
| Bans reach every node within seconds (Q1; judgment) | Not applicable: nothing is shared | Candidate: two network hops, through the hub | Candidate: two network hops, after the k-th report | Candidate: one hop, after the k-th report |
| Who must be trusted | Nobody outside the campus | The hub operator | The hub operator, who alone could ban an address at every campus | Any k members acting together |
| Messages for one detection, with n campuses | 0 | 1 to the hub, then n − 1 from it | 1 to the hub; once k campuses have reported, one ban message to each member, and a lift message to each when fewer than k remain | n − 1 from the reporting campus |
| Fewer attempts than local bans in the pilot (all 33 nodes / 5 outside the main pool) | Baseline | 27.7–37.7% / 7.0–12.2%, inferred from k = 1 | 9.0–19.4% / 1.3%, inferred from k = 2 | 9.0–19.4% / 1.3% |
| Prototype effort | Small: configure fail2ban | Medium: one server plus a client at each campus | Medium: one server that counts and expires reports, plus a client at each campus | Largest: each node keeps counts, expiry and a member list |
| Setup for a new campus (judgment) | Install fail2ban | Someone must host and run the hub; each campus installs a client and trusts the hub | Same as the other hub | Each campus installs a node, lists all n − 1 other members, and opens its node port to them; every existing member adds the new campus |

Table 6. Comparison against the requirements, all on the same inputs (the cases of Section 2), except the pilot row, which uses the pilot replay. The pilot row is Observed for local bans and k-of-n (Table 3); no hub was run, so the hub figures are inferred: a hub that forwards every report behaves like sharing with k = 1, and a hub requiring k = 2 applies the same rule to the same reports as k-of-n with k = 2. Rows marked judgment, and the trust, message and effort rows, come from how each approach works, not from measurements. The entries for one mistaken campus and for trust in both k = 2 columns assume members cannot fake each other's addresses; without signing (Section 2, Constraints), one member could do so and reach k alone.

The two k = 2 columns separate the agreement rule from where it is calculated. With the same rule, a hub and every node give the same protection and the same C1 result; they differ in who must be trusted, what happens when the deciding party fails, the path of each message, and effort.

**Choice and reason:** k-of-n agreement with no central operator, built as a small node beside fail2ban at each campus. It is the only approach in Table 6 that shares bans (F1, F2) and keeps one mistaken campus from banning an address everywhere (C1) without a single operator that every campus must trust, and sharing continues among any k nodes that can still reach each other. Its costs are that it blocks fewer attackers than sharing every report (pilot: 9.0–19.4% against 27.7–37.7% fewer attempts) and that every node keeps its own count and member list. Local bans only remain the baseline in the evaluation.

### Decision 1: Agreement at every node, with no central operator

**Context and requirement:** A hub could also count reports and require k campuses (Section 12). Table 6 compares that hub with k-of-n on the same inputs and the same k = 2 rule: both meet C1, and the hub needs less work, so the choice must rest on trust and failure behavior rather than on C1.  
**Options:** (1) local bans only; (2) a hub that forwards every report; (3) a hub that counts reports and bans once k campuses agree; (4) k-of-n counting at every node, with no central operator.  
**Decision and reason:** Option 4. Option 1 shares nothing (F1, F2) and option 2 spreads one campus's mistake to everyone (C1). Option 3 stops one mistaken campus, but its operator alone could still ban an address at every campus, and while the hub is down no campus shares anything. Option 4 removes that single trusted party, which is the question this project investigates, and sharing continues while any k nodes can reach each other.  
**Consequences:** Every node must count reports, keep the member list and expire reports itself, so the prototype is larger than a hub client (Table 6, effort row). It bans fewer attackers than sharing every report (Table 3). Until reports are signed, a member that fakes other members' addresses could still reach k alone (Section 2, Constraints).  
**Status and revisit condition:** Accepted for the prototype. Revisit if the prototype cannot meet C1 or Q1, if Semester II measurements show k-of-n keeps too little of the benefit, or if member campuses would accept one trusted operator; option 3 would then be the simpler choice.

### Decision 2: Connect to fail2ban with an action hook and a separate shared jail

**Context and requirement:** F1 needs each local ban to reach the node with its address. F2 and F5 need the node to add and remove shared bans that block SSH. A shared ban must not be reported again, or nodes would keep re-reporting each other's bans.  
**Options:** (1) the node reads fail2ban's log file to notice bans and adds its own firewall rules; (2) a fail2ban action runs a small hook on each local ban, and the node applies shared bans through a second fail2ban jail that has no hook; (3) replace fail2ban's banning with the node's own detector and firewall rules.  
**Decision and reason:** Option 2. The action hook is fail2ban's documented way to run a command on each ban [10], and `banip` and `unbanip` are fail2ban client commands [11]. The feasibility experiment (Section 9) showed that the hook receives the banned address, that a ban in the separate `shared` jail blocks SSH without calling the hook, and that a shared ban can be lifted by command, as the node will do. Option 1 depends on log formats and duplicates firewall handling; option 3 builds a new detector, which Section 1 excludes.  
**Consequences:** Each campus runs two jails: `sshd` for local bans and `shared` for shared bans, in separate firewall chains, so ending one kind of ban does not remove the other (F5; observed in T4, where A and B lifted their shared bans for 203.0.113.70 while their local bans for it remained). Both jails use an SSH-only firewall rule (port 22), so a ban never blocks reports between nodes on the node port; the experiment used fail2ban's all-ports rule, which would have. The SSH-only rule is in use in the lab of Assignments 5 and 6, where banned addresses were refused on SSH while reports kept flowing (T1). Shared bans never end on their own (ban time −1, which fail2ban treats as permanent [12]); the node lifts them when reports expire (F5). The hook also runs when a local ban ends, so the node must ignore those calls. The hook waits at most 2 seconds for the node and always exits successfully, so a stopped node never delays fail2ban's own bans (C2; observed in T6, where the hook exited in 0.065 seconds with no node). fail2ban runs one action command at a time across all its jails, so the node must never call `fail2ban-client` while the hook that called it is still waiting: in the Assignment 5 benchmark it did, and both waited until the hook's 2-second limit. Since Assignment 6 the node replies to the hook first and then records the ban (Sections 5, 7 and 10). The node depends on fail2ban's client commands; these commands were tested with fail2ban 1.0.2.  
**Status and revisit condition:** Accepted and implemented; observed in the feasibility experiment and in every container test (T1–T7), with the 2-second wait found in Assignment 5 fixed in Assignment 6. Revisit if the same steps fail on separate campus machines or if a later fail2ban version changes how actions or jails behave.

## 4 Architectural design

**Boundary and outside participants:**

![System context. An attacker sends failed SSH logins, a researcher sends ordinary SSH logins that must not be wrongly refused, a campus operator sets the member list, k and the report lifetime and lists shared bans, and a non-member sender's reports are ignored and logged. All of them interact with the distributed SSH blocklist: member campuses A, B and C, each running an SSH server, fail2ban and a blocklist node, with nodes exchanging reports directly.](assets/context.png)

Figure 2. System context. The project builds the blocklist node and configures fail2ban at each member campus; the SSH server, fail2ban and the firewall are reused. In the prototype, one test machine plays both the attacker and the non-member sender. Editable source: [assets/context.dot](assets/context.dot).

**Main parts and messages:**

![Main running parts at Campus C. Inside C's machine (a container in the lab), the SSH server writes the authentication log; fail2ban reads it and adds or removes firewall rules in two chains, f2b-sshd for local bans and f2b-shared for shared bans, and those rules refuse banned addresses. On a local ban, fail2ban gives the address to the ban hook, which sends it to the node's report receiver as a local-ban request. The node's report sender sends reports as JSON over HTTP to the nodes at Campuses A and B, and its report receiver accepts their reports after checking the member list and passes valid reports and local bans to the decision logic. The decision logic saves and reads reports in the report store, counts current reports, runs the expiry timer, and tells the ban applier to ban or lift an address in fail2ban's shared jail. An operator's list command reads the report store.](assets/architecture.png)

Figure 3. Main running parts at one campus (C); A and B run the same parts. Solid arrows are calls or messages; the dashed arrow is the firewall's effect on SSH; the dotted line shows that the receiver checks senders against the member list. The expiry timer is drawn inside the decision logic but is listed as its own component in Table 7. Editable source: [assets/architecture.dot](assets/architecture.dot).

One request through the parts, in the normal case of Section 2:

1. Failed logins from 203.0.113.7 at A are written to A's authentication log; fail2ban's `sshd` jail bans the address and runs the ban hook with it.
2. The hook sends the address to A's report receiver (`POST /local-ban`), which replies `202 accepted` at once so the hook can exit; the decision logic then records a report from A's own campus, and the report sender sends it to the nodes at B and C.
3. C's report receiver checks that the sender is a member; the decision logic saves the report and counts current reports for the address: 1 of 2.
4. When B's report arrives, the count reaches 2. The ban applier runs `fail2ban-client set shared banip 203.0.113.7`, fail2ban adds a rule to the `f2b-shared` chain, and C refuses SSH connections from the address.
5. The expiry timer rechecks stored reports every second. When fewer than 2 are current, the ban applier runs `unbanip` and the rule is removed.

Reports go directly from the reporting node to every other member, n − 1 messages per local ban, so no relay or broker becomes a central point. The shared ban in step 4 is enforcement, not a new detection: the `shared` jail has no hook (finding 2 in [evidence/feasibility](evidence/feasibility/README.md)), so C never reports it and it never counts toward k at any node.

**Saved state:**

- Report store (one SQLite database file per node; Section 6): for each address, the campuses with a report and each report's ban time, and the node's shared-ban decisions. It is the node's own authority for its shared-ban decisions; nodes never share a store.
- fail2ban's state: local and shared bans and their firewall rules.
- Member list and settings (one file per node, written by the operator): member campus names and network addresses, k, the report lifetime and the node's port.

After a restart, the node makes fail2ban's shared bans match its report store (Section 7, `START`).

**Where parts run:**

| Machine | Runs | Note |
|---|---|---|
| Campus A, B and C containers (`campus-a`, `campus-b`, `campus-c`) | SSH server, fail2ban with two jails, ban hook, blocklist node, report store, member list | One per simulated campus; n = 3. Node network 192.0.2.11–13, attack network 203.0.113.11–13 |
| Test container (`tester`) | SSH client for failed logins, with one added address per simulated attacker | Not a member; plays the attacker, the non-member sender (T5) and, in T2, the legitimate user at 198.51.100.20. In T2–T4, T7 and S2 some test commands run inside A, B or C instead |
| One laptop | All four containers, built from one image ([lab/Dockerfile](lab/Dockerfile)), on two Docker networks | Shared dependency: if the laptop or Docker fails, every campus fails together, which separate real campuses would not. The containers also share one clock |

Assignment 3 and 4 planned four virtual machines; Assignment 5 uses containers because this laptop has no hypervisor installed and the same lab runs unchanged in CI (Section 9). The virtual-machine choice is deferred, not reversed: T4 and T7 ran on one shared clock, and testing clock differences needs separate clocks (Semester II; Section 11).

**What I build reuse or simulate:**

| Part | Build, reuse or simulate | Note |
|---|---|---|
| Blocklist node: receiver, decision logic, expiry timer, sender, ban applier, list command | Build | Python 3, standard library only |
| Ban hook and fail2ban configuration (two jails, one action file) | Build (configuration) | Built and used in T1–T7 and the benchmark with the SSH-only rule ([node/hook.py](node/hook.py), [lab/config](lab/config/jail.local)) |
| fail2ban, SSH server, firewall | Reuse | fail2ban 1.0.2, OpenSSH and iptables on Debian 12, in the experiment and the lab of Assignments 5 and 6 |
| Campuses and their network | Simulate | Docker containers and networks on one laptop (Assignments 5 and 6) |
| Attackers and legitimate users | Simulate | Test machine with documentation-range addresses |
| Signed reports, withdrawal, recovery after network splits | Deferred | Semester II |

Python was chosen for correctness and simplicity over speed: a node handles one small message per ban, fail2ban itself is written in Python, and the standard library already includes an HTTP server and client and JSON parsing, so the prototype needs no extra packages.

## 5 Component design and interfaces

| Component | Responsibility | Input | Output or state change |
|---|---|---|---|
| Ban hook | Tell the local node about each local fail2ban ban | Run by fail2ban's `sshd` jail only, as `ban <address> sshd`; `unban` calls are ignored; the `shared` jail never runs it | One request to the node on the same machine with the address; exits as soon as the node replies `202 accepted`, and within 2 seconds in any case (F1, C2) |
| Report receiver | Accept reports from other nodes and local-ban requests from the ban hook; turn away non-members and malformed reports | `POST /report` with a report and the sender's network address; `POST /local-ban` from 127.0.0.1 only, answered before the decision logic runs | A valid report passed to the decision logic, or a defined error outcome (F4) |
| Decision logic | Keep at most one report per campus per address, count current reports, decide when to ban or lift | Reports from its own campus and from others; the clock | Updated report store; ban or lift requests (F2, C1, F5) |
| Expiry timer | Every second, drop reports past their lifetime and recheck every address | The report store | Lift requests when fewer than k current reports remain; retries of bans that failed (F5) |
| Report sender | Send its own campus's reports to every other member | Its own campus's report, from the decision logic | One `POST /report` per member, repeated a bounded number of times if unanswered (F1) |
| Ban applier | Add or remove shared bans through fail2ban | An address and "ban" or "lift" | `fail2ban-client set shared banip` or `unbanip` (F2, F5) |
| Report store | Keep reports and shared-ban decisions so a restart does not forget them | Saves from the decision logic and the expiry timer | An SQLite database file (Section 6) |
| List command | Show shared bans with the campuses whose reports caused them | The report store | A table for the operator (F3) |

Table 7. Components of one node. A, B and C run identical nodes.

**Critical operation:** `receive_report`. A node accepts a report from another member and, if that report brings the number of campuses with current reports to k, applies a shared ban. It carries F2, F4, C1, the `expired` part of F5 (the expiry timer carries the rest) and the k-th report timed in Q1.

**Input:**

- Caller: another member's node, sending `POST /report` (an HTTP request that carries data to the given path) to the node's port (8470 in the prototype).
- Caller identity: the sender's network address, which must be listed in the member list for the campus named in the report. This is not authenticated until reports are signed (Semester II; see below).
- Fields, as JSON:
  - `campus`: text, the name of a member campus, for example `"A"`.
  - `address`: text, an Internet Protocol version 4 (IPv4) address in dotted form, for example `"203.0.113.7"`.
  - `banned_at`: text, the time of the local ban in Coordinated Universal Time (UTC), in the international standard date-and-time format (ISO 8601), for example `"2026-11-20T09:00:00Z"`.
- Example, sent from A's address: `{"campus": "A", "address": "203.0.113.7", "banned_at": "2026-11-20T09:00:00Z"}`
- Origin: every report describes a local ban by the named campus. Nodes never forward reports they receive and never report their own shared bans, and the receiver checks that the named campus matches the sender's address, so a node cannot pass on another campus's report. The prototype therefore needs no origin field: only one kind of report exists.

**Output:** an HTTP status and a JSON body such as `{"outcome": "counted", "current_reports": 1, "k": 2}`.

| Outcome | HTTP status | Meaning | State change | Sender's action |
|---|---|---|---|---|
| `counted` | 200 | New current report from this campus; still fewer than k | Report saved | None |
| `banned` | 200 | Counted, and campuses with current reports reached k | Report saved; shared ban applied | None |
| `already_banned` | 200 | Counted, but the address already has a shared ban here (for example a third campus reports it) | Report saved; ban unchanged | None |
| `duplicate` | 200 | This campus already has a current report for the address | Ban time updated if the new one is later; count unchanged (C1) | None; repeating a report is safe |
| `expired` | 200 | The ban time is older than the report lifetime | None; logged | None; do not repeat |
| `not_member` | 403 | The sender's address is not in the member list or does not match the named campus, or the named campus is not a member | None; logged (F4) | Operator checks the member list |
| `invalid` | 400 | Missing field, malformed address or time, an Internet Protocol version 6 (IPv6) address, a message over 1 KB (kilobyte), a ban time more than 60 seconds in the future, or an address that belongs to a member node | None; logged | Fix the sender; do not repeat unchanged |
| `unavailable` | 503 | Report saved, but fail2ban did not apply the ban | Report saved; the next expiry-timer pass retries the ban | None |
| `not_saved` | 500 | The node could not save the report (store unreadable or disk full) | The report is not saved | Repeat as after no response |
| `over_limit` | 429 | The sending campus already has 10,000 current reports at this node (provisional cap) | None; logged | Operator checks that campus |
| No response | none | The sender cannot tell whether the report was saved | Unknown to the sender | Wait up to 2 seconds for a reply, then 2 seconds more, and repeat the same report, up to 3 times (provisional; about 14 seconds in all in the usual case, or about 6 seconds when the receiver refuses the connection at once); duplicates count once. If the receiver stays unreachable longer, the report is lost; recovery after network splits is Semester II work |

Table 8. Outcomes of `receive_report`. `POST /local-ban` answers differently (changed in Assignment 6): from any address other than 127.0.0.1 it returns `403 not_member`; a malformed body or a member's address returns `400 invalid`; otherwise it replies `202 accepted` at once and then records the ban and sends the reports in the background, so the outcome of recording (`counted`, `banned`, `duplicate`, `not_saved` and so on) is written to the event log as a `local_ban` event, not returned to the hook.

**Errors:** described in Table 8. A node never bans an address that belongs to a member node, so a mistaken report cannot cut members off from each other.

**Examples:** k = 2 and a 24-hour lifetime, using the cases in Section 2.

1. Ordinary, at C: A's report for 203.0.113.7 with `banned_at` 09:00 returns `counted` (1 of 2). B's report with `banned_at` 09:20 returns `banned` (2 of 2), and C runs `fail2ban-client set shared banip 203.0.113.7`.
2. Repeated, at A (the adverse case): C's report for 198.51.100.20 returns `counted` (1 of 2). The same report twice more returns `duplicate`, still 1 of 2, so A does not ban the address (C1).
3. Non-member: a report from the test machine naming campus `"A"` returns `not_member`; nothing is saved (F4).
4. Expiry: at 09:00 the next day, C's expiry timer finds A's report no longer current; only B's is (1 of 2), so C runs `unbanip` for 203.0.113.7 (F5). A report arriving with a `banned_at` more than 24 hours old returns `expired`.

**Repeated or overlapping calls:**

- Repeats are safe: a node keeps one report per campus per address, so a sender can repeat a report after no response without changing the count (C1).
- Overlapping calls are handled one at a time. The receiver, the ban hook's local requests and the expiry timer all change the report store under one lock, so two reports arriving together cannot both see "1 of 2" and miss the ban, and a ban and a lift for the same address cannot interleave.
- A local ban is counted by the same step as a received report. The ban hook sends `POST /local-ban` with `{"address": "203.0.113.7"}` to the node at 127.0.0.1; the node accepts it only from its own machine, uses its own campus name, and sets `banned_at` to the time it receives the request.
- Withdrawal is not part of the prototype: if an operator lifts a mistaken local ban, the campus's report keeps counting until it expires (24 hours). Withdrawing a report is built in Semester II.

**Resolved in Assignment 4:**

- Order of checks: the sender is a member; the message is well formed (IPv4 only: an IPv6 address returns `invalid` in the prototype); the named campus matches the sender; the address is not a member's and the ban time is not more than 60 seconds ahead; the report has not expired; then the report is recorded, which also applies the per-campus cap to new reports (Section 7).
- `POST /local-ban` replies with the same outcomes as `receive_report`; the hook ignores the reply and exits within 2 seconds. (Superseded in Assignment 6: it now replies `202 accepted` before recording; see below.) A second local ban while the campus's report is current updates its `banned_at` (`duplicate`) and is sent to the other members again, so they keep counting it.
- The report store is an SQLite database, and each decision is one transaction committed before the reply (Section 6). After a restart, the node makes fail2ban's shared jail match the database (Section 7, `START`).
- The event log holds one JSON object per line (Section 6). Table 8 gains `not_saved` and `over_limit`.

**Still open:** the clock difference to allow between real campuses (the prototype assumes 100 milliseconds per machine, Section 2), and the retry values and the 10,000-report cap, which stay provisional. T6 and S2 observed the retries against a stopped node (`lost` about 6 seconds after the first attempt, because each connection is refused at once); a peer that does not answer at all (about 14 seconds) and the cap are not tested.

**Checked against the code (Assignment 5):** [node/blocklist_node.py](node/blocklist_node.py) follows this contract, with these details settled while building:

- A well-formed report that names a campus not in the member list returns `not_member`, like a sender that does not match its campus (added to Table 8).
- Every reply carries `current_reports` and `k` when the count is known, as in T3: `{"outcome": "unavailable", "current_reports": 2, "k": 2}`.
- The retry budget in Table 8 was corrected from about 16 seconds to about 14 seconds: 4 attempts, each normally ending within 2 seconds, with 2 seconds between attempts. The 2-second wait applies to connecting and to each read separately, so a slow receiver can stretch an attempt.
- The hook's reply wait matters more than planned: when a local ban completes k, the node calls `fail2ban-client` while fail2ban is still running the hook, and both wait until the hook's 2-second limit (Sections 7 and 10).

**Changed in Assignment 6: `POST /local-ban` replies first.** fail2ban 1.0.2 runs every action command under one lock shared by all jails [18], and the hook is such a command, so fail2ban cannot run the node's `banip` until the hook exits. The node therefore checks the caller and the address, replies `202 {"outcome": "accepted", "current_reports": null, "k": 2}`, and only then records the ban and starts the report sender, in a background thread. The hook is unchanged; it never used the reply. What the caller loses: the hook no longer learns whether the ban was counted or saved, so a `not_saved` local ban is visible only in the event log (it was not repeated before either; S5). Implemented in [node/blocklist_node.py](node/blocklist_node.py) (`local_ban` and `local_ban_work`) and observed in the December 13 runs (Section 10).

**Signed reports (outline; built in Semester II):** each campus would sign all three report fields (`campus`, `address` and `banned_at`) with its own private key, so no one without that key can forge a report or extend its expiry interval, and every node would check the signature against that campus's public key in the member list. A report whose signature fails would be treated like `not_member`. Until then, membership rests on network addresses only (Section 2, Constraints).

## 6 Data structure design

Each node keeps its own data. Nothing in this section is shared between nodes except reports, which travel as the JSON message of Section 5. The values below are illustrative, for the ordinary case of Section 2 at Campus C after B's report; they are not results from a running prototype.

**Records:**

| Record | Fields and types | Meaning of the identifier | Where it is kept |
|---|---|---|---|
| Report | `address` (text, IPv4 in dotted form); `campus` (text, a member campus name); `banned_at` (text, UTC time of the local ban); `received_at` (text, UTC time on this node's clock when the report was saved); `source` (`own` or `peer`) | (`address`, `campus`): one campus's current detection of one address | `report` table in the node's SQLite database |
| Shared ban | `address` (text, IPv4); `state` (`applied`, `ban_pending` or `lift_pending`); `changed_at` (text, UTC) | `address`: this node's own enforcement decision for one address | `shared_ban` table in the same database |
| Member list and settings | `own_campus`; `k`; `expiry_seconds`; `port`; `members` (campus name → network address) | Campus name | One JSON file per node, written by the operator |
| Event | `time`; `event` (`report`, `local_ban`, `send`, `ban`, `lift`, `missing`, `start`, `tick_error`); `sender`; `campus`; `address`; `outcome` (a Table 8 outcome, `lost` for a send with no saved reply after 4 attempts, `test_stop` only when the S2 test switch stops the node (Section 10), or empty for `ban`, `lift`, `missing`, `start` and `tick_error`); and, where they apply, `current_reports`, `to` and `attempt` (sends), `k` and `expiry_seconds` (start), and `error` | None; an append-only line | Event log, one JSON object per line |

Table 9. Records kept by one node. Times are UTC text in one fixed format (`YYYY-MM-DDTHH:MM:SS.sssZ`), so comparing the text compares the times. A report's `banned_at` may arrive in any ISO 8601 UTC form, such as `2026-11-20T09:00:00Z` in Section 5; the receiver converts it to this format before saving, and rejects anything else as `invalid`.

The report and shared-ban tables are kept in SQLite, a small database stored in a single file, which Python's standard library includes as the `sqlite3` module [14]. A primary key gives each row a unique value [15], and a transaction saves all of its changes or none of them [13]:

```sql
CREATE TABLE report (
    address     TEXT NOT NULL,
    campus      TEXT NOT NULL,
    banned_at   TEXT NOT NULL,
    received_at TEXT NOT NULL,
    source      TEXT NOT NULL CHECK (source IN ('own', 'peer')),
    PRIMARY KEY (address, campus)
);
CREATE INDEX report_by_campus ON report (campus, banned_at);
CREATE TABLE shared_ban (
    address    TEXT PRIMARY KEY,
    state      TEXT NOT NULL CHECK (state IN ('applied', 'ban_pending', 'lift_pending')),
    changed_at TEXT NOT NULL
);
```

**Example values at C, after B's report:**

| `address` | `campus` | `banned_at` | `received_at` | `source` |
|---|---|---|---|---|
| 203.0.113.7 | A | 2026-11-20T09:00:00.000Z | 2026-11-20T09:00:00.140Z | peer |
| 203.0.113.7 | B | 2026-11-20T09:20:00.000Z | 2026-11-20T09:20:00.120Z | peer |

| `address` | `state` | `changed_at` |
|---|---|---|
| 203.0.113.7 | applied | 2026-11-20T09:20:00.300Z |

Member list and settings at C (192.0.2.0/24, the addresses 192.0.2.0 to 192.0.2.255, is a documentation range; in the container lab it is the Docker network that carries node traffic):

```json
{"own_campus": "C", "k": 2, "expiry_seconds": 86400, "port": 8470,
 "members": {"A": "192.0.2.11", "B": "192.0.2.12", "C": "192.0.2.13"}}
```

One event line, written when B's report caused the ban:

```json
{"time": "2026-11-20T09:20:00.310Z", "event": "report", "sender": "192.0.2.12", "campus": "B", "address": "203.0.113.7", "outcome": "banned", "current_reports": 2}
```

Observed rows and event lines from the same case, run in containers, are in [evidence/tests/T1](evidence/tests/T1/README.md) (`list-C.txt`, `events-C.jsonl`).

**Relationships:** one address has zero to n report rows, at most one per campus, and zero or one shared-ban row. Every report's `campus` names a campus in the member list. A shared-ban row normally exists only because of report rows: it is created when an address reaches k current reports and removed after the ban is lifted. The exceptions are `lift_pending` rows whose `unbanip` has not yet succeeded, including rows made at start-up for a ban fail2ban holds without reports (Section 7). Reports with `source` = `own` are this campus's local bans; they are the only rows the report sender sends to other members.

**Rules the data must obey:**

| Rule | How it is kept | Requirement |
|---|---|---|
| D1: at most one report per campus per address | Primary key (`address`, `campus`); a repeat updates `banned_at` if later and otherwise changes nothing | C1 |
| D2: every report names a member campus, and a `peer` report came from that campus's own network address | Checked by the receiver before saving; at start, reports from campuses removed from the member list are deleted (Section 7) | F4 |
| D3: `source` is `own` exactly when `campus` is this node's `own_campus` | Set by the node, never taken from a message; a message from this node's own address is refused | C1 (only local bans are reported) |
| D4: no report or shared ban for a member node's address | Checked before saving; such reports return `invalid` | Section 5, Errors |
| D5: a report is current while `banned_at` is less than `expiry_seconds` old; `banned_at` is at most 60 seconds ahead of this node's clock | Checked on arrival; the expiry timer deletes rows that are no longer current | F5 |
| D6: a shared ban is `applied` or `ban_pending` only while at least k campuses have current reports for its address, to within one expiry-timer pass (1 second) | Kept by the decision logic and the expiry timer under one lock (Section 7) | F2, F5, C1 |
| D7: each change to the two tables is one transaction, committed before the node replies or changes fail2ban | The node opens the connection in autocommit mode [14]. `RECORD` and `START` wrap their changes in `BEGIN IMMEDIATE` … `COMMIT`, or `ROLLBACK` on any error; planned as a `with connection:` block, changed while building so the transaction starts before the first read. Each change made by `EXPIRY_TICK`, and the final `applied` update in `RECORD`, is a single statement committed on its own; every one leaves a state that the next timer pass can finish | F2, C1 |

**Ownership and persistence:**

| Data | Owner and writer | Survives a node restart? | Retention |
|---|---|---|---|
| Report and shared-ban tables | The node; no other program writes them | Yes, in `blocklist.db` | A report is deleted within 1 second after it stops being current; a shared-ban row is deleted after its ban is lifted |
| Member list and settings | The operator; the node only reads it, at start | Yes (a file) | Until the operator changes it; the node must be restarted to use a change |
| Event log | The node, appending only | Yes (a file) | Kept for the whole experiment; it holds only test addresses |
| fail2ban's local and shared bans | fail2ban; the node changes only the `shared` jail, through `fail2ban-client` | fail2ban's own behavior; the node does not rely on it, because the expiry timer re-applies missing shared bans | Local bans end by fail2ban's ban time; shared bans only when the node lifts them |

The node's database is the authority for shared bans. After a restart, the node makes fail2ban's `shared` jail match the database, not the other way round (Section 7, `START`). If the database is lost, the node starts empty and lifts every shared ban it finds; this errs toward fewer bans, which keeps C1, and new local bans rebuild the reports.

**Interface details resolved in Section 5:** the order of checks, the reply to `POST /local-ban`, a repeated local ban, IPv6 addresses, the report store and the log format are settled here and in Section 7; Section 5 now points to them, and Table 8 gains two outcomes, `not_saved` and `over_limit`.

## 7 Algorithm design and execution

The critical operation is `receive_report` (Section 5). It shares one step, `RECORD`, with local bans, and the expiry timer and the start-up step change the same tables. All four take one lock, `LOCK`, so only one decision about reports and shared bans runs at a time on a node. The node opens one SQLite connection and uses it only while holding the lock; because the receiver, the timer and the senders run as separate threads (separate lines of execution inside the node), the connection is opened with `check_same_thread=False` [14]. `K`, `EXPIRY`, `OWN` and `MEMBERS` come from the member list and settings.

```text
RECEIVE_REPORT(sender_ip, body)                        # POST /report from another node
    if sender_ip is not any member's address, or is this node's own address:
        log not_member; return 403 not_member          # nothing parsed or saved
    r = PARSE(body)                                    # campus, address, banned_at
    if body > 1 KB, or r is malformed, or r.address is not IPv4 text,
            or r.banned_at is not an ISO 8601 UTC time:
        log invalid; return 400 invalid
    r.banned_at = r.banned_at in the fixed format of Table 9
    if MEMBERS[r.campus] != sender_ip:                 # MEMBERS: campus -> address, from the member list
        log not_member; return 403 not_member          # a node cannot pass on another campus's report
    if r.address is a member's address or r.banned_at > now + 60 s:
        log invalid; return 400 invalid
    if now - r.banned_at >= EXPIRY:
        log expired; return 200 expired
    return RECORD(r, source = peer)

LOCAL_BAN(caller_ip, body)                             # POST /local-ban from the ban hook
    if caller_ip != 127.0.0.1:
        log not_member; return 403 not_member
    if body.address is not IPv4 text or is a member's address:
        log invalid; return 400 invalid
    r = (campus = OWN, address = body.address, banned_at = now)
    in the background: LOCAL_BAN_WORK(r)               # changed in Assignment 6: reply first,
    return 202 accepted                                # so fail2ban's hook exits before any banip

LOCAL_BAN_WORK(r)                                      # background thread, one per local ban
    result = RECORD(r, source = own)                   # outcome goes to the event log only
    if result is not not_saved or over_limit:          # includes duplicate: a repeated local ban
        SEND(r) to every other member, in the background   # refreshes banned_at at the peers

RECORD(r, source)                                      # every reply also carries current_reports and k
    # each "log" below writes event local_ban when source = own, otherwise event report
    with LOCK:
        begin transaction
        old = report row (r.address, r.campus)
        if old exists and now - old.banned_at < EXPIRY:
            if r.banned_at > old.banned_at: set old.banned_at = r.banned_at
            commit; log duplicate; return 200 duplicate    # count unchanged (C1)
        if r.campus already has 10,000 current reports:   # provisional cap (Section 8, M2)
            roll back; log over_limit; return 429 over_limit
        insert or replace report row r with received_at = now, source
        n = number of report rows for r.address with now - banned_at < EXPIRY
        b = shared_ban row for r.address
        if n < K:
            commit; log counted; return 200 counted
        if b exists and b.state == applied:
            commit; log already_banned; return 200 already_banned
        set shared_ban(r.address) = ban_pending
        commit                                         # decision saved before fail2ban is touched
        # (test only: with BLOCKLIST_TEST_STOP_AFTER_PENDING=1 the node logs test_stop and exits
        #  here, to reproduce S2; the switch is off unless set)
        if F2B(set shared banip r.address) succeeds:
            log ban
            set shared_ban(r.address) = applied; commit
            log banned; return 200 banned
        log unavailable; return 503 unavailable        # stays ban_pending; EXPIRY_TICK retries
    if a commit fails before ban_pending is committed: # store unreadable or disk full
        roll back; log not_saved
        return 500 not_saved                           # the report is not saved; a peer repeats
    if only the last commit (applied) fails:
        log unavailable; return 503 unavailable        # report and ban_pending are saved and the
                                                       # ban is in place; EXPIRY_TICK sets applied

F2B(command)                                           # every fail2ban-client call
    run fail2ban-client command, waiting at most 5 s; a timeout counts as failure

EXPIRY_TICK()                                          # every second
    with LOCK:
        delete report rows with now - banned_at >= EXPIRY; commit
        jailed = F2B(get shared banned)                # skipped if fail2ban does not answer
        for each shared_ban row b with state applied and b.address not in jailed:
            set b.state = ban_pending; commit; log missing # fail2ban lost the ban (for example a restart)
        for each shared_ban row b, stopping after 10 fail2ban calls:  # the rest wait one second
            n = number of current report rows for b.address
            if n >= K and b.state != applied:
                set b.state = ban_pending; commit      # decision saved before fail2ban is touched
                if F2B(set shared banip b.address) succeeds:
                    log ban; set b.state = applied; commit
            if n < K:
                set b.state = lift_pending; commit
                if F2B(set shared unbanip b.address) succeeds:
                    log lift; delete b; commit         # if it fails, the next tick retries

START()                                                # when the node starts
    read the member list and settings; open blocklist.db
    jailed = F2B(get shared banned)                    # if fail2ban does not answer, retry every
                                                       # second before accepting reports
    with LOCK:
        delete report rows that are no longer current, or whose campus is no longer a member
        for each address with >= K current reports that is not in jailed:
            set shared_ban(address) = ban_pending
        for each address in jailed without >= K current reports:
            set shared_ban(address) = lift_pending     # a row without reports
        commit
    EXPIRY_TICK()                                      # applies the pending changes
    log start; start the HTTP receiver and the timer

SEND(r) to member m                                    # report sender, one thread per member
    repeat up to 4 times (the first attempt and up to 3 repeats):
        reply = POST r to m's /report, waiting at most 2 s
        if a reply arrives and it is not 500 not_saved:
            log send with its outcome; stop
        wait 2 s                                       # about 4 s between attempts
    log send with outcome lost                         # about 14 s after the first attempt if the peer
                                                       # never answers, about 6 s if it refuses at once
                                                       # (T6); recovery after splits is Semester II
```

`RECORD` calls `fail2ban-client` while holding the lock, so a ban and a lift for the same address can never interleave; the cost is that the lock is held for the duration of that call, at most about 5 seconds for one `RECORD` because `F2B` stops waiting then. An expiry-timer pass makes at most 11 fail2ban calls (one listing and up to 10 changes), so if fail2ban hangs, a pass can hold the lock for about a minute and reports wait. T3 measured recovery after fail2ban restarts: C logged the ban 0.11 seconds after fail2ban answered (the test's poll saw it in the jail at 0.29 seconds); a hung fail2ban was not tested. The expiry timer also compares the database with fail2ban every second, so a ban that fail2ban loses (for example when fail2ban restarts) is applied again within about a second of fail2ban answering. `banip` and `unbanip` are fail2ban client commands, and `get <JAIL> banned` returns a jail's banned addresses [11].

**Checked against the code (Assignment 5):** the pseudocode above matches [node/blocklist_node.py](node/blocklist_node.py), with these differences found while building:

- `EXPIRY_TICK` runs on a fixed one-second schedule: the first version slept one second after each pass, so passes drifted later, and the local simulation's lost-ban check caught it.
- `RECORD` and `START` use an explicit `BEGIN IMMEDIATE` … `COMMIT`; each `EXPIRY_TICK` change and `RECORD`'s final `applied` update is one statement committed on its own (rule D7). A database error in the timer is logged as `tick_error`, and the next pass tries again.
- `RECORD` logs the `ban` event when `banip` succeeds, then the report's outcome, so C's log shows `ban` just before `banned` (T1).
- The ban hook and `LOCAL_BAN` waited on each other (Assignment 5). When a campus's own local ban brought the count to k, `RECORD` called `banip` while fail2ban was still running that campus's hook, and the hook was waiting for `RECORD`'s reply. `banip` returned only when the hook gave up at 2 seconds, and `SEND` started after `RECORD` returned. Measured on all 20 benchmark addresses: 2.05–2.17 seconds from the hook's request to B's `local_ban` event, compared with 0.02–0.17 seconds at A, whose count stayed at 1, and one `BrokenPipeError` per address at B. Because `RECORD` holds `LOCK` during `banip`, B's node also handled nothing else during those 2 seconds.

**Fixed in Assignment 6.** The cause was confirmed in fail2ban 1.0.2's code: every action command, in every jail, runs under one module-wide lock (`_cmd_lock` in `fail2ban/server/action.py`), and `set <JAIL> banip` runs the jail's ban actions inside the client's request (`addBannedIP` in `fail2ban/server/actions.py`) [18]. So the shared jail's ban could not start until the `sshd` jail's hook exited. `LOCAL_BAN` now replies `202 accepted` first and runs `RECORD` and `SEND` in `LOCAL_BAN_WORK`, a background thread (pseudocode above). Rerun of the benchmark on December 13: hook request to B's `local_ban` event median 0.150 seconds (was 2.066), hook request to C's ban median 0.273 seconds (was 2.213), and no `BrokenPipeError` (Section 10). `RECORD` itself is unchanged, so the lock and the order of saves are the same as before.

**Normal sequence:** the ordinary case of Section 2, at C (k = 2).

```mermaid
sequenceDiagram
    participant FA as fail2ban at A
    participant A as Node A
    participant B as Node B
    participant C as Node C
    participant DB as C's database
    participant FC as fail2ban at C
    FA->>A: ban hook: POST /local-ban 203.0.113.7
    A->>C: POST /report (A, 203.0.113.7, 09:00)
    C->>DB: save A's report, 1 of 2, commit
    C-->>A: 200 counted
    Note over B,C: 09:20: fail2ban at B bans the same address
    B->>C: POST /report (B, 203.0.113.7, 09:20)
    C->>DB: save B's report, 2 of 2, shared ban ban_pending, commit
    C->>FC: set shared banip 203.0.113.7
    FC-->>C: ok
    C->>DB: shared ban applied, commit
    C-->>B: 200 banned
```

Figure 4. Normal sequence at C. A's report is saved and answered `counted`; B's report brings the count to 2, the decision is saved as `ban_pending` before fail2ban is called, and the reply `banned` comes only after fail2ban confirms the ban. T1 observed this order at C on December 6, 2026: `ban` at 01:44:44.731 UTC, then `banned` at 01:44:44.770, and again on December 13 (Section 10). Since Assignment 6, the ban hook's request at A (first arrow) is answered `202 accepted` before A records the ban; the rest of the figure is unchanged.

**Interrupted sequence: lost reply.** C saves B's report and applies the ban, but its reply never reaches B.

```mermaid
sequenceDiagram
    participant B as Node B
    participant C as Node C
    participant DB as C's database
    participant FC as fail2ban at C
    B->>C: POST /report (B, 203.0.113.7, 09:20)
    C->>DB: save B's report, 2 of 2, ban_pending, commit
    C->>FC: set shared banip 203.0.113.7
    FC-->>C: ok
    C->>DB: shared ban applied, commit
    C--xB: 200 banned (lost)
    Note over B: no reply within 2 s, so wait 2 s and repeat
    B->>C: POST /report (B, 203.0.113.7, 09:20)
    C->>DB: B already has a current report: duplicate, no change
    C-->>B: 200 duplicate
```

Figure 5. Lost reply. B cannot tell whether its first attempt was saved, so it repeats the same report. The repeat finds B's current report and returns `duplicate`: no second report, no second ban. The saved state after the interruption is the same as in the normal sequence.

Walking through the values: before B's report, C holds one row (203.0.113.7, A). B's first attempt adds (203.0.113.7, B) and the shared-ban row `applied`; the repeat finds that row less than 24 hours old, its `banned_at` (09:20) is not later, so nothing changes. If the request itself had been lost, or C had stopped before the commit, nothing would have been saved, and the repeat would be counted as new and return `banned`; either way C ends with two report rows and one ban.

**Overlapping calls:** A's and B's reports reach C at the same moment. The "without the lock" columns show a store with no protection, to explain why the lock is needed; SQLite itself would refuse a second writer, but the count would still be checked outside one decision.

| Step | Without the lock: A's report | Without the lock: B's report | With the lock: A's report | With the lock: B's report |
|---|---|---|---|---|
| 1 | Saves A's row, not yet committed | Saves B's row, not yet committed | Takes the lock; saves A's row; count 1; commits | Waits for the lock |
| 2 | Counts the rows it can see: 1 | Counts the rows it can see: 1 | Replies `counted`; releases the lock | Takes the lock; saves B's row; count 2 |
| 3 | Replies `counted` | Replies `counted`: no ban although 2 campuses reported (F2 fails) | — | `ban_pending`, `banip`, replies `banned` |

The lock makes each `RECORD` call see every earlier saved row, so exactly one of the two calls reaches k and bans. Observed in T2(b) on December 13, 2026: in 20 of 20 runs with A's and B's reports sent at the same instant, C answered one `counted` and one `banned` and logged one `ban`. A campus repeating its own report concurrently is limited by the primary key (D1): the second insert finds the first row and returns `duplicate`, so repeats never raise the count (C1). The expiry timer runs under the same lock, so it cannot lift a ban between a report's save and its `banip`.

**Cost:** each `RECORD` reads at most n rows for one address through the primary key and counts one campus's current reports through the `report_by_campus` index; the expiry timer scans all rows and starts one `fail2ban-client get shared banned` process once a second. Rows are bounded by current reports (at most 10,000 per campus), so a scan stays small. Assignment 4 assumed 0.1 seconds of lock time per ban decision (about 10 per second). Assignment 5 observed about 0.17 seconds for a ban at C (T1: B's report saved at 01:44:44.560, `ban` logged at 01:44:44.731), which suggests about 6 ban decisions per second. While the hook wait applied (Assignment 5), `RECORD` held the lock for about 2.1 seconds, which allowed only about 0.5 decisions per second. After the fix, T7 sent one new address every 2 seconds for 200 seconds (each node made one ban decision per address) and the slowest node banned each address within 0.54 seconds of the second report. That is 0.5 decisions per second per node, not a load test; the maximum rate is still unmeasured.

## 8 Failures and security

**Adverse scenarios:**

| # | Scenario | What may remain saved | What the caller observes | Recovery or response | Test |
|---|---|---|---|---|---|
| S1 | A peer node is unreachable when a report is sent (B's node is stopped while A reports) | A's own report at A; nothing at B | A's report sender gets no reply after 4 attempts and logs `lost` | None in the prototype: B never receives that report, though it can still reach k from other campuses' reports and from its own local bans. A's own fail2ban bans continue (C2). Recovery after a network split is Semester II | **Observed** in T6, December 13, 2026: `lost` for B and C after 4 attempts; A's bans continued |
| S2 | A node stops after saving a decision but before banning or replying (C stops right after committing `ban_pending`) | B's report and the shared-ban row `ban_pending` in C's database; no ban in fail2ban | B gets no reply and repeats; while C is down the repeats fail and the report is logged `lost` at B | When C restarts, `START` finds 2 current reports and no ban in fail2ban, and applies it. A repeat after the restart returns `duplicate` | **Observed** on December 13, 2026 (`lab/run_s2.sh`, a test-only switch stops C at that point): `ban_pending` with A,B saved, no ban; B logged `lost`; after restart `START` applied the ban (logged 0.78 seconds after the restart command); the repeat returned `duplicate` |
| S3 | fail2ban at C is not running when B's report brings the count to k (selected for demonstration) | Both reports and the shared-ban row `ban_pending` | B gets `503 unavailable` and does not need to repeat | The expiry timer retries `banip` every second; once fail2ban runs again, the ban is applied and the row becomes `applied`. Bans that were already `applied` before fail2ban stopped are found missing and applied again the same way. Until then C does not refuse the address, and the event log shows the gap | **Observed:** T3, passed December 6 and again December 13, 2026 |
| S4 | A sender's clock is wrong (more than 60 seconds ahead), or a report arrives after its expiry interval | Nothing new | `400 invalid` or `200 expired` | The operator fixes the sender's clock (chrony); within the 200-millisecond tolerance of Section 2, expiry happens at most that much early or late | **Observed:** the `expired` reply in T4 (December 13, 2026); the `invalid` future time in the local simulation. **Deferred:** a wrong clock on a real second machine |
| S5 | C's database cannot be written (disk full or damaged file) | Nothing new: the transaction is rolled back | `500 not_saved`; a peer node repeats as after no reply. The ban hook does not repeat, so a local ban that gets `not_saved` is not reported, although fail2ban's own ban stands (C2) | The operator frees space or moves the damaged file aside; C then starts empty and lifts its shared bans (Section 6) | Not tested; a test that makes the database unwritable is Semester II milestone 2 (Section 11) |

Table 10. Adverse scenarios. Excluded: the laptop or the whole virtual network failing (every campus fails together; Section 4), permanent loss of all copies of the data, and recovery after network splits (Semester II).

**Selected demonstration (Assignment 5): S3, fail2ban unavailable.** On C, stop fail2ban (`fail2ban-client stop`; planned as `systemctl stop fail2ban`, but the lab containers have no service manager, and both leave fail2ban unable to answer commands). From A's and B's nodes, send reports for 203.0.113.60. Expected: A's report returns `counted`, B's returns `unavailable` (503); C's list command shows the address with A and B and the state `ban_pending`; an SSH attempt from the test machine to C is not refused. Start fail2ban again. Expected: within 2 seconds of fail2ban answering commands, `fail2ban-client get shared banned` on C includes 203.0.113.60, the state is `applied`, and the next SSH attempt is refused. The event log is the evidence. This scenario was chosen because it exercises the `ban_pending` state and the expiry timer's retry, the parts of the recovery design that a normal run never reaches, and it can be repeated exactly. Observed on December 6, 2026: every expected result; C logged the ban 0.11 seconds after fail2ban answered, and the test saw it in the shared jail at 0.29 seconds ([evidence/tests/T3](evidence/tests/T3/README.md); Section 10).

**Misuse cases:** the assets are the ability to make every campus refuse an address (a shared ban) and each campus's own fail2ban protection.

| # | Possible misuse | What may remain saved | What the caller observes | Design response | What remains to verify |
|---|---|---|---|---|---|
| M1 | A machine on the network sends reports pretending to be a campus: a non-member, or a machine faking a member's network address | From a non-member, nothing; from a faked member address, one report row as that campus | Non-member: `403 not_member`, logged (F4). Faked address: the same replies a real member would get | Membership is checked against the member list (D2). A faked campus still adds at most one report per address (D1), so with k = 2 one faker alone cannot cause a shared ban; faking two members' addresses can. Signed reports (Section 5) close this in Semester II | F4 observed in T5 (December 13, 2026); faking a member's address is not tested in the prototype |
| M2 | A member campus (misconfigured or compromised) floods reports or reports a member node's address | Up to 10,000 current reports from that campus (provisional cap); never a report for a member's address | Within the cap, normal replies; beyond it, `429 over_limit`; a member's address, `400 invalid` | Each report from one campus counts once per address (C1), so a flood cannot raise any count above 1 per campus; the cap bounds the database; member addresses are never banned (D4). The operator removes the campus from the member list | C1 observed in T2 (December 13, 2026); the cap is implemented, not tested (milestone 2) |
| M3 | Another program on a campus machine sends false `POST /local-ban` requests | A false `own` report, which is then sent to other members | `202 accepted`, as for a real local ban | Only 127.0.0.1 is accepted, and the prototype machines have no other users. A false local ban is still one campus's report, so it cannot cause a shared ban alone (k = 2). Restricting the hook's channel to one system account is not scheduled; it belongs with signed reports (milestone 3) | Not tested in the prototype |

Table 11. Misuse cases and design responses. Protections marked "not tested" are implemented or designed but not demonstrated.

## 9 Implementation and feasibility

**Status labels used in this document:** **proposed** (designed or a target, not built), **implemented** (in the code, not yet shown by a run), **observed** (shown by a recorded run, with evidence linked), **blocked** (cannot proceed without something outside the project) and **deferred** (moved to Semester II, with the reason). At the end of Semester I nothing is blocked.

**Working path (Assignment 5):** the normal case of Section 2 now runs end to end. Failed logins from 203.0.113.7 at A and then at B are banned by each campus's own fail2ban. Each ban hook passes the address to its node (`POST /local-ban`), and the nodes send reports to the other members. At C the count reaches 2 of 2: C saves `ban_pending`, runs `fail2ban-client set shared banip 203.0.113.7`, saves `applied`, and refuses the address's first SSH connection. This is test T1 (Section 10), which also runs in CI. Run instructions are in [README.md](README.md).

**Change from the plan: containers instead of virtual machines.** Sections 2–4 planned four virtual machines with chrony, so that Q1 and F5 could be timed with each machine's own clock. Assignment 5 runs four Docker containers instead, built from one image ([lab/Dockerfile](lab/Dockerfile)):

- **Why:** this laptop has no hypervisor installed, and the same container lab runs unchanged on GitHub's CI runner.
- **Networks:** two Docker networks. 192.0.2.0/24 carries node traffic, at the member-list addresses of Section 6. 203.0.113.0/24 carries SSH, and the test container adds one address there for each simulated attacker.
- **Cost:** containers share the laptop's clock, so every clock offset is zero. Timings carry no clock uncertainty, but nothing tests clock differences.

This defers the virtual-machine decision rather than reversing it. In Assignment 6, T4 and T7 ran on the shared clock, with that limit stated (Section 10); separate clocks are a Semester II milestone (Section 11).

**Build path and status:**

| Step | What is built | Working check | Status on December 13, 2026 |
|---|---|---|---|
| 1 | The ban hook, `LOCAL_BAN` and `RECORD` without counting, the SQLite database (Section 6) and the event log | A local ban appears as an `own` report row and a `local_ban` event | Done: A's `local_ban` event with outcome `counted` (T1) |
| 2 | `SEND` and `RECEIVE_REPORT` with the member check | B saves A's report and replies `counted` | Done (T1) |
| 3 | Counting, the lock, the ban applier and the `shared` jail with the SSH-only rule | T1 and T2 (F2, C1) | Observed: T1 and T2 passed |
| 4 | `EXPIRY_TICK` and `START` | T4 (F5) with a 60-second lifetime; T3 (S3) | Observed: T3, T4 and S2 (`START`) passed; lost-ban recovery only in the local simulation |
| 5 | The list command (F3), the non-member check (F4) and local bans with the other nodes stopped (C2) | T1's list check, T5, T6 | Observed: list command in T1; T5 and T6 passed |
| 6 | One automated check of the normal case, the baseline run and the Q1 timing measurement | CI; the baseline and benchmark; T7 | Observed: CI, the benchmark against the baseline (run again after the fix) and T7 on one shared clock; separate clocks deferred |

**Current implementation:**

| Status | What |
|---|---|
| Built and run in containers | **Node:** [node/blocklist_node.py](node/blocklist_node.py), with the receiver, decision logic, expiry timer, `START`, sender, ban applier, report store and event log, in Python 3 standard library only.<br>**Around the node:** the ban hook [node/hook.py](node/hook.py), the list command [node/blocklist_list.py](node/blocklist_list.py), the fail2ban configuration with the SSH-only rule ([lab/config](lab/config/jail.local)), and the container lab and test scripts ([lab/](lab/)).<br>T1, T3 and the first benchmark ran at revision `f776fb3` (December 6). Every container test and the second benchmark ran on December 13 at `7b00c1b` plus the Assignment 6 changes, which are committed unchanged in the Assignment 6 commit; [evidence/code-at-run-20261213.sha256](evidence/code-at-run-20261213.sha256) lists the checksum of every file in `node/` and `lab/` as it ran. |
| Built (test tools) | [node/send_report.py](node/send_report.py), which sends one report as a member (T2–T5, S2); the test scripts `lab/run_t1.sh` … `run_t7.sh`, `run_s2.sh`, `run_bench.sh` and `run_all.sh`; the S2 test switch in the node (off unless set); [lab/sim/run_sim.py](lab/sim/run_sim.py), the local simulation below; [evidence/bench/analyze_stall.py](evidence/bench/analyze_stall.py) |
| Reused | fail2ban 1.0.2, OpenSSH, iptables and rsyslog on Debian 12; Docker [16]; GitHub Actions [17] |
| Simulated | Campuses, their network and the attacker: containers on one laptop. In the local simulation, fail2ban itself: a stand-in `fail2ban-client` that keeps the shared jail's list in a file, with no SSH or firewall |
| Incomplete | Separate clocks (T4 and T7 ran on one shared clock); the 10,000-report cap, a disk-full database (S5) and a hung fail2ban are untested |
| Blocked | Nothing at present |
| Deferred | Signed reports, withdrawal, recovery after network splits, and the replay with synthetic legitimate logins (Semester II) |

**Local simulation (simulated, not a substitute for the container tests):** [lab/sim/run_sim.py](lab/sim/run_sim.py) starts the three real nodes on 127.0.0.11–13 with the stand-in `fail2ban-client` and runs 28 checks in under a minute (about 11 seconds on the CI runner in Assignment 5, with 26) without root:

- the T1 logic;
- repeated reports and 20 overlapping pairs (C1, T2);
- every refusal outcome (F4, D2, D4, D5, IPv6, messages over 1 KB);
- `expired`;
- S3;
- 22 lost bans applied again within the 10-per-pass limit;
- the hook returning within 2 seconds with a peer down (C2);
- `lost` after 4 attempts (S1);
- `START`;
- `POST /local-ban` answering `202 accepted`, and the report being recorded after the reply (added in Assignment 6).

It checks the node's decisions, not SSH, the firewall or real fail2ban. It runs first in CI.

**What building changed:**

- **The expiry timer now runs on a fixed one-second schedule.** The first version drifted later with each pass, and the local simulation's lost-ban check caught it (Section 7).
- **Each report leaves from the node's member-list address.** The sender binds that address as its source, so the receiver's member check sees the address the list names.
- **S3 stops fail2ban with `fail2ban-client stop`.** The containers have no service manager, so `systemctl` is not available (Section 8).
- **Two test-tool defects were fixed.** A log counter in the lab scripts printed "0" twice when nothing matched, which failed one debug check before commit 1. The simulation's stand-in fail2ban could be read in the middle of a write, which failed CI run 1 (Section 10).
- **The 2-second wait between the hook and fail2ban was found in the benchmark data** (Assignment 5) and fixed in Assignment 6 by replying to the hook first (Sections 5, 7 and 10).
- **Assignment 6 additions for testing:** each campus container writes its node's process id to `node.pid`, so a test stops only the node and never fail2ban (T6, S2); the node has one test-only switch, `BLOCKLIST_TEST_STOP_AFTER_PENDING`, used only by S2 and off unless set.

**Feasibility experiment:**

- Question: Can a node learn of each local fail2ban ban with its address, and apply a shared ban through fail2ban that blocks SSH without being reported again? Can the node end a shared ban itself, as expiry requires? Every requirement in Section 2 depends on this.
- Procedure: two Docker containers on one laptop, standing in for virtual machines (Debian 12, fail2ban 1.0.2). The `campus` container ran SSH and fail2ban with the two jails of Decision 2 and a stand-in hook that only records its calls; the `attacker` container made failed SSH logins. A script made 7 login attempts in its first two steps (fail2ban banned the attacker after the third failed login), shared-banned a documentation address, removed the local ban, shared-banned the attacker, then lifted that shared ban, checking the hook's record or SSH access at each step. Details: [evidence/feasibility](evidence/feasibility/README.md).
- Evidence: [output.txt](evidence/feasibility/output.txt), from the second run on November 17, 2026, which also printed the SSH and fail2ban logs; the first run's transcript was overwritten.
- Finding: Yes to all three questions. The hook received `ban ip=172.18.0.3 jail=sshd`; shared bans never called the hook; the attacker got `Connection refused` while only the shared ban applied and reached the password check again after it was lifted. Among the unexpected results, two shaped the design. fail2ban counts matching log lines, not login attempts: each failed login wrote 3 or 4 lines to the SSH log, about 2 of which matched fail2ban's filter, so its threshold of 5 was reached within 3 failed logins. The hook also runs when a local ban ends.
- Design consequence: Decision 2 is accepted. The node ignores `unban` calls, because reports end by expiring (F5). The F1 and C2 checks now say "until fail2ban bans it" (Section 2).
- Limits: one run of each step, in containers rather than virtual machines, with fail2ban's all-ports firewall rule rather than the SSH-only rule planned in Decision 2, with one attacker and a user name that does not exist; timing was not measured.

**Run instructions and CI:**

- [README.md](README.md) lists the requirements, the quick simulation (`python3 lab/sim/run_sim.py`), the container runs (`sudo lab/run_all.sh`, about 55 minutes, or one test at a time: `run_t1.sh` … `run_t7.sh`, `run_s2.sh`, `run_bench.sh`), the machine addresses, where the evidence goes, a manual run on one campus, and how to stop and reset. The older experiment still runs with [evidence/feasibility/run.sh](evidence/feasibility/run.sh).
- **CI:** [.github/workflows/blocklist-hirwa.yml](../.github/workflows/blocklist-hirwa.yml) runs on GitHub Actions for each push to this branch that changes this folder or the workflow file, and can also be started by hand. It runs the local simulation, then T1 in containers, with a 15-minute limit, and uploads the T1 evidence. Recorded runs, with logs in [evidence/ci](evidence/ci/README.md):

| CI run | Commit | Result | What it shows |
|---|---|---|---|
| [47718302506](https://github.com/HirwaDivin1/CSC-SP1-Group-6/actions/runs/47718302506), December 6, 2026 | `64e3727` (node, lab and CI) | **Failure**; the run finished 16 seconds after it was created (the job log spans about 9 seconds) | The simulation passed 21 checks, then crashed reading the stand-in fail2ban's file in the middle of a write. This was a test-tool race, not a node defect. T1 was skipped |
| [47730720954](https://github.com/HirwaDivin1/CSC-SP1-Group-6/actions/runs/47730720954), December 6, 2026 | `f776fb3` (the race fixed: write a new file, then rename it) | **Success**; the run finished 75 seconds after it was created (the job log spans about 68 seconds) | Simulation 26 of 26; T1 11 of 11 checks on Ubuntu 24.04 with Docker 28.0.4 |
| [47936125397](https://github.com/HirwaDivin1/CSC-SP1-Group-6/actions/runs/47936125397), December 7, 2026 | `7b00c1b` (Assignment 5 submission) | **Success**; created 22:37:57 UTC, finished 22:39:08 | Simulation 26 of 26; T1 11 of 11 checks |
| [49313033663](https://github.com/HirwaDivin1/CSC-SP1-Group-6/actions/runs/49313033663), December 14, 2026 | `9c7ee55` (Assignment 6 work) | **Success**; created 14:46:25 UTC, finished 14:47:38 | Simulation 28 of 28, including the two `202 accepted` checks; T1 11 of 11 checks with the reply-first code |

The Assignment 6 code ran in CI after it was pushed (run 49313033663 above); this record was added in a second commit, because a commit cannot contain the result of its own CI run.

## 10 Testing and verification

**Status on December 13, 2026:** every planned test (T1–T7) and the S2 recovery scenario ran in the container lab and passed. All of them ran in one session with `sudo lab/run_all.sh` (tests 16:31–16:41 UTC, 117 checks, 0 failed), followed by the benchmark (16:41–17:25). The expected results below were written before any run (Assignment 4; S2's in Table 10) and have not been changed since. Each run's raw files and a README with expected and observed results are under `evidence/tests/<test>/` (links in Table 12).

**Common setup for the container runs** (times are UTC):

- the three campus containers and the test container of Section 4, on one laptop (December 6: Linux 7.2.15, Docker 29.9.2; December 13: Linux 7.3.6, Docker 29.10.1);
- Debian 12, fail2ban 1.0.2 and Python 3.11.2 in every container;
- k = 2, n = 3, a report lifetime of 86,400 seconds (60 seconds in T4) and empty databases;
- one shared clock.

**Code revision:** December 6 runs at `f776fb3`. December 13 runs at `7b00c1b` plus the uncommitted Assignment 6 changes, which are committed unchanged in the Assignment 6 commit; each transcript prints the revision and the number of changed files (11), and [evidence/code-at-run-20261213.sha256](evidence/code-at-run-20261213.sha256) holds the checksum of every file in `node/` and `lab/` as it ran (`sha256sum -c` from this folder checks them). The planned runs on virtual machines with chrony (Section 2) were replaced by this setup; only the clock-offset parts of T4 and T7 depend on that.

| Test | Requirement | Setup and input | Expected result | Observed through | Status |
|---|---|---|---|---|---|
| T1 Normal path | F1, F2, F3 | From the test machine at 203.0.113.7, make failed logins at A until fail2ban bans it, then at B until fail2ban bans it | B and C log A's report as `counted`; after B's ban, C logs `banned`, C's shared jail lists 203.0.113.7, and an SSH attempt from 203.0.113.7 to C is refused before it has tried C; C's list shows the address with A and B; A and B receive no report from C for it | Event logs; `get shared banned`; SSH client output | **Observed:** passed 11 of 11 on December 6 ([evidence](evidence/tests/T1/README.md)), in CI, and again on December 13 after the fix |
| T2 Correctness rule | C1 (and F2 under overlap) | (a) A test command at C sends the same report for 198.51.100.20 three times; then a test account logs in over SSH from 198.51.100.20 at A and at B. (b) Test commands at A and B send reports for a fresh address (203.0.113.80 + run number) to C at the same instant; 20 runs | (a) A and B each reply `counted`, then `duplicate` twice; each holds one row (198.51.100.20, C); no shared ban at A or B; both legitimate logins succeed. (b) In every run, C replies `counted` to one and `banned` to the other, holds two rows and one `applied` row, and logs exactly one `ban` event; never two `counted` | Event logs; database rows; `get shared banned` | **Observed:** passed 48 of 48 on December 13 ([evidence](evidence/tests/T2/README.md)); in (b) the report counted first was A's 14 times and B's 6 |
| T3 Adverse scenario S3 | F2, recovery from S3 | The selected demonstration in Section 8: fail2ban stopped at C, reports for 203.0.113.60 from A and B, then fail2ban started | B's reply `unavailable`; state `ban_pending` and SSH not refused while fail2ban is down; within 2 seconds of fail2ban answering commands, state `applied` and SSH refused | Event log times; list command; SSH client output | **Observed:** passed 8 of 8 on December 6 and again on December 13 ([evidence](evidence/tests/T3/README.md)) |
| T4 Expiry | F5 | Lifetime set to 60 seconds; failed logins from 203.0.113.70 at A until fail2ban bans it, then, 20 seconds after A's ban, at B until fail2ban bans it; then a test command at A sends C a report with a `banned_at` 61 seconds old | C bans the address after B's report and lifts it within 5 seconds after A's report expires; the test machine reaches C's password check again; A's and B's own local bans remain; the old report returns `expired` | Event log times; `get shared banned`; `fail2ban-client status sshd` at A and B | **Observed:** passed 9 of 9 on December 13 ([evidence](evidence/tests/T4/README.md)); C lifted 1.01 s after A's report expired. On one shared clock, so `chronyc` offsets were not recorded |
| T5 Non-member | F4 | The test machine sends a report naming campus A for 203.0.113.99 | Every node replies `not_member` (403), saves nothing and logs it | Event logs; database rows | **Observed:** passed 12 of 12 on December 13 ([evidence](evidence/tests/T5/README.md)) |
| T6 Other nodes down | C2 | (a) Stop the nodes at B and C; make failed logins from 203.0.113.90 at A. (b) Also stop A's own node; make failed logins from 203.0.113.91 at A | (a) fail2ban at A bans the address within its usual threshold; A's existing bans remain; A's sender logs `lost` for B and C after 4 attempts each. (b) fail2ban at A still bans 203.0.113.91, and the hook exits within 2 seconds | fail2ban log at A; A's event log; the hook's exit time | **Observed:** passed 15 of 15 on December 13 ([evidence](evidence/tests/T6/README.md)); `lost` after 4 attempts came about 6 s after the first, because a stopped node refuses at once; hook 0.065 s, timed by running it directly |
| T7 Timing | Q1 | 100 addresses, one new address every 2 seconds; for each, test commands at A and B send the 2 reports | At least 95 of 100 addresses banned at every running node within 5 seconds of the second report being sent, using the uncertainty rule of Section 2 | The test command's own send times; each node's `ban` event times; `chronyc tracking` before and after | **Observed on one shared clock:** 100 of 100 within 5 s on December 13 ([evidence](evidence/tests/T7/README.md)); slowest node median 0.40 s, max 0.54 s. Every offset is 0, so no address was uncertain. Reports sent through the ban hook (`POST /local-ban`) at A and then B, run directly by the test command, not by fail2ban. **Deferred:** separate clocks |
| S2 Adverse scenario S2 (added in Assignment 6) | Recovery from S2 | C's node runs with a test-only switch that stops it right after it commits `ban_pending`; failed logins from 203.0.113.50 at A, then B; restart C without the switch; B repeats its report | The S2 row of Table 10 (written in Assignment 4): `ban_pending` saved with no ban; B logs `lost`; after the restart `START` applies the ban; the repeat returns `duplicate` | Event logs; list command; `get shared banned`; SSH client output | **Observed:** passed 13 of 13 on December 13 ([evidence](evidence/tests/S2/README.md)); ban logged 0.78 s after the restart command, seen in the jail at 1.19 s |

Table 12. Tests, with their status on December 13, 2026. Each test is linked to the requirement it checks; Table 4 lists the tests for each requirement, and Table 14 traces each requirement to its design and evidence.

### Normal test: T1 (observed)

- **Runs:** December 6, 2026 (01:43:58–01:44:47 UTC on December 7) at `f776fb3`, and December 13 (16:31:36–16:32:26 UTC) after the stall fix, by `sudo lab/run_t1.sh`.
- **Expected:** the T1 row of Table 12.
- **Observed (December 6; December 13 gave the same results):**
  - A's fail2ban banned 203.0.113.7 after 3 attempts reached A's password check.
  - B and C answered A's report `counted` within 22 milliseconds.
  - B's fail2ban banned the address after 3 more attempts.
  - C logged `ban` at 01:44:44.731 and replied `banned` with 2 of 2.
  - The next SSH attempt to C got `Connection refused`, and C's SSH log has no line for 203.0.113.7.
  - C's list shows `203.0.113.7  applied  A,B`.
  - A and B received no report from C.
- **What the fix changed:** on December 6, B logged its `local_ban` 2.08 seconds after its hook's request; on December 13, 0.28 seconds, and C's ban followed 0.44 seconds after B's hook request.
- **Raw evidence:** [evidence/tests/T1](evidence/tests/T1/README.md). CI ran the same script on `f776fb3` and passed ([run 47730720954](https://github.com/HirwaDivin1/CSC-SP1-Group-6/actions/runs/47730720954)).

### Selected adverse test: T3, fail2ban unavailable at C (observed)

- **Runs:** December 6, 2026 (01:44:48–01:45:06 UTC on December 7) at `f776fb3`, and December 13 (16:32:27–16:32:43 UTC), by `sudo lab/run_t3.sh`.
- **Setup:** fail2ban stopped at C with `fail2ban-client stop`; test commands inside A and B send C a report for 203.0.113.60.
- **Expected:** the T3 row of Table 12.
- **Caller-visible results:**
  - A received `200 {"outcome": "counted", "current_reports": 1, "k": 2}`.
  - B received `503 {"outcome": "unavailable", "current_reports": 2, "k": 2}`.
  - While fail2ban was down, an SSH attempt from 203.0.113.60 reached C's password check.
  - After fail2ban started, the next attempt got `Connection refused`.
- **Saved state at C:**
  - While fail2ban was down: both report rows, and the shared ban `ban_pending`.
  - After restart (December 6): fail2ban answered at 01:45:02.902; C logged `ban` at 01:45:03.010, 0.11 seconds later, and the test's poll (every 0.05 seconds) saw the address in the shared jail at 0.29 seconds (the limit was 2 seconds). December 13: 0.06 and 0.19 seconds. The state became `applied`.
  - No report arrived after B's, so the expiry timer's retry applied the ban.
- **Raw evidence:** [evidence/tests/T3](evidence/tests/T3/README.md).

### The other tests (observed December 13, 2026)

- **T2, correctness rule (C1):** each of A and B answered C's three identical reports `counted`, `duplicate`, `duplicate` and kept one row; neither banned 198.51.100.20, and the test account logged in from it at both. In 20 runs with A's and B's reports started at the same instant, C answered one `counted` and one `banned` every time, with 2 rows, 1 `applied` row and 1 `ban` event ([evidence](evidence/tests/T2/README.md)).
- **T4, expiry (F5), 60-second lifetime:** C banned after B's report and lifted 1.01 seconds after A's report expired; the test machine reached C's password check again; A's and B's local bans remained; a report 61 seconds old returned `expired` ([evidence](evidence/tests/T4/README.md)).
- **T5, non-member (F4):** all three nodes answered the test machine `403 not_member`, saved no rows and logged the request ([evidence](evidence/tests/T5/README.md)).
- **T6, other nodes down (C2, S1):** with B's and C's nodes stopped, and then A's own node too, A's fail2ban still banned new addresses after 3 attempts, as with every node running, and kept its earlier bans; A logged `lost` for B and C after 4 attempts; the hook exited in 0.065 seconds with no node to answer ([evidence](evidence/tests/T6/README.md)).
- **S2, node stops after saving a decision:** C saved `ban_pending` with A,B and stopped before calling fail2ban; B logged `lost`; on restart `START` applied the ban (logged 0.78 seconds after the restart command) and B's repeat returned `duplicate` ([evidence](evidence/tests/S2/README.md)).
- **T7, timing (Q1):** 100 addresses, one every 2 seconds; every node banned all 100 within 5 seconds of the second report (slowest node: median 0.40, max 0.54 seconds). One shared clock, so Q1's clock rule did not apply; this measures the prototype's sharing speed, not clock tolerance ([evidence](evidence/tests/T7/README.md)).

### Benchmark against the baseline (observed)

- **Method:** the same attack sequence twice, each on a fresh lab, by `sudo lab/run_bench.sh`: first on December 6, 2026 (revision `f776fb3`), again on December 13 after the stall fix.
  - **Workload:** 20 attacker addresses, one at a time. Each makes failed SSH logins at A until A's fail2ban bans it, waits 10 seconds, does the same at B, waits 10 seconds, then tries C until C refuses or bans it.
  - **Baseline:** local bans only, with every node stopped.
  - **k-of-n:** the same sequence with the nodes running (k = 2).
  - **Units:** attempts per address that reach C's password check, counted from C's SSH log; and seconds between event-log times, all on one clock.
- **Raw evidence:** [evidence/bench](evidence/bench/README.md), with `results.csv`, `summary.txt`, the transcript and each mode's logs for both runs, and [stall_after_fix.txt](evidence/bench/stall_after_fix.txt).

| Measure | Baseline: local bans only (20 addresses, both runs) | k-of-n, k = 2, December 6 (20 addresses) | k-of-n, k = 2, December 13, after the fix (20 addresses) |
|---|---|---|---|
| Attempts reaching A's and B's password checks per address | 3 and 3, every time | 3 and 3, every time | 3 and 3, every time |
| **Attempts reaching C's password check per address** | **3 every time (60 in all)** | **0 every time (0 in all)** | **0 every time (0 in all)** |
| How C stopped the address | Its own local ban, 20 of 20 | Shared ban, 20 of 20 | Shared ban, 20 of 20 |
| From B's hook request to B's `local_ban` event | n/a | Median 2.066 s (2.054–2.166) | **Median 0.150 s (0.113–0.221)** |
| From B's `local_ban` event to C's `ban` event | n/a | Median 0.137 s (0.131–0.312) | Median 0.120 s (0.058–0.183) |
| **From B's hook request to C's `ban` event** | n/a | Median 2.213 s (2.189–2.386) | **Median 0.273 s (0.210–0.392)** |
| `BrokenPipeError` at B (replies to a hook that had given up) | n/a | 20 | 0 |
| Addresses without a measured time (unsuccessful) | — | 0 | 0 |

Table 13. Benchmark results (observed). The expectations written in Assignment 4, before any run, were 3 attempts per address in the baseline and 0 with k-of-n; both were observed in both runs.

**What it establishes:** for this workload, sharing stopped every address at C before it reached C's password check, saving 3 attempts per address compared with local bans only. After the fix, C's shared ban was in place about 0.27 seconds after B's fail2ban handed B's ban to the node, well before the attacker reached C 10 seconds later.

**What it does not establish:**

- **Fast attackers:** one who moves to the next campus within about 0.3 seconds (about 2 seconds before the fix) would reach C before the ban.
- **False bans:** there are no legitimate users in this workload (T2(a) checks one legitimate login, not a rate).
- **Real networks or separate clocks:** everything ran on one laptop, with one clock and no network delay.
- **Rates:** one address at a time; neither the benchmark nor T7 is a load test.

**Finding resolved: the 2-second wait at the campus whose own ban completes k.** Found in the December 6 benchmark: B's node logged its `local_ban` 2.05–2.17 seconds after its hook's request, with one `BrokenPipeError` per address, while A, whose count stayed at 1, took 0.02–0.17 seconds. Cause, confirmed in fail2ban 1.0.2's code [18]: fail2ban runs every action command under one lock shared by all jails, and `set shared banip` runs the shared jail's ban action inside the request, so the node's `banip` could not run until B's hook exited, and the hook was waiting for the node. Fix: `POST /local-ban` replies `202 accepted` before recording (Sections 5 and 7). Check: the December 13 benchmark (Table 13) and T1 (0.28 seconds). T7 runs the hook directly from a test command, not from inside fail2ban, so it does not exercise the fix. Local bans were never affected: B refused the attacker after 3 attempts in both runs.

**Requirement-to-evidence traceability:**

| Requirement | Operation (Section 7) | Design decisions and rules | Test and evidence | Status |
|---|---|---|---|---|
| F1 local ban becomes a report | `LOCAL_BAN`, `LOCAL_BAN_WORK`, `SEND` | Decision 2 (hook and `shared` jail); reply first (Section 5) | T1 ([evidence](evidence/tests/T1/README.md)); benchmark | Observed |
| F2 ban at k campuses | `RECEIVE_REPORT`, `RECORD` | Decision 1 (k-of-n at every node); D6, D7; one lock | T1, T2(b), T3, T7, benchmark | Observed |
| F3 list with reporting campuses | list command (Table 7) | Report store (Section 6) | T1 step 3 (`list-C.txt`) | Observed |
| F4 non-members ignored | `RECEIVE_REPORT` member check | D2; M1 | T5 ([evidence](evidence/tests/T5/README.md)) | Observed for honest non-members; a faked member address is **deferred** (signed reports) |
| F5 lift when agreement disappears | `EXPIRY_TICK` | D5, D6; shared jail ban time −1 (Decision 2) | T4 ([evidence](evidence/tests/T4/README.md)) | Observed on one clock and a 60-second lifetime; the 24-hour lifetime and clock differences are **deferred** |
| C1 one campus cannot cause a ban | `RECORD` (duplicate check) | D1 (primary key), D3; one lock | T2 ([evidence](evidence/tests/T2/README.md)) | Observed |
| C2 local bans survive node failures | hook's 2-second limit; `SEND` gives up | Decision 2 (hook always exits 0; SSH-only rule) | T6 ([evidence](evidence/tests/T6/README.md)); S2 | Observed |
| Q1 95 of 100 within 5 s | `LOCAL_BAN`, `RECORD`, `SEND` | Direct sends to every member (one hop, Section 4); one lock per node | T7 ([evidence](evidence/tests/T7/README.md)) | Observed on one shared clock (100 of 100); the clock-offset rule is **deferred** |
| Recovery: S2, S3 | `START`, `EXPIRY_TICK` | Decision saved as `ban_pending` before fail2ban (D7) | S2, T3 | Observed |

Table 14. Requirement-to-evidence traceability (December 13, 2026).

**Still unsupported, and the work needed to support it:**

- **Clock tolerance (Section 2, Q1 and F5):** run T4 and T7 with separate clocks (virtual machines with chrony, or a per-container time offset) and apply Q1's uncertainty rule to the recorded offsets. Semester II milestone 1 (Section 11).
- **Faked member addresses (M1):** signed reports, then a test that sends a correctly formed report with a wrong signature from a member's address. Milestone 3 (Section 11).
- **False bans of legitimate users (Section 2, after Table 4):** the replay with synthetic legitimate logins. Milestone 5 (Section 11).
- **The 10,000-report cap (M2 misuse case), a full or damaged database (S5), a hung fail2ban and a peer that never answers:** small container tests that fill the cap, make the database read-only, pause fail2ban and drop a peer's packets. Milestone 2 (Section 11).
- **Recovery after network splits and withdrawal of a report:** designed only in outline. Milestone 4 (Section 11).

**Failures, limits and corrections:**

| Problem | Effect | Correction or recovery | Check that it worked |
|---|---|---|---|
| The hook and fail2ban waited on each other | About 2 seconds of delay at the campus whose own ban completes k | **Done (Assignment 6):** cause confirmed in fail2ban's code [18]; `POST /local-ban` replies first | Benchmark rerun: hook request to B's `local_ban` median 0.150 s (was 2.066 s), attempts at C still 0 (Table 13) |
| CI run 1 failed: a race in the simulation's stand-in fail2ban | Test tool only | Fixed in `f776fb3` (write a new file, then rename it); CI run 2 passed | The two later recorded CI runs passed (Section 9) |
| T2, T4, T5, T6 and T7 not run in containers (Assignment 5) | C1, F4, F5, C2 and Q1 rested on the local simulation | **Done (Assignment 6):** all run in containers, plus S2 | Table 12 |
| One shared clock | Clock differences are never tested (T4 timing, T7) | **Deferred** to Semester II (milestone 1, Section 11): virtual machines with chrony, or a time-shifting library such as libfaketime | T7's uncertainty rule (Section 2) applied to recorded offsets |
| One run of each test | Rare failures could be missed, as CI run 1 showed for the simulation | T1 runs in CI on every push; T1, T3 and the benchmark have now run twice with the same outcomes | Repeated runs agree |

## 11 Operation maintenance and future work

Everything in this section describes the prototype as built and run in the container lab (implemented and observed), except where a step is marked planned or deferred. It is a local demonstration on one laptop, not a service ready for real campuses.

**Startup** (one campus machine, as [lab/campus-start.sh](lab/campus-start.sh) does in the lab):

1. Copy the same member list and settings file (Section 6) to every campus, changing only `own_campus`.
2. Start logging and the SSH server (`rsyslogd`, `/usr/sbin/sshd`), so fail2ban has an authentication log to read.
3. Start fail2ban with the `sshd` and `shared` jails ([lab/config](lab/config/jail.local)): `fail2ban-client start`. Check with `fail2ban-client ping`, which answers `Server replied: pong`.
4. Start the node: `python3 node/blocklist_node.py --config members.json --db blocklist.db --log events.jsonl`. It waits until fail2ban answers, makes the `shared` jail match the database (`START`), writes a `start` event with k and the lifetime, and then listens on port 8470. The lab script also saves the node's process id in `node.pid`, so the node can be stopped without touching fail2ban.
5. Check: the last line of `events.jsonl` is the `start` event, and `python3 node/blocklist_list.py --db blocklist.db` prints the shared bans (none on a new node).

In the lab, every test script does all of this for three campuses; `sudo KEEP_LAB=1 lab/run_t1.sh` leaves the lab running for manual use (README). On separate machines with their own clocks, chrony would start first (Section 2); this is **deferred** (milestone 1).

**Diagnosis:** read the event log, with one JSON line per event:

- every report and local ban and its outcome (since Assignment 6, the outcome of a local ban appears only here, as a `local_ban` event, because the hook gets `202 accepted` before the ban is recorded);
- every `ban`, `lift` and `missing`;
- every `send`, including `lost`;
- `tick_error` for a database error in the timer.

Then compare `python3 node/blocklist_list.py --db blocklist.db --reports` with `fail2ban-client get shared banned`, and check `fail2ban-client status sshd` for local bans. `ban_pending` in the list means fail2ban has not confirmed the ban yet. A local ban with no `local_ban` event means the hook never reached the node: check that the node is running and listening on port 8470.

**Recovery:**

| Problem | What the operator sees | Recovery | Status |
|---|---|---|---|
| fail2ban stopped or restarted | `unavailable` replies; `ban_pending` in the list; SSH from the address not refused | Start fail2ban (`fail2ban-client start`). Within about a second, the expiry timer applies pending bans and reapplies bans fail2ban lost (`missing` events) | Observed: T3 (ban logged 0.06–0.11 s after fail2ban answered); lost bans only in the local simulation |
| Node stopped or crashed | Peers log `send` with `lost` after 4 attempts; local bans continue | Start the node again; `START` makes fail2ban match the database. Reports sent while it was down are lost (recovery after splits is milestone 4) | Observed: T6 (`lost`, local bans continue) and S2 (`START` applied a saved `ban_pending` decision 0.78 s after the restart command) |
| Database damaged or disk full | `not_saved` (500) replies; `tick_error` events; `local_ban` events with `not_saved` | Free space, or move `blocklist.db` aside and restart; the node starts empty and lifts every shared ban it finds (Section 6) | Implemented, not tested (milestone 2) |
| Member list changed | Reports from a removed campus still in the database | Copy the new file to every campus and restart each node; `START` deletes reports from campuses no longer listed | Implemented, not tested |
| Lab left running, or a clean start wanted | Containers `campus-a`, `campus-b`, `campus-c`, `tester` still present | `sudo docker rm -f campus-a campus-b campus-c tester` and `sudo docker network rm bl-node bl-attack`; every test script also does this before and after it runs | Observed after every run |

**Likely future change: signed reports.** This is the change the design most needs (misuse case M1) and the first one a real deployment would ask for. Each campus signs `campus`, `address` and `banned_at` with its own private key (outline in Section 5). Its effects:

| Affected part | Change | What stays the same |
|---|---|---|
| Components (Table 7) | The report sender signs each report; the report receiver checks the signature against the named campus's public key before the decision logic runs. A small key tool creates a campus key pair | The decision logic, expiry timer, ban applier and list command; `RECORD` is unchanged |
| Interfaces (Section 5) | `POST /report` gains a `signature` field (text, base64). A missing or wrong signature returns `403 not_member`, as an unknown sender does today; the order of checks gains "signature valid" after "well formed". Python's standard library has no public-key signatures, so the node needs one outside package or a shared-secret scheme instead, which would change the standard-library-only constraint (Section 2) | `POST /local-ban` (local, never signed); every other outcome in Table 8 |
| Data (Section 6) | The member list gains a public key per campus; the `report` table may keep the signature so an operator can show who signed a ban (F3) | The primary key (`address`, `campus`) and rules D1–D7 |
| Tests (Section 10) | A new test sends a correctly formed report with a wrong signature from a member's address and expects `403`; T1–T7 rerun with signing on, and T5 unchanged | The expected results of T1–T7 |
| Failure behavior (Section 8) | M1 closes for anyone without a campus's key; a stolen key becomes the new risk, so key replacement needs a procedure | S1–S5 |

**Semester II milestones:**

| # | Milestone | Depends on | Completion criterion |
|---|---|---|---|
| 1 | Separate clocks: run the lab on virtual machines with chrony, or give each container its own clock offset | Nothing new; the existing lab and tests | T4 and T7 rerun with each machine's `chronyc tracking` offset recorded before and after; Q1's uncertainty rule applied; at least 95 of 100 addresses within 5 s, with no address counted as met while uncertain |
| 2 | Test the untested failure paths: the 10,000-report cap, a full or read-only database (S5) and a hung fail2ban | Nothing new | Four container tests with expected results written first: `429 over_limit` past the cap, `500 not_saved` with no partial row, a bounded lock hold while fail2ban hangs, and `lost` after about 14 s when a peer's network drops packets instead of refusing |
| 3 | Signed reports (the change above) | Milestone 2, so the failure paths are known before the interface changes | The wrong-signature test refused with `403`; T1–T7 and the simulation still pass; CI green |
| 4 | Withdrawal of a report and recovery after a network split | Milestone 3: a withdrawal must be signed, or anyone could withdraw a campus's report | A campus withdraws a mistaken report and every node lifts the shared ban within 5 s when fewer than k remain; a node cut off during a ban and reconnected ends with the same shared list as the others |
| 5 | Replay public honeypot data on 3–5 nodes with synthetic legitimate logins, and add the central-hub baseline | Milestones 1 and 3 (trustworthy timing and reports); 4 for the time-to-restore measure | For k = 1, 2 and 3 and for local bans and a hub: attempts stopped, legitimate logins wrongly refused, time until a wrongly banned address can log in again, and message overhead, each reported with its limits |

The first concrete action is milestone 1, because Q1 is the one requirement whose check is only half done.

**Main risks:**

| Risk | Effect | Response |
|---|---|---|
| Reports are unsigned | A machine faking two members' addresses could cause a shared ban (M1) | Isolated Docker networks in the lab; signed reports (milestone 3) |
| The hook no longer learns the outcome of a local ban | A `not_saved` local ban is silent to fail2ban; only the event log shows it | Accepted: fail2ban's own ban stands either way (C2) and the hook never repeated; diagnosis reads the log (above) |
| fail2ban's client commands, hook behavior or command lock change in a later version | Bans not applied or lifted, shared bans reported again, or a new wait between the hook and the node | The lab image installs Debian 12's fail2ban package (1.0.2); T1 in CI and the benchmark's timing detect a change |
| One lock per node, held during `fail2ban-client` calls | Decisions queue under heavy load | T7 met Q1 at one address every 2 s; the maximum rate is not load-tested and no milestone schedules it yet; milestone 5's replay at real attack rates will show whether it is needed |
| Clocks drift beyond the tolerance | Reports expire early or late, or are rejected as `invalid` | Not exercised in the lab (one clock); milestone 1 |
| Member lists edited by hand on every node | Nodes disagree about who is a member | The lab writes all three files from one template ([lab/lib.sh](lab/lib.sh)); separate machines need the same check |
| All machines on one laptop | One failure stops every campus (Section 4) | Accepted for the prototype; not a claim about real campuses |

**Responsible design considerations:**

- **Who can be harmed by a wrong ban:** researchers who share an address (the 198.51.100.20 case) lose SSH access at every campus that applies the ban. k = 2 keeps one campus's mistake local (C1, observed in T2), but a shared ban still applies without any human review. A deployment would need a documented way for a user to ask for access back and an operator command to lift one address; withdrawal (milestone 4) is the first step.
- **Measuring harm honestly:** the evidence so far has attackers only, plus one legitimate login in T2. Claims about protection must not be read as claims about false bans until milestone 5 measures them.
- **Data shared between campuses:** a report names an address in the clear (Section 1, Exclusions). Addresses can identify people, so a deployment would need each campus's agreement on what is shared and how long it is kept; the prototype keeps reports for their lifetime and the event log only for the experiment, with test addresses only.
- **Power over other campuses:** any k members together can ban an address everywhere. Choosing k, and who may join the member list, is a governance decision for the campuses, not a technical default.
- **Use of AI assistance:** disclosed in Section 12; every result in this document comes from a recorded run.

## 12 Revision history and references

| Revision date | Change to my design | Reason and evidence |
|---|---|---|
| November 5, 2026 | Replaced the ransomware tripwire proposal with a distributed SSH blocklist | The instructor found the earlier idea not clearly distributed; the new direction was approved on November 5 |
| November 7, 2026 | First version of Section 1, workflow figure and pilot evidence | Assignment 1 (committed after the November 6 deadline) |
| November 9, 2026 | Corrected the wording of the claims cited to [1] and [3], one sentence of the pilot method, and the progress note length | Rechecked each source against its claim; the progress note limit is 100–150 words |
| November 11, 2026 | Narrowed the six-week contribution to one working path with one normal and one adverse case; moved signed reports, withdrawal, expiry and the honeypot replay to Semester II | Chapter 4 asks for one important operation, a small input set, a normal case and one adverse case in the six weeks |
| November 15, 2026 | Added the initial Section 2 specification (Table 4, inputs and outputs, assumptions, constraints) and the Section 3 draft comparison (Tables 5 and 6). In Section 1: redrew Figure 1 for the k = 2 normal case; removed "signed" from Figure 1, Table 2 and the exclusions; named the test machine, the supporting checks and the Q1 timing measurement in the six-week contribution; shortened the Semester II network-split bullet; stated the three thresholds in Table 3's pilot row; corrected the claim cited to [1]; cited SEPIA [9] in the exclusions; expanded abbreviations. In Section 12: corrected the outside-pool k = 2 wording and updated the next actions of the existing open questions ("revocation" became "withdrawal"); added an open question about a hub that requires k campuses; updated the assistance statement for the Section 2 and 3 drafts; aligned the wording of reference [1] with Section 1; added reference [10] and extended the access dates | Assignment 2; signing moved to Semester II on November 11 |
| November 17, 2026 | Chose k-of-n with no central operator and wrote two decision records (Section 3); added the F5 row to Table 6. Added F5 (report lifetime and expiry, 24 hours, provisional), the definition of a current report and the expiry case to Section 2; reworded the F1 and C2 checks; updated the fail2ban and clock assumptions; set the language and messaging method in the constraints. First Section 4 architecture (Figures 2 and 3) and Section 5 components and `receive_report` contract. Began Section 9 with the minimal path and the feasibility experiment ([evidence/feasibility](evidence/feasibility/README.md)). In Section 1: added expiry to the six-week contribution, removed it from Semester II, and added synthetic legitimate logins to the Semester II replay. In Section 12: updated the open questions, the assistance statement, the supporting media and the access dates; added references [11] and [12] | Assignment 3; the Assignment 1 feedback (November 16) asked what counts as a current report and what happens when agreement disappears; the feasibility experiment of November 17 |
| November 20, 2026 | Section 3: added a "Hub requiring k = 2" column and rows for failure of the deciding party and for setup of a new campus to Table 6, with a note that the two k = 2 columns separate the rule from where it is calculated; pointed the hub row of Table 5 to it; reworded the choice and revised Decision 1's context; marked the hook's 2-second limit in Decision 2 as not yet tested. Section 2: defined local and shared bans and stated that only local bans are reported (also in C1, the F2 check, the Section 4 trace, the ban hook in Table 7 and the `receive_report` input); set a provisional clock tolerance (each machine within 100 milliseconds of a common source, recorded with `chronyc tracking`); made Q1 treat results near the 5-second limit as uncertain, measured again or counted as misses; added local bans to the F5 check; stated the six-week targets for wrong and missed bans; pointed the Table 4 references to the design. Section 1: added F3 to the supporting checks. Sections 4 and 5: the report receiver serves the hook's `POST /local-ban` (Figure 3 redrawn); stated that a report is lost if its receiver stays unreachable after the retries; noted the 100-millisecond assumption among open items; named the report lifetime as the expiry interval and gave the signing outline its own paragraph, stating which fields are signed | Assignment 2 feedback (November 19) asked how a shared ban differs from an independent detection, for a clock tolerance in Q1, and for a hub with the same k = 2 rule; the Assignment 1 feedback asked for a false-ban or convergence target |
| November 21, 2026 | Section 12: added the response to feedback table and the list of unresolved items; updated the commit deadline in the header | The Assignment 3 rubric on Brightspace asks for a response record for earlier feedback and an explanation of unresolved items; the deadline moved to November 22 |
| November 29, 2026 | Wrote Section 6 (records in SQLite with fields, example values, relationships, rules D1–D7, ownership, persistence and retention), Section 7 (pseudocode for `RECEIVE_REPORT`, `LOCAL_BAN`, `RECORD`, `EXPIRY_TICK`, `START` and `SEND`; normal and lost-reply sequences as Figures 4 and 5; overlapping calls and cost), Section 8 (adverse scenarios S1–S5, misuse cases M1–M3, S3 selected for demonstration), Section 10 (tests T1–T7, baseline and measurement method) and a Section 11 draft (startup, diagnosis, risks, signed reports as the likely change). Section 5: resolved the open items, added `not_saved` and `over_limit` to Table 8 and pointed the report store to Section 6. Section 4: saved state and restart behavior. Section 9: the build path now has dependencies and checks. Section 2: Table 4 links each requirement to its tests. Section 12: updated the response record, unresolved items and open questions (virtual machines chosen over containers) and gave the response record the template's columns with sources and dates; marked the old ransomware proposal file as retired; added references [13]–[15] | Assignment 4; the Section 5 open items from Assignment 3 |
| December 7, 2026 | Built the working path and recorded evidence. Section 9: the working path, a build table with status, a built, reused, simulated, incomplete, blocked and deferred table, the local simulation, what building changed, run instructions ([README.md](README.md)) and two recorded CI runs (one failure, one success). Section 10: a status column in Table 12, T1 and T3 observed with evidence, the benchmark against the baseline (Table 13), the 2-second wait between the hook and fail2ban, and a correction plan. Section 11: startup, diagnosis and recovery steps taken from the commands that worked, and updated risks. Sections 4–8 reconciled with the code: containers instead of virtual machines (Section 4 tables and Figure 3 label), the `not_member` case for an unknown campus, the retry budget corrected from about 16 to about 14 seconds, event fields, explicit transactions (D7), the fixed-schedule timer, `fail2ban-client stop` for S3, and observed results noted in Sections 7 and 8. Sections 1–3: test status in Table 4, assumptions observed in the lab, and Decision 2's SSH-only rule and hook limit. Section 12: this row, the response record's status, the container open question, unresolved items, the assistance statement and references [16] and [17]; the response table is now Table 14 | Assignment 5; this laptop has no hypervisor, so the planned virtual machines were replaced by containers, which also run in CI |
| December 13, 2026 | Resolved the main prototype issue and finished the design. Confirmed in fail2ban 1.0.2's code why `banip` waited for the hook, and changed `POST /local-ban` to reply `202 accepted` before recording (Sections 3, 5, 7; Table 8 note; pseudocode `LOCAL_BAN_WORK`). Ran T2, T4, T5, T6, T7 and S2 in containers for the first time and T1, T3 and the benchmark again (Section 10: Table 12 statuses, results of every test, Table 13 with a column after the fix, new Table 14 tracing requirements to operations, decisions and evidence, and the requirements still unsupported). Section 11: removed the draft note; recovery statuses from the runs; the signed-reports change analysed for components, interfaces, data, tests and failure behavior; five Semester II milestones with dependencies and completion criteria; updated risks; responsible design considerations. Sections 1–4, 8 and 9: status labels and a key for them (Section 9), observed statuses in Tables 4, 10, 11 and the build tables, the local simulation's 28 checks, the test-only S2 switch, and containers kept for Assignment 6 with separate clocks deferred. Section 12: this row, Table 15 (renumbered), unresolved items, open questions, the assistance statement, reference [18] and the evidence list | Assignment 6; the Assignment 5 benchmark finding; T7 ran on one shared clock by decision (December 11), with separate clocks deferred to Semester II |
| December 14, 2026 | Progress note. Recorded CI run 49313033663 on the Assignment 6 commit `9c7ee55` (Section 9; [evidence/ci](evidence/ci/README.md)). |

**Response to feedback:** Assignment 3, 4 and 5 feedback had not been posted when Brightspace was checked on December 13, so this record covers the Assignment 1 and 2 feedback. There was no peer review on November 16 or November 23 (the instructor waived it both weeks), and no written peer feedback in later weeks.

| Feedback source and date | Feedback or issue | Response and revised section | Status and remaining action |
|---|---|---|---|
| Instructor, Assignment 1 grade, November 16, 2026 | Give a specific false-ban or convergence target | Six-week targets: no shared ban caused by one campus's reports (C1), and no more than 5 of 100 addresses reported by k campuses left unbanned or late (Q1). Section 2, after Table 4 | Addressed; C1 observed in T2 and the delay part of Q1 observed in T7 (December 13, on one clock). False bans of legitimate users are still unmeasured (milestone 5) |
| Instructor, Assignment 1 grade, November 16, 2026 | Define a distinct, current report | A report counts for one expiry interval after its ban time; each campus counts once per address. Section 2 definitions, F5 and C1; Section 5 (`duplicate`, `expired`); rule D1 in Section 6 | Addressed |
| Instructor, Assignment 1 grade, November 16, 2026 | What happens when agreement disappears | Expiry added back to the six-week build: when fewer than k current reports remain, every node lifts the shared ban. Section 1; F5 in Section 2; `EXPIRY_TICK` in Section 7 | Addressed for expiry; withdrawal deferred to Semester II |
| Instructor, Assignment 1 grade, November 16, 2026 | How stale or malicious reports affect the decision | Old reports return `expired`; non-members `not_member`; future times and member addresses `invalid`. Section 5, Table 8; Section 8, S4, M1 and M2 | Partial: a member faking another member's address stays possible until signing (Semester II) |
| Instructor, Assignment 1 grade, November 16, 2026 | How reports are signed, how long they stay valid, how many sites must agree | k = 2 of n = 3; a provisional 24-hour expiry interval; a signing outline. Sections 2 and 5 | Partial: signing outlined, built in Semester II |
| Instructor, Assignment 1 grade, November 16, 2026 | Add synthetic legitimate logins from 198.51.100.20 and measure false bans | Added to the Semester II replay, kept separate from the attack-only results. Section 1, Semester II scope; open questions below | Partial: T2(a) observed one legitimate login from 198.51.100.20 succeeding at A and B after C's mistaken reports (December 13). Measuring false bans and time to restore access is deferred to the Semester II replay (milestone 5) |
| Instructor, Assignment 2 grade, November 19, 2026 | Say how a local detection differs from a shared ban; suggested an origin-type field | Defined local ban (detection) and shared ban (enforcement); only local bans are reported or count toward k; the `shared` jail has no hook. Section 2 definitions and C1; Section 4 trace; Section 5 (Origin); rule D3 | Addressed by an alternative: the origin field was not adopted, because only one kind of report exists and the receiver checks that the named campus matches the sender |
| Instructor, Assignment 2 grade, November 19, 2026 | Define the clock error allowed in the Q1 timing check | Each machine within 100 milliseconds of a common source (chrony), offsets recorded with `chronyc tracking`; results within the sum of the two largest offsets of 5 seconds are measured again or counted as misses. Section 2, Q1 and Assumptions; T7 | Addressed for the design. Partial in practice: T7 ran on December 13 on one shared clock (100 of 100 within 5 s), where every offset is 0, so the rule was not exercised. Deferred to Semester II milestone 1 (separate clocks); the tolerance between real campuses is open |
| Instructor, Assignment 2 grade, November 19, 2026 | Compare a hub that also requires k = 2 | Added a "Hub requiring k = 2" column and rows for failure of the deciding party and setup of a new campus. Section 3, Table 6 and Decision 1 | Addressed |
| Instructor, Assignment 2 grade, November 19, 2026 | Call reconnection future work | Recovery after network splits is listed as Semester II; a report whose receiver stays unreachable after the retries is lost. Section 1, Semester II scope; Section 5, Table 8; S1 in Section 8 | Addressed |

Table 15. Response to feedback.

**Unresolved items:**

- How many legitimate users a mistaken shared ban locks out, and for how long, is not measured; the pilot has only attackers. It needs the synthetic legitimate logins in the Semester II replay.
- Reports are not signed in the six-week prototype, so a member that fakes other members' network addresses could reach k alone (Section 2, Constraints). Signing is built in Semester II.
- Withdrawal of a mistaken report and recovery after network splits are Semester II work; until then a mistaken report counts until it expires.
- The allowed clock difference between real campuses is still open; the prototype assumes 100 milliseconds per machine (Section 2).
- The 24-hour expiry interval and the retry values are provisional. T4 observed expiry with a 60-second lifetime, and T6 and S2 the retries against a stopped node; a peer that never answers and the 10,000-report cap are untested (milestone 2).
- Separate clocks are not exercised: the lab runs containers that share one clock, so Q1's clock rule and expiry under clock differences are deferred (milestone 1).
- Resolved in Assignment 6: the 2-second wait between the hook and fail2ban (Section 10).

| Open question | Why it matters | Next action |
|---|---|---|
| Does k-of-n agreement keep enough of the benefit of sharing? | In the pilot, k = 2 kept roughly a third to a half of the k = 1 benefit on all nodes, and about a tenth to a fifth on the 5 nodes outside the main pool | Compared in Section 3 (Table 6); repeat the replay with expiry and withdrawal in Semester II |
| Would a hub that also requires k campuses give the same safety with less effort? | If so, the difference from my approach is only who does the counting and who must be trusted | Answered for the prototype in Section 3, Decision 1: k-of-n removes the single trusted operator; revisit if campuses would accept one |
| Is 24 hours a sensible report lifetime? | Too short and attackers that move slowly are forgotten; too long and a mistaken report keeps counting | Provisional (Section 2); compare lifetimes in the Semester II replay |
| Should the prototype run in containers instead of virtual machines? | The feasibility experiment used containers, which are lighter and easier to run in an automated check | Assignment 4 chose virtual machines, because containers share the host's clock and the Q1 and F5 checks need each machine's own clock offset (Section 2). Assignments 5 and 6 use containers, because this laptop has no hypervisor installed and the same lab runs in CI (Section 9). Decided December 11: run T4 and T7 on the one clock with the limit stated, and add separate clocks in Semester II (milestone 1), through a per-container time offset or virtual machines |
| Is honeypot data a fair stand-in for campus SSH traffic? | The pilot has only attackers, so it cannot show how many legitimate users a wrong ban affects | Not resolved yet; add synthetic legitimate logins from the shared address in Table 2 to the Semester II replay and report them separately from the attack-only results |

**Assistance and reuse:**

I used an AI assistant (Claude) to help find and check sources, to write the pilot analysis scripts in [evidence/pilot](evidence/pilot/README.md), to draft the tables, Figures 1–5, Sections 2–11 and the text of this section, and to write the feasibility experiment files in [evidence/feasibility](evidence/feasibility/README.md), which I ran myself; I reviewed and edited all of it. Choosing Python, running the experiment for real, adding expiry to the six-week build, choosing SQLite for the report store and choosing the fail2ban-unavailable scenario for the demonstration were my decisions. For Assignment 5, the assistant also wrote the node, the ban hook, the list and test commands, the container lab and test scripts, the local simulation, the CI workflow and the evidence READMEs, all at my direction. I ran T1, T3 and the benchmark myself on my laptop. Running Assignment 5 in containers, keeping the failed CI run on record, and adding a fix commit were my decisions. For Assignment 6, the assistant read fail2ban's code to confirm the cause of the 2-second wait, wrote the fix, the S2 test switch, the scripts for T2, T4–T7 and S2, the evidence READMEs, and drafted the revised Sections 1–12; I ran every test and the benchmark with `sudo lab/run_all.sh` on December 13. Fixing the wait by having the node reply first, and running T7 on one shared clock with separate clocks deferred, were my decisions. The project choice, scope and open questions are my own and were approved by the instructor. The pilot reuses the CyberLab honeynet dataset under the Creative Commons Attribution 4.0 (CC BY 4.0) license [4]. The prototype reuses fail2ban [8] as the local detector, and Docker [16] and GitHub Actions [17] to run the lab and the CI check.

### References

All sources accessed November 4 to December 13, 2026. Pilot data: CyberLab dataset version 1.0, daily files February 10–15, 2020.

1. National Science Foundation, "CICI: TCR: Cyber Threat Triage and Investigation for Scientific Institutions via Adaptive Deployable Provenance Analysis and Agentic AI-Based Threat Intelligence," award 2613277, Arizona State University, 2026. Supports: scientific institutions face advanced cyber attacks with limited cybersecurity expertise and resources. <https://www.nsf.gov/awardsearch/show-award?AWD_ID=2613277>
2. EGI CSIRT, "Attacks on multiple HPC sites," 2020. Supports: attackers hopped between HPC sites using compromised SSH credentials. <https://csirt.egi.eu/attacks-on-multiple-hpc-sites/>
3. M. Javed and V. Paxson, "Detecting Stealthy, Distributed SSH Brute-Forcing," ACM CCS 2013. Supports: distributed SSH password guessing is real and hard to detect per source; existing detection approach. <https://www.icir.org/vern/papers/dist-ssh-det.ccs13.pdf>
4. CyberLab honeynet dataset, Zenodo record 3687527, CC BY 4.0. Data for the pilot replay. <https://zenodo.org/records/3687527>
5. NYSERNet, "Membership." Supports: CUNY is a member. <https://nysernet.org/membership>
6. CUNY HPCC, "How to Login." Page last edited January 3, 2025. Supports: users off the CSI campus log in with a password through the `chizen.csi.cuny.edu` gateway, and the HPC systems accept connections only from the CSI campus. Accessed November 4, 2026; the site was unreachable on November 5, when the archived copy of October 10, 2025 was checked instead. <https://wiki.csi.cuny.edu/cunyhpc/index.php/How_to_Login> (archived: <https://web.archive.org/web/20251010024427/https://wiki.csi.cuny.edu/cunyhpc/index.php/How_to_Login>)
7. CrowdSec, "The CrowdSec Data." Existing approach: shared blocklist with central consensus and defenses against false positives and poisoning. <https://crowdsec.net/our-data>
8. fail2ban. Existing local detector, reused in this project. <https://github.com/fail2ban/fail2ban>
9. M. Burkhart et al., "SEPIA: Privacy-Preserving Aggregation of Multi-Domain Network Events and Statistics," USENIX Security 2010. Related work on correlating events across organizations privately. <https://static.usenix.org/events/sec10/tech/full_papers/Burkhart.pdf>
10. fail2ban, `config/action.d/dummy.conf` (example action file), accessed November 13, 2026. Supports: an action's `actionban` command runs on each ban and receives the banned address as `<ip>`, which is how a node can learn of local bans. <https://github.com/fail2ban/fail2ban/blob/master/config/action.d/dummy.conf>
11. fail2ban 1.0.2, `fail2ban/protocol.py` (list of client commands), accessed November 17, 2026. Supports: `fail2ban-client set <JAIL> banip <IP>` and `unbanip` ban and unban an address in a jail by hand, which is how a node applies and lifts shared bans; `get <JAIL> banned` returns a jail's banned addresses, which the node compares with its store after a restart. <https://github.com/fail2ban/fail2ban/blob/1.0.2/fail2ban/protocol.py>
12. fail2ban 1.0.2, `fail2ban/server/ticket.py`, accessed November 17, 2026. Supports: a ban time of −1 is treated as permanent, so bans in the shared jail end only when the node lifts them. <https://github.com/fail2ban/fail2ban/blob/1.0.2/fail2ban/server/ticket.py>
13. SQLite, "Atomic Commit In SQLite," accessed November 29, 2026. Supports: the changes in one transaction are saved all together or not at all, so a node's decision is never half saved. <https://www.sqlite.org/atomiccommit.html>
14. Python Software Foundation, "sqlite3: DB-API 2.0 interface for SQLite databases," accessed November 29, 2026. Supports: SQLite is part of Python's standard library; a connection opened with `isolation_level=None` is in autocommit mode, so the program starts and ends each transaction itself (`BEGIN` … `COMMIT` or `ROLLBACK`). <https://docs.python.org/3/library/sqlite3.html>
15. SQLite, "CREATE TABLE," accessed November 29, 2026. Supports: each row of a table with a primary key must have a unique primary key value, which enforces one report per campus per address. <https://www.sqlite.org/lang_createtable.html>
16. Docker, "Running containers" (`docker run` reference), accessed December 6, 2026. Supports: a container needs added capabilities for network-related operations, such as `NET_ADMIN` (`--cap-add=NET_ADMIN`). The lab grants `NET_ADMIN` and `NET_RAW` so fail2ban can change firewall rules inside each campus container; that firewall rules need them is my inference from the page, confirmed by the lab working. <https://docs.docker.com/engine/containers/run/>
17. GitHub, "Workflow syntax for GitHub Actions," accessed December 6, 2026. Supports: a workflow can run only on pushes to given branches that change given paths, and `timeout-minutes` bounds a job or step, which keeps the CI check to this branch and folder and limits its time. <https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax>
18. fail2ban 1.0.2, `fail2ban/server/action.py` and `fail2ban/server/actions.py`, accessed December 13, 2026. Supports: every action command runs under one module-wide lock (`_cmd_lock`, taken in `CommandAction.executeCmd`), and `set <JAIL> banip` runs the jail's ban actions inside the request (`Actions.addBannedIP` calls `__checkBan`), which is why the node's `banip` waited for the ban hook. <https://github.com/fail2ban/fail2ban/blob/1.0.2/fail2ban/server/action.py>, <https://github.com/fail2ban/fail2ban/blob/1.0.2/fail2ban/server/actions.py>

### Supporting media and evidence

- [assets/blocklist_workflow.png](assets/blocklist_workflow.png): Figure 1, the proposed workflow; source in [assets/blocklist_workflow.dot](assets/blocklist_workflow.dot).
- [evidence/pilot/README.md](evidence/pilot/README.md): pilot replay method, results, limits and run instructions; scripts and raw output in the same folder.
- [assets/context.png](assets/context.png) and [assets/architecture.png](assets/architecture.png): Figures 2 and 3; sources in [assets/context.dot](assets/context.dot) and [assets/architecture.dot](assets/architecture.dot).
- [evidence/feasibility/README.md](evidence/feasibility/README.md): feasibility experiment question, setup, findings and limits; configuration, scripts and [output.txt](evidence/feasibility/output.txt) in the same folder.
- Figures 4 and 5 (Section 7) are Mermaid sequence diagrams written in DESIGN.md itself; GitHub draws them when the file is viewed.
- [README.md](README.md): run instructions for the prototype; code in [node/](node/) and [lab/](lab/).
- [evidence/tests/T1](evidence/tests/T1/README.md) and [evidence/tests/T3](evidence/tests/T3/README.md): the normal and adverse test runs of December 6 and 13, 2026, with raw logs.
- [T2](evidence/tests/T2/README.md), [T4](evidence/tests/T4/README.md), [T5](evidence/tests/T5/README.md), [T6](evidence/tests/T6/README.md), [T7](evidence/tests/T7/README.md) and [S2](evidence/tests/S2/README.md): the December 13 runs, each with expected and observed results and raw logs; [code-at-run-20261213.sha256](evidence/code-at-run-20261213.sha256): checksums of the code they ran.
- [evidence/bench](evidence/bench/README.md): the benchmark against the baseline, run before and after the fix, with raw results, [analyze_stall.py](evidence/bench/analyze_stall.py) and [stall_after_fix.txt](evidence/bench/stall_after_fix.txt).
- [evidence/ci](evidence/ci/README.md): the recorded CI runs and their logs.

### Final document check

- [ ] Terms and examples make the project understandable to a beginner.
- [ ] All twelve sections contain project-specific content.
- [ ] Requirements connect to design and tests.
- [ ] Architecture, components, data, and algorithms agree.
- [ ] Targets and plans are separate from observations.
- [ ] Tables, images, pseudocode, references, and evidence links render correctly.
- [ ] Images have alternative text, captions, and readable labels.
- [ ] Run instructions and evidence support reproduction.
- [ ] I am prepared to present my work and orally review the same selected group mate.
- [ ] Remaining work and maintenance needs are explicit.
- [ ] Instructional placeholders are removed from the final submission.
