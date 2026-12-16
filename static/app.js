"use strict";

const REQUEST_TIMEOUT_MS = 8000;
const SVG_NS = "http://www.w3.org/2000/svg";

const state = {
  activePatientId: "P-101",
  sortOrder: "desc",
  logsAsc: [],
};

const els = {
  patientLookupForm: document.getElementById("patient-lookup-form"),
  activePatientInput: document.getElementById("active-patient-input"),
  knownPatientsList: document.getElementById("known-patients"),
  symptomForm: document.getElementById("symptom-form"),
  patientIdInput: document.getElementById("patient-id-input"),
  descriptionInput: document.getElementById("symptom-description-input"),
  descriptionCounter: document.getElementById("description-counter"),
  severityInput: document.getElementById("severity-input"),
  severityBadge: document.getElementById("severity-badge"),
  timestampInput: document.getElementById("timestamp-input"),
  resetTimeBtn: document.getElementById("reset-time-btn"),
  submitBtn: document.getElementById("submit-btn"),
  formFeedback: document.getElementById("form-feedback"),
  statCount: document.getElementById("stat-count"),
  statAvg: document.getElementById("stat-avg"),
  statLatest: document.getElementById("stat-latest"),
  statPeak: document.getElementById("stat-peak"),
  historyError: document.getElementById("history-error"),
  historyErrorText: document.getElementById("history-error-text"),
  retryLoadBtn: document.getElementById("retry-load-btn"),
  activePatientBadge: document.getElementById("active-patient-badge"),
  chartEmpty: document.getElementById("chart-empty"),
  chartSvg: document.getElementById("severity-chart"),
  chartTooltip: document.getElementById("chart-tooltip"),
  chartWrapper: document.getElementById("chart-container"),
  sortSelect: document.getElementById("sort-select"),
  tableEmpty: document.getElementById("table-empty"),
  tableWrapper: document.getElementById("table-wrapper"),
  tableBody: document.getElementById("symptom-table-body"),
};

function severityCategory(score) {
  if (score <= 3) {
    return { label: "Mild", className: "severity-mild", color: "#15803d" };
  }
  if (score <= 6) {
    return { label: "Moderate", className: "severity-moderate", color: "#b45309" };
  }
  return { label: "Severe", className: "severity-severe", color: "#b91c1c" };
}

function updateSeverityDisplay() {
  const score = Number(els.severityInput.value);
  const category = severityCategory(score);
  els.severityBadge.textContent = `${score} / 10 \u00b7 ${category.label}`;
  els.severityBadge.className = `severity-pill ${category.className}`;
}

function toLocalDateTimeInputValue(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

function formatDisplayTimestamp(isoString) {
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) {
    return isoString;
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(parsed);
}

function formatShortDate(isoString) {
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) {
    return "";
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(parsed);
}

function showFormFeedback(message, type) {
  els.formFeedback.textContent = message;
  els.formFeedback.className = `alert ${type === "error" ? "alert-error" : "alert-success"}`;
}

function clearFormFeedback() {
  els.formFeedback.textContent = "";
  els.formFeedback.className = "alert hidden";
}

async function fetchJson(url, options = {}) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(url, {
      ...options,
      signal: controller.signal,
    });

    const contentType = response.headers.get("content-type") || "";
    const payload = contentType.includes("application/json")
      ? await response.json().catch(() => null)
      : null;

    if (!response.ok) {
      throw new Error(extractErrorMessage(payload, response.status));
    }

    return payload;
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error("Request timed out. Please check that the server is running and try again.");
    }
    if (err instanceof TypeError) {
      throw new Error("Network error: unable to reach the HealthTrack server.");
    }
    throw err;
  } finally {
    clearTimeout(timeoutId);
  }
}

function extractErrorMessage(payload, statusCode) {
  if (payload && typeof payload.detail === "string") {
    return payload.detail;
  }
  if (payload && Array.isArray(payload.detail) && payload.detail.length > 0) {
    const first = payload.detail[0];
    if (first && first.msg) {
      return first.msg.replace(/^Value error,\s*/i, "");
    }
  }
  return `Server returned an unexpected error (HTTP ${statusCode}).`;
}

async function refreshKnownPatients() {
  try {
    const data = await fetchJson("/api/patients");
    els.knownPatientsList.innerHTML = "";
    (data.patients || []).forEach((id) => {
      const option = document.createElement("option");
      option.value = id;
      els.knownPatientsList.appendChild(option);
    });
  } catch {
    // Non-critical autocomplete lookup; manual patient ID entry still works.
  }
}

async function loadPatientHistory(patientId) {
  const trimmed = patientId.trim();
  if (!trimmed) {
    els.historyErrorText.textContent = "Please enter a patient ID to view symptom history.";
    els.historyError.classList.remove("hidden");
    return;
  }

  state.activePatientId = trimmed;
  els.activePatientInput.value = trimmed;
  els.patientIdInput.value = trimmed;
  els.activePatientBadge.textContent = `Patient: ${trimmed}`;
  els.historyError.classList.add("hidden");

  try {
    const data = await fetchJson(
      `/api/patients/${encodeURIComponent(trimmed)}/symptoms?order=asc`
    );
    state.logsAsc = data.logs || [];
    renderSummary(state.logsAsc);
    renderChart(state.logsAsc);
    renderTable();
  } catch (err) {
    els.historyErrorText.textContent = err.message;
    els.historyError.classList.remove("hidden");
  }
}

function renderSummary(logsAsc) {
  els.statCount.textContent = String(logsAsc.length);
  if (logsAsc.length === 0) {
    els.statAvg.textContent = "\u2014";
    els.statLatest.textContent = "\u2014";
    els.statPeak.textContent = "\u2014";
    return;
  }

  const severities = logsAsc.map((item) => item.severity);
  const avg = severities.reduce((sum, val) => sum + val, 0) / severities.length;
  const latest = severities[severities.length - 1];
  const peak = Math.max(...severities);

  els.statAvg.textContent = `${avg.toFixed(1)} / 10`;
  els.statLatest.textContent = `${latest} / 10`;
  els.statPeak.textContent = `${peak} / 10`;
}

function renderTable() {
  const rows = state.sortOrder === "desc" ? [...state.logsAsc].reverse() : state.logsAsc;
  els.tableBody.innerHTML = "";

  if (rows.length === 0) {
    els.tableEmpty.classList.remove("hidden");
    els.tableWrapper.classList.add("hidden");
    return;
  }

  els.tableEmpty.classList.add("hidden");
  els.tableWrapper.classList.remove("hidden");

  rows.forEach((entry) => {
    const tr = document.createElement("tr");

    const timeTd = document.createElement("td");
    timeTd.className = "time-cell";
    timeTd.textContent = formatDisplayTimestamp(entry.timestamp);

    const descTd = document.createElement("td");
    descTd.textContent = entry.symptom_description;

    const sevTd = document.createElement("td");
    const pill = document.createElement("span");
    const cat = severityCategory(entry.severity);
    pill.className = `severity-pill ${cat.className}`;
    pill.textContent = `${entry.severity} / 10 \u00b7 ${cat.label}`;
    sevTd.appendChild(pill);

    tr.appendChild(timeTd);
    tr.appendChild(descTd);
    tr.appendChild(sevTd);
    els.tableBody.appendChild(tr);
  });
}

function createSvgElement(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  Object.entries(attrs).forEach(([key, val]) => {
    node.setAttribute(key, String(val));
  });
  return node;
}

function renderChart(logsAsc) {
  els.chartTooltip.classList.add("hidden");
  els.chartSvg.innerHTML = "";

  if (logsAsc.length === 0) {
    els.chartSvg.classList.add("hidden");
    els.chartEmpty.textContent = "No symptom logs yet for this patient.";
    els.chartEmpty.classList.remove("hidden");
    return;
  }

  els.chartEmpty.classList.add("hidden");
  els.chartSvg.classList.remove("hidden");

  const width = 680;
  const height = 260;
  const pad = { top: 20, right: 24, bottom: 42, left: 42 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const yForSeverity = (sev) => pad.top + ((10 - sev) / 9) * plotH;

  // Subtle high-severity threshold band (7-10)
  const severeTop = yForSeverity(10);
  const severeBottom = yForSeverity(7);
  els.chartSvg.appendChild(
    createSvgElement("rect", {
      x: pad.left,
      y: severeTop,
      width: plotW,
      height: severeBottom - severeTop,
      fill: "#fef2f2",
    })
  );

  // Horizontal gridlines & Y labels
  [1, 2, 4, 6, 8, 10].forEach((tick) => {
    const y = yForSeverity(tick);
    els.chartSvg.appendChild(
      createSvgElement("line", {
        x1: pad.left,
        y1: y,
        x2: width - pad.right,
        y2: y,
        stroke: tick === 1 ? "#cbd5e1" : "#e5e7eb",
        "stroke-width": 1,
      })
    );

    const label = createSvgElement("text", {
      x: pad.left - 10,
      y: y + 4,
      "text-anchor": "end",
      fill: "#5c6978",
      "font-size": 11,
    });
    label.textContent = String(tick);
    els.chartSvg.appendChild(label);
  });

  // Compute X positions proportionally by timestamp (fallback to even spacing if identical timestamps)
  const times = logsAsc.map((item) => new Date(item.timestamp).getTime());
  const minTime = Math.min(...times);
  const maxTime = Math.max(...times);
  const timeSpan = maxTime - minTime;

  const points = logsAsc.map((item, idx) => {
    let x;
    if (logsAsc.length === 1) {
      x = pad.left + plotW / 2;
    } else if (timeSpan === 0) {
      x = pad.left + (idx / (logsAsc.length - 1)) * plotW;
    } else {
      x = pad.left + ((times[idx] - minTime) / timeSpan) * plotW;
    }
    return {
      x,
      y: yForSeverity(item.severity),
      entry: item,
    };
  });

  // Connect points with a line
  if (points.length > 1) {
    const pathData = points
      .map((pt, idx) => `${idx === 0 ? "M" : "L"} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
      .join(" ");

    els.chartSvg.appendChild(
      createSvgElement("path", {
        d: pathData,
        fill: "none",
        stroke: "#0f766e",
        "stroke-width": 2.5,
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
      })
    );
  }

  // X-axis boundary labels
  const firstLabel = createSvgElement("text", {
    x: points.length === 1 ? points[0].x : pad.left,
    y: height - 12,
    "text-anchor": points.length === 1 ? "middle" : "start",
    fill: "#5c6978",
    "font-size": 11,
  });
  firstLabel.textContent = formatShortDate(logsAsc[0].timestamp);
  els.chartSvg.appendChild(firstLabel);

  if (points.length > 1) {
    const lastLabel = createSvgElement("text", {
      x: width - pad.right,
      y: height - 12,
      "text-anchor": "end",
      fill: "#5c6978",
      "font-size": 11,
    });
    lastLabel.textContent = formatShortDate(logsAsc[logsAsc.length - 1].timestamp);
    els.chartSvg.appendChild(lastLabel);
  }

  // Interactive data points
  points.forEach((pt) => {
    const cat = severityCategory(pt.entry.severity);
    const circle = createSvgElement("circle", {
      cx: pt.x,
      cy: pt.y,
      r: 5.5,
      fill: cat.color,
      stroke: "#ffffff",
      "stroke-width": 2,
      tabindex: "0",
      style: "cursor: pointer;",
    });

    const showTip = () => {
      els.chartTooltip.innerHTML = "";
      const title = document.createElement("strong");
      title.textContent = `${pt.entry.severity}/10 (${cat.label}) \u2014 ${formatDisplayTimestamp(
        pt.entry.timestamp
      )}`;
      const body = document.createElement("span");
      body.textContent = pt.entry.symptom_description;
      els.chartTooltip.appendChild(title);
      els.chartTooltip.appendChild(body);

      const wrapperRect = els.chartWrapper.getBoundingClientRect();
      const svgRect = els.chartSvg.getBoundingClientRect();
      const scaleX = svgRect.width / width;
      const scaleY = svgRect.height / height;
      const leftPx = Math.min(
        Math.max(pt.x * scaleX - 80, 8),
        Math.max(wrapperRect.width - 250, 8)
      );
      const topPx = Math.max(pt.y * scaleY - 64, 4);

      els.chartTooltip.style.left = `${leftPx}px`;
      els.chartTooltip.style.top = `${topPx}px`;
      els.chartTooltip.classList.remove("hidden");
    };

    const hideTip = () => els.chartTooltip.classList.add("hidden");

    circle.addEventListener("mouseenter", showTip);
    circle.addEventListener("focus", showTip);
    circle.addEventListener("mouseleave", hideTip);
    circle.addEventListener("blur", hideTip);

    els.chartSvg.appendChild(circle);
  });
}

async function handleSymptomSubmit(event) {
  event.preventDefault();
  clearFormFeedback();

  const patientId = els.patientIdInput.value.trim();
  const description = els.descriptionInput.value.trim();
  const severity = Number(els.severityInput.value);
  const rawTimestamp = els.timestampInput.value;

  if (!patientId) {
    showFormFeedback("Patient ID is required.", "error");
    els.patientIdInput.focus();
    return;
  }

  if (!description) {
    showFormFeedback("Please enter a symptom description before saving.", "error");
    els.descriptionInput.focus();
    return;
  }

  if (!Number.isInteger(severity) || severity < 1 || severity > 10) {
    showFormFeedback("Severity must be a whole number from 1 to 10.", "error");
    return;
  }

  const payload = {
    patient_id: patientId,
    symptom_description: description,
    severity,
  };

  if (rawTimestamp) {
    const parsed = new Date(rawTimestamp);
    if (Number.isNaN(parsed.getTime())) {
      showFormFeedback("Please provide a valid date and time.", "error");
      return;
    }
    payload.timestamp = parsed.toISOString();
  }

  els.submitBtn.disabled = true;
  els.submitBtn.textContent = "Saving...";

  try {
    await fetchJson("/api/symptoms", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    els.descriptionInput.value = "";
    els.descriptionCounter.textContent = "0 / 500";
    els.timestampInput.value = toLocalDateTimeInputValue(new Date());
    showFormFeedback(`Symptom saved for ${patientId}.`, "success");

    await Promise.all([refreshKnownPatients(), loadPatientHistory(patientId)]);
  } catch (err) {
    showFormFeedback(err.message, "error");
  } finally {
    els.submitBtn.disabled = false;
    els.submitBtn.textContent = "Save Symptom Entry";
  }
}

function init() {
  els.timestampInput.value = toLocalDateTimeInputValue(new Date());
  updateSeverityDisplay();

  els.severityInput.addEventListener("input", updateSeverityDisplay);

  els.descriptionInput.addEventListener("input", () => {
    els.descriptionCounter.textContent = `${els.descriptionInput.value.length} / 500`;
  });

  els.resetTimeBtn.addEventListener("click", () => {
    els.timestampInput.value = toLocalDateTimeInputValue(new Date());
  });

  els.patientLookupForm.addEventListener("submit", (event) => {
    event.preventDefault();
    loadPatientHistory(els.activePatientInput.value);
  });

  els.symptomForm.addEventListener("submit", handleSymptomSubmit);

  els.sortSelect.addEventListener("change", () => {
    state.sortOrder = els.sortSelect.value;
    renderTable();
  });

  els.retryLoadBtn.addEventListener("click", () => {
    loadPatientHistory(state.activePatientId);
  });

  refreshKnownPatients();
  loadPatientHistory(state.activePatientId);
}

init();
