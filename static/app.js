/* HomeDesk — interface (JavaScript sans dépendances) */
(() => {
"use strict";

// ---------- état, langue ----------
const S = { lang: localStorage.getItem("hd.lang") || (navigator.language || "fr").slice(0, 2), cfg: null, chat: [] };
if (!I18N[S.lang]) S.lang = "fr";
const t = (k, vars = {}) => {
  let s = (I18N[S.lang] && I18N[S.lang][k]) ?? I18N.fr[k] ?? k;
  for (const [a, b] of Object.entries(vars)) s = s.replaceAll(`{${a}}`, b);
  return s;
};
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const locale = () => (S.lang === "fr" ? "fr-CA" : "en-CA");
const money = (n) => (n == null || n === "" ? "—" : new Intl.NumberFormat(locale(), { style: "currency", currency: "CAD", maximumFractionDigits: 0 }).format(n));
const fdate = (d, opts = { day: "numeric", month: "short", year: "numeric" }) => {
  if (!d) return "—";
  const x = new Date(d + "T12:00:00");
  return isNaN(x) ? d : x.toLocaleDateString(locale(), opts);
};
const today = () => new Date().toISOString().slice(0, 10);
const STATUSES = ["todo", "planned", "quoting", "in_progress", "blocked", "done"];
const stChip = (s) => `<span class="chip ${s === "done" ? "ok" : s === "blocked" ? "bad" : s === "quoting" ? "warn" : ""}">${esc(t("st_" + s))}</span>`;
const prio = (p, n) => `<span class="prio p${p}">P${p}${n ? " · #" + n : ""}</span>`;
const unitLabel = (n, u) => (+n === 1 ? t("every1_" + u) : t("every", { n, u: t("u_" + u) }));

function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.add("on");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.remove("on"), 2600);
}

async function api(path, opts = {}) {
  const o = { headers: { "Content-Type": "application/json" }, ...opts };
  if (o.body && typeof o.body !== "string") o.body = JSON.stringify(o.body);
  const r = await fetch(path, o);
  if (r.status === 204) return null;
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || data.message || r.statusText);
  return data;
}

function refLink(r) {
  const label = `${r.file.split("/").pop().replace(/\.pdf$/i, "")}${r.pages ? " p. " + r.pages : ""}`;
  if (!r.doc_id) return `<span class="chip warn" title="${esc(t("not_found_doc"))}">${esc(label)}</span>`;
  const href = `/api/documents/${r.doc_id}/file${r.first_page ? "#page=" + r.first_page : ""}`;
  return `<a class="chip ref" target="_blank" rel="noopener" href="${href}" title="${esc(r.label || "")}">${esc(shortName(r.file))}${r.pages ? " · p. " + esc(r.pages) : ""}</a>`;
}
function shortName(f) {
  const n = f.split("/").pop();
  const folder = f.includes("/") ? f.split("/")[0] : "";
  return (folder ? folder + " · " : "") + (n.length > 28 ? n.slice(0, 25) + "…" : n);
}
const docHref = (id, page) => `/api/documents/${id}/file${page ? "#page=" + page : ""}`;

// ---------- navigation ----------
const NAV = [
  ["#/", "nav_dashboard"], ["#/actions", "nav_actions"], ["#/calendar", "nav_calendar"],
  ["#/equipment", "nav_equipment"], ["#/documents", "nav_documents"], ["#/contractors", "nav_contractors"],
  ["#/costs", "nav_costs"], ["#/assistant", "nav_assistant"], ["#/review", "nav_review"], ["#/settings", "nav_settings"],
];
function renderNav(badge = S.badge || 0) {
  S.badge = badge;
  const cur = location.hash.split("/").slice(0, 2).join("/") || "#/";
  $("#nav").className = "nav";
  $("#nav").innerHTML = NAV.map(([h, k]) => {
    const on = (h === "#/" ? cur === "#/" || cur === "" : cur === h) ? "on" : "";
    const b = h === "#/actions" && badge ? `<span class="badge">${badge}</span>`
      : h === "#/review" && S.pending ? `<span class="badge" style="background:var(--accent)">${S.pending}</span>` : "";
    return `<a class="${on}" href="${h}">${esc(t(k))}${b}</a>`;
  }).join("");
  document.documentElement.lang = S.lang;
}
function page(html) {
  const m = $("#main");
  m.innerHTML = html;
  m.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
function header(title, right = "", eyebrow = "") {
  return `<div class="top"><div>${eyebrow ? `<div class="eyebrow">${esc(eyebrow)}</div>` : ""}<h1>${esc(title)}</h1></div><div class="row" style="gap:10px">${right}</div></div>`;
}

// ---------- boîtes de dialogue ----------
function dialog(title, fieldsHtml, onSave, { saveLabel } = {}) {
  const d = document.createElement("dialog");
  d.innerHTML = `<form method="dialog"><h2 style="margin-bottom:14px">${esc(title)}</h2><div class="form">${fieldsHtml}</div>
    <div class="dlg-actions"><button class="btn" value="cancel" type="button" data-x>${esc(t("cancel"))}</button>
    <button class="btn primary" value="ok">${esc(saveLabel || t("save"))}</button></div></form>`;
  document.body.appendChild(d);
  $("[data-x]", d).onclick = () => d.close();
  d.addEventListener("close", () => d.remove());
  $("form", d).addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = {};
    $$("[name]", d).forEach((el) => {
      if (el.type === "checkbox") data[el.name] = el.checked ? 1 : 0;
      else data[el.name] = el.value;
    });
    try { await onSave(data); d.close(); } catch (err) { toast(t("error") + " : " + err.message); }
  });
  d.showModal();
  return d;
}
const fld = (name, label, value = "", type = "text", extra = "") =>
  `<label${type === "textarea" ? ' class="wide"' : ""}>${esc(label)}${type === "textarea"
    ? `<textarea name="${name}" ${extra}>${esc(value)}</textarea>`
    : `<input type="${type}" name="${name}" value="${esc(value)}" ${extra}>`}</label>`;
const sel = (name, label, options, value) =>
  `<label>${esc(label)}<select name="${name}">${options.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(value ?? "") ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>`;

// ---------- tableau de bord ----------
async function viewDashboard() {
  const d = await api(`/api/dashboard?lang=${S.lang}`);
  S.pending = d.setup.pending;
  const p1 = d.counts[1] || { open: 0, total: 0 };
  const su = d.setup;
  const step = (ok, n, title, txt, href, btn) => `<div class="item"><span class="chip ${ok ? "ok" : "warn"}" style="min-width:28px;text-align:center">${ok ? "✓" : n}</span>
    <div style="flex:1"><div class="t">${esc(title)}</div><div class="small muted">${esc(txt)}</div></div>${href ? `<a class="btn sm ${ok ? "" : "primary"}" href="${href}">${esc(btn)}</a>` : ""}</div>`;
  const onboarding = (!su.actions || su.pending) ? `<section class="card" style="margin-bottom:20px;border:2px solid var(--accent)">
      <h2 style="margin-bottom:4px">${esc(su.actions ? t("ob_pending_title", { n: su.pending }) : t("ob_title"))}</h2>
      <div class="small muted" style="margin-bottom:6px">${esc(t("ob_intro"))}</div>
      ${step(su.manuals_dir && su.reports_dir, 1, t("ob_s1"), t("ob_s1_txt"), "#/settings", t("nav_settings"))}
      ${step(su.documents > 0, 2, t("ob_s2"), t("ob_s2_txt", { n: su.documents }), "#/documents", t("reindex"))}
      ${step(su.analyzed > 0, 3, t("ob_s3"), t("ob_s3_txt"), "#/review", t("ob_s3_btn"))}
      ${step(su.actions > 0 && !su.pending, 4, t("ob_s4"), t("ob_s4_txt", { n: su.pending }), su.pending ? "#/review" : "", t("ob_s4_btn"))}
    </section>` : "";
  renderNav(p1.open);
  const pct = d.total ? Math.round((d.done / d.total) * 100) : 0;
  const next = d.upcoming.find((e) => !e.overdue) || null;
  const dateLine = new Date().toLocaleDateString(locale(), { weekday: "long", day: "numeric", month: "long" });
  page(`
    ${header(`${t("hello")} ${p1.open ? t("things_before_winter", { n: p1.open }) : t("all_good")}`,
      `<label class="search"><input id="q" type="search" placeholder="${esc(t("search_ph"))}" aria-label="${esc(t("search_ph"))}"></label>
       <a class="btn primary" href="#/assistant">${esc(t("nav_assistant"))}</a>`, dateLine)}
    ${onboarding}
    <section class="kpis">
      <div class="card kpi"><div class="small muted">${esc(t("kpi_urgent"))}</div><div class="v" style="color:var(--p1)">${p1.open}</div><div class="s">${esc(t("st_done"))} : ${p1.total - p1.open} / ${p1.total}</div></div>
      <div class="card kpi"><div class="small muted">${esc(t("kpi_plan"))}</div><div class="v">${d.done} / ${d.total}</div><div class="bar"><i style="width:${pct}%"></i></div></div>
      <div class="card kpi"><div class="small muted">${esc(t("kpi_next"))}</div><div class="v" style="font-size:19px;margin-top:8px">${esc(next ? next.title : t("none"))}</div><div class="s">${next ? fdate(next.date, { day: "numeric", month: "long" }) : ""}${d.overdue.length ? ` · <b style="color:var(--p1)">${esc(t("kpi_overdue", { n: d.overdue.length }))}</b>` : ""}</div></div>
      <div class="card kpi"><div class="small muted">${esc(t("kpi_spent"))}</div><div class="v" style="font-size:24px;margin-top:6px">${money(d.spent_year)}</div><div class="s">${esc(t("kpi_budget_missing", { n: d.no_budget }))}</div></div>
    </section>
    <div class="row">
      <section class="card col2" aria-labelledby="todo">
        <div class="head"><h2 id="todo">${esc(t("do_now"))}</h2><a href="#/actions">${esc(t("whole_plan"))}</a></div>
        ${d.urgent.map((a) => `
          <div class="item">
            <div style="flex:1;min-width:0">
              <div class="row" style="gap:8px;align-items:center">${prio(a.priority, a.num)}<a href="#/actions/${a.id}" class="t" style="color:var(--ink);text-decoration:none">${esc(a.title)}</a></div>
              <div class="small muted" style="margin-top:4px">${esc(a.why)}</div>
              <div class="chips">${a.refs.slice(0, 3).map(refLink).join("")}<span class="chip">${esc(a.who)}</span>${stChip(a.status)}</div>
            </div>
          </div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}
      </section>
      <div class="col1">
        <section class="card" aria-labelledby="up">
          <div class="head"><h2 id="up">${esc(t("upcoming"))}</h2><a href="#/calendar">${esc(t("nav_calendar"))} →</a></div>
          ${d.overdue.map((m) => `<div class="item"><span class="chip warn">${esc(t("overdue"))}</span><div><div class="t small">${esc(m.title)}</div><div class="tiny muted">${fdate(m.next_due)}</div></div></div>`).join("")}
          ${d.upcoming.filter((e) => !e.overdue).slice(0, 7).map((e) => `
            <div class="item"><div style="width:44px;text-align:center;flex:none"><div style="font-family:var(--display);font-size:19px;font-weight:700">${new Date(e.date + "T12:00").getDate()}</div><div class="tiny muted">${fdate(e.date, { month: "short" })}</div></div>
            <div><div class="t small">${e.type === "action" ? prio(e.priority, e.num) + " " : ""}${esc(e.title)}</div><div class="tiny muted">${esc(e.equipment || "")}</div></div></div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}
        </section>
        <section class="card" aria-labelledby="war">
          <div class="head"><h2 id="war">${esc(t("warranties"))}</h2><a href="#/equipment">→</a></div>
          ${d.warranty_expiring.map((e) => `<div class="item"><span class="chip warn">${esc(t("warranty_expiring"))}</span><a href="#/equipment/${e.id}">${esc(e.name)}</a> <span class="tiny muted">${fdate(e.warranty_end)}</span></div>`).join("")}
          <div class="small muted">${esc(t("warranty_missing", { n: d.no_warranty }))}</div>
        </section>
        <section class="card" aria-labelledby="sup">
          <h2 id="sup">${esc(t("suppliers"))}</h2><div class="tiny muted" style="margin-bottom:6px">${esc(t("from_docs"))}</div>
          ${d.contractors.map((c) => `<div class="item"><div><div class="t small">${esc(c.name)}</div><div class="tiny muted">${esc(c.trade)}</div></div></div>`).join("")}
        </section>
        <section class="card dark" aria-labelledby="tip">
          <div class="eyebrow" style="color:#7FD1C7">${esc(t("season_tip"))}</div>
          ${d.tips.map((x) => `<p style="margin:8px 0 0;font-size:14px;color:#D6D3CA">${esc(x)}</p>`).join("")}
        </section>
      </div>
    </div>`);
  $("#q").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.value.trim()) location.hash = "#/search/" + encodeURIComponent(e.target.value.trim()); });
}

// ---------- recherche globale ----------
async function viewSearch(q) {
  const r = await api(`/api/search?q=${encodeURIComponent(q)}`);
  page(`${header(`« ${q} »`, `<a class="btn" href="#/assistant">${esc(t("nav_assistant"))}</a>`)}
    <div class="row">
      <section class="card col2"><h2>${esc(t("nav_documents"))}</h2>
        ${r.documents.map((h) => `<div class="item"><div><a href="${docHref(h.doc_id, h.page)}" target="_blank" rel="noopener" class="t">${esc(h.folder ? h.folder + " · " : "")}${esc(h.filename)}${h.page ? " · p. " + h.page : ""}</a>
          <div class="small muted">${esc(h.snippet).replaceAll("[", "<mark>").replaceAll("]", "</mark>")}</div></div></div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}
      </section>
      <div class="col1">
        <section class="card"><h2>${esc(t("nav_actions"))}</h2>${r.actions.map((a) => `<div class="item">${prio(a.priority, a.num)} <a href="#/actions/${a.id}">${esc(a.title)}</a></div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}</section>
        <section class="card"><h2>${esc(t("nav_equipment"))}</h2>${r.equipment.map((e) => `<div class="item"><a href="#/equipment/${e.id}">${esc(e.name)}</a></div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}</section>
      </div>
    </div>`);
}

// ---------- plan d'actions ----------
async function viewActions(filter = "open") {
  const list = await api("/api/actions");
  renderNav(list.filter((a) => a.priority === 1 && a.status !== "done").length);
  const f = (a) => filter === "all" ? true : filter === "open" ? a.status !== "done" : filter === "done" ? a.status === "done" : String(a.priority) === filter;
  const shown = list.filter(f);
  const groups = [1, 2, 3, 4].map((p) => [p, shown.filter((a) => a.priority === p)]).filter(([, l]) => l.length);
  page(`${header(t("nav_actions"), `<button class="btn primary" id="newA">${esc(t("new_action"))}</button>`)}
    <div class="pills">${[["open", t("open_only")], ["all", t("all")], ["1", "P1"], ["2", "P2"], ["3", "P3"], ["4", "P4"], ["done", t("st_done")]]
      .map(([v, l]) => `<button class="pill ${filter === v ? "on" : ""}" data-f="${v}">${esc(l)}</button>`).join("")}</div>
    ${groups.map(([p, l]) => `
      <section class="card" style="margin-bottom:18px"><h2 style="margin-bottom:6px">${esc(t("p" + p))}</h2>
      <div class="tablebox"><table><thead><tr><th>#</th><th>${esc(t("title"))}</th><th>${esc(t("who"))}</th><th>${esc(t("status"))}</th><th>${esc(t("due"))}</th><th>${esc(t("budget"))}</th></tr></thead><tbody>
      ${l.map((a) => `<tr><td>${prio(a.priority, a.num)}</td><td><a href="#/actions/${a.id}" style="font-weight:600;color:var(--ink)">${esc(a.title)}</a>${a.quotes ? ` <span class="chip">${a.quotes} ${esc(t("quotes").toLowerCase())}</span>` : ""}</td>
        <td class="small">${esc(a.who)}</td><td>${stChip(a.status)}</td><td class="small">${a.due_date ? fdate(a.due_date) : "—"}</td><td class="small">${money(a.budget)}</td></tr>`).join("")}
      </tbody></table></div></section>`).join("") || `<div class="card empty">${esc(t("empty"))}</div>`}`);
  $$("[data-f]").forEach((b) => (b.onclick = () => viewActions(b.dataset.f)));
  $("#newA").onclick = () => actionDialog();
}

function actionDialog(a = {}) {
  dialog(a.id ? t("edit") : t("new_action").replace("+ ", ""), `
    ${fld("title", t("title"), a.title, "text", "required")}
    ${sel("priority", t("priority"), [1, 2, 3, 4].map((p) => [p, t("p" + p)]), a.priority || 2)}
    ${sel("status", t("status"), STATUSES.map((s) => [s, t("st_" + s)]), a.status || "todo")}
    ${fld("who", t("who"), a.who)}
    ${fld("due_date", t("due"), a.due_date, "date")}
    ${fld("budget", t("budget"), a.budget ?? "", "number", 'step="1" min="0"')}
    ${fld("category", t("category"), a.category)}
    ${fld("details", t("details"), a.details, "textarea")}
    ${fld("why", t("why"), a.why, "textarea")}
    ${fld("questions", t("questions"), a.questions, "textarea")}`,
    async (data) => {
      if (a.id) { await api(`/api/actions/${a.id}`, { method: "PUT", body: data }); toast(t("saved")); viewAction(a.id); }
      else { const r = await api("/api/actions", { method: "POST", body: data }); location.hash = "#/actions/" + r.id; }
    });
}

async function viewAction(id) {
  const [a, contractors] = await Promise.all([api(`/api/actions/${id}`), api("/api/contractors")]);
  const isDone = a.status === "done";
  page(`
    <div class="small" style="margin-bottom:12px"><a href="#/actions">${esc(t("back"))}</a></div>
    <div class="top"><div style="flex:1 1 520px;min-width:0">
      <div class="chips" style="margin:0 0 10px">${prio(a.priority, a.num)}<span class="chip">${esc(a.category)}</span>${stChip(a.status)}</div>
      <h1>${esc(a.title)}</h1>
      <p style="margin:10px 0 0;color:#4A4842;max-width:780px">${esc(a.details)}</p>
    </div><div class="row" style="gap:8px">
      <select id="st" aria-label="${esc(t("status"))}" style="height:42px">${STATUSES.map((s) => `<option value="${s}" ${a.status === s ? "selected" : ""}>${esc(t("st_" + s))}</option>`).join("")}</select>
      <button class="btn" id="edit">${esc(t("edit"))}</button>
      <button class="btn primary" id="done">${esc(isDone ? t("reopen") : t("mark_done"))}</button>
    </div></div>
    <div class="row">
      <div class="col2">
        <section class="card"><h2>${esc(t("refs"))}</h2><div class="small muted" style="margin:2px 0 12px">${esc(t("refs_hint"))}</div>
          <div class="ref-grid">${a.refs.map((r) => r.doc_id
            ? `<a class="ref-card" target="_blank" rel="noopener" href="${docHref(r.doc_id, r.first_page)}"><b>${esc(shortName(r.file))}${r.pages ? " · p. " + esc(r.pages) : ""}</b><span>${esc(r.label || "")}</span></a>`
            : `<div class="ref-card" style="opacity:.7"><b>${esc(shortName(r.file))}${r.pages ? " · p. " + esc(r.pages) : ""}</b><span>${esc(t("not_found_doc"))}</span></div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}</div>
        </section>
        <section class="card"><div class="head"><h2>${esc(t("quotes"))}</h2><button class="btn sm" id="addQ">${esc(t("add_quote"))}</button></div>
          <div class="tablebox"><table><thead><tr><th>${esc(t("company"))}</th><th>${esc(t("license"))}</th><th>${esc(t("amount"))}</th><th>${esc(t("delay"))}</th><th>${esc(t("chosen"))}</th><th></th></tr></thead><tbody>
          ${a.quotes.map((q) => `<tr><td><b>${esc(q.contractor || q.company)}</b>${q.notes ? `<div class="tiny muted">${esc(q.notes)}</div>` : ""}</td>
            <td>${q.license_checked ? `<span class="chip ok">${esc(t("license_ok", { d: fdate(q.license_checked) }))}</span>` : `<span class="chip warn">${esc(t("license_todo"))}</span>`}</td>
            <td>${money(q.amount)}</td><td class="small muted">${esc(q.delay)}</td>
            <td><input type="radio" name="chosen" data-q="${q.id}" ${q.chosen ? "checked" : ""} aria-label="${esc(t("chosen"))}" style="width:20px;height:20px;accent-color:var(--accent)"></td>
            <td><button class="btn sm ghost danger" data-delq="${q.id}" aria-label="${esc(t("delete"))}">✕</button></td></tr>`).join("") || `<tr><td colspan="6" class="empty">${esc(t("empty"))}</td></tr>`}
          </tbody></table></div></section>
        <section class="card"><h2 style="margin-bottom:6px">${esc(t("log"))}</h2>
          ${a.log.map((l) => `<div class="item small"><div style="width:100px;flex:none" class="muted">${fdate(l.date)}</div><div>${esc(l.text)}</div></div>`).join("")}
          <label class="field" style="margin-top:12px">${esc(t("add_note"))}<textarea id="note" rows="2"></textarea></label>
          <div style="margin-top:8px"><button class="btn sm" id="addNote">${esc(t("add"))}</button></div>
        </section>
      </div>
      <aside class="col1">
        <section class="card"><h2 style="margin-bottom:10px">${esc(t("details"))}</h2><div class="kv">
          <span>${esc(t("who"))}</span><span>${esc(a.who) || "—"}</span>
          <span>${esc(t("due"))}</span><span>${a.due_date ? fdate(a.due_date) : "—"}</span>
          <span>${esc(t("budget"))}</span><span>${money(a.budget)}</span>
          <span>${esc(t("paid"))}</span><span>${money(a.paid)}</span>
          <span>${esc(t("equipment"))}</span><span>${a.equipment_id ? `<a href="#/equipment/${a.equipment_id}">${esc(a.equipment)}</a>` : "—"}</span>
        </div><div style="margin-top:12px"><button class="btn sm" id="addExp">${esc(t("costs_add"))}</button></div></section>
        ${a.why ? `<section class="card"><h3 style="margin-bottom:6px">${esc(t("why"))}</h3><div class="small">${esc(a.why)}</div></section>` : ""}
        ${(a.dependencies.length || a.blocks.length) ? `<section class="card"><h3 style="margin-bottom:6px">${esc(t("depends_on"))} / ${esc(t("blocks"))}</h3>
          ${a.dependencies.map((x) => `<div class="item small">← <a href="#/actions/${x.id}">#${x.num} ${esc(x.title)}</a> ${stChip(x.status)}</div>`).join("")}
          ${a.blocks.map((x) => `<div class="item small">→ <a href="#/actions/${x.id}">#${x.num} ${esc(x.title)}</a> ${stChip(x.status)}</div>`).join("")}</section>` : ""}
        ${a.questions ? `<section class="card dark"><h3 style="margin-bottom:6px">${esc(t("questions"))}</h3><ol style="margin:0;padding-left:18px;font-size:14px;color:#D6D3CA">${a.questions.split("\n").filter(Boolean).map((q) => `<li>${esc(q)}</li>`).join("")}</ol></section>` : ""}
        <button class="btn ghost danger" id="delA">${esc(t("delete"))}</button>
      </aside>
    </div>`);
  $("#st").onchange = async (e) => { await api(`/api/actions/${id}`, { method: "PUT", body: { status: e.target.value } }); toast(t("saved")); viewAction(id); };
  $("#done").onclick = async () => { await api(`/api/actions/${id}`, { method: "PUT", body: { status: isDone ? "todo" : "done" } }); toast(t("saved")); viewAction(id); };
  $("#edit").onclick = () => actionDialog(a);
  $("#delA").onclick = async () => { if (confirm(t("confirm_delete"))) { await api(`/api/actions/${id}`, { method: "DELETE" }); location.hash = "#/actions"; } };
  $("#addNote").onclick = async () => { const v = $("#note").value.trim(); if (!v) return; await api(`/api/actions/${id}/log`, { method: "POST", body: { text: v } }); viewAction(id); };
  $$("[data-q]").forEach((r) => (r.onchange = async () => {
    for (const q of a.quotes) await api(`/api/quotes/${q.id}`, { method: "PUT", body: { chosen: q.id === +r.dataset.q ? 1 : 0 } });
    toast(t("saved"));
  }));
  $$("[data-delq]").forEach((b) => (b.onclick = async () => { if (confirm(t("confirm_delete"))) { await api(`/api/quotes/${b.dataset.delq}`, { method: "DELETE" }); viewAction(id); } }));
  $("#addQ").onclick = () => dialog(t("add_quote").replace("+ ", ""), `
    ${sel("contractor_id", t("nav_contractors"), [["", "—"], ...contractors.map((c) => [c.id, c.name])], "")}
    ${fld("company", t("company"))}${fld("amount", t("amount"), "", "number", 'step="1" min="0"')}
    ${fld("received_date", t("date"), today(), "date")}${fld("delay", t("delay"))}${fld("notes", t("notes"), "", "textarea")}`,
    async (data) => { await api("/api/quotes", { method: "POST", body: { ...data, action_id: id } }); viewAction(id); });
  $("#addExp").onclick = () => expenseDialog({ action_id: id }, () => viewAction(id));
}

// ---------- calendrier ----------
async function viewCalendar(ym) {
  const now = new Date();
  const [y, m] = ym ? ym.split("-").map(Number) : [now.getFullYear(), now.getMonth() + 1];
  const first = new Date(y, m - 1, 1);
  const start = new Date(first); start.setDate(1 - ((first.getDay() + 6) % 7));
  const end = new Date(start); end.setDate(start.getDate() + 41);
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const [events, tasks] = await Promise.all([api(`/api/calendar?from=${iso(start)}&to=${iso(end)}`), api("/api/maintenance")]);
  const prev = new Date(y, m - 2, 1), next = new Date(y, m, 1);
  const ymOf = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  const days = [];
  for (let d = new Date(start); d <= end; d.setDate(d.getDate() + 1)) days.push(new Date(d));
  const dows = [...Array(7)].map((_, i) => new Date(2024, 0, 1 + i).toLocaleDateString(locale(), { weekday: "short" }));
  const tdy = today();
  page(`${header(first.toLocaleDateString(locale(), { month: "long", year: "numeric" }),
      `<a class="btn" href="#/calendar/${ymOf(prev)}" aria-label="prev">←</a><a class="btn" href="#/calendar">${esc(t("cal_month"))}</a><a class="btn" href="#/calendar/${ymOf(next)}" aria-label="next">→</a>
       <a class="btn" href="/calendar.ics">${esc(t("cal_subscribe"))}</a><button class="btn primary" id="newT">${esc(t("new_task"))}</button>`)}
    <section class="card" style="margin-bottom:20px"><div class="cal">
      ${dows.map((d) => `<div class="dow">${esc(d)}</div>`).join("")}
      ${days.map((d) => { const k = iso(d); const ev = events.filter((e) => e.date === k);
        return `<div class="day ${d.getMonth() !== m - 1 ? "out" : ""} ${k === tdy ? "today" : ""}"><div class="n">${d.getDate()}</div>
          ${ev.map((e) => e.type === "action"
            ? `<a class="ev action" href="#/actions/${e.id}" title="${esc(e.title)}">#${e.num} ${esc(e.title)}</a>`
            : `<span class="ev ${e.overdue ? "late" : ""}" title="${esc(e.title)}">${esc(e.title)}</span>`).join("")}</div>`; }).join("")}
    </div></section>
    <section class="card"><h2 style="margin-bottom:8px">${esc(t("cal_tasks"))}</h2>
      <div class="tablebox"><table><thead><tr><th>${esc(t("title"))}</th><th>${esc(t("equipment"))}</th><th>${esc(t("next_due"))}</th><th>${esc(t("last_done"))}</th><th>${esc(t("refs"))}</th><th></th></tr></thead><tbody>
      ${tasks.map((x) => `<tr style="${x.active ? "" : "opacity:.5"}"><td><b>${esc(x.title)}</b><div class="tiny muted">${esc(unitLabel(x.every_n, x.unit))}${x.details ? " · " + esc(x.details) : ""}</div></td>
        <td class="small">${x.equipment_id ? `<a href="#/equipment/${x.equipment_id}">${esc(x.equipment)}</a>` : "—"}</td>
        <td class="small">${x.next_due < tdy ? `<span class="chip warn">${fdate(x.next_due)}</span>` : fdate(x.next_due)}</td>
        <td class="small muted">${fdate(x.last_done)}</td><td><div class="chips" style="margin:0">${x.refs.map(refLink).join("")}</div></td>
        <td style="white-space:nowrap"><button class="btn sm primary" data-done="${x.id}">${esc(t("done"))}</button> <button class="btn sm" data-snz="${x.id}">${esc(t("snooze"))}</button> <button class="btn sm ghost" data-edt="${x.id}" aria-label="${esc(t("edit"))}">✎</button></td></tr>`).join("")}
      </tbody></table></div></section>`);
  $$("[data-done]").forEach((b) => (b.onclick = async () => { const r = await api(`/api/maintenance/${b.dataset.done}/done`, { method: "POST", body: {} }); toast(`${t("next_due")} : ${fdate(r.next_due)}`); viewCalendar(ym); }));
  $$("[data-snz]").forEach((b) => (b.onclick = async () => { await api(`/api/maintenance/${b.dataset.snz}/snooze`, { method: "POST", body: { days: 7 } }); viewCalendar(ym); }));
  $$("[data-edt]").forEach((b) => (b.onclick = () => taskDialog(tasks.find((x) => x.id === +b.dataset.edt), () => viewCalendar(ym))));
  $("#newT").onclick = () => taskDialog({}, () => viewCalendar(ym));
}

async function taskDialog(x, after) {
  const eq = await api("/api/equipment");
  dialog(x.id ? t("edit") : t("new_task").replace("+ ", ""), `
    ${fld("title", t("title"), x.title, "text", "required")}
    ${sel("equipment_id", t("equipment"), [["", "—"], ...eq.map((e) => [e.id, e.name])], x.equipment_id)}
    ${fld("every_n", "N", x.every_n || 1, "number", 'min="1" step="1"')}
    ${sel("unit", "", ["day", "week", "month", "year"].map((u) => [u, t("u_" + u)]), x.unit || "month")}
    ${fld("next_due", t("next_due"), x.next_due || today(), "date")}
    ${sel("active", "", [[1, "✓"], [0, "—"]], x.active ?? 1)}
    ${fld("details", t("details"), x.details, "textarea")}`,
    async (data) => {
      if (x.id) await api(`/api/maintenance/${x.id}`, { method: "PUT", body: data });
      else await api("/api/maintenance", { method: "POST", body: data });
      after();
    });
}

// ---------- équipements ----------
function warrantyChip(e) {
  if (!e.warranty_end) return `<span class="chip warn">${esc(t("warranty_unknown"))}</span>`;
  if (e.warranty_end < today()) return `<span class="chip">${esc(t("warranty_over"))}</span>`;
  return `<span class="chip ok">${esc(t("warranty_until", { d: fdate(e.warranty_end) }))}</span>`;
}
async function viewEquipment(cat = "") {
  const [list] = await Promise.all([api("/api/equipment")]);
  const cats = [...new Set(list.map((e) => e.category))].sort();
  const shown = cat ? list.filter((e) => e.category === cat) : list;
  const missing = list.filter((e) => !e.warranty_end).length;
  page(`${header(t("nav_equipment"), `<button class="btn primary" id="newE">${esc(t("eq_add"))}</button>`)}
    <div class="small" style="margin:-10px 0 16px;color:#4A4842">${esc(t("eq_synced"))} <code>${esc(S.cfg.manuals_dir)}</code></div>
    ${missing ? `<div class="note">${esc(t("warranty_missing", { n: missing }))}</div>` : ""}
    <div class="pills"><button class="pill ${cat ? "" : "on"}" data-c="">${esc(t("all"))}</button>${cats.map((c) => `<button class="pill ${c === cat ? "on" : ""}" data-c="${esc(c)}">${esc(c)}</button>`).join("")}</div>
    <div class="grid">${shown.map((e) => `
      <a class="card" href="#/equipment/${e.id}" style="text-decoration:none;color:var(--ink);display:flex;flex-direction:column;gap:6px">
        <div class="eyebrow">${esc(e.category)}</div>
        <div style="font-family:var(--display);font-size:17px;font-weight:600">${esc(e.name)}</div>
        <div class="small" style="color:#4A4842">${esc(e.brand_model)}</div>
        <div class="chips">${e.manuals ? `<span class="chip ref">${esc(t("eq_manuals", { n: e.manuals }))}</span>` : ""}${e.photos ? `<span class="chip">${esc(t("eq_photos", { n: e.photos }))}</span>` : ""}${warrantyChip(e)}</div>
        <div class="small" style="border-top:1px solid var(--line2);padding-top:6px;color:#4A4842">${e.next_task ? `${esc(t("eq_next"))} : ${esc(e.next_task)} · ${fdate(e.next_due)}` : "&nbsp;"}</div>
      </a>`).join("")}</div>`);
  $$("[data-c]").forEach((b) => (b.onclick = () => viewEquipment(b.dataset.c)));
  $("#newE").onclick = () => equipmentDialog({});
}
function equipmentDialog(e) {
  dialog(e.id ? t("edit") : t("eq_add").replace("+ ", ""), `
    ${fld("name", t("title"), e.name, "text", "required")}${fld("category", t("category"), e.category)}
    ${fld("brand_model", t("brand_model"), e.brand_model)}${fld("location", t("location"), e.location)}
    ${fld("install_date", t("install_date"), e.install_date, "date")}${fld("purchase_date", t("purchase_date"), e.purchase_date, "date")}
    ${fld("warranty_end", t("warranty_end"), e.warranty_end, "date")}${fld("supplier", t("supplier"), e.supplier)}
    ${fld("warranty_terms", t("warranty_terms"), e.warranty_terms, "textarea")}
    ${fld("notes", t("notes"), e.notes, "textarea")}`,
    async (data) => {
      if (e.id) { await api(`/api/equipment/${e.id}`, { method: "PUT", body: data }); viewEquipmentOne(e.id); }
      else { const r = await api("/api/equipment", { method: "POST", body: data }); location.hash = "#/equipment/" + r.id; }
      toast(t("saved"));
    });
}
async function viewEquipmentOne(id) {
  const e = await api(`/api/equipment/${id}`);
  page(`<div class="small" style="margin-bottom:12px"><a href="#/equipment">${esc(t("back"))}</a></div>
    ${header(e.name, `<button class="btn" id="editE">${esc(t("edit"))}</button>`, e.category)}
    <div class="row">
      <div class="col2">
        <section class="card"><div class="kv">
          <span>${esc(t("brand_model"))}</span><span>${esc(e.brand_model) || "—"}</span>
          <span>${esc(t("location"))}</span><span>${esc(e.location) || "—"}</span>
          <span>${esc(t("install_date"))}</span><span>${fdate(e.install_date)}</span>
          <span>${esc(t("purchase_date"))}</span><span>${fdate(e.purchase_date)}</span>
          <span>${esc(t("warranty_end"))}</span><span>${warrantyChip(e)}</span>
          <span>${esc(t("warranty_terms"))}</span><span style="white-space:pre-line">${esc(e.warranty_terms) || "—"}</span>
          <span>${esc(t("supplier"))}</span><span>${esc(e.supplier) || "—"}</span>
          <span>${esc(t("folder"))}</span><span>${e.folder_path ? `<code>${esc(e.folder_path)}</code>` : "—"}</span>
          <span>${esc(t("notes"))}</span><span>${esc(e.notes) || "—"}</span>
        </div></section>
        <section class="card"><h2 style="margin-bottom:8px">${esc(t("docs"))}</h2>
          ${e.documents.map((d) => `<div class="item"><span class="chip ${d.kind === "pdf" ? "ref" : ""}">${esc(d.kind.toUpperCase())}</span><div style="min-width:0"><a target="_blank" rel="noopener" href="${docHref(d.id)}">${esc(d.filename)}</a>
            <div class="tiny muted">${d.pages ? esc(t("pages", { n: d.pages })) : ""}${d.kind === "pdf" && d.indexed_chars < 50 ? " · " + esc(t("no_text")) : ""}</div></div></div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}
        </section>
        <section class="card"><h2 style="margin-bottom:8px">${esc(t("maintenance"))}</h2>
          ${e.maintenance.map((m) => `<div class="item"><div style="flex:1"><div class="t small">${esc(m.title)}</div><div class="tiny muted">${esc(unitLabel(m.every_n, m.unit))} · ${esc(t("next_due"))} ${fdate(m.next_due)}</div></div><button class="btn sm primary" data-done="${m.id}">${esc(t("done"))}</button></div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}
        </section>
        ${e.actions.length ? `<section class="card"><h2 style="margin-bottom:8px">${esc(t("linked_actions"))}</h2>${e.actions.map((a) => `<div class="item">${prio(a.priority, a.num)} <a href="#/actions/${a.id}">${esc(a.title)}</a> ${stChip(a.status)}</div>`).join("")}</section>` : ""}
      </div>
      <aside class="col1">${askPanel(e.id)}</aside>
    </div>`);
  $("#editE").onclick = () => equipmentDialog(e);
  $$("[data-done]").forEach((b) => (b.onclick = async () => { await api(`/api/maintenance/${b.dataset.done}/done`, { method: "POST", body: {} }); viewEquipmentOne(id); }));
  bindAsk(e.id);
}

// ---------- assistant ----------
function providerOptions() {
  const p = S.cfg.providers;
  const cur = localStorage.getItem("hd.provider") || S.cfg.default_provider;
  const loc = Object.entries(p).filter(([, v]) => v.local), cloud = Object.entries(p).filter(([, v]) => !v.local);
  const o = ([k, v]) => `<option value="${k}" ${k === cur ? "selected" : ""}>${esc(k === "search" ? t("provider_search") : v.label)}</option>`;
  return `<optgroup label="Local">${loc.map(o).join("")}</optgroup><optgroup label="Cloud">${cloud.map(o).join("")}</optgroup>`;
}
function askPanel(eqId = null, big = false) {
  return `<section class="card dark chat" id="ask" ${big ? 'style="min-height:60vh"' : ""}>
    <div class="head" style="margin:0"><h2>${esc(t("ask_manuals"))}</h2>
      <label class="tiny" style="display:flex;gap:6px;align-items:center;color:#D6D3CA">${esc(t("model"))}
        <select id="prov" style="height:34px;min-height:34px;padding:0 6px;background:var(--dark2);color:#fff;border-color:#4A4842">${providerOptions()}</select></label></div>
    <div class="tiny" style="color:#B8B4A8;margin-top:-6px">${esc(t("cite_note"))} ${esc(t("local_note"))}</div>
    <div id="msgs" class="chat"></div>
    <div class="sugg">${t("suggestions").split("|").map((s) => `<button type="button">${esc(s)}</button>`).join("")}</div>
    <form class="askbar" id="askf"><input id="askq" aria-label="${esc(t("ask_ph"))}" placeholder="${esc(t("ask_ph"))}" autocomplete="off">
      <button class="btn primary sm" style="height:40px" aria-label="→">→</button></form>
  </section>`;
}
function renderMsgs() {
  const box = $("#msgs");
  if (!box) return;
  box.innerHTML = S.chat.map((m) => m.role === "user"
    ? `<div class="msg me">${esc(m.content)}</div>`
    : `<div class="msg ${m.error ? "err" : "bot"}">${esc(m.content)}${m.sources && m.sources.length ? `<div style="display:grid;gap:6px;margin-top:10px">${m.sources.map((s) =>
        `<a class="src" target="_blank" rel="noopener" href="${docHref(s.doc_id, s.page)}"><b>[${s.n}] ${esc(s.folder ? s.folder + " · " : "")}${esc(s.filename)}${s.page ? " · p. " + s.page : ""}</b><div class="muted" style="white-space:normal">${esc(s.snippet).replaceAll("[", "<mark>").replaceAll("]", "</mark>")}</div></a>`).join("")}</div>` : ""}
        ${m.meta ? `<div class="tiny muted" style="margin-top:6px">${esc(m.meta)}</div>` : ""}</div>`).join("");
  box.lastElementChild?.scrollIntoView({ block: "nearest" });
}
function bindAsk(eqId = null) {
  renderMsgs();
  $("#prov").onchange = (e) => localStorage.setItem("hd.provider", e.target.value);
  $$("#ask .sugg button").forEach((b) => (b.onclick = () => { $("#askq").value = b.textContent; $("#askf").requestSubmit(); }));
  $("#askf").onsubmit = async (e) => {
    e.preventDefault();
    const q = $("#askq").value.trim();
    if (!q) return;
    $("#askq").value = "";
    const history = S.chat.filter((m) => !m.error).map(({ role, content }) => ({ role, content }));
    S.chat.push({ role: "user", content: q });
    S.chat.push({ role: "assistant", content: t("thinking"), pending: true });
    renderMsgs();
    try {
      const r = await api("/api/ask", { method: "POST", body: { question: q, provider: $("#prov").value, lang: S.lang, equipment_id: eqId, history } });
      S.chat.pop();
      S.chat.push({ role: "assistant", content: r.error ? `${t("error")} : ${r.error}` : r.answer || t("no_answer"), error: !!r.error, sources: r.sources, meta: r.provider === "search" ? "" : `${r.provider} · ${r.model || ""}` });
    } catch (err) {
      S.chat.pop();
      S.chat.push({ role: "assistant", content: `${t("error")} : ${err.message}`, error: true });
    }
    renderMsgs();
  };
}
function viewAssistant() {
  page(`${header(t("nav_assistant"), `<button class="btn" id="clr">${esc(t("delete"))}</button>`)}${askPanel(null, true)}`);
  $("#clr").onclick = () => { S.chat = []; renderMsgs(); };
  bindAsk(null);
}

// ---------- documents ----------
function indexBanner(st) {
  const p = st.progress;
  if (!st.indexing) return "";
  const pct = p && p.total ? Math.round((p.done / p.total) * 100) : 0;
  return `<div class="card" style="margin-bottom:14px;border:2px solid var(--accent)">
    <div class="small"><b>${esc(t("indexing"))}</b> ${p ? `${esc(p.source === "reports" ? t("docs_reports") : t("docs_manuals"))} · ${p.done}/${p.total} · ${esc(p.current)}` : ""}</div>
    <div class="bar"><i style="width:${pct}%"></i></div><div class="tiny muted" style="margin-top:6px">${esc(t("indexing_hint"))}</div></div>`;
}
async function viewDocuments(src = "reports") {
  clearTimeout(S.poll);
  const [docs, st] = await Promise.all([api(`/api/documents?source=${src}`), api("/api/index")]);
  const byFolder = {};
  docs.forEach((d) => (byFolder[d.folder || "—"] ||= []).push(d));
  page(`${header(t("nav_documents"), `<button class="btn" id="reidx" ${st.indexing ? "disabled" : ""}>${esc(t("reindex"))}</button>`)}
    ${indexBanner(st)}
    <div class="pills"><button class="pill ${src === "reports" ? "on" : ""}" data-s="reports">${esc(t("docs_reports"))}</button><button class="pill ${src === "manuals" ? "on" : ""}" data-s="manuals">${esc(t("docs_manuals"))}</button></div>
    <div class="small muted" style="margin-bottom:12px"><code>${esc(src === "reports" ? S.cfg.reports_dir : S.cfg.manuals_dir)}</code> · ${docs.length}</div>
    ${Object.entries(byFolder).map(([f, l]) => `<section class="card" style="margin-bottom:14px"><h3 style="margin-bottom:6px">${esc(f)}${l[0].equipment_id ? ` · <a href="#/equipment/${l[0].equipment_id}" class="small">${esc(l[0].equipment)}</a>` : ""}</h3>
      ${l.map((d) => `<div class="item"><span class="chip ${d.kind === "pdf" ? "ref" : ""}">${esc(d.kind.toUpperCase())}</span><div><a target="_blank" rel="noopener" href="${docHref(d.id)}">${esc(d.filename)}</a>
        <span class="tiny muted">${d.pages ? " · " + esc(t("pages", { n: d.pages })) : ""}${d.kind === "pdf" && d.indexed_chars < 50 ? " · " + esc(t("no_text")) : ""}</span></div></div>`).join("")}</section>`).join("") || `<div class="card empty">${esc(t("empty"))}</div>`}`);
  $$("[data-s]").forEach((b) => (b.onclick = () => viewDocuments(b.dataset.s)));
  $("#reidx").onclick = () => reindex(() => viewDocuments(src));
  if (st.indexing) S.poll = setTimeout(() => { if (location.hash.startsWith("#/documents")) viewDocuments(src); }, 3000);
}
async function reindex(after) {
  try {
    await api("/api/index", { method: "POST", body: {} });
    toast(t("indexing"));
  } catch (err) {
    toast(err.message === "busy" ? t("indexing_busy") : `${t("error")} : ${err.message}`);
  }
  after && setTimeout(after, 600);
}

// ---------- entrepreneurs ----------
const RBQ_URL = "https://www.pes.rbq.gouv.qc.ca/RegistreLicences";
async function viewContractors() {
  const list = await api("/api/contractors");
  page(`${header(t("nav_contractors"), `<a class="btn" target="_blank" rel="noopener" href="${RBQ_URL}">${esc(t("ct_verify"))}</a><button class="btn primary" id="newC">${esc(t("ct_add"))}</button>`)}
    <div class="note">${esc(t("ct_find_hint"))}</div>
    <div class="grid">${list.map((c) => `<div class="card" style="display:flex;flex-direction:column;gap:6px">
      <div class="eyebrow">${esc(c.trade)}</div><div style="font-family:var(--display);font-size:17px;font-weight:600">${esc(c.name)}</div>
      <div class="small">${[c.phone && `<a href="tel:${esc(c.phone)}">${esc(c.phone)}</a>`, c.email && `<a href="mailto:${esc(c.email)}">${esc(c.email)}</a>`, c.website && `<a target="_blank" rel="noopener" href="${esc(c.website)}">web</a>`].filter(Boolean).join(" · ")}</div>
      <div class="chips">${c.rbq_license ? `<span class="chip">RBQ ${esc(c.rbq_license)}</span>` : ""}${c.other_license ? `<span class="chip">${esc(c.other_license)}</span>` : ""}${c.license_checked ? `<span class="chip ok">${esc(t("license_ok", { d: fdate(c.license_checked) }))}</span>` : c.rbq_license ? `<span class="chip warn">${esc(t("license_todo"))}</span>` : ""}</div>
      <div class="small muted">${esc(c.notes)}</div>
      <div><button class="btn sm" data-ed="${c.id}">${esc(t("edit"))}</button> <button class="btn sm ghost danger" data-rm="${c.id}">${esc(t("delete"))}</button></div></div>`).join("")}</div>`);
  const edit = (c = {}) => dialog(c.id ? t("edit") : t("ct_add").replace("+ ", ""), `
    ${fld("name", t("company"), c.name, "text", "required")}${fld("trade", t("ct_trade"), c.trade)}
    ${fld("phone", t("ct_phone"), c.phone, "text")}${fld("email", t("ct_email"), c.email, "email")}
    ${fld("website", t("ct_web"), c.website, "url")}${fld("rbq_license", t("ct_rbq"), c.rbq_license)}
    ${fld("other_license", t("ct_other"), c.other_license)}${fld("license_checked", t("ct_checked"), c.license_checked, "date")}
    ${fld("notes", t("notes"), c.notes, "textarea")}`,
    async (data) => { await api(c.id ? `/api/contractors/${c.id}` : "/api/contractors", { method: c.id ? "PUT" : "POST", body: data }); viewContractors(); });
  $("#newC").onclick = () => edit();
  $$("[data-ed]").forEach((b) => (b.onclick = () => edit(list.find((c) => c.id === +b.dataset.ed))));
  $$("[data-rm]").forEach((b) => (b.onclick = async () => { if (confirm(t("confirm_delete"))) { await api(`/api/contractors/${b.dataset.rm}`, { method: "DELETE" }); viewContractors(); } }));
}

// ---------- coûts ----------
async function expenseDialog(pre = {}, after) {
  const [actions, contractors] = await Promise.all([api("/api/actions"), api("/api/contractors")]);
  dialog(t("costs_add").replace("+ ", ""), `
    ${fld("date", t("date"), today(), "date", "required")}${fld("amount", t("amount"), "", "number", 'step="0.01" required')}
    ${fld("category", t("category"))}${fld("description", t("description"))}
    ${sel("action_id", t("action"), [["", "—"], ...actions.map((a) => [a.id, `#${a.num} ${a.title}`])], pre.action_id)}
    ${sel("contractor_id", t("nav_contractors"), [["", "—"], ...contractors.map((c) => [c.id, c.name])], "")}`,
    async (data) => { await api("/api/expenses", { method: "POST", body: data }); toast(t("saved")); after && after(); });
}
async function viewCosts() {
  const [s, ex] = await Promise.all([api("/api/costs/summary"), api("/api/expenses")]);
  const maxB = Math.max(1, ...s.by_priority.map((p) => Math.max(p.budget, p.spent)));
  page(`${header(t("nav_costs"), `<button class="btn primary" id="newX">${esc(t("costs_add"))}</button>`)}
    <div class="row">
      <section class="card col2"><h2 style="margin-bottom:10px">${esc(t("costs_by_priority"))}</h2>
        ${s.by_priority.map((p) => `<div class="item" style="flex-direction:column;gap:6px"><div class="row" style="gap:8px;justify-content:space-between;width:100%">
          <span>${prio(p.priority)} <b>${esc(t("p" + p.priority))}</b></span><span class="small muted">${p.actions} · ${esc(t("unbudgeted", { n: p.unbudgeted }))}</span></div>
          <div class="small" style="width:100%">${esc(t("budget"))} ${money(p.budget)} · ${esc(t("spent"))} ${money(p.spent)}</div>
          <div class="bar" style="width:100%"><i style="width:${(p.budget / maxB) * 100}%;background:#CFCABD"></i></div>
          <div class="bar" style="width:100%;margin-top:0"><i style="width:${(p.spent / maxB) * 100}%"></i></div></div>`).join("")}
      </section>
      <section class="card col1"><h2 style="margin-bottom:8px">${esc(t("chosen_quotes"))}</h2>
        ${s.chosen_quotes.map((q) => `<div class="item small"><div style="flex:1">#${q.num} ${esc(q.title)}<div class="tiny muted">${esc(q.company || "")}</div></div><b>${money(q.amount)}</b></div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}
        <h3 style="margin:14px 0 6px">${esc(t("total"))}</h3>
        ${s.by_year.map((y) => `<div class="item small"><span style="flex:1">${esc(y.year)}</span><b>${money(y.total)}</b></div>`).join("") || `<div class="empty">${esc(t("empty"))}</div>`}
      </section>
    </div>
    <section class="card" style="margin-top:20px"><h2 style="margin-bottom:8px">${esc(t("costs_expenses"))}</h2>
      <div class="tablebox"><table><thead><tr><th>${esc(t("date"))}</th><th>${esc(t("description"))}</th><th>${esc(t("category"))}</th><th>${esc(t("amount"))}</th><th></th></tr></thead><tbody>
      ${ex.map((x) => `<tr><td class="small">${fdate(x.date)}</td><td>${esc(x.description)}${x.action_id ? ` <a class="chip" href="#/actions/${x.action_id}">${esc(t("action"))}</a>` : ""}</td><td class="small">${esc(x.category)}</td><td><b>${money(x.amount)}</b></td><td><button class="btn sm ghost danger" data-rm="${x.id}" aria-label="${esc(t("delete"))}">✕</button></td></tr>`).join("") || `<tr><td colspan="5" class="empty">${esc(t("empty"))}</td></tr>`}
      </tbody></table></div></section>`);
  $("#newX").onclick = () => expenseDialog({}, viewCosts);
  $$("[data-rm]").forEach((b) => (b.onclick = async () => { if (confirm(t("confirm_delete"))) { await api(`/api/expenses/${b.dataset.rm}`, { method: "DELETE" }); viewCosts(); } }));
}

// ---------- réglages ----------
async function viewSettings() {
  const c = await api("/api/config");
  S.cfg = c;
  const key = (name, set) => `<label>${esc(name)}<input type="password" name="${name}" placeholder="${esc(set ? "•••• " + t("key_set") : t("key_ph"))}" autocomplete="off"></label>`;
  page(`${header(t("nav_settings"), `<span class="small muted">${esc(t("version"))} ${esc(c.version)}</span>`)}
    <form id="sf" class="row">
      <div class="col2">
        <section class="card"><h2 style="margin-bottom:10px">${esc(t("settings_folders"))}</h2><div class="form">
          <label class="wide">${esc(t("manuals_dir"))}<input type="text" name="manuals_dir" value="${esc(c.manuals_dir)}"></label>
          <label class="wide">${esc(t("reports_dir"))}<input type="text" name="reports_dir" value="${esc(c.reports_dir)}"></label></div>
          <div style="margin-top:12px"><button type="button" class="btn" id="reidx">${esc(t("reindex"))}</button></div></section>
        <section class="card"><h2 style="margin-bottom:10px">${esc(t("settings_ai"))}</h2><div class="form">
          ${sel("default_provider", t("default_provider"), Object.entries(c.providers).map(([k, v]) => [k, k === "search" ? t("provider_search") : v.label]), c.default_provider)}
          <label>Timeout (s)<input type="number" name="llm_timeout" value="${esc(c.llm_timeout)}"></label>
          <label>Ollama URL<input type="text" name="ollama_url" value="${esc(c.ollama_url)}"></label>
          <label>Ollama ${esc(t("model"))}<input type="text" name="ollama_model" value="${esc(c.ollama_model)}" list="m-ollama"></label>
          <label>LM Studio URL<input type="text" name="lmstudio_url" value="${esc(c.lmstudio_url)}"></label>
          <label>LM Studio ${esc(t("model"))}<input type="text" name="lmstudio_model" value="${esc(c.lmstudio_model)}" list="m-lmstudio"></label>
          ${key("anthropic_api_key", c.anthropic_api_key)}
          <label>Claude ${esc(t("model"))}<input type="text" name="anthropic_model" value="${esc(c.anthropic_model)}" list="m-anthropic"></label>
          ${key("openai_api_key", c.openai_api_key)}
          <label>GPT ${esc(t("model"))}<input type="text" name="openai_model" value="${esc(c.openai_model)}" list="m-openai"></label>
        </div>
        <div class="row" style="gap:8px;margin-top:12px">${["ollama", "lmstudio", "anthropic", "openai"].map((p) => `<button type="button" class="btn sm" data-models="${p}">${esc(t("test_models"))} · ${esc(c.providers[p].label)}</button>`).join("")}</div>
        <div id="mres" class="small muted" style="margin-top:8px"></div>
        ${["ollama", "lmstudio", "anthropic", "openai"].map((p) => `<datalist id="m-${p}"></datalist>`).join("")}
        </section>
      </div>
      <div class="col1">
        <section class="card"><h2 style="margin-bottom:10px">${esc(t("settings_house"))}</h2><div class="form" style="grid-template-columns:1fr">
          <label>${esc(t("house_name"))}<input type="text" name="house_name" value="${esc(c.house_name)}"></label>
          <label>${esc(t("house_details"))}<input type="text" name="house_details" value="${esc(c.house_details)}"></label></div></section>
        <button class="btn primary">${esc(t("save"))}</button>
        <section class="card"><h2 style="margin-bottom:6px">${esc(t("profile_h"))}</h2><div class="small muted" style="margin-bottom:10px">${esc(t("profile_txt"))}</div>
          <div class="row" style="gap:8px"><a class="btn sm" href="/api/export">${esc(t("export"))}</a>
          <label class="btn sm" style="cursor:pointer">${esc(t("import"))}<input type="file" id="impf" accept=".json,application/json" style="display:none"></label></div></section>
      </div>
    </form>`);
  $("#impf").onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    try {
      const st = await api("/api/import", { method: "POST", body: JSON.parse(await f.text()) });
      toast(t("import_done", { a: st.actions, m: st.maintenance, e: st.equipment }));
    } catch (err) { toast(t("error") + " : " + err.message); }
  };
  $("#sf").onsubmit = async (e) => {
    e.preventDefault();
    const data = {};
    $$("#sf [name]").forEach((el) => { if (el.type === "password" && !el.value) return; data[el.name] = el.value; });
    S.cfg = { ...S.cfg, ...(await api("/api/config", { method: "PUT", body: data })) };
    S.cfg = await api("/api/config");
    renderHouse();
    toast(t("saved"));
  };
  $("#reidx").onclick = () => reindex();
  $$("[data-models]").forEach((b) => (b.onclick = async () => {
    const p = b.dataset.models;
    $("#mres").textContent = t("loading");
    const r = await api(`/api/models?provider=${p}`);
    $(`#m-${p}`).innerHTML = r.models.map((m) => `<option value="${esc(m)}">`).join("");
    $("#mres").textContent = r.error ? `${t("error")} : ${r.error}` : `${c.providers[p].label} : ${r.models.slice(0, 12).join(", ") || "—"}`;
  }));
}

// ---------- analyse IA ----------
async function viewReview(kind = "action") {
  clearTimeout(S.poll);
  const [st, props] = await Promise.all([api("/api/analyze"), api("/api/proposals?status=pending")]);
  S.pending = props.length;
  renderNav();
  const run = st.run;
  const running = run && run.status === "running";
  const pct = run && run.total_steps ? Math.round((run.done_steps / run.total_steps) * 100) : 0;
  const kinds = [["action", t("kind_action")], ["maintenance", t("kind_maintenance")], ["warranty", t("kind_warranty")]];
  const shown = props.filter((p) => p.kind === kind);
  const provs = Object.entries(S.cfg.providers).filter(([k]) => k !== "search");
  const cur = localStorage.getItem("hd.provider");
  const defProv = provs.some(([k]) => k === cur) ? cur : (S.cfg.default_provider !== "search" ? S.cfg.default_provider : "ollama");
  const runLine = !run ? t("rv_never") : running
    ? `${t("rv_running")} ${run.done_steps}/${run.total_steps} · ${run.current || ""}`
    : run.status === "error" ? `${t("error")} : ${run.error}`
    : run.status === "cancelled" ? t("rv_cancelled")
    : t("rv_last", { d: run.finished_at, n: run.proposals, p: run.provider + (run.model ? " · " + run.model : "") });
  const fmtData = (p) => {
    const d = p.data;
    if (p.kind === "action") return `<div class="row" style="gap:8px;align-items:center">${prio(d.priority)}<b>${esc(d.title)}</b></div>
      <div class="small" style="margin-top:4px">${esc(d.details)}</div><div class="small muted">${esc(d.why)}</div>
      <div class="chips"><span class="chip">${esc(d.category)}</span><span class="chip">${esc(d.who)}</span></div>`;
    if (p.kind === "maintenance") return `<b>${esc(d.title)}</b> <span class="chip">${esc(unitLabel(d.every_n, d.unit))}</span>
      <div class="small" style="margin-top:4px">${esc(d.details)}</div>${p.equipment ? `<div class="small muted">${esc(t("equipment"))} : ${esc(p.equipment)}</div>` : ""}`;
    return `<b>${esc(p.equipment || p.folder || "")}</b> <span class="chip">${d.years ? esc(t("years", { n: d.years })) : "?"}</span><div class="small" style="margin-top:4px">${esc(d.coverage)}</div>`;
  };
  page(`${header(t("nav_review"))}
    <section class="card" style="margin-bottom:20px">
      <div class="small muted" style="margin-bottom:12px">${esc(t("rv_intro"))}</div>
      <div class="form" style="align-items:end">
        ${sel("scope", t("rv_scope"), [["reports", t("rv_scope_reports") + ` (${st.todo_steps.reports})`], ["manuals", t("rv_scope_manuals") + ` (${st.todo_steps.manuals})`], ["all", t("all")]], "reports")}
        <label>${esc(t("model"))}<select name="provider">${provs.map(([k, v]) => `<option value="${k}" ${k === defProv ? "selected" : ""}>${esc(v.label)}</option>`).join("")}</select></label>
        <label style="flex-direction:row;align-items:center;gap:8px;font-weight:400"><input type="checkbox" name="force" style="width:20px;height:20px"> ${esc(t("rv_force"))}</label>
        <div>${running ? `<button class="btn" id="cancelRun">${esc(t("cancel"))}</button>` : `<button class="btn primary" id="startRun">${esc(t("rv_start"))}</button>`}</div>
      </div>
      <div class="small" style="margin-top:12px">${esc(runLine)}</div>
      ${running ? `<div class="bar"><i style="width:${pct}%"></i></div>` : ""}
      <div class="tiny muted" style="margin-top:8px">${esc(t("rv_privacy"))}</div>
    </section>
    <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:12px">
      <div class="pills" style="margin:0">${kinds.map(([k, l]) => `<button class="pill ${k === kind ? "on" : ""}" data-k="${k}">${esc(l)} (${props.filter((p) => p.kind === k).length})</button>`).join("")}</div>
      ${props.some((p) => p.verified && !p.duplicate_of && p.kind !== "warranty") ? `<button class="btn sm" id="bulk">${esc(t("rv_accept_verified"))}</button>` : ""}
    </div>
    ${shown.map((p) => `<section class="card" style="margin-bottom:12px">
      <div class="row" style="gap:16px;align-items:flex-start">
        <div style="flex:1 1 420px;min-width:0">${fmtData(p)}
          ${p.quote ? `<div class="small" style="margin-top:8px;border-left:3px solid var(--line);padding-left:10px;color:#4A4842">« ${esc(p.quote)} »</div>` : ""}
          <div class="chips">${p.doc_id ? `<a class="chip ref" target="_blank" rel="noopener" href="${docHref(p.doc_id, p.first_page)}">${esc(shortName((p.folder ? p.folder + "/" : "") + p.filename))} · p. ${esc(p.pages)}</a>` : ""}
            ${p.verified ? `<span class="chip ok">${esc(t("rv_verified"))}</span>` : `<span class="chip warn">${esc(t("rv_unverified"))}</span>`}
            ${p.duplicate_of ? `<span class="chip bad">${esc(t("rv_duplicate", { x: p.duplicate_of }))}</span>` : ""}</div>
        </div>
        <div class="row" style="gap:6px"><button class="btn sm primary" data-acc="${p.id}">${esc(t("rv_accept"))}</button>
          ${p.kind !== "warranty" ? `<button class="btn sm" data-edit="${p.id}">${esc(t("edit"))}</button>` : ""}
          <button class="btn sm ghost danger" data-rej="${p.id}">${esc(t("rv_reject"))}</button></div>
      </div></section>`).join("") || `<div class="card empty">${esc(props.length ? t("empty") : t("rv_none"))}</div>`}`);
  $$("[data-k]").forEach((b) => (b.onclick = () => viewReview(b.dataset.k)));
  const refresh = () => viewReview(kind);
  if ($("#startRun")) $("#startRun").onclick = async () => {
    const v = (n) => $(`[name=${n}]`);
    localStorage.setItem("hd.provider", v("provider").value);
    try { await api("/api/analyze", { method: "POST", body: { scope: v("scope").value, provider: v("provider").value, force: v("force").checked, lang: S.lang } }); }
    catch (err) { toast(t("error") + " : " + err.message); }
    refresh();
  };
  if ($("#cancelRun")) $("#cancelRun").onclick = async () => { await api(`/api/analyze/${run.id}/cancel`, { method: "POST", body: {} }); setTimeout(refresh, 800); };
  if ($("#bulk")) $("#bulk").onclick = async () => { const r = await api("/api/proposals/bulk", { method: "POST", body: { verified: true } }); toast(t("rv_bulk_done", { n: r.done })); refresh(); };
  $$("[data-acc]").forEach((b) => (b.onclick = async () => {
    try { await api(`/api/proposals/${b.dataset.acc}/accept`, { method: "POST", body: {} }); toast(t("saved")); } catch (err) { toast(t("error") + " : " + err.message); }
    refresh();
  }));
  $$("[data-rej]").forEach((b) => (b.onclick = async () => { await api(`/api/proposals/${b.dataset.rej}/reject`, { method: "POST", body: {} }); refresh(); }));
  $$("[data-edit]").forEach((b) => (b.onclick = () => {
    const p = props.find((x) => x.id === +b.dataset.edit), d = p.data;
    const fields = p.kind === "action"
      ? `${fld("title", t("title"), d.title, "text", "required")}${sel("priority", t("priority"), [1, 2, 3, 4].map((x) => [x, t("p" + x)]), d.priority)}
         ${fld("category", t("category"), d.category)}${fld("who", t("who"), d.who)}${fld("details", t("details"), d.details, "textarea")}${fld("why", t("why"), d.why, "textarea")}`
      : `${fld("title", t("title"), d.title, "text", "required")}${fld("every_n", "N", d.every_n, "number", 'min="1"')}
         ${sel("unit", "", ["day", "week", "month", "year"].map((u) => [u, t("u_" + u)]), d.unit)}${fld("details", t("details"), d.details, "textarea")}`;
    dialog(t("edit"), fields, async (data) => { await api(`/api/proposals/${p.id}/accept`, { method: "POST", body: { data } }); toast(t("saved")); refresh(); }, { saveLabel: t("rv_accept") });
  }));
  if (running) S.poll = setTimeout(() => { if (location.hash.startsWith("#/review")) refresh(); }, 2000);
}

// ---------- démarrage ----------
function renderHouse() {
  $("#house").innerHTML = `<b>${esc(S.cfg.house_name || t("my_house"))}</b>${esc(S.cfg.house_details)}`;
}
async function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/");
  const [p, a] = parts;
  renderNav();
  try {
    if (!p) await viewDashboard();
    else if (p === "actions") a ? await viewAction(+a) : await viewActions();
    else if (p === "calendar") await viewCalendar(a);
    else if (p === "equipment") a ? await viewEquipmentOne(+a) : await viewEquipment();
    else if (p === "documents") await viewDocuments();
    else if (p === "contractors") await viewContractors();
    else if (p === "costs") await viewCosts();
    else if (p === "assistant") viewAssistant();
    else if (p === "settings") await viewSettings();
    else if (p === "review") await viewReview();
    else if (p === "search") await viewSearch(decodeURIComponent(parts.slice(1).join("/")));
    else await viewDashboard();
  } catch (err) {
    page(`<div class="card msg err">${esc(t("error"))} : ${esc(err.message)}</div>`);
  }
  if (p !== "" && p !== undefined) renderNav();
}
async function start() {
  S.cfg = await api("/api/config");
  const ls = $("#langSel");
  ls.value = S.lang;
  ls.onchange = () => { S.lang = ls.value; localStorage.setItem("hd.lang", S.lang); renderHouse(); route(); };
  renderHouse();
  window.addEventListener("hashchange", route);
  route();
}
start();
})();
