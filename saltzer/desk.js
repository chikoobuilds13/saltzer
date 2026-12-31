"use strict";
const byId = id => document.getElementById(id);
let token = location.hash.slice(1);
window.history.replaceState(null, "", "/");
let role;
let mode = "pending", selected, epoch = 0;
const stamp = t => new Date(t * 1000).toLocaleString([], {month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"});
function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function group(cls, ...children) {
  const el = node("div", undefined, cls);
  el.append(...children);
  return el;
}
function message(text) { byId("notice").textContent = text; }
function lock() {
  epoch++;
  token = "";
  selected = undefined;
  byId("list").replaceChildren();
  byId("detail").replaceChildren();
  byId("desk").hidden = byId("lock").hidden = true;
  byId("login").hidden = false;
  message("");
}
async function api(path, decision) {
  const response = await fetch(path, {
    headers: {Authorization:"Bearer "+token, "Content-Type":"application/json"},
    method: decision ? "POST" : "GET",
    body: decision ? JSON.stringify({decision}) : undefined
  });
  if (response.status === 403) { lock(); throw Error("Check your reviewer key."); }
  if (!response.ok) throw Error("Unable to verify the request. Refresh before retrying.");
  return response.json();
}
async function show(row) {
  const current = ++epoch;
  const panel = byId("detail");
  panel.replaceChildren(node("p","Checking request…"));
  selected = row.id;
  for (const el of byId("list").children) el.classList.toggle("selected", el.dataset.id === selected);
  try {
    const r = await api("/requests/"+row.id);
    if (current !== epoch) return;

    const status = (label,value) => group("",node("small",label),node("b",value));
    const log = group("events",node("h3","Activity"));
    for (const e of r.events) {
      const p = node("p",e.actor+" · "+e.event);
      p.append(node("time",stamp(e.at)));
      log.append(p);
    }
    panel.replaceChildren(
      group("row",node("h2",r.ref),node("span",r.state,"badge "+r.state)),
      node("p",row.route+" · Revision "+r.revision,"route"),
      group("change",status("At submission",r.source),node("span","→"),status("Requested",r.target)),
      group("reason",node("h3","Agent’s reason"),node("p",r.reason)),
      log);
    if (r.state !== "pending") return;
    panel.append(node("small","Expires "+stamp(r.expires)+" · Approval updates the local register."));
    if (r.required === "supervisor" && role !== "supervisor") {
      panel.append(node("p","Supervisor review required. Open the supervisor desk to decide."));
      return;
    }
    const actions = group("actions");
    for (const choice of ["reject","approve"]) {
      const btn = node("button",choice==="approve"?"Approve "+r.action:"Reject",choice==="approve"?"primary":"");
      btn.onclick = async () => {
        if (!confirm(choice.toUpperCase()+" "+r.action+" for "+r.ref+"?")) return;
        for (const b of actions.children) b.disabled = true;
        try {
          const result = await api("/requests/"+r.id+"/decision",choice);
          if (!token) return;
          message(r.ref+" · "+r.action+" · "+result.state);
          await refresh();
        } catch(e) {message(e.message);}
      };
      actions.append(btn);
    }
    panel.append(actions);
  } catch(e) {message(e.message);}
}
async function refresh() {
  const current = ++epoch;
  byId("detail").replaceChildren();
  try {
    const data = await api("/requests");
    if (current !== epoch) return;
    role = data.role;
    byId("login").hidden = true;
    byId("desk").hidden = byId("lock").hidden = false;
    byId("pending").textContent = "Pending ("+data.requests.filter(r=>r.state==="pending").length+")";
    for (const id of ["pending","history"]) byId(id).classList.toggle("active",id===mode);
    const rows = data.requests.filter(r=>(r.state==="pending")===(mode==="pending"));
    const list = byId("list");
    list.replaceChildren();
    for (const r of rows) {
      const btn = node("button",undefined,"item");
      btn.dataset.id = r.id;
      btn.append(group("row",node("strong",r.ref),node("span",r.action,"badge "+r.action)),
        node("p",r.route),node("small",r.state+" · "+stamp(r.created)));
      btn.onclick = () => show(r);
      list.append(btn);
    }
    if (rows.length) await show(rows.find(r=>r.id===selected)||rows[0]);
    else {
      list.append(node("p","No requests here.","empty"));
      byId("detail").append(node("h2",mode==="pending"?"Queue clear":"No decisions yet"));
    }
  } catch(e) {message(e.message);}
}
byId("login").onsubmit = e => {
  e.preventDefault();
  token = byId("key").value;
  byId("key").value = "";
  message("");
  refresh();
};
byId("lock").onclick = lock;
byId("refresh").onclick = () => {message("");refresh();};
for (const id of ["pending","history"]) byId(id).onclick = () => {mode=id;refresh();};
if (token) refresh();
