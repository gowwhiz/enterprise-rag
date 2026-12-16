"use strict";
const $ = (id) => document.getElementById(id);
const escapeHTML = (val) =>
  String(val ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const paths = {
  search: "M17 17l5 5 M19 10.5a8.5 8.5 0 1 1-17 0 8.5 8.5 0 1 1 17 0",
  layers: "M12 2 2 7l10 5 10-5z M2 12l10 5 10-5 M2 17l10 5 10-5",
  chart: "M3 3v18h18 M8 16v-5 M13 16V5 M18 16V9",
  cpu: "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3",
  code: "M7 7l-5 5 5 5 M17 7l5 5-5 5 M14 4l-4 16",
  box: "M12 2 2 7v10l10 5 10-5V7z M2 7l10 5 10-5M12 12v10 M7 4.5l10 5",
  external: "M14 3h7v7m0-7L10 14M10 4H4v16h16v-6",
  panel: "M4 3h16q2 0 2 2v14q0 2-2 2H4q-2 0-2-2V5q0-2 2-2M9 3v18",
  right: "M9 6l6 6-6 6",
  down: "M6 9l6 6 6-6",
  arrow: "M4 12h16m-7-7 7 7-7 7",
  spark: "M10 3Q9 12 2 13q7 1 8 9 1-8 8-9-7-1-8-10 M19 2v6m-3-3h6",
  folder: "M3 5h6l2 3h10v12H3z M3 11h18",
  tune: "M3 6h5m5 0h8 M3 18h10m5 0h3M13 6a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0 M18 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0",
  shuffle:
    "M3 6h3c6 0 6 12 12 12h3m-3-3 3 3-3 3 M3 18h3q2 0 4-3 M14 9q2-3 4-3h3m-3-3 3 3-3 3",
  plus: "M12 4v16M4 12h16",
  close: "M5 5l14 14M5 19 19 5",
  play: "M6 4l14 8-14 8z",
  Runbooks: "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5Q17 3 12 6v14",
  Incidents: "M12 3 2 21h20z M12 10v4m0 3v.3",
  Policies: "M6 2h8l5 5v15H5V2z M14 2v6h5 M9 12h6m-6 4h5",
  Engineering: "M4 4h16v16H4z M8 9l3 3-3 3m6 0h2",
  up: "M6 18 18 6M7 6h11v11",
  chat: "M3 4h18v13H9l-6 4z",
  trash: "M3 6h18m-15 0 1 15h10l1-15 M9 6V3h6v3 M10 10v7m4-7v7",
  database:
    "M3 5c0-5 18-5 18 0s-18 5-18 0v14c0 5 18 5 18 0V5 M3 12c0 5 18 5 18 0",
};
function icon(name) {
  return `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
}
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
function landscape() {
  const hills = [
    [
      "#dbe9d5",
      "#a8c8ae",
      "M0 246 Q190 170 350 200 C510 230 545 128 650 140 S786 200 895 99 Q965 47 1070 103",
    ],
    [
      "#d2e6d2",
      "#96bda4",
      "M0 280 Q180 295 305 248 C461 207 510 235 630 183 S774 95 868 157 Q970 189 1070 116",
    ],
    [
      "#bdd9c5",
      "#78a992",
      "M0 300 Q250 180 420 250 C610 315 715 225 811 202 S981 81 1070 114",
    ],
    [
      "#a4cbb4",
      "#61987d",
      "M0 380 Q205 330 399 308 C514 285 668 286 815 219 S990 238 1070 143",
    ],
  ];
  let svg =
    '<svg viewBox="0 0 1050 325" preserveAspectRatio="xMaxYMid slice"><circle cx="832" cy="108" r="52" fill="#d9ec9c"/>';
  hills.forEach(([bg, line, d], idx) => {
    svg += `<path d="${d} V490 H0 Z" fill="${bg}"/>`;
    for (let i = 0; i < 38; i++)
      svg += `<path d="${d}" transform="translate(${-0.12 * i * idx} ${i * 4.8})" stroke="${line}" fill="none" opacity=".58" stroke-width=".85"/>`;
  });
  $("terrain").innerHTML = svg + "</svg>";
}
landscape();
const labels = {
  reranked: "Hybrid + rerank",
  hybrid: "Hybrid",
  dense: "Vector",
  bm25: "BM25",
};
const presets = [
  ["Runbooks", "What should I do if a settlement file is missing?"],
  ["Incidents", "What caused the checkout timeouts in INC-231?"],
  ["Policies", "How often should we send SEV-1 updates?"],
  ["Engineering", "What are the steps in a canary rollout?"],
  ["Runbooks", "When should we roll back a release?"],
  ["Policies", "How long are PostgreSQL backups kept?"],
  ["Incidents", "Why did dashboards stay stale in INC-267?"],
  ["Engineering", "How do consumers prevent duplicate events?"],
  ["Runbooks", "How do I replay a dead letter queue message?"],
];
let offset = 0,
  mode = "reranked",
  k = 5,
  info,
  docs = [],
  report,
  recent = [],
  timer,
  lastRequest = 0;
function prompts() {
  $("prompts").innerHTML = presets
    .slice(offset, offset + 3)
    .map(
      ([type, q], i) =>
        `<button class="prompt" data-prompt="${i + offset}"><span class="tile ${type}">${icon(type)}</span>${q}<span class="end">${icon("up")}</span></button>`,
    )
    .join("");
}
$("rotate").onclick = () => {
  offset = (offset + 3) % presets.length;
  prompts();
};
function toast(text) {
  clearTimeout(timer);
  $("toast").textContent = text;
  $("toast").hidden = false;
  timer = setTimeout(() => ($("toast").hidden = true), 4600);
}
function modal(title, body) {
  $("modalTitle").textContent = title;
  $("modalBody").innerHTML = body;
  $("modal").showModal();
}
$("close").onclick = () => $("modal").close();
function login() {
  modal(
    "Unlock workspace",
    '<form id="login"><label class="field">Workspace token<input type="password" id="token" required autocomplete="current-password"></label><button class="primary">Unlock</button></form>',
  );
  $("login").onsubmit = (e) => {
    e.preventDefault();
    sessionStorage.setItem("key", $("token").value);
    $("modal").close();
    init();
  };
}
async function api(path, config = {}) {
  const headers = {};
  if (sessionStorage.getItem("key"))
    headers.Authorization = "Bearer " + sessionStorage.getItem("key");
  if (config.body && !(config.body instanceof FormData))
    headers["Content-Type"] = "application/json";
  const res = await fetch("/api/" + path, { ...config, headers });
  if (res.status === 401) {
    login();
    throw Error("Enter your workspace token.");
  }
  if (!res.ok) {
    const msg = await res.json().catch(() => ({}));
    throw Error(
      typeof msg.detail === "string"
        ? msg.detail
        : "Request failed (" + res.status + ").",
    );
  }
  return res.json();
}
window.addEventListener("unhandledrejection", (e) => toast(e.reason.message));
function options(withAll = true) {
  return (
    (withAll ? '<option value="">All collections</option>' : "") +
    info.collections.map((c) => `<option>${escapeHTML(c)}</option>`).join("")
  );
}
async function refresh() {
  info = await api("workspace");
  $("status").textContent =
    info.generator === "chat" ? "LLM configured" : "Local models";
  $("count").textContent = info.documents;
  $("facts").innerHTML =
    icon("database") +
    `${info.documents} documents &nbsp;·&nbsp; ${info.passages} passages &nbsp;·&nbsp; ${info.collections.length} collections`;
  $("docSummary").textContent =
    `${info.documents} indexed documents across ${info.collections.length} collections.`;
}
function renderHistory() {
  $("clearHistory").hidden = !recent.length;
  $("recent").innerHTML = recent.length
    ? recent
        .map(
          (q, i) =>
            `<button data-recent="${i}" title="${escapeHTML(q)}">${icon("chat")}<span>${escapeHTML(q)}</span></button>`,
        )
        .join("")
    : "<p>Your questions will appear here during this session.</p>";
}
$("clearHistory").onclick = () => {
  recent = [];
  renderHistory();
};
$("about").onclick = () => {
  const entries = [
    ["Database", info.database],
    ["Embedding model", info.embedding],
    ["Vector dimensions", info.dimension],
    ["Cross-encoder", info.reranker],
    ["Answer mode", info.generator],
  ];
  modal(
    "System details",
    entries
      .map(
        ([key, value]) =>
          `<div class="kv"><span>${key}</span><strong>${escapeHTML(value)}</strong></div>`,
      )
      .join("") +
      "<p>Recent questions stay in this tab until you refresh or clear them. Document changes persist in the workspace.</p>",
  );
};
$("tune").setAttribute("aria-label", "Retrieval settings");
$("tune").onclick = () => {
  modal(
    "Retrieval settings",
    `<form id="settings"><label class="field">Method<select id="method">${Object.entries(
      labels,
    )
      .map(
        ([val, label]) =>
          `<option value="${val}" ${mode === val ? "selected" : ""}>${label}</option>`,
      )
      .join(
        "",
      )}</select></label><p>Hybrid combines keyword and vector rankings. Reranking scores each candidate against your question with a cross-encoder.</p><label class="field">Maximum sources<input id="limit" type="number" min="1" max="10" value="${k}" required></label><div class="actions"><button class="primary">Apply settings</button></div></form>`,
  );
  $("settings").onsubmit = (e) => {
    e.preventDefault();
    mode = $("method").value;
    k = Number($("limit").value);
    $("modeName").textContent = labels[mode];
    $("modal").close();
  };
};
function startOver() {
  lastRequest++;
  $("ask").classList.remove("answered");
  $("question").value = "";
  $("suggestions").hidden = false;
  $("results").hidden = true;
  $("submit").disabled = false;
}
async function route() {
  const current = ["documents", "evaluation"].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "ask";
  document
    .querySelectorAll("main>section")
    .forEach((el) => (el.hidden = el.id !== current));
  document
    .querySelectorAll("nav a")
    .forEach((a) => a.classList.toggle("current", a.dataset.page === current));
  $("crumb").textContent = current[0].toUpperCase() + current.slice(1);
  window.scrollTo(0, 0);
  if (current === "documents") {
    docs = await api("documents");
    renderDocs();
  }
  if (current === "evaluation") {
    report = await api("evaluation");
    renderReport();
  }
}
function renderAnswer(r) {
  const methods = {
    extractive: "Cited excerpts",
    gguf: "Local LLM",
    chat: "LLM answer",
    fallback: "Verbatim fallback",
    abstained: "Insufficient evidence",
  };
  const scores = {
    bm25: "BM25",
    cosine: "Cosine",
    rrf: "RRF",
    logit: "Cross-encoder",
  };
  const body =
    r.claims
      .map(
        (c) =>
          `<p>${escapeHTML(c.answer)} <button class="citation" data-cite="${c.source}" aria-label="Show source ${c.source}">${c.source}</button></p>`,
      )
      .join("") ||
    "<p>I couldn’t verify an answer from these documents. Try a different question or broaden the collection filter.</p>";
  $("results").innerHTML =
    `<div class="heading"><h2>Answer</h2><button class="link" id="reset">${icon("plus")}New question</button></div>
 <div class="answer">${body}</div><div class="sub">${methods[r.generator]} &nbsp;·&nbsp; ${labels[r.mode]} &nbsp;·&nbsp; ${Math.round(r.latency_ms)} ms ${r.cache !== "miss" ? "&nbsp;·&nbsp; " + r.cache + " cache" : ""}</div>
 <div class="heading sourceHeading"><h2>${r.claims.length ? "Sources" : "Nearest passages"} <span>${r.sources.length}</span></h2><button class="link" id="trace">${icon("chart")}Search details</button></div>
 <div class="box sources">${r.sources
   .map(
     (
       s,
       i,
     ) => `<details id="source${i + 1}"><summary><span class="num">${i + 1}</span><div>${escapeHTML(s.title)}<small>${escapeHTML(s.collection)} · ${escapeHTML(s.heading || s.name)} · p. ${s.page}</small></div>${icon("down")}</summary><div class="sourceContent">
 <p class="copy">${escapeHTML(s.body)}</p><div class="scores">${Object.entries(
   s.scores,
 )
   .filter(([, v]) => v != null)
   .map(
     ([key, v]) =>
       `<span>${scores[key]} ${v.toFixed(key === "rrf" ? 4 : 3)}</span>`,
   )
   .join("")}</div>
 <button data-open="${s.doc_id}" class="link">View document ${icon("up")}</button></div></details>`,
   )
   .join("")}</div>`;
  $("reset").onclick = () => {
    startOver();
    $("question").focus();
  };
  $("trace").onclick = () =>
    modal(
      "Search details",
      `<p>Queries after expansion</p>${r.queries.map((q) => `<p><strong>${escapeHTML(q)}</strong></p>`).join("")}<div class="kv"><span>Retrieval</span>${labels[r.mode]}</div><div class="kv"><span>Cache</span>${r.cache}</div><div class="kv"><span>Request time</span>${r.latency_ms} ms</div><div class="kv"><span>Generator</span>${methods[r.generator]}</div>${Object.entries(
        r.usage,
      )
        .map(
          ([n, v]) =>
            `<div class="kv"><span>${escapeHTML(n)}</span>${escapeHTML(v)}</div>`,
        )
        .join(
          "",
        )}<p>Expand each source to see its retrieval scores. The cross-encoder score measures relevance, not confidence in an answer.</p>`,
    );
}
async function askQuestion(q) {
  if (!q.trim()) {
    $("question").focus();
    return;
  }
  const id = ++lastRequest;
  if (location.hash !== "#ask") location.hash = "ask";
  $("question").value = q;
  $("ask").classList.add("answered");
  $("suggestions").hidden = true;
  $("results").hidden = false;
  $("submit").disabled = true;
  $("results").innerHTML =
    '<div class="running">Searching your documents…</div>';
  try {
    const r = await api("ask", {
      method: "POST",
      body: JSON.stringify({
        question: q,
        mode,
        k,
        collection: $("collection").value || null,
      }),
    });
    if (id !== lastRequest) return;
    recent = [q, ...recent.filter((item) => item !== q)].slice(0, 6);
    renderHistory();
    renderAnswer(r);
  } catch (e) {
    if (id === lastRequest) $("results").textContent = e.message;
  } finally {
    if (id === lastRequest) $("submit").disabled = false;
  }
}
$("queryBox").onsubmit = (e) => {
  e.preventDefault();
  askQuestion($("question").value);
};
$("question").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    if (!$("submit").disabled) $("queryBox").requestSubmit();
  }
};

function renderDocs() {
  const filter = $("docFilter").value,
    term = $("docSearch").value.toLowerCase();
  $("docList").innerHTML =
    docs
      .filter(
        (d) =>
          (!filter || d.collection === filter) &&
          [d.title, d.name].join(" ").toLowerCase().includes(term),
      )
      .map(
        (d) =>
          `<div class="docrow"><button data-open="${d.id}"><span class="tile ${d.collection}">${icon(d.collection)}</span><span>${escapeHTML(d.title)}<small>${escapeHTML(d.name)} · ${d.passages} ${d.passages === 1 ? "passage" : "passages"}</small></span></button><span class="tag">${escapeHTML(d.collection)}</span><button aria-label="Delete ${escapeHTML(d.name)}" data-remove="${d.id}">${icon("trash")}</button></div>`,
      )
      .join("") || '<p class="empty">No matching documents.</p>';
}
$("docSearch").oninput = renderDocs;
$("docFilter").onchange = renderDocs;
async function updateDocs() {
  $("docSearch").value = "";
  $("docFilter").value = "";
  startOver();
  await refresh();
  docs = await api("documents");
  renderDocs();
}
$("upload").onclick = () => {
  modal(
    "Add document",
    `<form id="addForm"><label class="field">Collection<select name="collection">${options(false)}</select></label><label class="field">Document<input name="file" type="file" required accept=".pdf,.txt,.md,.docx"></label>
 <p>Markdown, text, DOCX or searchable PDF up to 8 MiB. Uploading the same filename in the same collection replaces that document.</p>
 <div id="uploadError" class="error" role="alert"></div><div class="actions"><button id="index" class="primary">Index document</button></div></form>`,
  );
  $("addForm").onsubmit = async (e) => {
    e.preventDefault();
    const form = new FormData(e.target),
      button = $("index");
    if (form.get("file").size > 8388608) {
      $("uploadError").textContent = "The upload exceeds 8 MiB.";
      return;
    }
    button.disabled = true;
    button.textContent = "Indexing…";
    try {
      const r = await api("documents", { method: "POST", body: form });
      if ($("addForm")) $("modal").close();
      await updateDocs();
      toast(`Document ${r.status} · ${r.passages} passages`);
    } catch (err) {
      if ($("uploadError")) $("uploadError").textContent = err.message;
      else toast(err.message);
    } finally {
      button.disabled = false;
      button.textContent = "Index document";
    }
  };
};
async function openDocument(id) {
  const doc = await api("documents/" + id);
  modal(
    doc.title,
    `<p>${escapeHTML(doc.name)} · ${doc.collection} · ${doc.passages} passages</p>` +
      doc.content
        .map(
          (c) =>
            `<h3>${escapeHTML(c.heading || "Page " + c.page)}</h3><p>${escapeHTML(c.body)}</p>`,
        )
        .join(""),
  );
}
function deleteDocument(id) {
  const doc = docs.find((d) => d.id === id);
  modal(
    "Delete document?",
    `<p>This removes <strong>${escapeHTML(doc.name)}</strong> and its ${doc.passages} passages from search.</p><div class="actions"><button class="secondary" id="cancel">Cancel</button><button class="danger" id="delete">Delete document</button></div>`,
  );
  $("cancel").onclick = () => $("modal").close();
  $("delete").onclick = async () => {
    await api("documents/" + id, { method: "DELETE" });
    $("modal").close();
    await updateDocs();
    toast("Document removed");
  };
}
function renderReport() {
  if (!report.modes) {
    $("metrics").innerHTML = "<p>Run a benchmark to see results.</p>";
    return;
  }
  const answers = report.answers;
  const cards = [
    ["Answer keyword checks", answers.keyword_passes, report.questions],
    ["Correct abstentions", answers.correct_abstentions, report.negatives],
    ["Verified quotes", answers.verified_quotes, answers.total_quotes],
  ];
  $("metrics").innerHTML =
    `<div class="sub">${report.documents} sample documents · ${report.passages} passages · ${report.questions} answerable questions · ${report.negatives} unanswerable questions</div>
 <div class="metrics">${cards.map(([l, n, total]) => `<div class="metric box"><span>${l}</span><strong>${n} / ${total}</strong></div>`).join("")}</div>
 <h2>Retrieval comparison</h2>
 <div class="scroll box"><table><thead><tr><th>Method</th><th>Recall@5</th><th>MRR@5</th><th>nDCG@5</th><th>p95</th></tr></thead><tbody>${Object.entries(
   report.modes,
 )
   .map(
     ([m, v]) =>
       `<tr><td>${labels[m]}</td><td>${(100 * v.recall).toFixed(1)}%</td><td>${v.mrr.toFixed(3)}</td><td>${v.ndcg.toFixed(3)}</td><td>${v.p95_ms.toFixed(1)} ms</td></tr>`,
   )
   .join("")}</tbody></table></div>
 <p class="sub">${new Date(report.created).toLocaleString()} · Isolated sample run · Response caches off</p>
 <p class="copy">Recall measures coverage, MRR measures the rank of the first relevant passage, and nDCG rewards earlier relevant results. The answer checks use ${escapeHTML(answers.generator)} mode. Quote matching alone cannot verify a claim’s meaning.</p>
 <div class="heading sourceHeading"><h2>Answer checks</h2><button id="download" class="link">Download JSON ${icon("down")}</button></div>
 <div class="box trial">${answers.details.map((a) => `<details><summary>${escapeHTML(a.question)}<span class="${a.passed ? "success" : "warning"}">${a.passed ? "Passed" : "Missed"}</span>${icon("down")}</summary><p class="copy">${escapeHTML(a.answer || "No answer returned.")}</p><p class="copy">Expected: ${escapeHTML(a.expected?.join(", ") || (a.answerable ? "See labels" : "Abstain"))}</p></details>`).join("")}</div>`;
  $("download").onclick = () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }),
    );
    link.download = "kestrel-evaluation.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
}
$("run").onclick = async () => {
  $("run").disabled = true;
  $("metrics").innerHTML =
    '<div class="running">Evaluating four retrieval methods…</div>';
  try {
    report = await api("evaluation", { method: "POST" });
    toast("Benchmark complete");
  } finally {
    renderReport();
    $("run").disabled = false;
  }
};
document.addEventListener("click", (event) => {
  const el = event.target.closest("button,a");
  if (!el) return;
  const d = el.dataset;
  if (d.prompt !== undefined) askQuestion(presets[d.prompt][1]);
  if (d.recent !== undefined) askQuestion(recent[d.recent]);
  if (d.cite) {
    const section = $("source" + d.cite);
    section.open = true;
    section.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
  if (d.open) openDocument(d.open);
  if (d.remove) deleteDocument(d.remove);
  if (d.page === "ask" || el.classList.contains("brand")) startOver();
});
async function init() {
  try {
    await refresh();
    $("docFilter").innerHTML = $("collection").innerHTML = options();
    renderHistory();
    prompts();
    await route();
  } catch (err) {
    $("status").textContent = "Offline";
    toast(err.message);
  }
}
window.addEventListener("hashchange", route);
init();
