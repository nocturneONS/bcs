"""Minimal same-origin editorial review dashboard."""

EDITORIAL_DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>BetterCourtSide · Editorial Desk</title>
<style>
:root{font-family:Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif;color:#e8edf5;background:#0b1018;font-synthesis:none}
*{box-sizing:border-box}body{margin:0}button,input,select,textarea{font:inherit}
header{height:68px;border-bottom:1px solid #263244;display:flex;align-items:center;justify-content:space-between;padding:0 clamp(18px,4vw,56px);background:#101824}
.brand{font-weight:750;letter-spacing:.04em}.brand span{color:#7dd3c7}.muted{color:#91a0b5}.shell{max-width:1440px;margin:auto;padding:28px clamp(16px,4vw,56px)}
h1{font-size:clamp(25px,3vw,34px);margin:0 0 7px}.sub{margin:0;color:#91a0b5}
.topline{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin-bottom:24px;flex-wrap:wrap}
.toolbar{display:flex;gap:10px;flex-wrap:wrap}.panel{background:#121c29;border:1px solid #273548;border-radius:14px}
input,select,textarea{background:#0d1520;color:#e8edf5;border:1px solid #33445b;border-radius:9px;padding:11px 12px;min-width:0}
button{border:1px solid #3b5068;background:#1a293a;color:#e8edf5;border-radius:9px;padding:10px 14px;cursor:pointer}
button:hover{background:#243950}button.primary{background:#167c75;border-color:#24988e}button.danger{border-color:#75404b;color:#ffb6bd}
button:disabled{opacity:.45;cursor:not-allowed}.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:18px}
.stat{padding:16px}.stat b{font-size:25px;display:block;margin-top:4px}.stat small{color:#91a0b5}
.layout{display:grid;grid-template-columns:minmax(320px, .95fr) minmax(0,1.35fr);gap:16px;align-items:start}
.list{padding:12px}.list-head{display:flex;justify-content:space-between;align-items:center;padding:5px 5px 12px}
.topic{width:100%;text-align:left;display:block;margin:7px 0;padding:13px;background:#0f1824;border-color:#26384d}
.topic.active{border-color:#4fc5b5;background:#13252c}.topic-title{font-weight:650;line-height:1.35;margin-bottom:9px}
.meta{display:flex;gap:7px;flex-wrap:wrap;color:#91a0b5;font-size:12px}.pill{border-radius:99px;padding:3px 8px;background:#263447;color:#cbd6e5;font-size:11px}
.pill.high{background:#4b3324;color:#ffd2a6}.pill.selected,.pill.verified,.pill.cleared,.pill.approved{background:#16463f;color:#a8f0df}
.detail{padding:22px;min-height:460px}.detail h2{font-size:22px;line-height:1.3;margin:0 0 10px}.detail-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:18px 0}
.field{background:#0e1722;border:1px solid #27384c;border-radius:10px;padding:12px}.field small{display:block;color:#91a0b5;margin-bottom:5px}.field strong{font-size:13px}
.section{border-top:1px solid #273548;margin-top:18px;padding-top:17px}.section h3{font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#9eb0c5;margin:0 0 12px}
.actions{display:flex;gap:8px;flex-wrap:wrap}.notes{width:100%;min-height:72px;margin:8px 0;resize:vertical}
a{color:#82d8ce;overflow-wrap:anywhere}.history-item{padding:9px 0;border-bottom:1px solid #273548;font-size:13px}
.login{max-width:520px;margin:10vh auto;padding:24px}.login input{width:100%;margin:12px 0}.notice{padding:11px 13px;border-radius:9px;background:#30251a;color:#ffd5a8;font-size:13px;margin:14px 0}
.status{color:#9eafc2;font-size:13px;margin:12px 0}.empty{padding:34px 16px;text-align:center;color:#91a0b5}
@media(max-width:850px){.layout{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:480px){.detail-grid{grid-template-columns:1fr}.topline{align-items:flex-start}}
</style>
</head>
<body>
<header><div class="brand">BETTER<span>COURT</span>SIDE <span class="muted">/ EDITORIAL DESK</span></div><div class="muted" id="connection">Not connected</div></header>
<main class="shell">
<section id="login" class="panel login">
<h1>Editorial Desk</h1><p class="sub">Administrator access is required. Your token stays in this page's memory and is not saved in browser storage.</p>
<label for="token">Admin bearer token</label><input id="token" type="password" autocomplete="off" placeholder="Paste AI_RESEARCH_ADMIN_TOKEN">
<button class="primary" id="connect">Connect</button><div class="status" id="login-status"></div>
</section>
<section id="desk" hidden>
<div class="topline"><div><h1>Editorial review</h1><p class="sub">Review discovered topics, verify facts and document media rights.</p></div>
<div class="toolbar"><select id="filter"><option value="">All statuses</option><option value="pending_editor_selection">Needs selection</option><option value="selected">Selected</option><option value="deferred">Deferred</option><option value="rejected">Rejected</option></select><button id="refresh">Refresh</button><button id="disconnect">Disconnect</button></div></div>
<div class="stats">
<div class="panel stat"><small>Topics loaded</small><b id="count-total">0</b></div>
<div class="panel stat"><small>Awaiting selection</small><b id="count-pending">0</b></div>
<div class="panel stat"><small>Fact-check verified</small><b id="count-facts">0</b></div>
<div class="panel stat"><small>Rights cleared</small><b id="count-rights">0</b></div>
</div>
<div class="layout"><section class="panel list"><div class="list-head"><strong>Topic shortlist</strong><span class="muted" id="list-count">0</span></div><div id="topics"><div class="empty">Connect to load topics.</div></div></section>
<section class="panel detail" id="detail"><div class="empty">Select a topic to inspect its source and review status.</div></section></div>
<div class="notice">Publishing is disabled. This dashboard has no publish button and cannot upload content.</div>
</section>
</main>
<script>
(() => {
  let token = "";
  let topics = [];
  let selectedId = null;
  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value ?? "");
  const auth = () => ({Authorization: "Bearer " + token});
  const label = (value) => esc(value || "—").replaceAll("_", " ");
  const pill = (value) => '<span class="pill ' + esc(value) + '">' + label(value) + '</span>';
  const safeUrl = (value) => {
    try { const u = new URL(value); return u.protocol === "https:" ? u.href : ""; }
    catch (_) { return ""; }
  };
  async function api(path, options = {}) {
    const response = await fetch(path, { ...options, headers: {...auth(), ...(options.headers || {})} });
    if (response.status === 401) throw new Error("Authorization failed. Check the administrator token.");
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.detail || "Request failed (" + response.status + ").");
    return body;
  }
  function status(message, target = "connection") { $(target).textContent = message; }
  async function connect() {
    token = $("token").value.trim();
    if (!token) { status("Enter the administrator token.", "login-status"); return; }
    try {
      await loadTopics();
      $("login").hidden = true; $("desk").hidden = false;
      status("Connected · admin API");
    } catch (error) {
      token = ""; status(error.message, "login-status");
    }
  }
  async function loadTopics() {
    const query = $("filter").value;
    const data = await api("/api/v1/editorial/topics?limit=200" + (query ? "&status=" + encodeURIComponent(query) : ""));
    topics = data.topics || [];
    renderList();
    updateStats();
    if (selectedId && topics.some(t => t.id === selectedId)) renderDetail(selectedId);
    else if (topics.length) { selectedId = topics[0].id; renderDetail(selectedId); }
    else { selectedId = null; $("detail").innerHTML = '<div class="empty">No topics match this filter.</div>'; }
    $("list-count").textContent = String(topics.length);
  }
  function updateStats() {
    $("count-total").textContent = topics.length;
    $("count-pending").textContent = topics.filter(t => t.editorial_status === "pending_editor_selection").length;
    $("count-facts").textContent = topics.filter(t => t.fact_check_status === "verified").length;
    $("count-rights").textContent = topics.filter(t => t.rights_status === "cleared").length;
  }
  function renderList() {
    const root = $("topics"); root.replaceChildren();
    if (!topics.length) { root.innerHTML = '<div class="empty">No topics found.</div>'; return; }
    topics.forEach(topic => {
      const button = document.createElement("button");
      button.className = "topic" + (topic.id === selectedId ? " active" : "");
      const title = document.createElement("div"); title.className = "topic-title"; title.textContent = topic.title;
      const meta = document.createElement("div"); meta.className = "meta";
      meta.innerHTML = pill(topic.editorial_status) + pill(topic.priority) + '<span>Score ' + esc(topic.triage_score) + '</span>';
      button.append(title, meta);
      button.addEventListener("click", () => { selectedId = topic.id; renderList(); renderDetail(topic.id); });
      root.append(button);
    });
  }
  async function renderDetail(id) {
    const topic = topics.find(t => t.id === id); if (!topic) return;
    selectedId = id;
    const root = $("detail"); root.replaceChildren();
    const h = document.createElement("h2"); h.textContent = topic.title; root.append(h);
    const source = safeUrl(topic.source_url);
    const sourceLine = document.createElement("p"); sourceLine.className = "muted";
    sourceLine.textContent = (topic.publisher || "Unknown publisher") + " · " + (topic.source_published_at || "Date unknown");
    root.append(sourceLine);
    if (source) { const a = document.createElement("a"); a.href = source; a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = "Open original source ↗"; root.append(a); }
    const grid = document.createElement("div"); grid.className = "detail-grid";
    const fields = [
      ["Editorial", topic.editorial_status], ["Fact-check", topic.fact_check_status],
      ["Media rights", topic.rights_status], ["Approval", topic.approval_status],
      ["Publishing", topic.publish_status], ["Pillar", topic.suggested_pillar],
      ["Triage score", topic.triage_score], ["Priority", topic.priority]
    ];
    fields.forEach(([name,value]) => {
      const box = document.createElement("div"); box.className = "field";
      const small = document.createElement("small"); small.textContent = name;
      const strong = document.createElement("strong"); strong.textContent = label(value);
      box.append(small,strong); grid.append(box);
    });
    root.append(grid);
    const textBlock = (heading, content) => {
      const section = document.createElement("div"); section.className = "section";
      const h3 = document.createElement("h3"); h3.textContent = heading;
      const p = document.createElement("p"); p.textContent = content || "Not provided.";
      section.append(h3,p); root.append(section);
    };
    const research = topic.research && typeof topic.research === "object" ? topic.research : {};
    textBlock("Research source page", research.source_page_title);
    textBlock("Research summary (AI suggestion, not verified)", research.research_summary);
    textBlock("Suggested angle", topic.suggested_angle);
    textBlock("Story direction", topic.story_direction);
    textBlock("Source license", [research.source_license, research.source_license_url].filter(Boolean).join(" · "));
    textBlock("Media rights note", research.media_rights_note);
    const claimsSection = document.createElement("div"); claimsSection.className = "section";
    const claimsHeading = document.createElement("h3"); claimsHeading.textContent = "Candidate claims — verify independently";
    claimsSection.append(claimsHeading);
    const claims = Array.isArray(research.candidate_claims) ? research.candidate_claims : [];
    if (!claims.length) {
      const emptyClaims = document.createElement("p"); emptyClaims.textContent = "No candidate claims were returned. Do not infer missing facts.";
      claimsSection.append(emptyClaims);
    } else {
      claims.forEach(claim => {
        const card = document.createElement("div"); card.className = "field";
        const statement = document.createElement("strong"); statement.textContent = claim.statement || "Unspecified claim";
        const meta = document.createElement("small");
        meta.textContent = "Confidence: " + (claim.confidence || "unknown") + " · Sources: " + ((claim.source_ids || []).join(", ") || "none");
        card.append(statement, meta);
        (claim.verification_questions || []).forEach(question => {
          const q = document.createElement("p"); q.className = "muted"; q.textContent = "Verify: " + question; card.append(q);
        });
        claimsSection.append(card);
      });
    }
    root.append(claimsSection);
    const missing = Array.isArray(research.missing_information) ? research.missing_information : [];
    textBlock("Missing information to research", missing.join(" · "));
    textBlock("Editorial notes", topic.decision_notes);
    const review = document.createElement("div"); review.className = "section";
    const heading = document.createElement("h3"); heading.textContent = "Record a decision";
    const notes = document.createElement("textarea"); notes.className = "notes"; notes.placeholder = "Reviewer notes (optional)"; notes.id = "decision-notes";
    const groups = [
      [["Select topic","select","primary"],["Defer","defer",""],["Reject","reject","danger"]],
      [["Mark facts verified","mark_fact_checked",""],["Clear media rights","clear_rights",""]],
      [["Approve for production","approve","primary"]]
    ];
    review.append(heading,notes);
    groups.forEach(group => {
      const row = document.createElement("div"); row.className = "actions"; row.style.margin = "8px 0";
      group.forEach(([caption,action,style]) => {
        const button = document.createElement("button"); button.textContent = caption; if(style) button.className = style;
        if (action === "approve" && (topic.fact_check_status !== "verified" || topic.rights_status !== "cleared")) button.disabled = true;
        button.addEventListener("click", () => recordDecision(id, action, notes.value));
        row.append(button);
      });
      review.append(row);
    });
    root.append(review);
    const history = document.createElement("div"); history.className = "section";
    const histHead = document.createElement("h3"); histHead.textContent = "Decision history";
    const histBody = document.createElement("div"); histBody.className = "status"; histBody.textContent = "Loading audit trail…";
    history.append(histHead,histBody); root.append(history);
    try {
      const data = await api("/api/v1/editorial/topics/" + encodeURIComponent(id) + "/decisions");
      histBody.replaceChildren();
      if (!data.decisions.length) histBody.textContent = "No decisions recorded yet.";
      data.decisions.forEach(event => {
        const item = document.createElement("div"); item.className = "history-item";
        item.textContent = label(event.action) + " · " + (event.actor || "admin") + " · " + (event.created_at || "") + (event.notes ? " — " + event.notes : "");
        histBody.append(item);
      });
    } catch (error) { histBody.textContent = error.message; }
  }
  async function recordDecision(id, action, notes) {
    try {
      await api("/api/v1/editorial/topics/" + encodeURIComponent(id) + "/decisions", {
        method: "POST", headers: {"Content-Type":"application/json"},
        body: JSON.stringify({action, notes: notes.trim() || null})
      });
      status("Decision saved · " + action);
      await loadTopics();
    } catch (error) { status(error.message); }
  }
  function disconnect() {
    token = ""; topics = []; selectedId = null; $("token").value = "";
    $("desk").hidden = true; $("login").hidden = false; status("Not connected");
    status("", "login-status");
  }
  $("connect").addEventListener("click", connect);
  $("token").addEventListener("keydown", event => { if (event.key === "Enter") connect(); });
  $("refresh").addEventListener("click", () => loadTopics().catch(error => status(error.message)));
  $("filter").addEventListener("change", () => loadTopics().catch(error => status(error.message)));
  $("disconnect").addEventListener("click", disconnect);
})();
</script>
</body>
</html>
"""
