"use strict";

/**
 * Local-first graph view for siguiente-materia.
 *
 * The view renders the canonical plan as a layered prerequisite DAG and
 * delegates every academic rule to the Python engine behind the same-origin
 * stateless API. The prerequisite edges returned by `GET /api/plan` are used
 * only to draw the graph; eligibility, graduation terms and the critical path
 * come exclusively from `/api/analyze` and `/api/simulate`.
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

const SVG_NS = "http://www.w3.org/2000/svg";
const NODE_WIDTH = 220;
const NODE_H_GAP = 130;
const NODE_V_GAP = 24;
const GRAPH_PADDING = 36;
const CHARS_PER_LINE = 24;
const NAME_LINE_HEIGHT = 16.25;
const NODE_BASE_HEIGHT = 42;
const MIN_ZOOM = 0.5;
const MAX_ZOOM = 2;
const ZOOM_STEP = 0.15;

/**
 * @typedef {Object} Subject
 * @property {string} id
 * @property {string} name
 * @property {string} kind
 * @property {string | null} elective_group
 */

/**
 * @typedef {Object} PrerequisiteEdge
 * @property {string} subject_id
 * @property {string} prerequisite_id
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
 * @property {PrerequisiteEdge[]} prerequisites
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
  searchHint: document.getElementById("search-hint"),
  analyzeButton: document.getElementById("analyze-button"),
  exampleButton: document.getElementById("example-button"),
  resetButton: document.getElementById("reset-button"),
  graphViewport: document.getElementById("graph-viewport"),
  graphSizer: document.getElementById("graph-sizer"),
  graphStage: document.getElementById("graph-stage"),
  graphEdges: document.getElementById("graph-edges"),
  graphNodes: document.getElementById("graph-nodes"),
  zoomOutButton: document.getElementById("zoom-out-button"),
  zoomInButton: document.getElementById("zoom-in-button"),
  zoomResetButton: document.getElementById("zoom-reset-button"),
  zoomLevel: document.getElementById("zoom-level"),
  nodeEditor: document.getElementById("node-editor"),
  nodeEditorSubject: document.getElementById("node-editor-subject"),
  nodeStatusSelect: document.getElementById("node-status-select"),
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
  analysisLoading: false,
  simulationLoading: false,
  selectedSubjectId: null,
  layout: null,
  nodeElements: new Map(),
  edgeElements: [],
  eligibleIds: new Set(),
  criticalIds: new Set(),
  criticalEdgeKeys: new Set(),
  zoom: 1,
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

/* --------------------------------------------------------------------------
 * Layered DAG layout (visualization of canonical plan data only)
 * ------------------------------------------------------------------------ */

function nodeLineCount(name) {
  const length = typeof name === "string" ? name.length : 0;
  return Math.max(1, Math.ceil(length / CHARS_PER_LINE));
}

function nodeHeight(subject) {
  return Math.round(NODE_BASE_HEIGHT + nodeLineCount(subject.name) * NAME_LINE_HEIGHT);
}

function collectEdges(plan, subjectIds) {
  const edges = [];
  const seen = new Set();
  const rawEdges = Array.isArray(plan.prerequisites) ? plan.prerequisites : [];
  for (const raw of rawEdges) {
    if (
      !raw ||
      typeof raw.subject_id !== "string" ||
      typeof raw.prerequisite_id !== "string"
    ) {
      continue;
    }
    const subjectId = raw.subject_id;
    const prerequisiteId = raw.prerequisite_id;
    if (!subjectIds.has(subjectId) || !subjectIds.has(prerequisiteId)) {
      continue;
    }
    const key = `${prerequisiteId}->${subjectId}`;
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    edges.push({ subjectId, prerequisiteId, key });
  }
  return edges;
}

function pairKey(first, second) {
  return first < second ? `${first}|${second}` : `${second}|${first}`;
}

function computeLayout(plan) {
  const subjects = Array.isArray(plan.subjects)
    ? plan.subjects.filter(
        (subject) =>
          subject &&
          typeof subject.id === "string" &&
          typeof subject.name === "string",
      )
    : [];
  if (subjects.length === 0) {
    return {
      nodes: [],
      nodeById: new Map(),
      edges: [],
      orderedByLevel: new Map(),
      width: 0,
      height: 0,
    };
  }
  const subjectIds = new Set(subjects.map((subject) => subject.id));
  const edges = collectEdges(plan, subjectIds);
  const prereqsBySubject = new Map();
  const childrenByPrereq = new Map();
  const orderIndex = new Map();
  for (const subject of subjects) {
    prereqsBySubject.set(subject.id, []);
    childrenByPrereq.set(subject.id, []);
    orderIndex.set(subject.id, orderIndex.size);
  }
  for (const edge of edges) {
    prereqsBySubject.get(edge.subjectId).push(edge.prerequisiteId);
    childrenByPrereq.get(edge.prerequisiteId).push(edge.subjectId);
  }

  const indegree = new Map();
  const levelById = new Map();
  for (const subject of subjects) {
    indegree.set(subject.id, prereqsBySubject.get(subject.id).length);
    levelById.set(subject.id, 0);
  }
  const queue = subjects
    .filter((subject) => indegree.get(subject.id) === 0)
    .map((subject) => subject.id);
  let head = 0;
  while (head < queue.length) {
    const current = queue[head];
    head += 1;
    for (const child of childrenByPrereq.get(current)) {
      const candidate = levelById.get(current) + 1;
      if (candidate > levelById.get(child)) {
        levelById.set(child, candidate);
      }
      const remaining = indegree.get(child) - 1;
      indegree.set(child, remaining);
      if (remaining === 0) {
        queue.push(child);
      }
    }
  }

  const groups = new Map();
  for (const subject of subjects) {
    const level = levelById.get(subject.id);
    if (!groups.has(level)) {
      groups.set(level, []);
    }
    groups.get(level).push(subject);
  }
  const levelNumbers = Array.from(groups.keys()).sort((first, second) => first - second);
  const rowIndexById = new Map();
  const orderedByLevel = new Map();
  for (const level of levelNumbers) {
    const entries = groups.get(level).map((subject) => {
      const prereqs = prereqsBySubject.get(subject.id);
      let total = 0;
      let count = 0;
      for (const prereqId of prereqs) {
        const prereqLevel = levelById.get(prereqId);
        const prereqRows = orderedByLevel.get(prereqLevel);
        const prereqIndex = rowIndexById.get(prereqId);
        if (!prereqRows || typeof prereqIndex !== "number") {
          continue;
        }
        total += prereqIndex / Math.max(prereqRows.length - 1, 1);
        count += 1;
      }
      return {
        subject,
        barycenter: count > 0 ? total / count : 0,
        order: orderIndex.get(subject.id),
      };
    });
    entries.sort((first, second) => {
      if (first.barycenter !== second.barycenter) {
        return first.barycenter - second.barycenter;
      }
      return first.order - second.order;
    });
    const ordered = entries.map((entry) => entry.subject);
    ordered.forEach((subject, index) => rowIndexById.set(subject.id, index));
    orderedByLevel.set(level, ordered);
  }

  const columnHeights = new Map();
  let maxColumnHeight = 0;
  for (const level of levelNumbers) {
    const ordered = orderedByLevel.get(level);
    let columnHeight = 0;
    ordered.forEach((subject, index) => {
      columnHeight += nodeHeight(subject);
      if (index < ordered.length - 1) {
        columnHeight += NODE_V_GAP;
      }
    });
    columnHeights.set(level, columnHeight);
    if (columnHeight > maxColumnHeight) {
      maxColumnHeight = columnHeight;
    }
  }

  const nodes = [];
  const nodeById = new Map();
  levelNumbers.forEach((level, columnIndex) => {
    const ordered = orderedByLevel.get(level);
    const columnHeight = columnHeights.get(level);
    let y = GRAPH_PADDING + (maxColumnHeight - columnHeight) / 2;
    const x = GRAPH_PADDING + columnIndex * (NODE_WIDTH + NODE_H_GAP);
    for (const subject of ordered) {
      const height = nodeHeight(subject);
      const node = { subject, level, x, y, width: NODE_WIDTH, height };
      nodes.push(node);
      nodeById.set(subject.id, node);
      y += height + NODE_V_GAP;
    }
  });

  const layoutEdges = [];
  for (const edge of edges) {
    const from = nodeById.get(edge.prerequisiteId);
    const to = nodeById.get(edge.subjectId);
    if (!from || !to) {
      continue;
    }
    layoutEdges.push({
      key: edge.key,
      fromId: edge.prerequisiteId,
      toId: edge.subjectId,
    });
  }

  const width =
    GRAPH_PADDING * 2 +
    levelNumbers.length * NODE_WIDTH +
    (levelNumbers.length - 1) * NODE_H_GAP;
  const height = GRAPH_PADDING * 2 + maxColumnHeight;
  return { nodes, nodeById, edges: layoutEdges, orderedByLevel, width, height };
}

/* --------------------------------------------------------------------------
 * SVG and DOM rendering (no innerHTML with server or user data)
 * ------------------------------------------------------------------------ */

function createSvgElement(tagName, attributes) {
  const element = document.createElementNS(SVG_NS, tagName);
  for (const [name, value] of Object.entries(attributes)) {
    element.setAttribute(name, String(value));
  }
  return element;
}

function appendArrowMarkers(svg) {
  const defs = createSvgElement("defs", {});
  const markers = [
    { id: "edge-arrow-normal", color: "#8796aa" },
    { id: "edge-arrow-selected", color: "#1c4f8a" },
    { id: "edge-arrow-critical", color: "#b42318" },
  ];
  for (const markerSpec of markers) {
    const marker = createSvgElement("marker", {
      id: markerSpec.id,
      viewBox: "0 0 10 10",
      refX: "8",
      refY: "5",
      markerWidth: "8",
      markerHeight: "8",
      markerUnits: "userSpaceOnUse",
      orient: "auto",
    });
    const arrow = createSvgElement("path", {
      d: "M 0 0 L 10 5 L 0 10 z",
      fill: markerSpec.color,
    });
    marker.appendChild(arrow);
    defs.appendChild(marker);
  }
  svg.appendChild(defs);
}

function renderNodeFlags(flagsSpan, eligible, critical) {
  flagsSpan.replaceChildren();
  if (eligible) {
    const badge = document.createElement("span");
    badge.className = "graph-flag flag-eligible";
    badge.textContent = "Habilitada";
    flagsSpan.appendChild(badge);
  }
  if (critical) {
    const badge = document.createElement("span");
    badge.className = "graph-flag flag-critical";
    badge.textContent = "Crítica";
    flagsSpan.appendChild(badge);
  }
  flagsSpan.hidden = !eligible && !critical;
}

function syncNodeVisuals() {
  for (const [subjectId, ref] of state.nodeElements) {
    const status = VALID_STATUSES.includes(state.statuses[subjectId])
      ? state.statuses[subjectId]
      : "pending";
    const eligible = state.eligibleIds.has(subjectId);
    const critical = state.criticalIds.has(subjectId);
    const selected = state.selectedSubjectId === subjectId;
    ref.statusSpan.textContent = STATUS_LABELS[status];
    for (const candidate of VALID_STATUSES) {
      ref.button.classList.toggle(`status-${candidate}`, candidate === status);
    }
    ref.button.classList.toggle("is-eligible", eligible);
    ref.button.classList.toggle("is-critical", critical);
    ref.button.classList.toggle("is-selected", selected);
    ref.button.setAttribute("aria-pressed", selected ? "true" : "false");
    renderNodeFlags(ref.flagsSpan, eligible, critical);
    const parts = [`${ref.subject.name}: ${STATUS_LABELS[status]}`];
    if (ref.subject.kind === "elective") {
      parts.push("optativa");
    }
    if (eligible) {
      parts.push("habilitada para inscribir");
    }
    if (critical) {
      parts.push("en camino crítico");
    }
    if (selected) {
      parts.push("seleccionada");
    }
    ref.button.setAttribute("aria-label", parts.join(", "));
  }
}

function syncEdgeVisuals() {
  for (const edge of state.edgeElements) {
    const critical = state.criticalEdgeKeys.has(edge.key);
    const selected =
      Boolean(state.selectedSubjectId) &&
      (edge.fromId === state.selectedSubjectId || edge.toId === state.selectedSubjectId);
    edge.element.classList.toggle("is-critical-edge", critical);
    edge.element.classList.toggle("is-selected-edge", selected);
    let marker = "url(#edge-arrow-normal)";
    if (critical) {
      marker = "url(#edge-arrow-critical)";
    } else if (selected) {
      marker = "url(#edge-arrow-selected)";
    }
    edge.element.setAttribute("marker-end", marker);
  }
}

function subjectMatches(ref, query) {
  return (
    query === "" ||
    normalizeText(ref.subject.name).includes(query) ||
    normalizeText(ref.subject.id).includes(query)
  );
}

function applySubjectFilter() {
  const query = normalizeText(els.subjectSearch.value || "");
  let matchCount = 0;
  for (const ref of state.nodeElements.values()) {
    const matches = subjectMatches(ref, query);
    if (matches) {
      matchCount += 1;
    }
    ref.button.classList.toggle("is-match", query !== "" && matches);
    ref.button.classList.toggle("is-dimmed", query !== "" && !matches);
  }
  els.searchHint.textContent =
    query === "" ? "" : `${matchCount} materia(s) coinciden con la búsqueda.`;
}

function applyZoom() {
  if (!state.layout) {
    els.zoomLevel.textContent = "100%";
    updateZoomControls();
    return;
  }
  const width = state.layout.width;
  const height = state.layout.height;
  els.graphStage.style.width = `${width}px`;
  els.graphStage.style.height = `${height}px`;
  els.graphStage.style.transform = `scale(${state.zoom})`;
  els.graphSizer.style.width = `${Math.round(width * state.zoom)}px`;
  els.graphSizer.style.height = `${Math.round(height * state.zoom)}px`;
  els.zoomLevel.textContent = `${Math.round(state.zoom * 100)}%`;
  updateZoomControls();
}

function updateZoomControls() {
  const ready = Boolean(state.plan && state.layout);
  els.zoomOutButton.disabled = !ready || state.zoom <= MIN_ZOOM + 0.001;
  els.zoomInButton.disabled = !ready || state.zoom >= MAX_ZOOM - 0.001;
  els.zoomResetButton.disabled = !ready;
}

function setZoom(value) {
  const clamped = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round(value * 100) / 100));
  state.zoom = clamped;
  applyZoom();
}

function renderGraph() {
  const layout = state.layout;
  els.graphEdges.replaceChildren();
  els.graphNodes.replaceChildren();
  state.nodeElements = new Map();
  state.edgeElements = [];
  if (!layout || layout.nodes.length === 0) {
    const paragraph = document.createElement("p");
    paragraph.className = "muted graph-loading";
    paragraph.textContent = "No hay materias para mostrar.";
    els.graphNodes.appendChild(paragraph);
    els.graphStage.style.width = "0px";
    els.graphStage.style.height = "0px";
    els.graphSizer.style.width = "0px";
    els.graphSizer.style.height = "0px";
    els.zoomLevel.textContent = "100%";
    updateZoomControls();
    return;
  }

  els.graphEdges.setAttribute("width", String(layout.width));
  els.graphEdges.setAttribute("height", String(layout.height));
  els.graphEdges.setAttribute("viewBox", `0 0 ${layout.width} ${layout.height}`);
  appendArrowMarkers(els.graphEdges);

  for (const edge of layout.edges) {
    const from = layout.nodeById.get(edge.fromId);
    const to = layout.nodeById.get(edge.toId);
    if (!from || !to) {
      continue;
    }
    const startX = from.x + from.width;
    const startY = from.y + from.height / 2;
    const endX = to.x - 3;
    const endY = to.y + to.height / 2;
    const curve = Math.max(24, (endX - startX) * 0.45);
    const d =
      `M ${startX} ${startY} C ${startX + curve} ${startY}, ` +
      `${endX - curve} ${endY}, ${endX} ${endY}`;
    const path = createSvgElement("path", {
      d,
      fill: "none",
      class: "graph-edge",
      "marker-end": "url(#edge-arrow-normal)",
      "data-from": edge.fromId,
      "data-to": edge.toId,
    });
    els.graphEdges.appendChild(path);
    state.edgeElements.push({
      element: path,
      fromId: edge.fromId,
      toId: edge.toId,
      key: edge.key,
    });
  }

  for (const node of layout.nodes) {
    const subject = node.subject;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "graph-node";
    button.dataset.subjectId = subject.id;
    button.style.left = `${node.x}px`;
    button.style.top = `${node.y}px`;
    button.style.width = `${node.width}px`;
    button.style.height = `${node.height}px`;

    const nameSpan = document.createElement("span");
    nameSpan.className = "graph-node-name";
    nameSpan.textContent = subject.name;
    const metaSpan = document.createElement("span");
    metaSpan.className = "graph-node-meta";
    const statusSpan = document.createElement("span");
    statusSpan.className = "graph-node-status";
    metaSpan.appendChild(statusSpan);
    if (subject.kind === "elective") {
      const kindSpan = document.createElement("span");
      kindSpan.textContent = "Optativa";
      metaSpan.appendChild(kindSpan);
    }
    const flagsSpan = document.createElement("span");
    flagsSpan.className = "graph-node-flags";
    flagsSpan.hidden = true;

    button.appendChild(nameSpan);
    button.appendChild(metaSpan);
    button.appendChild(flagsSpan);
    button.addEventListener("click", () => selectNode(subject.id));
    els.graphNodes.appendChild(button);
    state.nodeElements.set(subject.id, { subject, button, statusSpan, flagsSpan });
  }

  syncNodeVisuals();
  syncEdgeVisuals();
  applySubjectFilter();
  applyZoom();
}

/* --------------------------------------------------------------------------
 * Node selection and status editor
 * ------------------------------------------------------------------------ */

function refreshNodeEditor() {
  if (!state.selectedSubjectId || !state.plan) {
    els.nodeEditor.hidden = true;
    return;
  }
  const subject = state.plan.subjects.find((item) => item.id === state.selectedSubjectId);
  if (!subject) {
    state.selectedSubjectId = null;
    els.nodeEditor.hidden = true;
    return;
  }
  els.nodeEditor.hidden = false;
  els.nodeEditorSubject.textContent = `${subject.name} (${subject.id})`;
  els.nodeStatusSelect.setAttribute("aria-label", `Estado de ${subject.name}`);
  els.nodeStatusSelect.value = VALID_STATUSES.includes(state.statuses[subject.id])
    ? state.statuses[subject.id]
    : "pending";
}

function selectNode(subjectId) {
  if (!state.plan) {
    return;
  }
  const subject = state.plan.subjects.find((item) => item.id === subjectId);
  if (!subject) {
    return;
  }
  state.selectedSubjectId = subjectId;
  refreshNodeEditor();
  syncNodeVisuals();
  syncEdgeVisuals();
  if (typeof els.nodeEditor.scrollIntoView === "function") {
    els.nodeEditor.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
}

function handleStatusChange(subjectId, value) {
  if (!VALID_STATUSES.includes(value)) {
    return;
  }
  state.statuses[subjectId] = value;
  saveState();
  refreshNodeEditor();
  invalidateResults(
    "Cambiaste el estado de una materia. Ejecutá “Analizar mi situación” para actualizar los resultados.",
  );
}

function handleNodeStatusChange() {
  if (!state.selectedSubjectId) {
    return;
  }
  handleStatusChange(state.selectedSubjectId, els.nodeStatusSelect.value);
}

/* --------------------------------------------------------------------------
 * Results, highlights and scenario comparator (API-driven only)
 * ------------------------------------------------------------------------ */

function computeCriticalEdgeKeys(criticalPath) {
  const keys = new Set();
  if (!state.layout || !Array.isArray(criticalPath)) {
    return keys;
  }
  const pairKeys = new Set();
  for (let index = 0; index < criticalPath.length - 1; index += 1) {
    const first = criticalPath[index];
    const second = criticalPath[index + 1];
    if (typeof first === "string" && typeof second === "string") {
      pairKeys.add(pairKey(first, second));
    }
  }
  for (const edge of state.layout.edges) {
    if (pairKeys.has(pairKey(edge.fromId, edge.toId))) {
      keys.add(edge.key);
    }
  }
  return keys;
}

function clearAnalysisHighlights() {
  state.eligibleIds = new Set();
  state.criticalIds = new Set();
  state.criticalEdgeKeys = new Set();
  syncNodeVisuals();
  syncEdgeVisuals();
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
  updateZoomControls();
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
  state.eligibleIds = new Set();
  state.criticalIds = new Set();
  state.criticalEdgeKeys = new Set();
  clearResults();
  clearScenarioUI();
  els.scenarioSection.hidden = true;
  if (state.plan) {
    els.statusRegion.textContent = message;
  }
  syncNodeVisuals();
  syncEdgeVisuals();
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

  const eligible = Array.isArray(data.eligible_for_enrollment)
    ? data.eligible_for_enrollment.filter((id) => typeof id === "string")
    : [];
  const critical = Array.isArray(data.critical_path)
    ? data.critical_path.filter((id) => typeof id === "string")
    : [];
  state.eligibleIds = new Set(eligible);
  state.criticalIds = new Set(critical);
  state.criticalEdgeKeys = computeCriticalEdgeKeys(critical);
  syncNodeVisuals();
  syncEdgeVisuals();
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

function applyStateToForm() {
  els.maxCourses.value = String(state.maxCoursesPerTerm);
  if (objectiveExists(state.objective)) {
    els.objective.value = state.objective;
  } else {
    state.objective = DEFAULT_OBJECTIVE;
    els.objective.value = DEFAULT_OBJECTIVE;
  }
  els.maxCourses.disabled = false;
  els.objective.disabled = false;
  els.subjectSearch.disabled = false;
  refreshNodeEditor();
  syncNodeVisuals();
}

async function loadPlan() {
  clearError();
  try {
    const response = await fetch("/api/plan", { headers: { Accept: "application/json" } });
    const payload = await readJsonResponse(response);
    if (!response.ok) {
      throw new Error(responseError(response, payload));
    }
    if (!payload || !Array.isArray(payload.subjects)) {
      throw new Error("La respuesta del plan no tiene materias.");
    }
    state.plan = payload;
    state.statuses = sanitizeStatuses(payload);
    renderPlanInfo(payload);
    state.layout = computeLayout(payload);
    renderGraph();
    applyStateToForm();
    updateControls();
  } catch (error) {
    state.plan = null;
    state.layout = null;
    state.nodeElements = new Map();
    state.edgeElements = [];
    clearElement(els.planMeta);
    appendMuted(els.planMeta, "No se pudieron cargar los datos del plan.");
    clearElement(els.graphNodes);
    appendMuted(els.graphNodes, "No se pudieron cargar las materias.");
    els.graphEdges.replaceChildren();
    els.graphStage.style.width = "0px";
    els.graphStage.style.height = "0px";
    els.graphSizer.style.width = "0px";
    els.graphSizer.style.height = "0px";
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
  clearAnalysisHighlights();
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
    clearAnalysisHighlights();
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
  state.selectedSubjectId = null;
  state.eligibleIds = new Set();
  state.criticalIds = new Set();
  state.criticalEdgeKeys = new Set();
  if (state.plan) {
    applyStateToForm();
  }
  els.subjectSearch.value = "";
  applySubjectFilter();
  refreshNodeEditor();
  clearResults();
  clearScenarioUI();
  els.scenarioSection.hidden = true;
  els.statusRegion.textContent =
    "Estado reiniciado. Todos los estados quedaron en Pendiente.";
  syncNodeVisuals();
  syncEdgeVisuals();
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
  els.nodeStatusSelect.addEventListener("change", handleNodeStatusChange);
  els.zoomInButton.addEventListener("click", () => setZoom(state.zoom + ZOOM_STEP));
  els.zoomOutButton.addEventListener("click", () => setZoom(state.zoom - ZOOM_STEP));
  els.zoomResetButton.addEventListener("click", () => setZoom(1));
}

function init() {
  loadStoredState();
  bindEvents();
  updateControls();
  loadPlan();
}

document.addEventListener("DOMContentLoaded", init);
