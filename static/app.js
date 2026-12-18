"use strict";

const REQUEST_TIMEOUT_MS = 8000;
const SVG_NS = "http://www.w3.org/2000/svg";
const ALLOWED_GENDERS = new Set(["", "Male", "Female", "Prefer not to say"]);

const state = {
  patients: [], // Array of { patient_id, full_name, age, gender, notes, created_at }
  activePatientId: "",
  sortOrder: "desc",
  logsAsc: [],
  historyRequestId: 0,
  comboboxOpen: false,
  comboboxHighlightIndex: -1,
};

const els = {
  patientSelect: document.getElementById("patient-select"),
  addPatientBtn: document.getElementById("add-patient-btn"),
  addPatientForm: document.getElementById("add-patient-form"),
  newPatientInput: document.getElementById("new-patient-input"),
  newPatientName: document.getElementById("new-patient-name"),
  newPatientAge: document.getElementById("new-patient-age"),
  newPatientGender: document.getElementById("new-patient-gender"),
  newPatientNotes: document.getElementById("new-patient-notes"),
  savePatientBtn: document.getElementById("save-patient-btn"),
  cancelPatientBtn: document.getElementById("cancel-patient-btn"),
  addPatientError: document.getElementById("add-patient-error"),
  patientCodeStrip: document.getElementById("patient-code-strip"),
  detailName: document.getElementById("detail-name"),
  detailMeta: document.getElementById("detail-meta"),
  detailNotes: document.getElementById("detail-notes"),
  symptomForm: document.getElementById("symptom-form"),
  patientCombobox: document.getElementById("patient-combobox"),
  patientIdInput: document.getElementById("patient-id-input"),
  patientComboboxToggle: document.getElementById("patient-combobox-toggle"),
  patientComboboxList: document.getElementById("patient-combobox-list"),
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

function showAddPatientError(message) {
  els.addPatientError.textContent = message;
  els.addPatientError.classList.remove("hidden");
}

function clearAddPatientError() {
  els.addPatientError.textContent = "";
  els.addPatientError.classList.add("hidden");
}

async function openAddPatientPopover() {
  clearAddPatientError();
  els.newPatientName.value = "";
  els.newPatientAge.value = "";
  els.newPatientGender.value = "";
  els.newPatientNotes.value = "";
  els.newPatientInput.value = "Loading...";
  els.addPatientForm.classList.remove("hidden");
  els.newPatientName.focus();

  try {
    const data = await fetchJson("/api/patients/next-id");
    if (!els.addPatientForm.classList.contains("hidden")) {
      els.newPatientInput.value = data.next_patient_id;
    }
  } catch (err) {
    if (!els.addPatientForm.classList.contains("hidden")) {
      els.newPatientInput.value = "Auto";
      showAddPatientError(err.message);
    }
  }
}

function closeAddPatientPopover() {
  clearAddPatientError();
  els.addPatientForm.classList.add("hidden");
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

function findPatientRecord(patientId) {
  return state.patients.find((p) => p.patient_id === patientId) || null;
}

function formatPatientInputLabel(patient) {
  return patient.full_name
    ? `${patient.patient_id} \u2014 ${patient.full_name}`
    : patient.patient_id;
}

function resolveRegisteredPatient(rawInput) {
  const query = rawInput.trim().toLowerCase();
  if (!query) {
    return null;
  }
  return (
    state.patients.find(
      (p) =>
        p.patient_id.toLowerCase() === query ||
        formatPatientInputLabel(p).toLowerCase() === query
    ) || null
  );
}

function getFilteredPatients(filterText) {
  const query = filterText.trim().toLowerCase();
  if (!query) {
    return state.patients;
  }
  // If the input already matches the active formatted display label, show all options on open.
  const exactActive = resolveRegisteredPatient(filterText);
  if (exactActive && exactActive.patient_id === state.activePatientId) {
    return state.patients;
  }
  return state.patients.filter(
    (p) =>
      p.patient_id.toLowerCase().includes(query) ||
      (p.full_name && p.full_name.toLowerCase().includes(query)) ||
      formatPatientInputLabel(p).toLowerCase().includes(query)
  );
}

function renderComboboxList(filterText = "") {
  const matches = getFilteredPatients(filterText);
  els.patientComboboxList.innerHTML = "";

  if (state.patients.length === 0) {
    const emptyLi = document.createElement("li");
    emptyLi.className = "combobox-empty";
    emptyLi.textContent = "No registered patients. Click Add Patient above.";
    els.patientComboboxList.appendChild(emptyLi);
    state.comboboxHighlightIndex = -1;
    return;
  }

  if (matches.length === 0) {
    const emptyLi = document.createElement("li");
    emptyLi.className = "combobox-empty";
    emptyLi.textContent = "No matching registered patient found.";
    els.patientComboboxList.appendChild(emptyLi);
    state.comboboxHighlightIndex = -1;
    return;
  }

  if (state.comboboxHighlightIndex >= matches.length) {
    state.comboboxHighlightIndex = matches.length - 1;
  }

  matches.forEach((patient, index) => {
    const li = document.createElement("li");
    li.setAttribute("role", "option");
    li.dataset.patientId = patient.patient_id;

    const isSelected = patient.patient_id === state.activePatientId;
    const isHighlighted = index === state.comboboxHighlightIndex;
    li.className = `combobox-option${isSelected ? " selected" : ""}${
      isHighlighted ? " highlighted" : ""
    }`;
    li.setAttribute("aria-selected", isSelected ? "true" : "false");

    const idSpan = document.createElement("span");
    idSpan.className = "combobox-option-id";
    idSpan.textContent = patient.patient_id;

    const nameSpan = document.createElement("span");
    nameSpan.className = "combobox-option-name";
    nameSpan.textContent = patient.full_name || "Unnamed patient";

    li.appendChild(idSpan);
    li.appendChild(nameSpan);

    li.addEventListener("mousedown", (event) => {
      // Select before input blur fires so clicks register reliably.
      event.preventDefault();
      selectRegisteredPatient(patient.patient_id);
    });

    els.patientComboboxList.appendChild(li);
  });
}

function openCombobox(showAll = false) {
  state.comboboxOpen = true;
  state.comboboxHighlightIndex = -1;
  renderComboboxList(showAll ? "" : els.patientIdInput.value);
  els.patientComboboxList.classList.remove("hidden");
  els.patientIdInput.setAttribute("aria-expanded", "true");
}

function closeCombobox() {
  state.comboboxOpen = false;
  state.comboboxHighlightIndex = -1;
  els.patientComboboxList.classList.add("hidden");
  els.patientIdInput.setAttribute("aria-expanded", "false");
}

function selectRegisteredPatient(patientId) {
  closeCombobox();
  clearFormFeedback();
  loadPatientHistory(patientId);
}

function renderPatientCodeStrip() {
  els.patientCodeStrip.innerHTML = "";

  if (state.patients.length === 0) {
    const msg = document.createElement("span");
    msg.className = "muted";
    msg.textContent = "No patients registered yet. Click Add Patient to create one.";
    els.patientCodeStrip.appendChild(msg);
    return;
  }

  state.patients.forEach((patient) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `patient-chip${patient.patient_id === state.activePatientId ? " active" : ""}`;
    btn.setAttribute("role", "listitem");
    btn.setAttribute(
      "aria-pressed",
      patient.patient_id === state.activePatientId ? "true" : "false"
    );

    const codeSpan = document.createElement("span");
    codeSpan.className = "patient-chip-code";
    codeSpan.textContent = patient.patient_id;
    btn.appendChild(codeSpan);

    if (patient.full_name) {
      const nameSpan = document.createElement("span");
      nameSpan.className = "patient-chip-name";
      nameSpan.textContent = patient.full_name;
      btn.appendChild(nameSpan);
    }

    btn.addEventListener("click", () => {
      clearFormFeedback();
      loadPatientHistory(patient.patient_id);
    });

    els.patientCodeStrip.appendChild(btn);
  });
}

function renderPatientDetails(patientId) {
  if (!patientId) {
    els.detailName.textContent = "No patient selected";
    els.detailMeta.textContent = "Select or add a patient to view details.";
    els.detailNotes.textContent = "";
    els.detailNotes.classList.add("hidden");
    return;
  }

  const record = findPatientRecord(patientId);
  if (!record) {
    els.detailName.textContent = `Patient ${patientId}`;
    els.detailMeta.textContent = "No patient profile details recorded.";
    els.detailNotes.textContent = "";
    els.detailNotes.classList.add("hidden");
    return;
  }

  els.detailName.textContent = record.full_name
    ? `${record.full_name} (${record.patient_id})`
    : `Patient ${record.patient_id}`;

  const metaParts = [];
  if (record.age !== null && record.age !== undefined) {
    metaParts.push(`${record.age} yrs`);
  }
  if (record.gender) {
    metaParts.push(record.gender);
  }
  els.detailMeta.textContent =
    metaParts.length > 0 ? metaParts.join(" \u00b7 ") : "Age & gender not specified";

  if (record.notes) {
    els.detailNotes.textContent = record.notes;
    els.detailNotes.classList.remove("hidden");
  } else {
    els.detailNotes.textContent = "";
    els.detailNotes.classList.add("hidden");
  }
}

function renderPatientOptions(preferredPatientId = null) {
  els.patientSelect.innerHTML = "";

  if (state.patients.length === 0) {
    const emptyOption = document.createElement("option");
    emptyOption.value = "";
    emptyOption.textContent = "No patients yet";
    els.patientSelect.appendChild(emptyOption);
    els.patientSelect.disabled = true;
    renderPatientCodeStrip();
    return "";
  }

  els.patientSelect.disabled = false;
  state.patients.forEach((patient) => {
    const selectOption = document.createElement("option");
    selectOption.value = patient.patient_id;
    selectOption.textContent = formatPatientInputLabel(patient);
    els.patientSelect.appendChild(selectOption);
  });

  const ids = state.patients.map((p) => p.patient_id);
  let selectedId = ids[0];
  if (preferredPatientId && ids.includes(preferredPatientId)) {
    selectedId = preferredPatientId;
  } else if (state.activePatientId && ids.includes(state.activePatientId)) {
    selectedId = state.activePatientId;
  }

  els.patientSelect.value = selectedId;
  renderPatientCodeStrip();
  return selectedId;
}

async function refreshPatients(preferredPatientId = null) {
  const data = await fetchJson("/api/patients/details");
  state.patients = data.patients || [];
  return renderPatientOptions(preferredPatientId);
}

function renderNoPatientSelected() {
  state.activePatientId = "";
  state.logsAsc = [];
  els.activePatientBadge.textContent = "No patient selected";
  els.patientIdInput.value = "";
  renderPatientCodeStrip();
  renderPatientDetails("");
  renderSummary([]);
  renderChart([]);
  renderTable();
}

async function loadPatientHistory(patientId) {
  const trimmed = patientId.trim();
  if (!trimmed) {
    renderNoPatientSelected();
    return;
  }

  const record = findPatientRecord(trimmed);
  state.activePatientId = trimmed;
  if (record) {
    els.patientSelect.value = trimmed;
    els.patientIdInput.value = formatPatientInputLabel(record);
  } else {
    els.patientIdInput.value = trimmed;
  }
  els.activePatientBadge.textContent = `Patient: ${trimmed}`;
  els.historyError.classList.add("hidden");
  renderPatientCodeStrip();
  renderPatientDetails(trimmed);

  const requestId = ++state.historyRequestId;

  try {
    const data = await fetchJson(
      `/api/patients/${encodeURIComponent(trimmed)}/symptoms?order=asc`
    );
    if (requestId !== state.historyRequestId) {
      return;
    }
    state.logsAsc = data.logs || [];
    renderSummary(state.logsAsc);
    renderChart(state.logsAsc);
    renderTable();
  } catch (err) {
    if (requestId !== state.historyRequestId) {
      return;
    }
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
    els.tableEmpty.textContent = state.activePatientId
      ? `No symptom records for ${state.activePatientId} yet. Log a symptom on the left to get started.`
      : "No patient selected. Click Add Patient above to register a patient.";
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
    els.chartEmpty.textContent = state.activePatientId
      ? `No symptom logs recorded yet for ${state.activePatientId}.`
      : "Add or select a patient to view severity trends.";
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

  if (points.length > 1) {
    const pathData = points
      .map((pt, idx) => `${idx === 0 ? "M" : "L"} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
      .join(" ");

    els.chartSvg.appendChild(
      createSvgElement("path", {
        d: pathData,
        fill: "none",
        stroke: "#03396C",
        "stroke-width": 2.5,
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
      })
    );
  }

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
    if (points.length >= 3 && timeSpan > 0) {
      const midTime = new Date(minTime + timeSpan / 2).toISOString();
      const midLabel = createSvgElement("text", {
        x: pad.left + plotW / 2,
        y: height - 12,
        "text-anchor": "middle",
        fill: "#5c6978",
        "font-size": 11,
      });
      midLabel.textContent = formatShortDate(midTime);
      els.chartSvg.appendChild(midLabel);
    }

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
    circle.addEventListener("click", showTip);
    circle.addEventListener("mouseleave", hideTip);
    circle.addEventListener("blur", hideTip);

    els.chartSvg.appendChild(circle);
  });
}

async function handleAddPatientSubmit(event) {
  event.preventDefault();
  clearAddPatientError();

  const rawAge = els.newPatientAge.value.trim();
  let parsedAge = null;
  if (rawAge !== "") {
    parsedAge = Number(rawAge);
    if (!Number.isInteger(parsedAge) || parsedAge < 0 || parsedAge > 130) {
      showAddPatientError("Age must be a whole number between 0 and 130.");
      els.newPatientAge.focus();
      return;
    }
  }

  const gender = els.newPatientGender.value.trim();
  if (!ALLOWED_GENDERS.has(gender)) {
    showAddPatientError("Gender must be Male, Female, or Prefer not to say.");
    els.newPatientGender.focus();
    return;
  }

  els.savePatientBtn.disabled = true;
  els.savePatientBtn.textContent = "Saving...";

  try {
    // Omit patient_id so the backend atomically generates the next sequential ID (P001, P002, ...).
    const created = await fetchJson("/api/patients", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: els.newPatientName.value.trim(),
        age: parsedAge,
        gender,
        notes: els.newPatientNotes.value.trim(),
      }),
    });

    const newId = created.patient_id;
    closeAddPatientPopover();
    await refreshPatients(newId);
    await loadPatientHistory(newId);
    showFormFeedback(
      `Patient ${formatPatientInputLabel(created)} registered and selected.`,
      "success"
    );
  } catch (err) {
    showAddPatientError(err.message);
  } finally {
    els.savePatientBtn.disabled = false;
    els.savePatientBtn.textContent = "Save Patient";
  }
}

async function handleSymptomSubmit(event) {
  event.preventDefault();
  clearFormFeedback();

  const matchedPatient = resolveRegisteredPatient(els.patientIdInput.value);
  if (!matchedPatient) {
    showFormFeedback(
      "Please select a registered patient from the dropdown (or click Add Patient to register a new one).",
      "error"
    );
    openCombobox(true);
    els.patientIdInput.focus();
    return;
  }

  const patientId = matchedPatient.patient_id;
  const description = els.descriptionInput.value.trim();
  const severity = Number(els.severityInput.value);
  const rawTimestamp = els.timestampInput.value;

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
    showFormFeedback(`Symptom saved for ${formatPatientInputLabel(matchedPatient)}.`, "success");

    await refreshPatients(patientId);
    await loadPatientHistory(patientId);
  } catch (err) {
    showFormFeedback(err.message, "error");
  } finally {
    els.submitBtn.disabled = false;
    els.submitBtn.textContent = "Save Symptom Entry";
  }
}

async function bootstrapPatients() {
  els.historyError.classList.add("hidden");
  try {
    const selectedId = await refreshPatients();
    if (selectedId) {
      await loadPatientHistory(selectedId);
    } else {
      renderNoPatientSelected();
    }
  } catch (err) {
    renderNoPatientSelected();
    els.historyErrorText.textContent = err.message;
    els.historyError.classList.remove("hidden");
  }
}

function setupComboboxEvents() {
  els.patientIdInput.addEventListener("focus", () => {
    openCombobox(true);
  });

  els.patientIdInput.addEventListener("input", () => {
    if (!state.comboboxOpen) {
      state.comboboxOpen = true;
      els.patientComboboxList.classList.remove("hidden");
      els.patientIdInput.setAttribute("aria-expanded", "true");
    }
    state.comboboxHighlightIndex = -1;
    renderComboboxList(els.patientIdInput.value);
  });

  els.patientIdInput.addEventListener("keydown", (event) => {
    const matches = getFilteredPatients(els.patientIdInput.value);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!state.comboboxOpen) {
        openCombobox(false);
      }
      if (matches.length > 0) {
        state.comboboxHighlightIndex = (state.comboboxHighlightIndex + 1) % matches.length;
        renderComboboxList(els.patientIdInput.value);
      }
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      if (matches.length > 0) {
        state.comboboxHighlightIndex =
          state.comboboxHighlightIndex <= 0
            ? matches.length - 1
            : state.comboboxHighlightIndex - 1;
        renderComboboxList(els.patientIdInput.value);
      }
    } else if (event.key === "Enter" && state.comboboxOpen) {
      if (state.comboboxHighlightIndex >= 0 && matches[state.comboboxHighlightIndex]) {
        event.preventDefault();
        selectRegisteredPatient(matches[state.comboboxHighlightIndex].patient_id);
      } else {
        const exact = resolveRegisteredPatient(els.patientIdInput.value);
        if (exact) {
          event.preventDefault();
          selectRegisteredPatient(exact.patient_id);
        }
      }
    } else if (event.key === "Escape" && state.comboboxOpen) {
      closeCombobox();
    }
  });

  els.patientIdInput.addEventListener("blur", () => {
    setTimeout(() => {
      const exact = resolveRegisteredPatient(els.patientIdInput.value);
      if (exact && exact.patient_id !== state.activePatientId) {
        loadPatientHistory(exact.patient_id);
      } else if (!els.patientIdInput.value.trim() && state.activePatientId) {
        const activeRecord = findPatientRecord(state.activePatientId);
        if (activeRecord) {
          els.patientIdInput.value = formatPatientInputLabel(activeRecord);
        }
      }
      closeCombobox();
    }, 120);
  });

  els.patientComboboxToggle.addEventListener("click", () => {
    if (state.comboboxOpen) {
      closeCombobox();
    } else {
      openCombobox(true);
      els.patientIdInput.focus();
    }
  });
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

  els.patientSelect.addEventListener("change", () => {
    clearFormFeedback();
    loadPatientHistory(els.patientSelect.value);
  });

  els.addPatientBtn.addEventListener("click", () => {
    if (els.addPatientForm.classList.contains("hidden")) {
      openAddPatientPopover();
    } else {
      closeAddPatientPopover();
    }
  });

  els.cancelPatientBtn.addEventListener("click", closeAddPatientPopover);
  els.addPatientForm.addEventListener("submit", handleAddPatientSubmit);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !els.addPatientForm.classList.contains("hidden")) {
      closeAddPatientPopover();
    }
  });

  document.addEventListener("click", (event) => {
    if (
      !els.addPatientForm.classList.contains("hidden") &&
      !els.addPatientForm.contains(event.target) &&
      !els.addPatientBtn.contains(event.target)
    ) {
      closeAddPatientPopover();
    }
    if (state.comboboxOpen && !els.patientCombobox.contains(event.target)) {
      closeCombobox();
    }
  });

  setupComboboxEvents();
  els.symptomForm.addEventListener("submit", handleSymptomSubmit);

  els.sortSelect.addEventListener("change", () => {
    state.sortOrder = els.sortSelect.value;
    renderTable();
  });

  els.retryLoadBtn.addEventListener("click", () => {
    if (state.activePatientId) {
      loadPatientHistory(state.activePatientId);
    } else {
      bootstrapPatients();
    }
  });

  bootstrapPatients();
}

init();
