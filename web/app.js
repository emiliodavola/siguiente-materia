"use strict";

/**
 * Local-first browser UI for siguiente-materia.
 *
 * The UI only renders the canonical plan payload and engine responses. It does
 * not compute eligibility, prerequisites or graduation rules; those stay in the
 * Python engine behind the same-origin stateless API.
 */

const STORAGE_KEY = "siguiente-materia:ui:v1";
const STORAGE_VERSION = 1;
const DEFAULT_MAX_COURSES = 4;
const DEFAULT_OBJECTIVE = "minimize_graduation_term";
const VALID_STATUSES = ["pending", "in_progress", "regular", "approved"];
const STATUS_LABELS = {
  pending: "Pendiente",
  in_progress: "Cursando",
  regular: "Regular",
  approved: "Aprobada",
};

/**
 * @typedef {Object} Subject
 * @property {string} id
 * @property {string} name
 * @property {string} kind
 * @property {string | null} elective_group
 */

/**
 * @typedef {Object} PlanPayload
 * @property {string} plan_id
 * @property {string} name
 * @property {string} institution
 * @property {string} duration_unit
 * @property {string | null} updated_at
 * @property {string[]} sources
 * @property {{id: string, choose: number}[]} elective_groups
 * @property {Subject[]} subjects
 */

/**
 * @typedef {Object} AnalysisPayload
 * @property {string} plan_id
 * @property {string} objective
 * @property {number} graduation_term
 * @property {string[]} eligible_for_enrollment
 * @property {string[][]} optimal_enrollment_sets
 * @property {string[]} critical_path
 * @property {boolean} ties_truncated
 */

/**
 * @typedef {Object} ScenarioPayload
 * @property {number} base_graduation_term
 * @property {number | null} scenario_graduation_term
 * @property {number | null} delta_terms
 * @property {boolean} feasible
 * @property {string} explanation
 */

const els = {
  planMeta: document.getElementById("plan-meta"),
  errorRegion: document.getElementById("error-region"),
  statusRegion: document.getElementById("status-region"),
  maxCourses: document.getElementById("max-courses"),
  objective: document.getElementById("objective"),
  subjectSearch: document.getElementById("subject-search"),
  subjectGroups: document.getElementById("subject-groups"),
  subjectEmpty: document.getElementById("subject-empty"),
  analyzeButton: document.getElementById("analyze-button"),
  exampleButton: document.getElementById("example-button"),
  resetButton: document.getElementById("reset-button"),
  resultsSection: document.getElementById("results-section"),
  resultsSummary: document.getElementById("results-summary"),
  timeline: document.getElementById("timeline"),
  eligibleList: document.getElementById("eligible-list"),
  optimalSets: document.getElementById("optimal-sets"),
  criticalPath: document.getElementById("critical-path"),
  scenarioSection: document.getElementById("scenario-section"),
  scenarioAddOptions: document.getElementById("scenario-add-options"),
  scenarioRemoveOptions: document.getElementById("scenario-remove-options"),
  simulateButton: document.getElementById("simulate-button"),
  clearScenarioButton: document.getElementById("clear-scenario-button"),
  scenarioResult: document.getElementById("scenario-result"),
};

const state = {
  plan: null,
  statuses: {},
  maxCoursesPerTerm: DEFAULT_MAX_COURSES,
  objective: DEFAULT_OBJECTIVE,
  lastAnalysis: null,
  subjectRows: [],
  analysisLoading: false,
  simulationLoading: false,
};

let analysisSeq = 0;
let scenarioSeq = 0;

function normalizeText(value) {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function clearElement(element) {
  element.textContent = "";
}

function appendMuted(container, text) {
  const paragraph = document.createElement("p");
  paragraph.className = "muted";
  paragraph.textContent = text;
  container.appendChild(paragraph);
}

function objectiveExists(value) {
  return Array.from(els.objective.options).some((option) => option.value === value);
}

function loadStoredState() {
  let raw = null;
  try {
    raw = window.localStorage.getItem(STORAGE_KEY);
  } catch (error) {
    return;
  }
  if (!raw) {
    return;
  }
  let parsed = null;
  try {
    parsed = JSON.parse(raw);
  } catch (error) {
    return;
  }
  if (!parsed || typeof parsed !== "object" || parsed.version !== STORAGE_VERSION) {
    return;
  }
  if (parsed.statuses && typeof parsed.statuses === "object" && !Array.isArray(parsed.statuses)) {
    for (const entry of Object.entries(parsed.statuses)) {
      const id = entry[0];
      const status = entry[1];
      if (typeof status === "string" && VALID_STATUSES.includes(status)) {
        state.statuses[id] = status;
      }
    }
  }
  if (
    typeof parsed.maxCoursesPerTerm === "number" &&
    Number.isInteger(parsed.maxCoursesPerTerm) &&
    parsed.maxCoursesPerTerm >= 1
  ) {
    state.maxCoursesPerTerm = parsed.maxCoursesPerTerm;
  }
  if (typeof parsed.objective === "string" && objectiveExists(parsed.objective)) {
    state.objective = parsed.objective;
  }
}

function saveState() {
  const payload = {
    version: STORAGE_VERSION,
    statuses: state.statuses,
    maxCoursesPerTerm: state.maxCoursesPerTerm,
    objective: state.objective,
  };
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  } catch (error) {
    // Storage can be unavailable; the UI still works in memory.
  }
}

function clearStoredState() {
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch (error) {
    // Ignore storage failures.
  }
}

function showError(message) {
  els.errorRegion.textContent = message;
  els.errorRegion.hidden = false;
}

function clearError() {
  els.errorRegion.textContent = "";
  els.errorRegion.hidden = true;
}

function readMaxCoursesValue() {
  const raw = els.maxCourses.value.trim();
  if (!/^\d+$/.test(raw)) {
    return null;
  }
  const value = Number(raw);
  if (!Number.isInteger(value) || value < 1) {
    return null;
  }
  return value;
}

function errorMessage(error) {
  if (error && typeof error.message === "string" && error.message.trim() !== "") {
    return error.message;
  }
  return "Error inesperado.";
}

function responseError(response, payload) {
  if (payload && typeof payload.error === "string" && payload.error.trim() !== "") {
    return payload.error;
  }
  return `Error del servidor (HTTP ${response.status}).`;
}

async function readJsonResponse(response) {
  let text = "";
  try {
    text = await response.text();
  } catch (error) {
    return {};
  }
  if (!text) {
    return {};
  }
  try {
    return JSON.parse(text);
  } catch (error) {
    return {};
  }
}

function getSubjectName(subjectId) {
  if (!state.plan) {
    return subjectId;
  }
  const subject = state.plan.subjects.find((item) => item.id === subjectId);
  return subject ? subject.name : subjectId;
}

function buildDefaultStatuses(plan) {
  const statuses = {};
  for (const subject of plan.subjects) {
    statuses[subject.id] = "pending";
  }
  return statuses;
}

function sanitizeStatuses(plan) {
  const sanitized = {};
  for (const subject of plan.subjects) {
    const stored = state.statuses[subject.id];
    sanitized[subject.id] = VALID_STATUSES.includes(stored) ? stored : "pending";
  }
  return sanitized;
}

function createSourceList(sources) {
  const list = document.createElement("ul");
  if (!Array.isArray(sources) || sources.length === 0) {
    const item = document.createElement("li");
    item.textContent = "Sin fuentes registradas.";
    list.appendChild(item);
    return list;
  }
  for (const source of sources) {
    if (typeof source !== "string" || source.trim() === "") {
      continue;
    }
    const item = document.createElement("li");
    if (/^https?:\/\//i.test(source)) {
      const link = document.createElement("a");
      link.href = source;
      link.textContent = source;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      item.appendChild(link);
    } else {
      item.textContent = source;
    }
    list.appendChild(item);
  }
  if (list.childElementCount === 0) {
    const item = document.createElement("li");
    item.textContent = "Sin fuentes registradas.";
    list.appendChild(item);
  }
  return list;
}

function appendMetaItem(label, valueNode) {
  const wrapper = document.createElement("div");
  const labelElement = document.createElement("span");
  labelElement.className = "meta-label";
  labelElement.textContent = label;
  const valueElement = document.createElement("div");
  valueElement.className = "meta-value";
  valueElement.appendChild(valueNode);
  wrapper.appendChild(labelElement);
  wrapper.appendChild(valueElement);
  els.planMeta.appendChild(wrapper);
}

function renderPlanInfo(plan) {
  clearElement(els.planMeta);
  appendMetaItem("Plan", document.createTextNode(plan.name));
  appendMetaItem("Institución", document.createTextNode(plan.institution));
  const updatedAt =
    typeof plan.updated_at === "string" && plan.updated_at.trim() !== ""
      ? plan.updated_at
      : "sin fecha de actualización";
  appendMetaItem(
    "Versión de datos",
    document.createTextNode(`Plan ${plan.plan_id} · Actualización: ${updatedAt}`),
  );
  appendMetaItem("Fuentes", createSourceList(plan.sources));
}

function handleStatusChange(subjectId, value) {
  if (!VALID_STATUSES.includes(value)) {
    return;
  }
  state.statuses[subjectId] = value;
  saveState();
  invalidateResults(
    "Cambiaste el estado de una materia. Ejecutá “Analizar mi situación” para actualizar los resultados.",
  );
}

function renderSubjects() {
  const plan = state.plan;
  clearElement(els.subjectGroups);
  state.subjectRows = [];
  if (!plan) {
    return;
  }
  const groups = [
    { kind: "mandatory", title: "Materias obligatorias" },
    { kind: "elective", title: "Materias optativas" },
  ];
  for (const group of groups) {
    const subjects = plan.subjects.filter((subject) => subject.kind === group.kind);
    if (subjects.length === 0) {
      continue;
    }
    const section = document.createElement("section");
    section.className = "subject-group";
    const heading = document.createElement("h3");
    heading.textContent = `${group.title} (${subjects.length})`;
    section.appendChild(heading);
    const tableWrap = document.createElement("div");
    tableWrap.className = "table-wrap";
    const table = document.createElement("table");
    table.className = "subject-table";
    const head = document.createElement("thead");
    const headRow = document.createElement("tr");
    const nameHeader = document.createElement("th");
    nameHeader.scope = "col";
    nameHeader.textContent = "Materia";
    const statusHeader = document.createElement("th");
    statusHeader.scope = "col";
    statusHeader.textContent = "Estado";
    headRow.appendChild(nameHeader);
    headRow.appendChild(statusHeader);
    head.appendChild(headRow);
    table.appendChild(head);
    const body = document.createElement("tbody");
    for (const subject of subjects) {
      const row = document.createElement("tr");
      const nameCell = document.createElement("td");
      nameCell.textContent = subject.name;
      const statusCell = document.createElement("td");
      const select = document.createElement("select");
      select.className = "status-select";
      select.setAttribute("aria-label", `Estado de ${subject.name}`);
      for (const status of VALID_STATUSES) {
        const option = document.createElement("option");
        option.value = status;
        option.textContent = STATUS_LABELS[status];
        select.appendChild(option);
      }
      select.value = state.statuses[subject.id] || "pending";
      select.addEventListener("change", () => handleStatusChange(subject.id, select.value));
      statusCell.appendChild(select);
      row.appendChild(nameCell);
      row.appendChild(statusCell);
      body.appendChild(row);
      state.subjectRows.push({
        subject,
        row,
        select,
        normalizedName: normalizeText(subject.name),
        normalizedId: normalizeText(subject.id),
      });
    }
    table.appendChild(body);
    tableWrap.appendChild(table);
    section.appendChild(tableWrap);
    els.subjectGroups.appendChild(section);
  }
  applySubjectFilter();
}

function applySubjectFilter() {
  const query = normalizeText(els.subjectSearch.value || "");
  let visibleCount = 0;
  for (const entry of state.subjectRows) {
    const matches =
      query === "" ||
      entry.normalizedName.includes(query) ||
      entry.normalizedId.includes(query);
    entry.row.hidden = !matches;
    if (matches) {
      visibleCount += 1;
    }
  }
  els.subjectEmpty.hidden = visibleCount > 0 || state.subjectRows.length === 0;
  for (const group of els.subjectGroups.querySelectorAll(".subject-group")) {
    const rows = Array.from(group.querySelectorAll("tbody tr"));
    const groupVisible = rows.some((row) => !row.hidden);
    group.hidden = !groupVisible;
  }
}

function applyStateToForm() {
  els.maxCourses.value = String(state.maxCoursesPerTerm);
  if (objectiveExists(state.objective)) {
    els.objective.value = state.objective;
  } else {
    state.objective = DEFAULT_OBJECTIVE;
    els.objective.value = DEFAULT_OBJECTIVE;
  }
  for (const entry of state.subjectRows) {
    entry.select.value = state.statuses[entry.subject.id] || "pending";
  }
  els.maxCourses.disabled = false;
  els.objective.disabled = false;
  els.subjectSearch.disabled = false;
}

function updateControls() {
  const planReady = Boolean(state.plan);
  els.analyzeButton.disabled = !planReady || state.analysisLoading;
  els.analyzeButton.textContent = state.analysisLoading
    ? "Calculando..."
    : "Analizar mi situación";
  els.exampleButton.disabled = !planReady || state.analysisLoading;
  const eligible =
    state.lastAnalysis && Array.isArray(state.lastAnalysis.eligible_for_enrollment)
      ? state.lastAnalysis.eligible_for_enrollment
      : [];
  els.simulateButton.disabled =
    !planReady ||
    !state.lastAnalysis ||
    state.analysisLoading ||
    state.simulationLoading ||
    eligible.length === 0;
  els.simulateButton.textContent = state.simulationLoading
    ? "Simulando..."
    : "Simular escenario";
  els.clearScenarioButton.disabled = state.simulationLoading;
}

function clearResults() {
  els.resultsSection.hidden = true;
  els.resultsSummary.textContent = "";
  clearElement(els.timeline);
  clearElement(els.eligibleList);
  clearElement(els.optimalSets);
  clearElement(els.criticalPath);
}

function clearScenarioResult() {
  clearElement(els.scenarioResult);
}

function clearScenarioUI() {
  clearElement(els.scenarioAddOptions);
  clearElement(els.scenarioRemoveOptions);
  clearScenarioResult();
}

function invalidateResults(message) {
  analysisSeq += 1;
  scenarioSeq += 1;
  state.analysisLoading = false;
  state.simulationLoading = false;
  state.lastAnalysis = null;
  clearResults();
  clearScenarioUI();
  els.scenarioSection.hidden = true;
  if (state.plan) {
    els.statusRegion.textContent = message;
  }
  updateControls();
}

function renderTimeline(term) {
  clearElement(els.timeline);
  const list = document.createElement("ol");
  list.className = "timeline";
  list.setAttribute("aria-label", "Cronograma proyectado por cuatrimestres");
  if (typeof term !== "number" || term <= 0) {
    const endItem = document.createElement("li");
    endItem.className = "timeline-end";
    endItem.textContent =
      term === 0 ? "Egreso (sin cuatrimestres pendientes)" : "Sin cronograma disponible";
    list.appendChild(endItem);
    els.timeline.appendChild(list);
    return;
  }
  for (let index = 1; index <= term; index += 1) {
    const item = document.createElement("li");
    item.textContent = `Cuatrimestre ${index}`;
    list.appendChild(item);
  }
  const endItem = document.createElement("li");
  endItem.className = "timeline-end";
  endItem.textContent = "Egreso";
  list.appendChild(endItem);
  els.timeline.appendChild(list);
}

function renderEligible(ids) {
  clearElement(els.eligibleList);
  if (!Array.isArray(ids) || ids.length === 0) {
    appendMuted(
      els.eligibleList,
      "No hay materias pendientes habilitadas para inscribir en el próximo cuatrimestre.",
    );
    return;
  }
  const list = document.createElement("ul");
  list.className = "chip-list";
  for (const id of ids) {
    const item = document.createElement("li");
    item.textContent = getSubjectName(id);
    list.appendChild(item);
  }
  els.eligibleList.appendChild(list);
}

function renderOptimalSets(sets, tiesTruncated) {
  clearElement(els.optimalSets);
  if (!Array.isArray(sets) || sets.length === 0) {
    appendMuted(els.optimalSets, "No hay alternativas de inscripción para mostrar.");
    return;
  }
  const list = document.createElement("ol");
  for (const option of sets) {
    const item = document.createElement("li");
    if (!Array.isArray(option) || option.length === 0) {
      item.textContent = "Sin materias nuevas para inscribir en el próximo cuatrimestre.";
    } else {
      item.textContent = option.map((id) => getSubjectName(id)).join(", ");
    }
    list.appendChild(item);
  }
  els.optimalSets.appendChild(list);
  if (tiesTruncated) {
    const note = document.createElement("p");
    note.className = "note-warning";
    note.textContent =
      "Se muestran las primeras alternativas óptimas; existen más combinaciones posibles.";
    els.optimalSets.appendChild(note);
  }
}

function renderCriticalPath(path) {
  clearElement(els.criticalPath);
  if (!Array.isArray(path) || path.length === 0) {
    appendMuted(els.criticalPath, "Sin materias pendientes en el camino crítico.");
    return;
  }
  const list = document.createElement("ol");
  for (const id of path) {
    const item = document.createElement("li");
    item.textContent = getSubjectName(id);
    list.appendChild(item);
  }
  els.criticalPath.appendChild(list);
  const note = document.createElement("p");
  note.className = "hint";
  note.textContent =
    "Cadena más larga de correlativas pendientes: es el cuello de botella para el egreso.";
  els.criticalPath.appendChild(note);
}

function renderResults(data) {
  els.resultsSection.hidden = false;
  const term = typeof data.graduation_term === "number" ? data.graduation_term : null;
  if (term === 0) {
    els.resultsSummary.textContent = "Ya cumplís los requisitos de egreso.";
  } else if (term === null) {
    els.resultsSummary.textContent = "No se pudo determinar el cuatrimestre de egreso.";
  } else {
    els.resultsSummary.textContent = `Cuatrimestre de egreso estimado: ${term}`;
  }
  renderTimeline(term);
  renderEligible(data.eligible_for_enrollment);
  renderOptimalSets(data.optimal_enrollment_sets, Boolean(data.ties_truncated));
  renderCriticalPath(data.critical_path);
}

function buildScenarioOptions(container, ids, namePrefix) {
  for (const id of ids) {
    const label = document.createElement("label");
    label.className = "checkbox-item";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.value = id;
    checkbox.name = namePrefix;
    checkbox.addEventListener("change", () => {
      if (checkbox.checked) {
        const otherContainer =
          namePrefix === "scenario-add"
            ? els.scenarioRemoveOptions
            : els.scenarioAddOptions;
        const other = Array.from(
          otherContainer.querySelectorAll('input[type="checkbox"]'),
        ).find((input) => input.value === id);
        if (other) {
          other.checked = false;
        }
      }
      clearScenarioResult();
    });
    const text = document.createElement("span");
    text.textContent = getSubjectName(id);
    label.appendChild(checkbox);
    label.appendChild(text);
    container.appendChild(label);
  }
}

function setupScenario(data) {
  clearScenarioUI();
  els.scenarioSection.hidden = false;
  const eligible = Array.isArray(data.eligible_for_enrollment)
    ? data.eligible_for_enrollment.filter((id) => typeof id === "string")
    : [];
  if (eligible.length === 0) {
    appendMuted(
      els.scenarioAddOptions,
      "No hay materias habilitadas para agregar en el próximo cuatrimestre.",
    );
    appendMuted(
      els.scenarioRemoveOptions,
      "No hay materias habilitadas para excluir en el próximo cuatrimestre.",
    );
    updateControls();
    return;
  }
  buildScenarioOptions(els.scenarioAddOptions, eligible, "scenario-add");
  buildScenarioOptions(els.scenarioRemoveOptions, eligible, "scenario-remove");
  updateControls();
}

function collectScenarioSelection(container) {
  const values = [];
  for (const input of container.querySelectorAll('input[type="checkbox"]:checked')) {
    values.push(input.value);
  }
  return values;
}

function formatGraduationTerm(value) {
  if (typeof value !== "number") {
    return "No disponible";
  }
  if (value === 0) {
    return "Requisitos de egreso ya cumplidos";
  }
  return `Cuatrimestre ${value}`;
}

function formatDelta(delta, feasible) {
  if (!feasible || typeof delta !== "number") {
    return "Sin comparación (escenario no factible).";
  }
  if (delta === 0) {
    return "0 cuatrimestres (sin cambios)";
  }
  const absolute = Math.abs(delta);
  const unit = absolute === 1 ? "cuatrimestre" : "cuatrimestres";
  return delta > 0
    ? `+${absolute} ${unit} (se demora)`
    : `-${absolute} ${unit} (se adelanta)`;
}

function appendDefinition(list, term, description) {
  const termElement = document.createElement("dt");
  termElement.textContent = term;
  const descriptionElement = document.createElement("dd");
  descriptionElement.textContent = description;
  list.appendChild(termElement);
  list.appendChild(descriptionElement);
}

function renderScenarioResult(payload) {
  clearScenarioResult();
  const list = document.createElement("dl");
  appendDefinition(list, "Base", formatGraduationTerm(payload.base_graduation_term));
  appendDefinition(
    list,
    "Escenario",
    payload.feasible
      ? formatGraduationTerm(payload.scenario_graduation_term)
      : "No factible",
  );
  appendDefinition(list, "Diferencia", formatDelta(payload.delta_terms, Boolean(payload.feasible)));
  const explanation =
    typeof payload.explanation === "string" && payload.explanation.trim() !== ""
      ? payload.explanation
      : "Sin detalle adicional.";
  appendDefinition(list, "Detalle", explanation);
  els.scenarioResult.appendChild(list);
}

function buildRequestBase() {
  const statuses = {};
  if (state.plan) {
    for (const subject of state.plan.subjects) {
      statuses[subject.id] = state.statuses[subject.id] || "pending";
    }
  }
  return {
    statuses,
    max_courses_per_term: state.maxCoursesPerTerm,
    objective: state.objective,
  };
}

async function loadPlan() {
  clearError();
  try {
    const response = await fetch("/api/plan", { headers: { Accept: "application/json" } });
    const payload = await readJsonResponse(response);
    if (!response.ok) {
      throw new Error(responseError(response, payload));
    }
    state.plan = payload;
    state.statuses = sanitizeStatuses(payload);
    renderPlanInfo(payload);
    renderSubjects();
    applyStateToForm();
    updateControls();
  } catch (error) {
    clearElement(els.planMeta);
    appendMuted(els.planMeta, "No se pudieron cargar los datos del plan.");
    clearElement(els.subjectGroups);
    appendMuted(els.subjectGroups, "No se pudieron cargar las materias.");
    showError(`No se pudo cargar el plan: ${errorMessage(error)}`);
    updateControls();
  }
}

async function runAnalysis() {
  if (!state.plan || state.analysisLoading) {
    return;
  }
  const maxCourses = readMaxCoursesValue();
  if (maxCourses === null) {
    showError("Ingresá un límite de materias por cuatrimestre entero mayor o igual a 1.");
    els.maxCourses.focus();
    return;
  }
  state.maxCoursesPerTerm = maxCourses;
  state.objective = els.objective.value || DEFAULT_OBJECTIVE;
  saveState();
  clearError();
  const requestId = ++analysisSeq;
  scenarioSeq += 1;
  state.simulationLoading = false;
  state.analysisLoading = true;
  state.lastAnalysis = null;
  clearResults();
  clearScenarioUI();
  els.scenarioSection.hidden = true;
  els.statusRegion.textContent = "Calculando... Esto puede demorar unos segundos.";
  updateControls();
  try {
    const response = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(buildRequestBase()),
    });
    const payload = await readJsonResponse(response);
    if (requestId !== analysisSeq) {
      return;
    }
    if (!response.ok) {
      throw new Error(responseError(response, payload));
    }
    state.lastAnalysis = payload;
    renderResults(payload);
    setupScenario(payload);
    els.statusRegion.textContent = "Análisis actualizado.";
  } catch (error) {
    if (requestId !== analysisSeq) {
      return;
    }
    state.lastAnalysis = null;
    clearResults();
    clearScenarioUI();
    els.scenarioSection.hidden = true;
    els.statusRegion.textContent = "";
    showError(`No se pudo analizar la situación: ${errorMessage(error)}`);
  } finally {
    if (requestId === analysisSeq) {
      state.analysisLoading = false;
      updateControls();
    }
  }
}

async function runScenario() {
  if (!state.plan || !state.lastAnalysis || state.simulationLoading) {
    return;
  }
  clearError();
  const requestId = ++scenarioSeq;
  state.simulationLoading = true;
  clearScenarioResult();
  els.statusRegion.textContent = "Simulando escenario...";
  updateControls();
  try {
    const add = collectScenarioSelection(els.scenarioAddOptions);
    const remove = collectScenarioSelection(els.scenarioRemoveOptions);
    const body = { ...buildRequestBase(), add, remove };
    const response = await fetch("/api/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body),
    });
    const payload = await readJsonResponse(response);
    if (requestId !== scenarioSeq) {
      return;
    }
    if (!response.ok) {
      throw new Error(responseError(response, payload));
    }
    renderScenarioResult(payload);
    els.statusRegion.textContent = "Escenario actualizado.";
  } catch (error) {
    if (requestId !== scenarioSeq) {
      return;
    }
    els.statusRegion.textContent = "";
    showError(`No se pudo simular el escenario: ${errorMessage(error)}`);
  } finally {
    if (requestId === scenarioSeq) {
      state.simulationLoading = false;
      updateControls();
    }
  }
}

function clearScenarioSelection() {
  scenarioSeq += 1;
  state.simulationLoading = false;
  for (const input of els.scenarioAddOptions.querySelectorAll('input[type="checkbox"]')) {
    input.checked = false;
  }
  for (const input of els.scenarioRemoveOptions.querySelectorAll('input[type="checkbox"]')) {
    input.checked = false;
  }
  clearScenarioResult();
  els.statusRegion.textContent = "Escenario limpiado.";
  updateControls();
}

function handleConfigChange() {
  const value = readMaxCoursesValue();
  if (value !== null) {
    state.maxCoursesPerTerm = value;
  }
  state.objective = els.objective.value || DEFAULT_OBJECTIVE;
  saveState();
  invalidateResults(
    "Los datos cambiaron. Ejecutá “Analizar mi situación” para actualizar los resultados.",
  );
}

function loadExample() {
  if (!state.plan) {
    return;
  }
  const statuses = buildDefaultStatuses(state.plan);
  if (Object.prototype.hasOwnProperty.call(statuses, "curso_de_ingreso")) {
    statuses["curso_de_ingreso"] = "approved";
  }
  state.statuses = statuses;
  state.maxCoursesPerTerm = DEFAULT_MAX_COURSES;
  state.objective = DEFAULT_OBJECTIVE;
  saveState();
  els.subjectSearch.value = "";
  applySubjectFilter();
  applyStateToForm();
  clearError();
  runAnalysis();
}

function resetAll() {
  analysisSeq += 1;
  scenarioSeq += 1;
  clearStoredState();
  clearError();
  state.statuses = state.plan ? buildDefaultStatuses(state.plan) : {};
  state.maxCoursesPerTerm = DEFAULT_MAX_COURSES;
  state.objective = DEFAULT_OBJECTIVE;
  state.lastAnalysis = null;
  state.analysisLoading = false;
  state.simulationLoading = false;
  if (state.plan) {
    applyStateToForm();
  }
  els.subjectSearch.value = "";
  applySubjectFilter();
  clearResults();
  clearScenarioUI();
  els.scenarioSection.hidden = true;
  els.statusRegion.textContent =
    "Estado reiniciado. Todos los estados quedaron en Pendiente.";
  updateControls();
}

function bindEvents() {
  els.analyzeButton.addEventListener("click", runAnalysis);
  els.exampleButton.addEventListener("click", loadExample);
  els.resetButton.addEventListener("click", resetAll);
  els.maxCourses.addEventListener("change", handleConfigChange);
  els.objective.addEventListener("change", handleConfigChange);
  els.subjectSearch.addEventListener("input", applySubjectFilter);
  els.simulateButton.addEventListener("click", runScenario);
  els.clearScenarioButton.addEventListener("click", clearScenarioSelection);
}

function init() {
  loadStoredState();
  bindEvents();
  updateControls();
  loadPlan();
}

document.addEventListener("DOMContentLoaded", init);
