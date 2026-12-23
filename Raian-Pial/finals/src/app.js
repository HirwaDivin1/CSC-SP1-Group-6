"use strict";
const byId = id => document.getElementById(id);
const put = (id, text) => { byId(id).textContent = text; };
function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}
function clearRecord() {
  selected = null;
  put("get", "");
  put("record", "Submit a job or look up its ID.");
  for (const key of ["count", "sum", "mean"]) put(key, "–");
}
function notify(message, kind = "ok") {
  put("reply", message);
  byId("reply").className = kind;
}
async function api(path, data) {
  const res = await fetch(path, data === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
  });
  return [res.status, await res.json()];
}
let current, selected, working = false, serial = 0, previous = "";
function lane(s, name) {
  const queue = s.queues[name];
  const box = element("div", "", "lane");
  const head = element("div", "", "bar");
  head.append(element("h3", "Service " + name), element("span", queue.length + " / 8 waiting"));
  const slots = element("div", "", "slots");
  for (let i = 0; i < 8; ++i) {
    const slot = element("div", queue[i] ?? "", queue[i] ? "slot full" : "slot");
    slot.title = queue[i] ?? "Free";
    slots.append(slot);
  }
  const workers = element("div", "", "workers");
  for (const [worker, service] of Object.entries(s.workers)) {
    if (service === name) workers.append(element("span", worker + " · " + (s.busy[worker] ?? "Idle")));
  }
  box.append(head, slots, workers);
  return box;
}
function eventLine(e) {
  const j = e.job_id, w = e.worker, s = e.service;
  const message = {
    accepted: j + " accepted by Service " + s,
    transfer: w + " moved from " + (s === "A" ? "B" : "A") + " to " + s,
    start: w + " started " + j + " at Service " + s,
    complete: w + " completed " + j + " at Service " + s,
    duplicate: j + " declined · duplicate ID (409)",
    capacity: j + " declined · queues full (429)",
    invalid: "Invalid input (400)"
  }[e.event];
  const line = element("div", "", "event");
  line.append(element("time", (e.ms / 1000).toFixed(3) + " s"), element("div", message));
  return line;
}
function controls() {
  const s = current;
  const n = s ? s.queues.A.length + s.queues.B.length : 0;
  for (const name of ["lookup", "submit", "toggle", "fill", "race"]) {
    byId(name).disabled = working || !s;
  }
  if (!s) return;
  const running = Object.values(s.busy).filter(Boolean).length;
  byId("fill").disabled = working || !s.paused || n !== 0 || running > 0;
  byId("race").disabled = working || !s.paused || n !== 15 || running > 0;
  put("hint", n === 16 ? "Both queues are full. Resume workers to process the jobs." :
    !s.paused ? "Pause workers once the queues are empty to set up the test." :
    running ? "Waiting for active jobs to finish." :
    n === 15 ? "One slot remains. Send two requests at the same time." :
    n ? "Resume workers to finish the waiting jobs first." :
    "Fill 15 of the 16 slots, then send two requests together.");
}
function show(s) {
  current = s;
  const signature = JSON.stringify(s);
  if (signature !== previous) {
    previous = signature;
    const n = s.queues.A.length + s.queues.B.length;
    const running = Object.values(s.busy).filter(Boolean).length;
    put("summary", n + " waiting  ·  " + running + " running  ·  " + s.completed + " completed");
    put("policy", s.policy === "coordinated" ? "Coordinated routing" : "Fixed round-robin");
    put("mode", s.paused ? "Claims paused" : "Claims active");
    byId("mode").className = s.paused ? "warn" : "ok";
    put("toggle", s.paused ? "Resume workers" : "Pause workers");
    put("remaining", (16 - n) + " free " + (n === 15 ? "slot" : "slots"));
    byId("queues").replaceChildren(lane(s, "A"), lane(s, "B"));
    if (s.events.length) {
      byId("log").replaceChildren(...s.events.slice().reverse().map(eventLine));
      byId("log").scrollTop = 0;
    }
  }
  put("live", "Local · online");
  byId("live").className = "badge";
  controls();
}
async function lookup(id) {
  const path = (id === "." || id === ".." ? "/lookup?id=" : "/jobs/") + encodeURIComponent(id);
  const [status, job] = await api(path);
  if (id !== selected) return;
  if (byId("reply").textContent.startsWith("Looking up")) notify("Lookup · " + id, "");
  put("get", "GET · HTTP " + status);
  put("record", status === 404 ? id + " · No record found" :
    [id, job.status, job.service && "Service " + job.service, job.worker].filter(Boolean).join(" · "));
  for (const key of ["count", "sum", "mean"]) put(key, job.result?.[key] ?? "–");
  if (job.status === "completed" || status === 404 || job.status === "rejected-capacity") selected = null;
}
async function refresh() {
  const token = ++serial;
  const [, state] = await api("/state");
  if (serial !== token) return;
  show(state);
  if (selected) await lookup(selected);
}
function offline() {
  current = null;
  controls();
  put("live", "Disconnected");
  byId("live").className = "warn";
}
async function action(fn) {
  if (working) return;
  working = true;
  serial++;
  controls();
  try {
    await fn();
    await refresh();
  } catch (err) {
    notify("Check the coordinator connection and look up the job ID.", "warn");
    offline();
  } finally {
    working = false;
    controls();
  }
}
byId("form").onsubmit = e => {
  e.preventDefault();
  action(async () => {
    clearRecord();
    const job_id = byId("jid").value;
    let values;
    try { values = JSON.parse(byId("values").value); }
    catch { notify("Use a list with brackets, such as [2, 4, 6].", "warn"); return; }
    const [status, job] = await api("/jobs", {job_id, values});
    if (status === 400) {
      notify("HTTP 400 · Use an ID and 1–100,000 integers from −1000 to 1000.", "warn");
      return;
    }
    selected = job_id;
    if (status === 202) notify("HTTP 202 · " + job_id + " accepted at Service " + job.service);
    else if (status === 409) notify("HTTP 409 · Duplicate ID. Original record kept.", "warn");
    else notify("HTTP 429 · Queues full. Retry later with a new ID.", "warn");
  });
};
byId("lookup").onclick = () => action(async () => {
  clearRecord();
  selected = byId("jid").value;
  if (selected) notify("Looking up the stored record for " + selected + ".", "");
  if (!selected) notify("Enter a job ID to look up.", "warn");
});
byId("toggle").onclick = () => action(() => api(current.paused ? "/resume" : "/pause", {}));
let seed = 0;
byId("fill").onclick = () => action(async () => {
  byId("raceResult").replaceChildren();
  for (let i = 0; i < 15;) {
    const id = "Q" + String(++seed).padStart(2, "0");
    const [status] = await api("/jobs", {job_id: id, values: [i, 1, 2]});
    if (status === 409) continue;
    if (status !== 202) break;
    ++i;
  }
});
byId("race").onclick = () => action(async () => {
  const [code, data] = await api("/race", {});
  if (code !== 200) { put("raceResult", "Check the number of free slots."); return; }
  byId("raceResult").replaceChildren(...data.replies.map(([status, job]) =>
    element("span", job.job_id + " · HTTP " + status + (job.service ? " · " + job.service : " · Full"),
            status === 202 ? "ok" : "warn")));
});
async function poll() {
  if (!working) {
    try { await refresh(); } catch { offline(); }
  }
  setTimeout(poll, 450);
}
poll();
