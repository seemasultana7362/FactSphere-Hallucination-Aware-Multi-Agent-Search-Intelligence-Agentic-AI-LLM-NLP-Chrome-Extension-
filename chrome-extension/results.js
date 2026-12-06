import { DEFAULT_SETTINGS, normalizeBackendUrl } from "./config.js";

const STORAGE_KEYS = {
  HISTORY: "factsphere_history",
  LAST_RESULT: "factsphere_last_result",
  TEMP_RESULTS: "factsphere_temp_results",
};

const AGENT_DESCRIPTIONS = {
  perception: { name: "1. Perception Agent", role: "Retrieved external search evidence" },
  cleaning: { name: "2. Cleaning Agent", role: "Deduplicated & filtered sources" },
  reasoning: { name: "3. Reasoning Agent", role: "Analyzed stances & contradictions" },
  verdict: { name: "4. Verdict Agent", role: "Synthesized grounded verdict" },
};

let currentReport = null;

function safeExternalUrl(raw) {
  if (!raw || typeof raw !== "string") return "";
  try {
    const parsed = new URL(raw);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.href;
    }
  } catch {
    return "";
  }
  return "";
}

function showBanner(elId, message) {
  const el = document.getElementById(elId);
  if (!message) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.textContent = String(message);
  el.hidden = false;
}

function createLink(href, label, className) {
  const safe = safeExternalUrl(href);
  if (!safe) {
    const span = document.createElement("span");
    span.className = className || "";
    span.textContent = label || "Source";
    return span;
  }
  const a = document.createElement("a");
  a.href = safe;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  if (className) a.className = className;
  a.textContent = label || safe;
  return a;
}

function renderEvidenceList(containerId, items, emptyText) {
  const container = document.getElementById(containerId);
  container.textContent = "";
  if (!items || items.length === 0) {
    const p = document.createElement("p");
    p.className = "empty-note";
    p.textContent = emptyText;
    container.append(p);
    return;
  }

  for (const item of items) {
    const card = document.createElement("article");
    card.className = "evidence-item";
    card.append(createLink(item.url, item.title || item.domain || "Source", "evidence-title"));

    const meta = document.createElement("div");
    meta.className = "evidence-meta";
    if (item.domain) {
      const dom = document.createElement("span");
      dom.textContent = item.domain;
      meta.append(dom);
    }
    if (item.credibility_label) {
      const tier = document.createElement("span");
      tier.className = "tier-pill";
      tier.textContent = item.credibility_label;
      meta.append(tier);
    }
    card.append(meta);

    if (item.excerpt) {
      const ex = document.createElement("p");
      ex.className = "evidence-excerpt";
      ex.textContent = item.excerpt;
      card.append(ex);
    }
    if (item.note) {
      const note = document.createElement("p");
      note.className = "evidence-note";
      note.textContent = `Reasoning: ${item.note}`;
      card.append(note);
    }
    container.append(card);
  }
}

function renderSources(sources) {
  const list = document.getElementById("sources-list");
  list.textContent = "";
  document.getElementById("src-count").textContent = String(sources.length);

  if (sources.length === 0) {
    const p = document.createElement("p");
    p.className = "empty-note";
    p.textContent = "No external sources were retrieved for this verification.";
    list.append(p);
    return;
  }

  for (const src of sources) {
    const row = document.createElement("article");
    row.className = "source-row";
    row.append(createLink(src.url, src.title || src.domain || src.url, "source-title"));

    const meta = document.createElement("div");
    meta.className = "source-meta";

    const stance = src.stance || "NEUTRAL";
    const stancePill = document.createElement("span");
    stancePill.className = `stance-pill stance-${stance}`;
    stancePill.textContent = stance;
    meta.append(stancePill);

    if (src.domain) {
      const dom = document.createElement("span");
      dom.textContent = src.domain;
      meta.append(dom);
    }
    if (src.credibility_label) {
      const tier = document.createElement("span");
      tier.className = "tier-pill";
      tier.textContent = src.credibility_label;
      meta.append(tier);
    }
    if (src.provider) {
      const prov = document.createElement("span");
      prov.textContent = `via ${src.provider}`;
      meta.append(prov);
    }
    row.append(meta);

    if (src.snippet) {
      const snip = document.createElement("p");
      snip.className = "evidence-excerpt";
      snip.textContent = src.snippet;
      row.append(snip);
    }
    list.append(row);
  }
}

function renderAgents(agents) {
  const grid = document.getElementById("agents-grid");
  grid.textContent = "";
  const map = agents || {};
  for (const key of ["perception", "cleaning", "reasoning", "verdict"]) {
    const info = AGENT_DESCRIPTIONS[key];
    const status = String(map[key] || "completed").toLowerCase();
    const card = document.createElement("div");
    card.className = "agent-card";

    const title = document.createElement("div");
    title.className = "agent-title";
    title.textContent = info.name;

    const role = document.createElement("div");
    role.className = "agent-role";
    role.textContent = info.role;

    const badge = document.createElement("span");
    badge.className = `agent-status agent-status-${status}`;
    badge.textContent = status;

    card.append(title, role, badge);
    grid.append(card);
  }
}

function renderPageClaims(claims, summaryCounts) {
  const section = document.getElementById("page-claims-section");
  if (!Array.isArray(claims) || claims.length === 0) {
    section.hidden = true;
    return;
  }
  section.hidden = false;

  const countsEl = document.getElementById("page-counts");
  countsEl.textContent = "";
  for (const key of ["SUPPORTED", "CONTRADICTED", "MISLEADING", "MIXED", "UNVERIFIED"]) {
    const n = summaryCounts?.[key] || 0;
    if (n > 0) {
      const pill = document.createElement("span");
      pill.className = `verdict-badge verdict-${key}`;
      pill.textContent = `${key}: ${n}`;
      countsEl.append(pill);
    }
  }

  const list = document.getElementById("page-claims-list");
  list.textContent = "";
  for (const item of claims) {
    const card = document.createElement("article");
    card.className = "claim-item";

    const head = document.createElement("div");
    head.className = "claim-item-head";

    const verdict = item.verdict || "UNVERIFIED";
    const badge = document.createElement("span");
    badge.className = `verdict-badge verdict-${verdict}`;
    badge.textContent = verdict;

    const conf = document.createElement("span");
    conf.className = "meta-pill";
    conf.textContent = `${item.confidence ?? 0}% est. confidence`;

    head.append(badge, conf);

    const claimP = document.createElement("p");
    claimP.className = "claim-item-text";
    claimP.textContent = item.claim || "";

    const expP = document.createElement("p");
    expP.className = "claim-item-exp";
    expP.textContent = item.explanation || "";

    card.append(head, claimP, expP);

    if (Array.isArray(item.sources) && item.sources.length > 0) {
      const srcRow = document.createElement("div");
      srcRow.className = "source-meta";
      for (const s of item.sources.slice(0, 3)) {
        srcRow.append(createLink(s.url, s.domain || s.title || "Source", "tier-pill"));
      }
      card.append(srcRow);
    }

    list.append(card);
  }
}

function renderReport(report) {
  currentReport = report;
  if (!report) {
    showBanner("error-banner", "Verification report not found. It may have been cleared from local storage.");
    return;
  }

  if (report.success === false && report.error) {
    showBanner("error-banner", report.error);
  }

  const verdict = report.verdict || "UNVERIFIED";
  const confidence = Math.max(0, Math.min(100, Number(report.confidence || 0)));

  const verdictEl = document.getElementById("verdict-pill");
  verdictEl.textContent = verdict;
  verdictEl.className = `verdict-badge verdict-${verdict}`;

  const modeLabels = {
    selected: "Selected Text Check",
    page: "Full Webpage Check",
    claim: "Manual Claim Check",
  };
  document.getElementById("mode-pill").textContent = modeLabels[report.mode] || "Verification";

  document.getElementById("confidence-value").textContent = `${confidence}%`;
  document.getElementById("confidence-bar").value = confidence;
  document.getElementById("claim-heading").textContent = report.claim || report.page_title || "Verification Report";
  document.title = `${verdict} — FactSphere Report`;

  const safePageUrl = safeExternalUrl(report.page_url);
  if (safePageUrl) {
    const pageMeta = document.getElementById("page-meta");
    const link = document.getElementById("page-link");
    link.href = safePageUrl;
    link.textContent = report.page_title ? `${report.page_title} (${safePageUrl})` : safePageUrl;
    pageMeta.hidden = false;
  }

  document.getElementById("explanation-text").textContent =
    report.explanation || report.error || "No explanation provided.";

  // Context & Caveats
  const caveats = [...(report.missing_context || [])];
  if (report.temporal_notes) caveats.push(`Timeline note: ${report.temporal_notes}`);
  if (caveats.length > 0) {
    const ul = document.getElementById("caveats-list");
    ul.textContent = "";
    for (const c of caveats) {
      const li = document.createElement("li");
      li.textContent = c;
      ul.append(li);
    }
    document.getElementById("caveats-box").hidden = false;
  }

  document.getElementById("hero-card").hidden = false;

  if (report.agents) {
    renderAgents(report.agents);
    document.getElementById("agents-card").hidden = false;
  }

  renderPageClaims(report.claims, report.summary_counts);

  const supporting = report.supporting_evidence || [];
  const contradicting = report.contradicting_evidence || [];
  document.getElementById("sup-count").textContent = String(supporting.length);
  document.getElementById("con-count").textContent = String(contradicting.length);
  renderEvidenceList(
    "supporting-list",
    supporting,
    "No directly supporting evidence excerpts were identified."
  );
  renderEvidenceList(
    "contradicting-list",
    contradicting,
    "No directly contradicting evidence excerpts were identified."
  );
  document.getElementById("evidence-columns").hidden = false;

  renderSources(report.sources || []);
  document.getElementById("sources-card").hidden = false;

  document.getElementById("meta-id").textContent = `Report ID: ${report.verification_id || "N/A"}`;
  document.getElementById("meta-model").textContent = `Model: ${report.model || "default"}`;
  document.getElementById("meta-time").textContent = report.timestamp
    ? `Verified: ${new Date(report.timestamp).toLocaleString()}`
    : "";
  document.getElementById("report-meta-footer").hidden = false;
}

async function loadReport() {
  const params = new URLSearchParams(window.location.search);
  const id = params.get("id");

  const sessionStore = chrome.storage.session || chrome.storage.local;
  const sessionData = await sessionStore.get([STORAGE_KEYS.TEMP_RESULTS, STORAGE_KEYS.LAST_RESULT]);
  const localData = await chrome.storage.local.get(STORAGE_KEYS.HISTORY);
  const history = Array.isArray(localData[STORAGE_KEYS.HISTORY]) ? localData[STORAGE_KEYS.HISTORY] : [];

  let found = null;
  if (id) {
    found = sessionData[STORAGE_KEYS.TEMP_RESULTS]?.[id] || history.find((item) => item.verification_id === id);
    // Optional fallback: fetch from backend by ID
    if (!found) {
      try {
        const storedSettings = await chrome.storage.sync.get(DEFAULT_SETTINGS);
        const base = normalizeBackendUrl(storedSettings.backendUrl);
        const res = await fetch(`${base}/api/verification/${encodeURIComponent(id)}`);
        if (res.ok) {
          found = await res.json();
        }
      } catch {
        // Ignore network fallback failure
      }
    }
  } else {
    found = sessionData[STORAGE_KEYS.LAST_RESULT] || history[0] || null;
  }

  renderReport(found);
}

document.getElementById("btn-copy").addEventListener("click", async () => {
  if (!currentReport) return;
  const lines = [
    `FactSphere Verification Report`,
    `Claim: ${currentReport.claim}`,
    `Verdict: ${currentReport.verdict} (Model Confidence Estimate: ${currentReport.confidence}%)`,
    `Explanation: ${currentReport.explanation}`,
    `Sources:`,
    ...(currentReport.sources || []).map((s) => `- [${s.stance}] ${s.title}: ${s.url}`),
  ];
  try {
    await navigator.clipboard.writeText(lines.join("\n"));
    showBanner("status-banner", "Summary copied to clipboard.");
    setTimeout(() => showBanner("status-banner", ""), 2500);
  } catch {
    showBanner("error-banner", "Could not copy to clipboard.");
  }
});

document.getElementById("btn-export").addEventListener("click", () => {
  if (!currentReport) return;
  const blob = new Blob([JSON.stringify(currentReport, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${currentReport.verification_id || "factsphere-report"}.json`;
  a.click();
  URL.revokeObjectURL(url);
});

await loadReport();
