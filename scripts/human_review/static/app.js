"use strict";

(() => {
  const $ = (selector) => document.querySelector(selector);
  const main = $("#main");
  const state = {
    boot: null, reviewer: "", data: { drafts: {}, records: [], counts: {} },
    route: "queue", packet: null, form: null, dirty: false, edit: 0,
    timer: null, saves: Promise.resolve(), navigating: false, request: 0,
    selectedCase: "", search: "", category: "all", casePage: 0,
    material: null, materialRequest: 0, submitting: false, pendingSubmission: null,
  };
  const steps = ["Brief", "Reference", "Cases", "Evidence", "Your review"];
  const labels = { specification: "Specification", domain: "Domain", reference: "Reference", oracle: "Oracle" };
  const verdictLabels = { approve: "Approve", reject: "Reject", unresolved: "Unresolved" };
  const escape = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
  const text = (value) => typeof value === "string" ? value : value == null ? "" : JSON.stringify(value, null, 2);
  const clone = (value) => JSON.parse(JSON.stringify(value));
  const person = (id) => state.boot?.reviewers.find((reviewer) => reviewer.id === id)?.name || id;
  const firstName = (id) => person(id).split(" ")[0];
  const packetName = (id) => state.boot?.packets.find((packet) => packet.id === id)?.title || `Mbpp/${id}`;
  const prettyDate = (value) => {
    if (!value) return "Saved locally";
    const date = new Date(value);
    return Number.isNaN(date.valueOf()) ? String(value) : date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  };
  const isInspected = (id) => state.form?.inspected_materials.includes(id);
  const key = (form) => form ? `${form.reviewer}:${form.packet_id}:${form.packet_hash}` : "";
  const unique = (items) => [...new Set(items)];

  async function api(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      headers: { ...(options.body ? { "Content-Type": "application/json", "X-Review-Token": state.boot.token } : {}), ...options.headers },
      cache: "no-store",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || data.message || `Request failed (${response.status}).`);
    return data;
  }

  let toastTimer;
  function toast(message) {
    clearTimeout(toastTimer);
    $("#toast").textContent = message;
    $("#toast").hidden = false;
    toastTimer = setTimeout(() => { $("#toast").hidden = true; }, 5500);
  }

  function saveLabel(label, error = false) {
    const element = $("#save-label");
    if (element) { element.textContent = label; element.parentElement.classList.toggle("error", error); }
  }

  function changed() {
    state.dirty = true;
    state.edit += 1;
    state.form.affirmed = false;
    delete state.form.submission_id;
    state.pendingSubmission = null;
    saveLabel("Unsaved changes");
    clearTimeout(state.timer);
    state.timer = setTimeout(() => persist().catch((error) => { saveLabel("Not saved — try Save draft", true); toast(error.message); }), 650);
  }

  function persist() {
    clearTimeout(state.timer);
    state.timer = null;
    if (!state.form || !state.dirty) return state.saves;
    const snapshot = clone(state.form);
    snapshot.affirmed = false;
    delete snapshot.submission_id;
    const edit = state.edit;
    const currentKey = key(snapshot);
    saveLabel("Saving locally…");
    const action = state.saves.catch(() => {}).then(async () => {
      const result = await api("/api/draft", { method: "POST", body: JSON.stringify(snapshot) });
      if (state.reviewer === snapshot.reviewer) state.data.drafts[snapshot.packet_id] = snapshot;
      if (key(state.form) === currentKey && state.edit === edit) {
        state.dirty = false;
        saveLabel(`Saved locally · ${new Date(result.saved_at || Date.now()).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`);
      }
      return result;
    });
    state.saves = action;
    return action;
  }

  async function flushDraft() {
    clearTimeout(state.timer);
    state.timer = null;
    if (state.dirty) await persist();
    else await state.saves.catch(() => {});
  }

  async function transition(action) {
    if (state.navigating || state.submitting) return;
    state.navigating = true;
    main.inert = true;
    $("#reviewer-select").disabled = true;
    const request = ++state.request;
    try {
      await flushDraft();
      await action(request);
      if (request === state.request) main.focus({ preventScroll: true });
    } catch (error) {
      toast(`Your current work is still here. ${error.message}`);
      saveLabel("Could not save — stay on this review", true);
    } finally {
      state.navigating = false;
      main.inert = false;
      $("#reviewer-select").disabled = false;
      $("#reviewer-select").value = state.reviewer;
    }
  }

  async function navigate(route) {
    await transition(async () => {
      state.route = route;
      state.packet = null;
      state.form = null;
      state.dirty = false;
      render();
      window.scrollTo({ top: 0, behavior: "instant" });
    });
  }

  async function changeReviewer(reviewer) {
    if (!state.boot.reviewers.some((entry) => entry.id === reviewer)) return;
    await transition(async (request) => {
      const data = await api(`/api/state?reviewer=${encodeURIComponent(reviewer)}`);
      if (request !== state.request) return;
      state.reviewer = reviewer;
      state.data = { drafts: {}, records: [], counts: {}, ...data };
      state.packet = null;
      state.form = null;
      state.dirty = false;
      state.route = "queue";
      try { localStorage.setItem("team18-reviewer", reviewer); } catch { /* Browser storage is optional. */ }
      render();
    });
  }

  function freshForm(packet, source = {}) {
    return {
      reviewer: state.reviewer, packet_id: packet.id, packet_hash: packet.packet_hash,
      step: Number.isInteger(source.step) ? Math.max(0, Math.min(4, source.step)) : 0,
      verdicts: { ...(source.verdicts || {}) }, rationale: source.rationale || "",
      inspected_materials: [...(source.inspected_materials || [])],
      inspected_cases: [...(source.inspected_cases || [])],
      opened_materials: [...(source.opened_materials || [])],
      ai_reasoning_opened: Boolean(source.ai_reasoning_opened),
      prior_exposure: source.prior_exposure || "", assistance: source.assistance || "",
      affirmed: false, ...(source.submission_id ? { submission_id: source.submission_id } : {}),
    };
  }

  async function openPacket(id, revise = false) {
    await transition(async (request) => {
      const packet = await api(`/api/packets/${encodeURIComponent(id)}`);
      if (request !== state.request) return;
      const draft = state.data.drafts[id];
      const prior = revise ? [...state.data.records].reverse().find((record) => record.packet_id === id && record.packet_hash === packet.packet_hash) : null;
      const source = prior || (draft?.packet_hash === packet.packet_hash ? draft : {});
      state.packet = packet;
      state.form = freshForm(packet, source);
      if (revise) { delete state.form.submission_id; state.form.step = 4; }
      state.route = "packet";
      state.dirty = false;
      state.selectedCase = packet.cases[0]?.id || "";
      state.search = "";
      state.category = "all";
      state.casePage = 0;
      state.pendingSubmission = null;
      render();
      if (draft && draft.packet_hash !== packet.packet_hash) toast("The packet changed. This review starts fresh; your earlier record remains preserved.");
      if (revise) toast("You are preparing a new record. The earlier record will remain unchanged.");
      window.scrollTo({ top: 0, behavior: "instant" });
    });
  }

  function updateSidebar() {
    const assigned = state.boot.packets.filter((packet) => packet.assignments.includes(state.reviewer));
    $("#queue-count").textContent = String(assigned.length);
    $("#saved-count").textContent = String(state.data.records.length);
    for (const button of document.querySelectorAll("[data-route]")) {
      const active = button.dataset.route === (state.route === "packet" ? "queue" : state.route);
      button.classList.toggle("active", active);
      if (active) button.setAttribute("aria-current", "page"); else button.removeAttribute("aria-current");
    }
    $("#breadcrumb").textContent = state.packet ? `Development reviews / Mbpp/${state.packet.id}` : { queue: "Development reviews", team: "Team workload", saved: "Your saved review records" }[state.route];
  }

  function render() {
    updateSidebar();
    if (state.route === "packet") renderPacket();
    else if (state.route === "team") renderTeam();
    else if (state.route === "saved") renderSaved();
    else renderQueue();
  }

  function renderQueue() {
    const packets = state.boot.packets.filter((packet) => packet.assignments.includes(state.reviewer));
    const recorded = new Set(state.data.records.map((record) => record.packet_id));
    const drafts = packets.filter((packet) => state.data.drafts[packet.id] && !recorded.has(packet.id)).length;
    const finished = packets.filter((packet) => recorded.has(packet.id)).length;
    const cards = packets.map((packet) => {
      const saved = recorded.has(packet.id);
      const draft = !saved && state.data.drafts[packet.id];
      const status = saved ? '<span class="badge saved">Record saved</span>' : draft ? '<span class="badge draft">Draft in progress</span>' : '<span class="badge">Ready to review</span>';
      return `<article class="packet-card ${packet.kind === "oracle" ? "featured" : ""}">
        <div class="card-top"><span class="packet-code">MBPP / ${escape(packet.id)}</span>${status}</div>
        <h3>${escape(packet.title)}</h3><p>${escape(packet.summary)}</p>
        <div class="card-bottom"><div class="card-meta">${packet.kind === "oracle" ? "Oracle decision" : "Specification + reference"} · ${escape(packet.case_count)} cases${packet.assignment_basis === "proposed" ? '<br><span class="badge proposed">Proposed pairing</span>' : ""}</div>
        <button type="button" class="button ${saved ? "secondary" : "primary"} small" data-action="open" data-id="${escape(packet.id)}">${saved ? "View packet" : draft ? "Continue" : "Start review"} <span aria-hidden="true">→</span></button></div>
      </article>`;
    }).join("");
    main.innerHTML = `<section class="page-heading"><div><span class="eyebrow">YOUR INDEPENDENT REVIEW</span><h1>A clear path through the evidence.</h1><p>${escape(firstName(state.reviewer))}, your assigned packets are ready. Work one at a time, keep your own notes, and pick up exactly where you left off.</p></div><button type="button" class="button secondary" data-route="team">See team workload <span aria-hidden="true">↗</span></button></section>
      <div class="summary-strip"><div class="summary-metric"><strong>${packets.length}</strong><span><b>Assigned to you</b>Across the shared review plan</span></div><div class="summary-metric"><strong>${drafts}</strong><span><b>Drafts in progress</b>Saved on this computer</span></div><div class="summary-metric"><strong>${finished}</strong><span><b>Packets with a record</b>Pending lead verification</span></div></div>
      <div class="section-heading"><h2>Your review queue</h2><span>Source → cases → your decision</span></div><div class="packet-grid">${cards}</div>
      <p class="page-note"><span aria-hidden="true">◌</span><span>These are development materials. The guide helps you navigate; your scientific verdict is yours. No code runs from this desk, and other reviewers’ answers are kept out of your review.</span></p>`;
  }

  function renderTeam() {
    const reviewers = state.boot.reviewers;
    const count = (reviewer, packet) => state.data.counts?.[reviewer]?.[packet] || 0;
    const rows = state.boot.packets.map((packet) => `<tr><td><button type="button" class="table-link" data-action="open" data-id="${escape(packet.id)}">Mbpp/${escape(packet.id)} · ${escape(packet.title)}</button><br><span class="muted small">${packet.kind === "oracle" ? "Separate oracle decision" : "Specification / domain / reference"}</span>${packet.assignment_basis === "proposed" ? '<br><span class="badge proposed">Proposed pairing</span>' : ""}</td>${reviewers.map((reviewer) => `<td>${packet.assignments.includes(reviewer.id) ? count(reviewer.id, packet.id) ? '<span class="badge saved">Record saved</span>' : '<span class="badge">To review</span>' : '<span class="muted" aria-label="Not assigned">—</span>'}</td>`).join("")}</tr>`).join("");
    main.innerHTML = `<section class="page-heading"><div><span class="eyebrow">SHARED WORK, INDEPENDENT JUDGMENT</span><h1>The work is split three ways.</h1><p>Six reference reviews per person across nine packets. Florin also has the separate Mbpp/429 oracle decision. Each reference still needs two different humans.</p></div></section>
      <div class="summary-strip">${reviewers.map((reviewer) => { const assignments = state.boot.packets.filter((packet) => packet.assignments.includes(reviewer.id)); const done = assignments.filter((packet) => count(reviewer.id, packet.id)).length; return `<div class="summary-metric"><strong>${done}<small>/${assignments.length}</small></strong><span><b>${escape(person(reviewer.id))}</b>Assigned packets with a local record</span></div>`; }).join("")}</div>
      <div class="table-wrap"><table class="workload-table"><thead><tr><th scope="col">Review packet</th>${reviewers.map((reviewer) => `<th scope="col">${escape(firstName(reviewer.id))}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>
      <div class="team-legend"><span><span class="badge proposed">Proposed pairing</span> New assignments for Mbpp/554 and Mbpp/11</span><span>“Record saved” is a local attestation, not scientific acceptance.</span></div><p class="page-note">Only records stored on this computer appear in these counts. Each reviewer exports their own records for lead reconciliation. Candidate custody remains with Aarnav.</p>`;
  }

  function renderSaved() {
    const records = [...state.data.records].reverse();
    main.innerHTML = `<section class="page-heading"><div><span class="eyebrow">YOUR REASONING, PRESERVED</span><h1>Saved review records.</h1><p>Your records are saved locally and remain pending lead verification. Revisions create a new record; earlier records stay intact.</p></div>${records.length ? `<a class="button primary" href="/api/export?reviewer=${encodeURIComponent(state.reviewer)}" download>Export my records <span aria-hidden="true">↓</span></a>` : ""}</section>
      ${records.length ? records.map((record) => `<article class="record-card"><div class="card-top"><span class="packet-code">MBPP / ${escape(record.packet_id)}</span><span class="badge saved">Pending lead verification</span></div><h3>${escape(packetName(record.packet_id))}</h3><div class="verdict-line">${Object.entries(record.verdicts || {}).map(([field, verdict]) => `<span class="verdict-chip">${escape(labels[field] || field)}: <strong>${escape(verdictLabels[verdict] || verdict)}</strong></span>`).join("")}</div><p>${escape(record.rationale)}</p><details><summary>Inspection and provenance</summary><p class="small">Materials: ${escape((record.inspected_materials || []).join(", ") || "None declared")}<br>Cases: ${escape((record.inspected_cases || []).join(", ") || "None declared")}</p><p class="small"><strong>Prior exposure:</strong> ${escape(record.prior_exposure)}<br><strong>Assistance:</strong> ${escape(record.assistance)}</p><p class="hash">Packet SHA-256: ${escape(record.packet_hash)}<br>Record: ${escape(record.record_id || record.submission_id)}</p></details><div class="record-footer"><span>${escape(prettyDate(record.saved_at || record.created_at))}</span><button type="button" class="button secondary small" data-action="revise" data-id="${escape(record.packet_id)}">Prepare a revision</button></div></article>`).join("") : `<div class="empty-state"><span class="empty-icon" aria-hidden="true">✓</span><h2>Your first record starts with a packet.</h2><p>Nothing has been approved for you. Open a packet, inspect its materials, and record your own conclusions when ready.</p><button type="button" class="button primary" data-route="queue">Open my queue <span aria-hidden="true">→</span></button></div>`}`;
  }

  function materialButtons() {
    return state.packet.materials.map((material) => `<div class="material-row"><div><strong>${escape(material.label)}</strong><small>${isInspected(material.id) ? "Marked inspected" : state.form.opened_materials.includes(material.id) ? "Opened · not marked inspected" : "Not opened"} · ${Math.ceil(material.size / 1024)} KB</small></div><button type="button" data-action="material" data-id="${escape(material.id)}">Open ↗</button></div>`).join("");
  }

  function provenancePanel() {
    return `<section class="panel"><span class="eyebrow">SOURCE MATERIALS</span><h3>Exact files, available throughout.</h3>${materialButtons()}<details><summary>Revision and hashes</summary><p class="hash">Source commit: ${escape(state.boot.source_commit)}<br>Packet SHA-256: ${escape(state.packet.packet_hash)}</p>${state.packet.materials.map((material) => `<p class="hash"><strong>${escape(material.label)}</strong><br>${escape(material.path)}<br>${escape(material.sha256)}</p>`).join("")}</details></section>`;
  }

  function briefStep() {
    const packet = state.packet;
    return `<div class="review-columns"><div><section class="panel"><span class="eyebrow">THE PROPOSED TASK</span><p class="specification text-block">${escape(packet.public_proposal.specification)}</p><div class="signature">${escape(packet.public_proposal.signature || packet.public_proposal.entry_point)}</div><h3>Proposed domain</h3><p class="text-block small">${escape(text(packet.public_proposal.domain))}</p>${packet.public_proposal.domain_clarification ? `<div class="callout"><strong>Domain clarification</strong><span class="text-block">${escape(text(packet.public_proposal.domain_clarification))}</span></div>` : ""}</section><section class="panel"><span class="eyebrow">ORIGINAL MATERIAL</span><h3>The upstream prompt and contract</h3><p class="text-block small">${escape(packet.upstream.prompt)}</p>${packet.upstream.contract ? `<div class="source-code">${escape(text(packet.upstream.contract))}</div>` : ""}<button type="button" class="button ghost" data-action="material" data-id="upstream">Open the exact upstream file ↗</button></section></div><div><section class="panel soft"><span class="eyebrow">WHAT YOU ARE DECIDING</span><p class="text-block small">${escape(packet.scope)}</p><details open><summary>Review guide · AI-prepared navigation</summary><ol class="guide-list">${packet.guide.map((item) => `<li><strong>${escape(item.title)}</strong>${escape(item.body)}</li>`).join("")}</ol></details></section>${provenancePanel()}</div></div>`;
  }

  function referenceStep() {
    const packet = state.packet;
    return `<div class="review-columns"><div><section class="panel"><span class="eyebrow">${packet.kind === "oracle" ? "ORACLE PROPOSAL" : "REFERENCE IMPLEMENTATION"}</span><h2>${packet.kind === "oracle" ? "Inspect the expected-result calculation." : "Read the reference against the specification."}</h2><pre class="source-code reference" tabindex="0">${escape(packet.kind === "oracle" ? text(packet.oracle_source || "(x + y - (x ^ y)) // 2\nBoolean cases retain conjunction and Boolean outputs.") : packet.upstream.reference_code)}</pre><p class="small muted">Read-only source. This app does not execute the implementation or prepared cases.</p>${packet.kind === "oracle" ? `<h3>Upstream reference for comparison</h3><pre class="source-code reference" tabindex="0">${escape(packet.upstream.reference_code)}</pre>` : ""}</section><section class="panel"><h3>Upstream assertions</h3><pre class="source-code" tabindex="0">${escape(text(packet.upstream.assertions))}</pre></section></div><div><section class="panel soft"><span class="eyebrow">YOUR OWN CHECK FIRST</span><h3>Trace a few contrasting inputs.</h3><p class="small">Compare the claimed behavior with the source. Pay attention to exact types, boundaries, mutation, and what the domain excludes. Use the Cases step to inspect retained examples.</p><details id="ai-reasoning" ${state.form.ai_reasoning_opened ? "open" : ""}><summary>Reveal AI-prepared reasoning</summary><p class="small muted">This is assistance, not independent proof. Revealing it is recorded separately from your own assistance declaration.</p><p class="text-block small">${escape(packet.ai_reasoning)}</p><h4>Prepared hand checks</h4><pre class="source-code">${escape(text(packet.hand_checks_display))}</pre></details></section><section class="panel"><h3>Historical exposure</h3><p class="text-block small">${escape(text(packet.historical_exposure))}</p><details><summary>Attribution</summary><p class="text-block small">${escape(text(packet.attribution))}</p></details></section>${provenancePanel()}</div></div>`;
  }

  function casesStep() {
    return `<div class="section-heading"><div><h2>Inspect the retained cases.</h2><p class="small muted">Inputs and expected values preserve their exact stored literals. Choose a row for its full details.</p></div><span id="inspection-count">${state.form.inspected_cases.length} marked inspected</span></div><div class="review-columns case-review-columns"><section><div class="case-toolbar"><input id="case-search" type="search" placeholder="Search IDs, inputs, or expected values" aria-label="Search retained cases" value="${escape(state.search)}"><select id="case-category" aria-label="Filter case category"><option value="all">All cases</option><option value="original">Original inputs</option><option value="control">Separate controls</option><option value="upstream">Upstream-only</option><option value="inspected">Marked inspected</option></select></div><div id="cases-list"></div></section><aside id="case-detail" class="case-detail"></aside></div><details><summary>Open exact prepared materials</summary>${materialButtons()}</details>`;
  }

  function filteredCases() {
    const query = state.search.toLowerCase().trim();
    return state.packet.cases.filter((entry) => {
      const control = entry.id.startsWith("C") || /control/.test(entry.role);
      const upstream = /upstream/.test(entry.classification);
      const category = state.category === "all" || state.category === "original" && !control || state.category === "control" && control || state.category === "upstream" && upstream || state.category === "inspected" && state.form.inspected_cases.includes(entry.id);
      return category && (!query || [entry.id, entry.args_display, entry.runtime_display, entry.expected_display, entry.classification].join(" ").toLowerCase().includes(query));
    });
  }

  function renderCases() {
    if (!$("#cases-list")) return;
    const entries = filteredCases();
    const size = 12;
    const pages = Math.max(1, Math.ceil(entries.length / size));
    state.casePage = Math.min(state.casePage, pages - 1);
    const selected = state.packet.cases.find((entry) => entry.id === state.selectedCase) || entries[0];
    const shown = entries.slice(state.casePage * size, (state.casePage + 1) * size);
    $("#case-category").value = state.category;
    $("#inspection-count").textContent = `${state.form.inspected_cases.length} marked inspected`;
    $("#cases-list").innerHTML = `<div class="table-wrap"><table class="case-table"><thead><tr><th scope="col">Case</th><th scope="col">Category</th><th scope="col">Inputs</th><th scope="col">Expected</th><th scope="col">Read</th></tr></thead><tbody>${shown.map((entry) => `<tr data-case="${escape(entry.id)}" class="${selected?.id === entry.id ? "selected" : ""}"><td><button type="button" class="table-link" data-action="case" data-id="${escape(entry.id)}">${escape(entry.id)}</button></td><td><span class="small muted">${escape(entry.id.startsWith("C") ? "Control" : /upstream/.test(entry.classification) ? "Upstream-only" : "Original")}</span></td><td><span class="case-cell">${escape(entry.args_display)}</span></td><td><span class="case-cell">${escape(entry.expected_display)}</span></td><td><input type="checkbox" data-case-check="${escape(entry.id)}" aria-label="I inspected case ${escape(entry.id)}" ${state.form.inspected_cases.includes(entry.id) ? "checked" : ""}></td></tr>`).join("") || '<tr><td colspan="5">No cases match this filter.</td></tr>'}</tbody></table></div><div class="case-pagination"><span>${entries.length} cases · page ${state.casePage + 1} of ${pages}</span><div><button type="button" class="button secondary small" data-action="case-prev" ${state.casePage === 0 ? "disabled" : ""} aria-label="Previous case page">←</button><button type="button" class="button secondary small" data-action="case-next" ${state.casePage >= pages - 1 ? "disabled" : ""} aria-label="Next case page">→</button></div></div>`;
    $("#case-detail").innerHTML = selected ? `<section class="panel"><div class="card-top"><span class="packet-code">CASE ${escape(selected.id)}</span><span class="badge">${escape(selected.classification.replaceAll("_", " "))}</span></div><h4>Original arguments</h4><pre class="source-code" tabindex="0">${escape(selected.args_display)}</pre>${selected.runtime_display ? `<h4>Runtime representation</h4><pre class="source-code" tabindex="0">${escape(selected.runtime_display)}</pre>` : ""}<h4>Prepared expected result</h4><pre class="source-code" tabindex="0">${escape(selected.expected_display)}</pre><dl><dt>Return type / element types</dt><dd>${escape(selected.return_type || "See source")}${selected.element_types_display ? ` · ${escape(selected.element_types_display)}` : ""}</dd><dt>Source position</dt><dd>${escape(selected.source)} · index ${escape(selected.source_index)} · request ${escape(selected.request_index)}</dd>${selected.mutation ? `<dt>Mutation contract</dt><dd>${escape(selected.mutation)}</dd>` : ""}${selected.oracle_status ? `<dt>Oracle status</dt><dd>${escape(selected.oracle_status)}</dd>` : ""}</dl><label class="check-label"><input type="checkbox" data-case-check="${escape(selected.id)}" ${state.form.inspected_cases.includes(selected.id) ? "checked" : ""}>I inspected this case</label></section>` : '<div class="panel"><p>No case selected.</p></div>';
  }

  function evidenceStep() {
    const evidence = state.packet.evidence;
    return `<div class="review-columns"><div><section class="panel"><span class="eyebrow">RETAINED EXECUTION EVIDENCE</span><h2>${evidence.available ? "Read the observed validation evidence." : "Prepared cases are not an execution result."}</h2><div class="callout ${evidence.available ? "info" : ""}"><strong>${evidence.available ? "An engineering observation" : "No execution evidence for this packet"}</strong>${escape(evidence.limitation)}</div>${evidence.summary_display ? `<h3>${evidence.available ? "Retained summary" : "Current status"}</h3><pre class="source-code" tabindex="0">${escape(evidence.summary_display)}</pre>` : ""}</section><section class="panel soft"><h3>Keep the claim as narrow as the evidence.</h3><p class="small">Passing prepared cases does not establish correctness over the whole domain. Your specification, domain and source reasoning are separate human judgments. A saved record is not an execution or research approval.</p></section></div><div>${provenancePanel()}</div></div>`;
  }

  function reviewStep() {
    const fields = state.packet.kind === "oracle" ? ["oracle"] : ["specification", "domain", "reference"];
    const instructions = { specification: "Is the proposed behavior clear and faithful to the task?", domain: "Do you accept the proposed input domain and any stated extensions?", reference: "Does the reference implement that specification within the accepted domain?", oracle: "Do you accept this expected-result calculation, including its retained Boolean cases?" };
    return `<div id="review-errors" class="form-error" role="alert" hidden></div><div class="review-columns"><section class="panel"><span class="eyebrow">YOUR SCIENTIFIC JUDGMENT</span><h2>Record your own conclusion.</h2><p class="small muted">There is no suggested verdict. “Unresolved” is a valid outcome when a question remains.</p>${fields.map((field) => `<fieldset class="verdict-field"><legend>${escape(labels[field])} · ${escape(instructions[field])}</legend><div class="verdict-options">${Object.entries(verdictLabels).map(([value, label]) => `<label class="verdict-option"><input type="radio" name="verdict-${field}" data-verdict="${field}" value="${value}" ${state.form.verdicts[field] === value ? "checked" : ""}>${label}</label>`).join("")}</div></fieldset>`).join("")}<div class="field"><label for="review-rationale">Your reasoning</label><p>Explain the behavior or cases you checked, your conclusion, and any uncertainty. Use your own words.</p><textarea id="review-rationale" class="rationale" data-field="rationale" maxlength="12000" placeholder="What convinced you, or what remains unresolved?">${escape(state.form.rationale)}</textarea></div><div class="field"><label for="review-exposure">Your prior exposure</label><p>What had you already seen about this task, source, proposed answer or cases? Write “None” if none.</p><textarea id="review-exposure" data-field="prior_exposure" maxlength="4000" placeholder="Describe your own prior exposure…">${escape(state.form.prior_exposure)}</textarea></div><div class="field"><label for="review-assistance">Assistance used in this review</label><p>Include this AI-prepared guide, any revealed reasoning, other AI tools, people or references. Be specific.</p><textarea id="review-assistance" data-field="assistance" maxlength="4000" placeholder="Describe what helped you review…">${escape(state.form.assistance)}</textarea></div></section><aside><section class="panel soft"><span class="eyebrow">YOUR INSPECTION RECORD</span><h3>Mark only what you inspected.</h3><p class="small">Opening a file does not mark it reviewed. These are your declarations about the material you actually used.</p><div class="review-checklist">${state.packet.materials.map((material) => `<label class="check-label"><input type="checkbox" data-material-check="${escape(material.id)}" ${isInspected(material.id) ? "checked" : ""}><span>${escape(material.label)}<br><small class="muted">${state.form.opened_materials.includes(material.id) ? "Opened in the file viewer" : "Not opened in the file viewer"}</small></span></label>`).join("")}</div><details open><summary>Cases marked inspected (${state.form.inspected_cases.length})</summary><p class="small text-block">${escape(state.form.inspected_cases.join(", ") || "None yet. Mark cases in the Cases step.")}</p><button type="button" class="button ghost small" data-action="step" data-step="2">Return to cases →</button></details><p class="small muted">Optional AI reasoning: ${state.form.ai_reasoning_opened ? "revealed or included in an opened proposal" : "not revealed"}.</p></section><section class="panel"><h3>What saving does</h3><p class="small">Creates a dated record bound to these exact materials. The lead still verifies authorship, content and the required distinct-human reviews before updating scientific records.</p><p class="small">You can export your records and make a new revision later.</p></section></aside></div>`;
  }

  function renderPacket() {
    const packet = state.packet;
    const step = state.form.step;
    const assigned = packet.assignments.includes(state.reviewer);
    main.innerHTML = `<section class="review-header"><button type="button" class="button ghost small" data-route="queue">← Back to my queue</button><div class="review-title-row"><div><span class="packet-code">MBPP / ${escape(packet.id)} <span class="badge ${packet.kind === "oracle" ? "oracle" : ""}">${packet.kind === "oracle" ? "Oracle decision only" : "Specification + reference"}</span></span><h1>${escape(packet.title)}</h1><p>Reviewing as ${escape(person(state.reviewer))} · ${packet.case_count} retained cases${packet.assignment_basis === "proposed" ? " · Proposed pairing" : ""}</p></div><div class="save-indicator"><span class="status-dot" aria-hidden="true"></span><span id="save-label">${state.dirty ? "Unsaved changes" : "Draft saves automatically"}</span></div></div></section>${!assigned ? '<div class="callout"><strong>You are not assigned to this packet.</strong>You can inspect the material here; the team workload shows its assigned reviewers.</div>' : ""}<nav class="step-nav" aria-label="Review steps">${steps.map((label, index) => `<button type="button" class="step-button ${step === index ? "active" : ""}" data-action="step" data-step="${index}" ${step === index ? 'aria-current="step"' : ""}><span>${index + 1}</span>${index === 1 && packet.kind === "oracle" ? "Oracle" : label}</button>`).join("")}</nav>${[briefStep, referenceStep, casesStep, evidenceStep, reviewStep][step]()}<footer class="step-footer"><button type="button" class="button ghost small" data-action="save-draft">Save draft</button><span class="footer-note">No scientific verdict is saved until you confirm it.</span><div class="footer-actions">${step > 0 ? `<button type="button" class="button secondary" data-action="step" data-step="${step - 1}">← Back</button>` : ""}${step < 4 ? `<button type="button" class="button primary" data-action="step" data-step="${step + 1}">Continue to ${escape(step === 0 && packet.kind === "oracle" ? "oracle" : steps[step + 1].toLowerCase())} <span aria-hidden="true">→</span></button>` : '<button type="button" class="button primary" data-action="preview">Preview my review <span aria-hidden="true">→</span></button>'}</div></footer>`;
    if (step === 2) renderCases();
  }

  function setStep(step) {
    if (!state.form || !Number.isInteger(step) || step < 0 || step > 4) return;
    state.form.step = step;
    changed();
    renderPacket();
    window.scrollTo({ top: 0, behavior: "instant" });
    main.focus({ preventScroll: true });
  }

  async function openMaterial(id) {
    const material = state.packet.materials.find((entry) => entry.id === id);
    if (!material) { toast("This material is not part of the packet."); return; }
    const packetId = state.packet.id;
    const request = ++state.materialRequest;
    state.material = id;
    const dialog = $("#material-dialog");
    $("#material-title").textContent = material.label;
    $("#material-path").textContent = `${material.path} · SHA-256 ${material.sha256}`;
    $("#material-text").textContent = "Loading the exact pinned file…";
    $("#material-inspected").checked = isInspected(id);
    $("#material-inspected").disabled = true;
    const path = `/api/materials/${encodeURIComponent(packetId)}/${encodeURIComponent(id)}`;
    $("#material-download").href = path;
    $("#material-download").setAttribute("download", material.path.split("/").pop());
    if (!dialog.open) dialog.showModal();
    try {
      const response = await fetch(path, { cache: "no-store" });
      if (!response.ok) throw new Error(`Could not open material (${response.status}).`);
      const content = await response.text();
      if (request !== state.materialRequest || !dialog.open || state.packet?.id !== packetId) return;
      $("#material-text").textContent = content;
      $("#material-inspected").disabled = false;
      const newlyOpened = !state.form.opened_materials.includes(id);
      state.form.opened_materials = unique([...state.form.opened_materials, id]);
      const aiWasOpened = state.form.ai_reasoning_opened;
      if (id === "proposal") state.form.ai_reasoning_opened = true;
      if (newlyOpened || aiWasOpened !== state.form.ai_reasoning_opened) changed();
    } catch (error) {
      if (request === state.materialRequest && dialog.open) $("#material-text").textContent = error.message;
    }
  }

  function markMaterial(id, checked) {
    if (!state.packet.materials.some((material) => material.id === id)) return;
    state.form.inspected_materials = checked ? unique([...state.form.inspected_materials, id]) : state.form.inspected_materials.filter((item) => item !== id);
    changed();
  }

  function validationErrors() {
    const errors = [];
    const fields = state.packet.kind === "oracle" ? ["oracle"] : ["specification", "domain", "reference"];
    if (fields.some((field) => !Object.hasOwn(verdictLabels, state.form.verdicts[field]))) errors.push("Choose a verdict for each decision. Unresolved is a valid choice.");
    if (!state.form.rationale.trim()) errors.push("Add your own reasoning.");
    if (!state.form.prior_exposure.trim()) errors.push("Describe your prior exposure, or write None.");
    if (!state.form.assistance.trim()) errors.push("Describe the assistance you used, including this guide.");
    if (Object.values(state.form.verdicts).includes("approve")) {
      const required = ["proposal", "upstream", "prepared", ...(state.packet.kind === "oracle" ? ["oracle"] : [])];
      const missing = required.filter((id) => !state.form.inspected_materials.includes(id));
      if (missing.length) errors.push(`Before an approval, inspect and explicitly mark these materials: ${missing.map((id) => state.packet.materials.find((material) => material.id === id)?.label || id).join(", ")}.`);
      if (!state.form.inspected_cases.length) errors.push("Before an approval, inspect and mark at least one case. Choose meaningful cases for your own reasoning.");
    }
    return errors;
  }

  async function preview() {
    const errors = validationErrors();
    const errorBox = $("#review-errors");
    errorBox.hidden = !errors.length;
    errorBox.textContent = errors.join("\n");
    if (errors.length) { errorBox.scrollIntoView({ block: "center", behavior: "smooth" }); return; }
    try { await flushDraft(); } catch (error) { toast(`Please save your draft before submitting. ${error.message}`); return; }
    state.form.affirmed = false;
    $("#affirm-review").checked = false;
    $("#submit-review").disabled = true;
    $("#submit-error").hidden = true;
    $("#affirm-label").textContent = `I am ${person(state.reviewer)}. These are my own conclusions about the materials I inspected. I have recorded my prior exposure and assistance.`;
    $("#preview-content").innerHTML = `<div class="preview-section"><h3>Mbpp/${escape(state.packet.id)} · ${escape(state.packet.title)}</h3><p class="muted">${escape(state.packet.scope)}</p></div><div class="preview-section"><h3>Your decisions</h3><p>${Object.entries(state.form.verdicts).map(([field, verdict]) => `${escape(labels[field] || field)}: <strong>${escape(verdictLabels[verdict])}</strong>`).join("<br>")}</p></div><div class="preview-section"><h3>Your reasoning</h3><p>${escape(state.form.rationale)}</p></div><div class="preview-section"><h3>What you inspected</h3><p>Materials: ${escape(state.form.inspected_materials.map((id) => state.packet.materials.find((material) => material.id === id)?.label || id).join(", ") || "None declared")}<br>Cases: ${escape(state.form.inspected_cases.join(", ") || "None declared")}</p></div><div class="preview-section"><h3>Prior exposure</h3><p>${escape(state.form.prior_exposure)}</p></div><div class="preview-section"><h3>Assistance</h3><p>${escape(state.form.assistance)}</p><p class="muted small">Optional AI reasoning or raw proposal opened: ${state.form.ai_reasoning_opened ? "Yes" : "No"}.</p></div><details><summary>Exact packet binding</summary><p class="hash">${escape(state.packet.packet_hash)}</p><p class="small muted">Opening and inspection declarations are retained separately. Your selected name is a declaration, not an authenticated identity.</p></details>`;
    $("#preview-dialog").showModal();
  }

  async function submitReview() {
    if (state.submitting || !$("#affirm-review").checked) return;
    state.submitting = true;
    $("#submit-review").disabled = true;
    $("#submit-review").textContent = "Saving your record…";
    $("#submit-error").hidden = true;
    const submission = state.pendingSubmission || { ...clone(state.form), affirmed: true, submission_id: state.form.submission_id || crypto.randomUUID() };
    state.pendingSubmission = submission;
    state.form.submission_id = submission.submission_id;
    try {
      const result = await api("/api/submit", { method: "POST", body: JSON.stringify(submission) });
      const record = result.record;
      if (!state.data.records.some((entry) => entry.record_id === record.record_id)) state.data.records.push(record);
      state.data.counts[state.reviewer] ||= {};
      state.data.counts[state.reviewer][state.packet.id] = state.data.records.filter((entry) => entry.packet_id === state.packet.id).length;
      state.dirty = false;
      state.pendingSubmission = null;
      $("#preview-dialog").close();
      state.form = null;
      state.packet = null;
      state.route = "saved";
      render();
      main.focus({ preventScroll: true });
      toast(result.duplicate ? "Your existing record is preserved. No duplicate was created." : "Your review record is saved locally, pending lead verification.");
    } catch (error) {
      $("#submit-error").textContent = `${error.message} Your draft remains here. Retrying uses the same record ID.`;
      $("#submit-error").hidden = false;
    } finally {
      state.submitting = false;
      $("#submit-review").textContent = state.pendingSubmission ? "Retry saving this record" : "Save review record →";
      $("#submit-review").disabled = !$("#affirm-review").checked;
    }
  }

  document.addEventListener("click", async (event) => {
    const route = event.target.closest("[data-route]");
    if (route) { event.preventDefault(); await navigate(route.dataset.route); return; }
    if (event.target.closest(".brand")) { event.preventDefault(); await navigate("queue"); return; }
    const button = event.target.closest("[data-action]");
    if (button && !button.disabled) {
      const action = button.dataset.action;
      if (action === "open" || action === "revise") await openPacket(button.dataset.id, action === "revise");
      else if (action === "step") setStep(Number(button.dataset.step));
      else if (action === "material") await openMaterial(button.dataset.id);
      else if (action === "close-material") { ++state.materialRequest; $("#material-dialog").close(); }
      else if (action === "close-preview" && !state.submitting) $("#preview-dialog").close();
      else if (action === "case") { state.selectedCase = button.dataset.id; renderCases(); }
      else if (action === "case-prev") { state.casePage -= 1; renderCases(); }
      else if (action === "case-next") { state.casePage += 1; renderCases(); }
      else if (action === "save-draft") { try { await flushDraft(); toast("Draft saved locally."); } catch (error) { toast(error.message); } }
      else if (action === "preview") await preview();
      else if (action === "submit") await submitReview();
      return;
    }
    const row = event.target.closest("tr[data-case]");
    if (row && !event.target.closest("input")) { state.selectedCase = row.dataset.case; renderCases(); }
  });

  document.addEventListener("input", (event) => {
    const target = event.target;
    if (target.id === "case-search") { state.search = target.value; state.casePage = 0; renderCases(); }
    else if (target.dataset.field && state.form) { state.form[target.dataset.field] = target.value; changed(); }
  });

  document.addEventListener("change", async (event) => {
    const target = event.target;
    if (target.id === "reviewer-select") { await changeReviewer(target.value); return; }
    if (target.id === "case-category") { state.category = target.value; state.casePage = 0; renderCases(); }
    else if (target.dataset.verdict && state.form) { state.form.verdicts[target.dataset.verdict] = target.value; changed(); }
    else if (target.dataset.caseCheck && state.form) {
      const id = target.dataset.caseCheck;
      const inDetail = Boolean(target.closest("#case-detail"));
      if (!state.packet.cases.some((entry) => entry.id === id)) return;
      state.form.inspected_cases = target.checked ? unique([...state.form.inspected_cases, id]) : state.form.inspected_cases.filter((entry) => entry !== id);
      changed(); renderCases();
      const scope = inDetail ? "#case-detail" : "#cases-list";
      document.querySelector(`${scope} [data-case-check="${CSS.escape(id)}"]`)?.focus({ preventScroll: true });
    } else if (target.dataset.materialCheck && state.form) markMaterial(target.dataset.materialCheck, target.checked);
    else if (target.id === "material-inspected" && state.form) markMaterial(state.material, target.checked);
    else if (target.id === "affirm-review") { state.form.affirmed = target.checked; $("#submit-review").disabled = !target.checked || state.submitting; }
  });

  document.addEventListener("toggle", (event) => {
    if (event.target.id === "ai-reasoning" && event.target.open && state.form && !state.form.ai_reasoning_opened) { state.form.ai_reasoning_opened = true; changed(); }
  }, true);

  $("#material-dialog").addEventListener("cancel", () => { ++state.materialRequest; });
  $("#material-dialog").addEventListener("close", () => { if (state.packet && !state.navigating) renderPacket(); });
  $("#preview-dialog").addEventListener("cancel", (event) => { if (state.submitting) event.preventDefault(); });
  window.addEventListener("beforeunload", (event) => { if (state.dirty || state.submitting) { event.preventDefault(); event.returnValue = ""; } });

  async function start() {
    try {
      state.boot = await api("/api/bootstrap");
      let remembered;
      try { remembered = localStorage.getItem("team18-reviewer"); } catch { /* Optional convenience only. */ }
      state.reviewer = state.boot.reviewers.some((reviewer) => reviewer.id === remembered) ? remembered : state.boot.default_reviewer;
      state.data = { drafts: {}, records: [], counts: {}, ...await api(`/api/state?reviewer=${encodeURIComponent(state.reviewer)}`) };
      $("#reviewer-select").innerHTML = state.boot.reviewers.map((reviewer) => `<option value="${escape(reviewer.id)}">${escape(reviewer.name)}</option>`).join("");
      $("#reviewer-select").value = state.reviewer;
      $("#reviewer-select").disabled = false;
      $("#connection-label").textContent = "· ready";
      render();
    } catch (error) {
      $("#connection-label").textContent = "· unavailable";
      main.innerHTML = `<div class="empty-state"><h1>The review desk could not open.</h1><p>${escape(error.message)}</p><p>Check that the local launcher is running, then reload this page. Existing files are unchanged.</p><button type="button" class="button primary" id="reload-app">Try again</button></div>`;
      $("#reload-app").addEventListener("click", () => location.reload());
    }
  }
  start();
})();
