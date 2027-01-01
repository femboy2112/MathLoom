import {
  assignOutput, definitionFor, definitionKey, nodeInputs, nodeOutputs, outputEntries,
  runStream, sameReference, singleOutput, sourceId, sourceKey, sourceSort, visibleGraph,
} from "/weft.js";

const version = 1;
const storageKey = "mathloom.workbench.v1";
const libraryKey = "mathloom.box-library.v1";
const byId = (id) => document.getElementById(id);
const clone = (value) => structuredClone(value);
const own = (record, key) => Object.hasOwn(record, key);
const svgNS = "http://www.w3.org/2000/svg";

function element(tag, text = "", className = "") {
  const item = document.createElement(tag);
  if (text) item.textContent = text;
  if (className) item.className = className;
  return item;
}

function button(text, handler, className = "") {
  const item = element("button", text, className);
  item.type = "button";
  item.addEventListener("click", handler);
  return item;
}

function svgElement(tag, attributes, text = "") {
  const item = document.createElementNS(svgNS, tag);
  for (const [name, value] of Object.entries(attributes)) item.setAttribute(name, value);
  item.textContent = text;
  return item;
}

function displayType(sort) {
  if (typeof sort === "string") return sort === "Q" ? "Rational" : sort;
  if (sort?.product) return sort.product.map((part) => part?.product ? "(" + displayType(part) + ")" : displayType(part)).join(" × ");
  if (sort?.sequence) return "Sequence of " + displayType(sort.sequence);
  return "Unknown type";
}

function sameType(a, b) {
  if (typeof a === "string" || typeof b === "string") return a === b;
  if (a?.sequence && b?.sequence) return sameType(a.sequence, b.sequence);
  return !!(a?.product && b?.product && a.product.length === b.product.length &&
    a.product.every((part, index) => sameType(part, b.product[index])));
}

function displayValue(value) {
  if (value == null) return "—";
  if (Array.isArray(value)) return "[" + value.map(displayValue).join(", ") + "]";
  if (typeof value === "object") {
    if (Array.isArray(value.states) && Array.isArray(value.carries)) {
      return value.carries.length + (value.carries.length === 1 ? " transition" : " transitions");
    }
    return Object.entries(value).map(([name, val]) => name + " = " + displayValue(val)).join(" · ");
  }
  return String(value);
}

function exactText(value) {
  return typeof value === "string" ? value : JSON.stringify(value, null, 2);
}

function parseExactJSON(value) {
  const lossless = value.replace(/"(?:[^"\\]|\\.)*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/g,
    (token) => token.startsWith('"') ? token : JSON.stringify(token));
  return JSON.parse(lossless);
}

function requestInputs() {
  return Object.fromEntries(Object.entries(session.document.inputs).map(([name, sort]) => {
    const value = session.inputs[name];
    if (typeof value === "string" && isStructured(sort)) {
      try {
        return [name, parseExactJSON(value)];
      } catch {
        throw new Error(name + " needs a JSON array of values.");
      }
    }
    return [name, value];
  }));
}

async function api(path, payload, signal) {
  const response = await fetch("/api/v1/" + path, payload === undefined ? {signal} : {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({version, ...payload}),
    signal,
  });
  const data = await response.json();
  if (data.version !== version) throw new Error("The kernel sent an unsupported protocol version.");
  if (!response.ok || data.ok === false) throw new Error(data.error?.message || "The kernel could not complete the request.");
  return data;
}

let bootstrap;
let session;
let selected = null;
let wireSource = null;
let lens = "explore";
let revision = 0;
let latestResult = null;
let latestRevision = -1;
let latestCheck = null;
let pending = null;
let debounce = null;
let past = [];
let future = [];
let lastGroup = null;
let watchEvent = 0;
let traceIndex = 0;
let tracePlayback = null;
let eventFilter = "";
let checkingRevision = null;
let boxPath = [];
let selectionMode = false;
let groupMembers = new Set();
let boxLibrary = [];
let graphBusy = false;
let nestedEventsOnly = false;
let lastExact = null;

const symbols = {
  add: "+", sub: "−", mul: "×", div: "÷", neg: "±", abs: "|x|", id: "→",
  identity: "→", pair: "⟨⟩", first: "1", second: "2", collatz_replay: "↻",
  collatz_trace: "↻", collatz_result: "↦", collatz_carries: "⇢",
};
const inputTypes = [
  ["Q", "Number", "x"],
  ["Nat", "Whole number", "n"],
  ["Int", "Signed integer", "z"],
  ["OddPositive", "Positive odd number", "odd"],
  ["CarrySeq", "Carry signal", "a"],
];
const captions = {
  line: "Change slope or intercept and watch the line move.",
  parabola: "Change the height, position, or width of the curve.",
  collatz: "Change the replay window to follow more or fewer carries.",
  carry_box: "Follow the carry signal through two reusable boxes.",
  plane: "Move the point or edit the matrix to see where it lands.",
  blank: "Add a block and connect it to a value to begin.",
};
const inputNames = {
  line: {x: "Position x", m: "Slope", b: "Intercept"},
  parabola: {x: "Position x", a: "Curve width and direction", h: "Horizontal shift", c: "Vertical shift"},
  collatz: {n: "Starting number", a: "Carry signal", k: "Replay window"},
};
const statusNames = {
  completed: "Exact · complete",
  undefined: "Undefined",
  cancelled: "Cancelled",
  budget_exceeded: "Budget exceeded",
  invalid: "Invalid inputs",
  aborted: "Run aborted",
  backend_error: "Kernel error",
};
const watchNames = {
  positive_odd: "States stay positive and odd",
  strict_descent: "Steps strictly decrease",
  carry_identity: "Carry identity",
  parity_residue: "Carry parity and landing residue",
  nonzero: "Nonzero residue",
  one: "Ends at 1",
};
const staticLegend = "Choose an output, then an input to wire two blocks.";
const scalarTypes = new Set(["Q", "Int", "Nat", "PositiveNat", "OddPositive"]);

const examples = () => bootstrap?.examples || [];
const example = () => examples().find((item) => item.id === session?.exampleId);
const catalog = () => bootstrap?.catalog || [];
const currentView = () => visibleGraph(session.document, boxPath);
const graph = () => currentView().graph;
const sourceNode = (id) => graph().nodes.find((node) => node.id === id);
const isInput = (id) => own(graph().inputs, id);
const sourceType = (reference) => sourceSort(session.document, graph(), reference);
const allSources = () => [...Object.keys(graph().inputs), ...graph().nodes.map((node) => node.id)];
const outputReferences = () => outputEntries(graph()).map(([, reference]) => reference).filter(Boolean);
const workspaceType = (reference) => sourceSort(session.document, session.document, reference);

function friendlyDefinition(reference) {
  const key = definitionKey(reference);
  const custom = own(session.boxLabels, key) ? session.boxLabels[key] : null;
  const imported = [...boxLibrary, ...(bootstrap?.standard_boxes || [])].find((entry) => definitionKey(entry.bundle.root) === key);
  return custom || imported?.label || reference.id.replaceAll("_", " ").replace(/^./u, (first) => first.toUpperCase());
}

function labelForInput(name) {
  const controls = example()?.controls;
  const fallback = own(inputNames, session.exampleId) ? inputNames[session.exampleId] : null;
  return (controls && own(controls, name) && controls[name].label) ||
    (fallback && own(fallback, name) && fallback[name]) || name;
}

function primitiveFor(node) {
  if (node.box?.term.kind !== "call") return null;
  return catalog().find((row) => row.id === node.box.term.primitive &&
    sameType(row.output, node.box.term.sort) &&
    row.inputs.length === node.box.term.args.length &&
    row.inputs.every((port, i) => sameType(port.sort, node.box.term.args[i]?.sort)));
}

function sourceLabel(reference) {
  const id = sourceId(reference);
  if (typeof reference === "string" && isInput(id)) return boxPath.length ? id : labelForInput(id);
  const node = sourceNode(id);
  if (!node) return sourceKey(reference);
  if (node.module) return friendlyDefinition(node.module) + (reference?.port ? " · " + reference.port : "");
  if (node.box.id.startsWith("formula_")) {
    const suffix = node.box.id.slice("formula_".length);
    return suffix ? "Formula " + suffix : "Formula";
  }
  return primitiveFor(node)?.label || node.box.id;
}

function isStructured(sort) {
  return sort === "CarrySeq" || sort === "CollatzTrace" || typeof sort === "object";
}

function defaultValue(sort) {
  if (sort === "CarrySeq" || sort?.sequence) return [];
  if (sort?.product) return sort.product.map(defaultValue);
  if (sort === "CollatzTrace") return {states: ["1"], carries: []};
  if (sort === "OddPositive" || sort === "PositiveNat") return "1";
  return sort === "Bool" ? false : "0";
}

function exampleSession(item) {
  return {
    document: clone(item.document),
    inputs: clone(item.inputs),
    positions: {},
    formulas: {},
    boxLabels: {},
    exampleId: item.id,
    plot: item.plot ? clone(item.plot) : null,
    watches: Array.isArray(item.watches) ? clone(item.watches) : null,
  };
}

function persist() {
  try {
    localStorage.setItem(storageKey, JSON.stringify({kind: "mathloom-workbench", version, ...session}));
  } catch {
    // File export remains available in browsers that disable or limit local storage.
  }
}

function graphIssue() {
  const document = session.document;
  if (!outputEntries(document).some(([, reference]) => reference)) return "Choose a block to use as the result.";
  for (const node of document.nodes) {
    const missing = Object.keys(nodeInputs(document, node)).find((name) => !own(node.wires, name));
    if (missing) return "Connect " + (node.module ? friendlyDefinition(node.module) : node.id) + " · " + missing + " to run this diagram.";
  }
  return null;
}

function showNotice(message, kind = "info", action) {
  const notice = byId("notice");
  notice.hidden = !message;
  notice.dataset.kind = kind;
  notice.replaceChildren();
  if (message) notice.append(element("div", message));
  if (action) notice.append(action);
}

function updateHistoryButtons() {
  byId("undo").disabled = !past.length;
  byId("redo").disabled = !future.length;
}

function invalidate() {
  revision += 1;
  latestCheck = null;
  stopPlayback();
  stopRun(false);
  if (!byId("plot-label").hidden) byId("plot-label").textContent = session.exampleId === "plane"
    ? "Previous coordinates" : "Previous samples";
}

function commit(edit, options = {}) {
  const {group = null, semantic = true, render = "all"} = options;
  const previous = clone(session);
  edit(session);
  if (JSON.stringify(previous) === JSON.stringify(session)) return;
  if (!group || lastGroup !== group) {
    past.push(previous);
    if (past.length > 64) past.shift();
  }
  lastGroup = group;
  future = [];
  if (semantic) invalidate();
  updateHistoryButtons();
  if (render === "all") draw();
  if (render === "values") {
    updateNodeValues();
    updateResult();
    renderCarrySummary();
    if (lens === "inspect") renderObservatory();
  }
  if (render === "plot") {
    renderPlotControls();
    renderPlotQuickControl();
  }
  persist();
  if (semantic) scheduleRun();
}

function travel(direction) {
  const [from, to] = direction === "undo" ? [past, future] : [future, past];
  if (!from.length) return;
  to.push(clone(session));
  session = from.pop();
  resetGraphView();
  lastGroup = null;
  wireSource = null;
  if (!allSources().includes(selected)) selected = null;
  invalidate();
  draw();
  persist();
  scheduleRun();
}

function loadExample(id) {
  const next = examples().find((item) => item.id === id);
  if (!next) return;
  selected = null;
  wireSource = null;
  resetGraphView();
  latestResult = null;
  lastExact = null;
  byId("graph-viewport").scrollTo(0, 0);
  showNotice("");
  commit((data) => Object.assign(data, exampleSession(next)));
}

function findAvailable(base) {
  const names = new Set(allSources());
  if (!names.has(base)) return base;
  let count = 2;
  while (names.has(base + "_" + count)) count += 1;
  return base + "_" + count;
}

function upgrade(data) {
  if (data.document.schema >= 2) return;
  data.document.schema = 2;
  data.document.primitive_set = "mathloom.core.v1";
}

function useV2Sort(sort) {
  return typeof sort !== "string" || !["Q", "Nat", "OddPositive", "CarrySeq", "CollatzTrace"].includes(sort);
}

function makeNode(id, row, wires = {}) {
  const ports = Object.fromEntries(row.inputs.map(({name, sort}) => [name, sort]));
  return {
    id,
    box: {
      id: row.id, inputs: ports,
      term: {kind: "call", primitive: row.id, sort: row.output,
        args: row.inputs.map(({name, sort}) => ({kind: "input", name, sort}))},
    },
    wires,
  };
}

function sourceAdded(id) {
  byId("mobile-blocks").setAttribute("aria-expanded", "false");
  document.querySelector(".library").classList.remove("open");
  const card = document.querySelector(".node-card[data-id='" + CSS.escape(id) + "']");
  card?.querySelector(".node-title")?.focus({preventScroll: true});
  card?.scrollIntoView({block: "nearest", inline: "nearest"});
}

function addSource(sort, base) {
  if (boxPath.length) return;
  const id = findAvailable(base);
  selected = id;
  showNotice("");
  commit((data) => {
    if (useV2Sort(sort)) upgrade(data);
    Object.defineProperty(data.document.inputs, id, {value: sort, enumerable: true, writable: true, configurable: true});
    data.inputs[id] = defaultValue(sort);
    if (!outputEntries(data.document).some(([, ref]) => ref)) assignOutput(data.document, [[null, id]]);
  });
  sourceAdded(id);
}

function addPrimitive(row) {
  if (boxPath.length) return;
  const id = findAvailable(row.id);
  const node = makeNode(id, row);
  selected = id;
  showNotice("");
  commit((data) => {
    if (row.schema === 2 || useV2Sort(row.output) || row.inputs.some(({sort}) => useV2Sort(sort))) upgrade(data);
    data.document.nodes.push(node);
    if (!outputEntries(data.document).some(([, ref]) => ref)) assignOutput(data.document, [[null, id]]);
  });
  sourceAdded(id);
}

function sortedNodes(nodes) {
  const ids = new Set(nodes.map(({id}) => id));
  const left = [...nodes];
  const sorted = [];
  const done = new Set();
  while (left.length) {
    const ready = left.findIndex((node) => Object.values(node.wires).every((ref) => !ids.has(sourceId(ref)) || done.has(sourceId(ref))));
    if (ready < 0) return null;
    const [node] = left.splice(ready, 1);
    sorted.push(node);
    done.add(node.id);
  }
  return sorted;
}

function connect(target, port, converter = null) {
  if (boxPath.length || selectionMode) return;
  if (!wireSource) {
    showNotice("Choose an output first, then select this input.");
    return;
  }
  const src = wireSource;
  const dst = sourceNode(target);
  if (!dst) return;
  const expected = nodeInputs(session.document, dst)[port];
  const actual = sourceType(src);
  if (!sameType(actual, expected) && !converter) {
    const option = catalog().find((row) => row.conversion && row.inputs.length === 1 &&
      sameType(row.inputs[0].sort, actual) && sameType(row.output, expected));
    const repair = option ? button("Insert " + option.label, () => connect(target, port, option)) : undefined;
    showNotice("This input needs " + displayType(expected) + ". " + sourceLabel(src) + " sends " + displayType(actual) + ".", "error", repair);
    return;
  }
  const newId = converter && findAvailable(converter.id);
  const newNodes = clone(session.document.nodes);
  if (converter) newNodes.push(makeNode(newId, converter, {[converter.inputs[0].name]: src}));
  Object.defineProperty(newNodes.find(({id}) => id === target).wires, port, {
    value: newId || src, enumerable: true, writable: true, configurable: true,
  });
  const sorted = sortedNodes(newNodes);
  if (!sorted) {
    showNotice("This connection would create a loop. Choose an output from an earlier block.", "error");
    return;
  }
  wireSource = null;
  selected = target;
  showNotice(converter ? "Connected through " + converter.label + "." : "Connected " + sourceLabel(src) + " to " + sourceLabel(target) + ".");
  commit((data) => {
    if (converter?.schema === 2) upgrade(data);
    data.document.nodes = sorted;
  });
  byId("wire-instruction").textContent = staticLegend;
}

function disconnect(target, port) {
  if (boxPath.length) return;
  showNotice("Disconnected " + sourceLabel(target) + " · " + port + ".");
  commit((data) => delete data.document.nodes.find(({id}) => id === target).wires[port]);
}

function deleteSelected() {
  const id = selected;
  if (!id || boxPath.length) return;
  const label = sourceLabel(id);
  if (sourceId(wireSource) === id) wireSource = null;
  selected = null;
  commit((data) => {
    delete data.document.inputs[id];
    delete data.inputs[id];
    delete data.positions[id];
    delete data.formulas[id];
    data.document.nodes = data.document.nodes.filter((node) => node.id !== id);
    for (const node of data.document.nodes) {
      for (const port of Object.keys(node.wires)) {
        if (sourceId(node.wires[port]) === id) delete node.wires[port];
      }
    }
    const firstNode = data.document.nodes[0];
    const firstPort = nodeOutputs(data.document, firstNode)[0]?.[0];
    const fallback = Object.keys(data.document.inputs)[0] || (firstNode?.module && firstPort
      ? {node: firstNode.id, port: firstPort} : firstNode?.id) || null;
    const kept = outputEntries(data.document).filter(([, ref]) => sourceId(ref) !== id);
    assignOutput(data.document, kept.length ? kept : [[null, fallback]]);
    if (data.plot?.input === id) data.plot = null;
    if (Array.isArray(data.watches)) data.watches = data.watches.filter((watch) => watch.source.split(/[./]/)[0] !== id &&
      watch.scope?.path?.split(/[./]/)[0] !== id);
  });
  showNotice("Removed " + label + ". Undo is available.");
}

function moveBlock(id, direction) {
  const nodes = [...session.document.nodes];
  const from = nodes.findIndex((node) => node.id === id);
  const to = from + direction;
  if (from < 0 || to < 0 || to >= nodes.length) return;
  [nodes[from], nodes[to]] = [nodes[to], nodes[from]];
  const order = new Set(Object.keys(session.document.inputs));
  for (const node of nodes) {
    if (Object.values(node.wires).some((source) => !order.has(sourceId(source)))) {
      showNotice("This block must stay after the blocks that supply its inputs.", "error");
      return;
    }
    order.add(node.id);
  }
  showNotice("");
  commit((data) => { data.document.nodes = nodes; });
}

function selectSource(reference) {
  selected = sourceId(reference);
  if (!boxPath.length && !selectionMode) wireSource = sameReference(wireSource, reference) ? null : reference;
  showNotice("");
  drawGraph();
  renderSelection();
}

function selectBlock(id) {
  if (selectionMode && !isInput(id)) {
    toggleGroupMember(id);
    return;
  }
  selected = id;
  drawGraph();
  renderSelection();
}

function layoutPositions() {
  const shown = graph();
  const depths = new Map(Object.keys(shown.inputs).map((id) => [id, 0]));
  const positions = new Map();
  const mobile = matchMedia("(max-width: 620px)").matches || matchMedia("(pointer: coarse)").matches;
  const rows = new Map();
  const orderedInputs = new Set();
  for (const node of shown.nodes) {
    for (const source of Object.values(node.wires)) if (typeof source === "string" && isInput(source)) orderedInputs.add(source);
  }
  for (const source of Object.keys(shown.inputs)) orderedInputs.add(source);
  [...orderedInputs].forEach((id, rank) => positions.set(id, [20, 18 + rank * (mobile ? 109 : 106)]));
  for (const node of shown.nodes) {
    const used = Object.values(node.wires).map((src) => depths.get(sourceId(src)) || 0);
    const depth = Math.max(0, ...used) + 1;
    depths.set(node.id, depth);
    const offset = rows.get(depth) || 0;
    const ports = Object.keys(nodeInputs(session.document, node)).length + nodeOutputs(session.document, node).length;
    rows.set(depth, offset + 77 + ports * (mobile ? 34 : 26));
    positions.set(node.id, [20 + depth * 192, 18 + offset + 37]);
  }
  return positions;
}

function nodeAnchor(reference, port = null) {
  const id = sourceId(reference);
  const card = document.querySelector(".node-card[data-id='" + CSS.escape(id) + "']");
  if (!card) return null;
  const socket = port !== null ? "input:" + port
    : typeof reference === "string" ? "output" : "output:" + reference.port;
  return [...card.querySelectorAll(".port")].find((item) =>
    item.dataset.port === socket)?.querySelector(".port-dot");
}

function drawWires() {
  const stage = byId("graph-stage");
  const origin = stage.getBoundingClientRect();
  const wires = byId("wires");
  wires.replaceChildren();
  const coordinate = (anchor) => {
    const rect = anchor.getBoundingClientRect();
    return [rect.left + rect.width / 2 - origin.left, rect.top + rect.height / 2 - origin.top];
  };
  for (const node of graph().nodes) {
    for (const [port, src] of Object.entries(node.wires)) {
      const a = nodeAnchor(src);
      const b = nodeAnchor(node.id, port);
      if (!a || !b) continue;
      const [x1, y1] = coordinate(a);
      const [x2, y2] = coordinate(b);
      const reach = Math.max(34, Math.abs(x2 - x1) * .46);
      let path = "M " + x1 + " " + y1 + " C " + (x1 + reach) + " " + y1 + ", " +
        (x2 - reach) + " " + y2 + ", " + x2 + " " + y2;
      if (x2 - x1 > 205) {
        path = "M " + x1 + " " + y1 + " H " + (x2 - 38) + " C " +
          (x2 - 10) + " " + y1 + ", " + (x2 - 31) + " " + y2 + ", " + x2 + " " + y2;
      } else if (x2 < x1 && Math.abs(y2 - y1) < 4) {
        path = "M " + x1 + " " + y1 + " C " + (x1 + 42) + " " + (y1 - 54) + ", " +
          (x2 - 42) + " " + (y2 - 54) + ", " + x2 + " " + y2;
      }
      const type = typeof src === "string" && isInput(src) ? " input-wire" : "";
      const highlight = selected === sourceId(src) || selected === node.id ? " selected-wire" : "";
      wires.append(svgElement("path", {d: path, class: "wire-path" + type + highlight}));
    }
  }
}

function setStageSize(cards) {
  const stage = byId("graph-stage");
  let width = 0;
  let height = 0;
  for (const card of cards.children) {
    if (!card.classList.contains("node-card")) continue;
    width = Math.max(width, card.offsetLeft + card.offsetWidth + 19);
    height = Math.max(height, card.offsetTop + card.offsetHeight + 17);
  }
  stage.style.width = width + "px";
  stage.style.height = height + "px";
}

function spaceCardColumns(container, positions) {
  const columns = new Map();
  for (const card of container.querySelectorAll(".node-card:not(.dragging)")) {
    const id = card.dataset.id;
    if (!boxPath.length && own(session.positions, id)) continue;
    const [left, top] = positions.get(id);
    if (!columns.has(left)) columns.set(left, []);
    columns.get(left).push({card, top, height: card.offsetHeight});
  }
  for (const cards of columns.values()) {
    let bottom = 0;
    cards.sort((a, b) => a.top - b.top);
    for (const {card, top, height} of cards) {
      const y = Math.max(top, bottom + 9);
      card.style.top = y + "px";
      bottom = y + height;
    }
  }
}

function installDrag(handle, card, id) {
  let start = null;
  let dragged = false;
  handle.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || !event.isPrimary || boxPath.length || selectionMode) return;
    dragged = false;
    start = {x: event.clientX, y: event.clientY, left: card.offsetLeft, top: card.offsetTop};
    handle.setPointerCapture(event.pointerId);
  });
  handle.addEventListener("pointermove", (event) => {
    if (!start) return;
    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;
    if (!dragged && Math.hypot(dx, dy) < 5) return;
    dragged = true;
    card.classList.add("dragging");
    card.style.left = Math.max(8, Math.round(start.left + dx)) + "px";
    card.style.top = Math.max(8, Math.round(start.top + dy)) + "px";
    setStageSize(byId("nodes"));
    drawWires();
  });
  handle.addEventListener("pointerup", () => {
    if (!start) return;
    start = null;
    card.classList.remove("dragging");
    if (!dragged) return;
    commit((data) => {
      data.positions = Object.fromEntries([...Object.entries(data.positions), [id, [card.offsetLeft, card.offsetTop]]]);
    }, {semantic: false, render: "none"});
  });
  handle.addEventListener("pointercancel", () => {
    start = null;
    if (dragged) drawGraph();
  });
  handle.addEventListener("click", (event) => {
    if (event.detail && dragged) {
      dragged = false;
      return;
    }
    selectBlock(id);
  });
}

function drawGraph() {
  const container = byId("nodes");
  const previousFocus = document.activeElement;
  const focusNode = previousFocus?.closest(".node-card")?.dataset.id;
  const focusPort = previousFocus?.dataset.port;
  container.replaceChildren();
  const defaults = layoutPositions();
  const outputs = outputReferences();
  for (const id of allSources()) {
    const input = isInput(id);
    const node = sourceNode(id);
    const card = element("article", "", "node-card");
    card.dataset.id = id;
    card.classList.toggle("source", input);
    card.classList.toggle("module", !!node?.module);
    card.classList.toggle("output", outputs.some((reference) => sourceId(reference) === id));
    card.classList.toggle("selected", id === selected);
    card.classList.toggle("grouped-selection", groupMembers.has(id));
    const position = !boxPath.length && own(session.positions, id) ? session.positions[id] : defaults.get(id);
    card.style.left = position[0] + "px";
    card.style.top = position[1] + "px";
    const title = element("button", "", "node-title");
    title.type = "button";
    title.dataset.port = "title";
    title.setAttribute("aria-pressed", String(selectionMode ? groupMembers.has(id) : id === selected));
    if (selectionMode && node) title.setAttribute("aria-label", "Select " + sourceLabel(id) + " for grouping");
    title.append(element("span", sourceLabel(id)));
    if (selectionMode && node) title.append(element("span", groupMembers.has(id) ? "✓" : "□", "node-badge"));
    else if (node?.module) title.append(element("span", "Box", "node-badge"));
    else if (outputs.some((reference) => sameReference(reference, id))) title.append(element("span", "Result", "node-badge"));
    installDrag(title, card, id);
    card.append(title);
    const ports = element("div", "", "node-ports");
    if (node) {
      for (const [port, sort] of Object.entries(nodeInputs(session.document, node))) {
        const source = own(node.wires, port) ? node.wires[port] : null;
        const control = button("", () => connect(id, port), "port in-port" + (source ? " connected" : ""));
        control.dataset.port = "input:" + port;
        control.disabled = !!boxPath.length || selectionMode;
        control.setAttribute("aria-label", sourceLabel(id) + " input " + port + ", " + displayType(sort) +
          (source ? ", connected to " + sourceLabel(source) : ", disconnected"));
        control.append(element("span", "", "port-dot"), element("span", port, "port-name"),
          element("span", displayType(sort), "port-sort"));
        ports.append(control);
      }
    }
    for (const [port, sort] of input ? [[null, sourceType(id)]] : nodeOutputs(session.document, node)) {
      const reference = port === null ? id : {node: id, port};
      const out = button("", () => selectSource(reference), "port out-port");
      out.dataset.port = port === null ? "output" : "output:" + port;
      out.disabled = !!boxPath.length || selectionMode;
      out.classList.toggle("connected", outputs.some((value) => sameReference(value, reference)));
      out.setAttribute("aria-pressed", String(sameReference(wireSource, reference)));
      out.setAttribute("aria-label", sourceLabel(reference) + " output, " + displayType(sort));
      if (port !== null) out.append(element("span", port, "port-name"));
      out.append(element("span", displayType(sort), "port-sort"), element("span", "", "port-dot"));
      ports.append(out);
    }
    card.append(ports, element("div", "", "node-value"));
    container.append(card);
  }
  if (!container.childElementCount) {
    container.append(element("p", "Add a value or operation from Blocks to start a diagram.", "graph-empty"));
  }
  updateNodeValues(defaults);
  updateGroupBar();
  byId("wire-instruction").textContent = boxPath.length ? "Inspect this box’s inputs, operations, and results."
    : selectionMode ? "Choose the blocks you want to turn into one box." : wireSource
    ? "Sending " + sourceLabel(wireSource) + " · choose an input port. Escape cancels."
    : staticLegend;
  renderGraphText();
  if (focusNode) {
    const card = [...container.children].find((item) => item.dataset.id === focusNode);
    [...(card?.querySelectorAll("button") || [])].find((item) => item.dataset.port === focusPort)?.focus({preventScroll: true});
  }
}

function updateNodeValues(positions = layoutPositions()) {
  const values = latestRevision === revision ? latestResult?.values : null;
  for (const card of byId("nodes").querySelectorAll(".node-card")) {
    const id = card.dataset.id;
    const key = [...boxPath, id].join("/");
    const node = sourceNode(id);
    const output = card.querySelector(".node-value");
    output.classList.toggle("module-values", !!node?.module);
    const value = !boxPath.length && isInput(id) ? session.inputs[id]
      : values && own(values, key) ? values[key] : undefined;
    if (node?.module && values) {
      const ports = nodeOutputs(session.document, node).filter(([port]) => own(values, key + "/@" + port));
      if (ports.length) {
        output.replaceChildren(...ports.map(([port]) => {
          const row = element("div", "", "module-value-row");
          const exact = displayValue(values[key + "/@" + port]);
          const number = element("span", exact, "module-exact-value");
          number.title = exact;
          row.append(element("span", port, "module-value-port"), number);
          return row;
        }));
        output.removeAttribute("title");
        continue;
      }
    }
    const latest = latestRevision === revision ? latestResult?.report?.events : [];
    const event = value === undefined ? latest?.find((item) => item.source === key && item.index == null) : null;
    output.textContent = displayValue(value ?? event?.value);
    output.title = output.textContent;
  }
  const container = byId("nodes");
  spaceCardColumns(container, positions);
  setStageSize(container);
  drawWires();
}

function renderGraphText() {
  const result = byId("graph-text");
  result.replaceChildren();
  const list = element("ul");
  for (const id of allSources()) {
    const node = sourceNode(id);
    const signature = node?.module ? nodeOutputs(session.document, node).map(([port, sort]) => port + " · " + displayType(sort)).join(", ")
      : displayType(sourceType(id));
    let line = sourceLabel(id) + " (" + id + "), " + signature;
    if (node) {
      const wires = Object.keys(nodeInputs(session.document, node)).map((port) =>
        port + " from " + (own(node.wires, port) ? sourceKey(node.wires[port]) : "unconnected"));
      if (wires.length) line += ". Inputs: " + wires.join(", ");
    }
    const returned = outputEntries(graph()).filter(([, reference]) => sourceId(reference) === id);
    if (returned.length) line += ". Results: " + returned.map(([name, reference]) => name || sourceKey(reference)).join(", ");
    list.append(element("li", line));
  }
  result.append(list);
}

function paletteGroup(title, items) {
  const group = element("section", "", "palette-group");
  group.append(element("h3", title));
  for (const item of items) {
    const choice = button("", item.action);
    choice.setAttribute("aria-label", "Add " + (item.accessibleName || item.label));
    if (item.description) choice.title = item.description;
    const text = element("span", item.label);
    if (item.signature) text.append(element("span", item.signature, "catalog-meta"));
    choice.append(element("span", item.symbol, "block-icon " + (item.className || "")), text);
    group.append(choice);
  }
  return group;
}

function renderPalette() {
  const query = byId("palette-search").value.trim().toLowerCase();
  const shown = byId("palette");
  const match = (text) => !query || query.split(/\s+/).every((word) => text.toLowerCase().includes(word));
  shown.replaceChildren();
  if (boxPath.length) {
    shown.append(element("p", "Return to the workspace to add blocks.", "section-note"));
    return;
  }
  const reusable = availableBoxes().filter(({label, reference}) => match(label + " " + reference.id + " box reusable version " + reference.version));
  if (reusable.length) shown.append(paletteGroup("Reusable boxes", reusable.map(({label, reference, bundle}) => ({
    label, symbol: "◇", signature: "Version " + reference.version,
    accessibleName: reusable.some((entry) => entry.label === label && definitionKey(entry.reference) !== definitionKey(reference))
      ? label + " version " + reference.version : label,
    action: () => addBox(reference, bundle),
  }))));
  const inputs = inputTypes.map(([sort, label, base]) => ({
    label, description: displayType(sort), symbol: base, className: "input-icon", action: () => addSource(sort, base),
  })).filter((item) => match(item.label + " " + item.description + " input value"));
  if (inputs.length) shown.append(paletteGroup("Inputs", inputs));
  const groups = new Map();
  const basics = [];
  for (const row of catalog()) {
    const signature = row.inputs.map(({sort}) => displayType(sort)).join(", ") + " → " + displayType(row.output);
    const label = row.label || row.id;
    if (!match(label + " " + row.id + " " + signature + " " + row.category + " " + row.description)) continue;
    const item = {label, signature: query ? signature : "", description: row.description || row.law || signature,
      symbol: symbols[row.id] || (row.conversion ? "↪" : "ƒ"), action: () => addPrimitive(row),
      className: row.id.startsWith("collatz_") ? "trace-icon" : ""};
    if (["add", "sub", "mul", "div", "neg", "abs"].includes(row.id)) basics.push(item);
    else {
      const category = row.category || "Operations";
      if (!groups.has(category)) groups.set(category, []);
      groups.get(category).push(item);
    }
  }
  if (match("formula expression custom equation")) {
    basics.push({label: "Formula", description: "Write an exact arithmetic expression.", symbol: "ƒ", action: () => openFormula()});
  }
  if (basics.length) shown.append(paletteGroup("Operations", basics));
  if (groups.size) {
    let container = shown;
    if (!query) {
      container = element("details", "", "catalog-rest");
      container.append(element("summary", "More blocks"));
      shown.append(container);
    }
    for (const [name, items] of groups) container.append(paletteGroup(name, items));
  }
  if (!shown.childElementCount) shown.append(element("p", "No matching blocks.", "section-note"));
}

function availableBoxes() {
  const definitions = new Map();
  for (const {label, bundle} of [...(bootstrap.standard_boxes || []), ...boxLibrary]) {
    definitions.set(definitionKey(bundle.root), {reference: bundle.root, label, bundle});
  }
  for (const {id, version, sha256} of session.document.definitions || []) {
    const reference = {id, version, sha256};
    const key = definitionKey(reference);
    definitions.set(key, {reference, label: friendlyDefinition(reference), bundle: definitions.get(key)?.bundle});
  }
  return [...definitions.values()];
}

function resetGraphView() {
  boxPath = [];
  selectionMode = false;
  groupMembers = new Set();
  eventFilter = "";
  nestedEventsOnly = false;
}

function updateGroupBar() {
  byId("group-actions").hidden = !!boxPath.length;
  byId("group-mode").setAttribute("aria-pressed", String(selectionMode));
  byId("group-mode").textContent = selectionMode ? "Cancel selection" : "Select blocks";
  byId("group-mode").disabled = !session.document.nodes.length || graphBusy;
  byId("group-count").hidden = !selectionMode;
  byId("group-count").textContent = groupMembers.size + " selected";
  byId("group-selected").hidden = !selectionMode;
  byId("group-selected").disabled = !groupMembers.size || graphBusy;
}

function toggleGroupMember(id) {
  if (groupMembers.has(id)) groupMembers.delete(id);
  else groupMembers.add(id);
  drawGraph();
}

function graphPath(next, focusId = null) {
  boxPath = next;
  wireSource = null;
  groupMembers = new Set();
  selectionMode = false;
  selected = focusId;
  eventFilter = "";
  watchEvent = 0;
  nestedEventsOnly = !!next.length;
  byId("graph-viewport").scrollTo(0, 0);
  draw();
  if (focusId) {
    document.querySelector(".node-card[data-id='" + CSS.escape(focusId) + "'] .node-title")?.focus();
  } else if (next.length) byId("box-path").querySelector("button")?.focus();
}

function renderBreadcrumb() {
  const nav = byId("box-path");
  nav.hidden = !boxPath.length;
  nav.replaceChildren();
  if (!boxPath.length) return;
  nav.append(button("Workspace", () => graphPath([], boxPath[0]), "quiet-button"));
  for (const [index, {node}] of currentView().breadcrumb.entries()) {
    nav.append(element("span", "›"));
    const label = friendlyDefinition(node.module) + " v" + node.module.version;
    if (index === boxPath.length - 1) {
      const current = element("span", label);
      current.setAttribute("aria-current", "location");
      nav.append(current);
    } else nav.append(button(label, () => graphPath(boxPath.slice(0, index + 1), boxPath[index + 1]), "quiet-button"));
  }
}

function resetScrollAndFocus(id) {
  const card = document.querySelector(".node-card[data-id='" + CSS.escape(id) + "']");
  card?.querySelector(".node-title")?.focus({preventScroll: true});
  card?.scrollIntoView({block: "nearest", inline: "nearest"});
}

function transformationNotice(message, mapping) {
  const entries = mapping?.paths || [];
  let paths = null;
  if (entries.length || mapping?.removed?.length || mapping?.introduced?.length) {
    paths = element("details");
    paths.append(element("summary", "View mapped operation paths"));
    const list = element("ul");
    for (const {from, to} of entries) list.append(element("li", from + " → " + to));
    for (const source of mapping.removed || []) list.append(element("li", source + " · removed scope"));
    for (const source of mapping.introduced || []) list.append(element("li", source + " · new scope"));
    paths.append(list);
  }
  showNotice(message, "info", paths);
}

async function transformGraph(route, payload, after, failure = null) {
  if (graphBusy || boxPath.length) return;
  graphBusy = true;
  updateGroupBar();
  const start = revision;
  try {
    const request = {document: session.document, ...payload};
    if (session.watches !== null) request.watches = session.watches;
    const response = await api(route, request);
    if (start !== revision) {
      showNotice("The diagram changed. Repeat this action on the current diagram.", "error");
      return;
    }
    after(response);
  } catch (error) {
    if (failure) failure.textContent = error.message;
    else showNotice(error.message, "error");
  } finally {
    graphBusy = false;
    updateGroupBar();
  }
}

function openGroupDialog() {
  const dialog = element("dialog", "", "formula-dialog");
  dialog.id = "group-dialog";
  dialog.setAttribute("aria-labelledby", "group-title");
  const title = element("h2", "Group into a box");
  title.id = "group-title";
  const form = element("form");
  const label = element("label", "Box name");
  label.htmlFor = "group-name";
  const name = element("input");
  name.id = label.htmlFor;
  name.placeholder = "Scale and shift";
  name.required = true;
  name.maxLength = 80;
  const error = element("p", "", "group-error");
  error.setAttribute("role", "status");
  const actions = element("div", "", "selection-actions");
  const submit = element("button", "Create box", "run-button");
  submit.type = "submit";
  actions.append(button("Cancel", () => dialog.close()), submit);
  form.append(label, name, error, actions);
  dialog.append(title, form);
  document.body.append(dialog);
  dialog.addEventListener("close", () => dialog.remove());
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submit.disabled = true;
    error.textContent = "";
    const nodes = session.document.nodes.map(({id}) => id).filter((id) => groupMembers.has(id));
    await transformGraph("group", {nodes, name: name.value.trim()}, (response) => {
      const instance = response.document.nodes.find(({id}) => id === response.instance);
      selected = instance.id;
      resetGraphView();
      commit((data) => {
        data.document = response.document;
        if (response.watches) data.watches = response.watches;
        data.boxLabels = Object.fromEntries([...Object.entries(data.boxLabels), [definitionKey(instance.module), name.value.trim()]]);
        for (const id of nodes) delete data.positions[id];
      });
      transformationNotice("Grouped " + nodes.length + " blocks into " + name.value.trim() + ".", response.mapping);
      dialog.close();
      resetScrollAndFocus(selected);
    }, error);
    submit.disabled = false;
  });
  dialog.showModal();
  name.focus();
}

function unpackBox(node) {
  transformGraph("ungroup", {instance: node.id}, (response) => {
    selected = null;
    wireSource = null;
    commit((data) => {
      data.document = response.document;
      if (response.watches) data.watches = response.watches;
      delete data.positions[node.id];
    });
    transformationNotice("Ungrouped " + friendlyDefinition(node.module) + ".", response.mapping);
  });
}

function rememberBox(bundle, label) {
  const key = definitionKey(bundle.root);
  boxLibrary = boxLibrary.filter((entry) => definitionKey(entry.bundle.root) !== key);
  boxLibrary.push({bundle, label});
  try {
    localStorage.setItem(libraryKey, JSON.stringify(boxLibrary));
  } catch {
    showNotice("This browser could not keep the box after reload. Export a copy to keep it.", "error");
    renderPalette();
    return false;
  }
  renderPalette();
  return true;
}

async function exportBox(reference, keep = false) {
  try {
    const {bundle} = await api("box-export", {document: session.document, definition: reference});
    const label = friendlyDefinition(reference);
    if (keep) {
      if (rememberBox(bundle, label)) showNotice(label + " is available in your local box library.");
    } else {
      downloadJSON(bundle, reference.id + "-v" + reference.version + ".mathloom-box.json");
      showNotice("Exported " + label + " and its dependencies.");
    }
  } catch (error) {
    showNotice(error.message, "error");
  }
}

async function importBoxFile(file) {
  if (!file) return;
  const start = revision;
  try {
    if (file.size > bootstrap.limits.body_bytes) throw new Error("This box file exceeds the workbench size limit.");
    const text = await file.text();
    const result = await api("box-import", {document: session.document, text});
    if (start !== revision) throw new Error("The diagram changed. Open the box file again to import it here.");
    commit((data) => { data.document = result.document; });
    const label = friendlyDefinition(result.definition);
    if (rememberBox(JSON.parse(text), label)) showNotice("Imported " + label + ". Choose it from Reusable boxes to use it.");
  } catch (error) {
    showNotice(error.message, "error");
  } finally {
    byId("open-box-file").value = "";
  }
}

async function addBox(reference, bundle) {
  if (boxPath.length) return;
  const start = revision;
  try {
    let document = session.document;
    if (!definitionFor(document, reference)) {
      if (!bundle) throw new Error("The box definition is unavailable.");
      const response = await api("box-import", {document, text: JSON.stringify(bundle)});
      if (start !== revision) throw new Error("The diagram changed. Choose the box again to add it here.");
      document = response.document;
    }
    const definition = definitionFor(document, reference);
    const id = findAvailable(reference.id);
    selected = id;
    wireSource = null;
    commit((data) => {
      data.document = {...document, nodes: [...document.nodes, {id, module: reference, wires: {}}]};
      if (!outputEntries(data.document).some(([, ref]) => ref)) {
        assignOutput(data.document, [[null, {node: id, port: Object.keys(definition.outputs)[0]}]]);
      }
    });
    showNotice("Added " + friendlyDefinition(reference) + ". Connect its input ports to bind this instance.");
    sourceAdded(id);
  } catch (error) {
    showNotice(error.message, "error");
  }
}

function formulaDialog() {
  const dialog = element("dialog", "", "formula-dialog");
  dialog.id = "formula-dialog";
  dialog.setAttribute("aria-labelledby", "formula-title");
  const title = element("h2", "Add a formula");
  title.id = "formula-title";
  const form = element("form");
  const formulaLabel = element("label", "Expression");
  formulaLabel.htmlFor = "formula-expression";
  const formula = element("input");
  formula.id = formulaLabel.htmlFor;
  formula.required = true;
  formula.placeholder = "x*x + 1/2";
  formula.autocomplete = "off";
  const portsLabel = element("label", "Input names (new inputs are rational)");
  portsLabel.htmlFor = "formula-inputs";
  const ports = element("input");
  ports.id = portsLabel.htmlFor;
  ports.autocomplete = "off";
  ports.placeholder = "x, m, b";
  const error = element("p", "", "formula-error");
  error.id = "formula-error";
  error.setAttribute("role", "status");
  const submit = element("button", "Add formula", "run-button");
  submit.id = "formula-submit";
  submit.type = "submit";
  const actions = element("div", "", "selection-actions");
  actions.append(button("Cancel", () => dialog.close()), submit);
  form.append(formulaLabel, formula, portsLabel, ports, error, actions);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const editing = dialog.hasAttribute("data-node-id") ? sourceNode(dialog.dataset.nodeId) : null;
    const revisionTarget = editing && boxPath.length === 1 ? currentView().breadcrumb[0] : null;
    const expression = formula.value;
    const names = ports.value.split(",").map((name) => name.trim()).filter(Boolean);
    if (new Set(names).size !== names.length) {
      error.textContent = "Use each input name once.";
      return;
    }
    const inputs = Object.fromEntries(names.map((name) => [name,
      editing && own(editing.box.inputs, name) ? editing.box.inputs[name] : "Q"]));
    if (revisionTarget && (names.length !== Object.keys(editing.box.inputs).length ||
        names.some((name) => !own(editing.box.inputs, name)))) {
      error.textContent = "Keep the same input names when publishing a new version of this box.";
      return;
    }
    const ticket = dialog.dataset.ticket;
    submit.disabled = true;
    error.textContent = "";
    try {
      const response = await api("formula", {formula: expression, inputs});
      if (!dialog.open || dialog.dataset.ticket !== ticket) return;
      if (revisionTarget) {
        if (!sameType(response.term.sort, editing.box.term.sort)) {
          error.textContent = "Keep this operation’s output type when publishing a new box version.";
          return;
        }
        await reviseFormula(revisionTarget, editing, response.term);
        dialog.close();
        resetScrollAndFocus(editing.id);
        return;
      }
      const id = editing?.id || findAvailable("formula");
      let disconnects = 0;
      selected = id;
      dialog.close();
      commit((data) => {
        upgrade(data);
        const box = {id: editing?.box.id || "formula_" + id.replace(/^formula_?/, ""), inputs, term: response.term};
        data.formulas = Object.fromEntries([...Object.entries(data.formulas), [id, expression]]);
        if (editing) {
          const index = data.document.nodes.findIndex((node) => node.id === id);
          const retained = Object.entries(editing.wires).filter(([port]) => own(inputs, port) &&
            sameType(inputs[port], editing.box.inputs[port]));
          disconnects = Object.keys(editing.wires).length - retained.length;
          data.document.nodes[index] = {id, box, wires: Object.fromEntries(retained)};
          for (const node of data.document.nodes) {
            for (const [port, source] of Object.entries(node.wires)) {
              if (sourceId(source) === id && !sameType(response.term.sort, nodeInputs(data.document, node)[port])) {
                delete node.wires[port];
                disconnects += 1;
              }
            }
          }
        } else {
          data.document.nodes.push({id, box, wires: {}});
        }
        if (!outputEntries(data.document).some(([, ref]) => ref)) assignOutput(data.document, [[null, id]]);
      });
      showNotice(editing ? (disconnects ? "Updated formula and disconnected " + disconnects + " changed ports." : "Formula updated.")
        : names.length ? "Connect each formula input to a rational value." : "Formula added.");
      sourceAdded(id);
    } catch (err) {
      if (dialog.dataset.ticket === ticket) error.textContent = err.message;
    } finally {
      if (dialog.dataset.ticket === ticket) submit.disabled = false;
    }
  });
  dialog.append(title, form);
  document.body.append(dialog);
  return dialog;
}

function formulaSource(term) {
  if (term.kind === "input") return term.name;
  if (term.kind === "constant") {
    const literals = {Nat: "nat", Int: "integer", PositiveNat: "positive", OddPositive: "odd"};
    if (own(literals, term.sort)) return literals[term.sort] + "(" + term.value + ")";
    if (term.sort === "Bool") return term.value ? "True" : "False";
    return term.denominator === "1" ? term.numerator : "(" + term.numerator + "/" + term.denominator + ")";
  }
  return term.primitive + "(" + term.args.map(formulaSource).join(", ") + ")";
}

let formulaTicket = 0;

function openFormula(node = null) {
  if (boxPath.length > 1 || (boxPath.length && !node)) return;
  const dialog = byId("formula-dialog") || formulaDialog();
  dialog.dataset.ticket = String(++formulaTicket);
  if (node) dialog.dataset.nodeId = node.id;
  else delete dialog.dataset.nodeId;
  byId("formula-title").textContent = node ? (boxPath.length ? "Revise box operation" : "Edit formula") : "Add a formula";
  byId("formula-submit").textContent = node ? (boxPath.length ? "Publish new version" : "Apply formula") : "Add formula";
  byId("formula-submit").disabled = false;
  byId("formula-error").textContent = "";
  byId("formula-expression").value = node
    ? (own(session.formulas, node.id) ? session.formulas[node.id] : formulaSource(node.box.term)) : "";
  byId("formula-inputs").value = node ? Object.keys(node.box.inputs).join(", ") : "";
  byId("formula-inputs").readOnly = !!boxPath.length;
  dialog.showModal();
  byId("formula-expression").focus();
}

async function reviseFormula(target, edited, term) {
  const start = revision;
  const {inputs, nodes, outputs} = target.definition;
  const updated = nodes.map((node) => node.id === edited.id ? {...node, box: {...node.box, term}} : node);
  const payload = {document: session.document, instance: target.node.id, body: {inputs, nodes: updated, outputs}};
  if (session.watches !== null) payload.watches = session.watches;
  const response = await api("box-revise", payload);
  if (start !== revision) throw new Error("The diagram changed. Open this operation again before publishing a version.");
  const label = friendlyDefinition(target.node.module);
  const next = response.document.nodes.find(({id}) => id === response.instance);
  commit((data) => {
    data.document = response.document;
    if (response.watches) data.watches = response.watches;
    data.boxLabels = Object.fromEntries([...Object.entries(data.boxLabels), [definitionKey(next.module), label]]);
  });
  transformationNotice("Published " + label + " version " + next.module.version + " and rebound this instance.", response.mapping);
}

function typedTerm(term, depth = 0) {
  if (depth > 12) return "…";
  if (term.kind === "input") return term.name;
  if (term.kind === "constant") {
    return term.value ?? (term.denominator === "1" ? term.numerator : term.numerator + "/" + term.denominator);
  }
  if (term.kind === "call") return term.primitive + "(" + term.args.map((arg) => typedTerm(arg, depth + 1)).join(", ") + ")";
  return term.kind;
}

function renderBoxInterface(panel, node) {
  const definition = definitionFor(session.document, node.module);
  if (!definition) return;
  panel.append(element("p", "Definition " + definition.id + " · version " + definition.version));
  const signature = element("ul", "", "box-interface");
  for (const [name, sort] of Object.entries(definition.inputs)) {
    const line = "Input " + name + " · " + displayType(sort);
    signature.append(element("li", line + (own(node.wires, name) ? " ← " + sourceKey(node.wires[name]) : " · unbound")));
  }
  for (const [name, output] of Object.entries(definition.outputs)) {
    signature.append(element("li", "Output " + name + " · " + displayType(output.sort)));
  }
  panel.append(signature);
}

function renderSelection() {
  const panel = byId("selection");
  panel.replaceChildren();
  panel.hidden = selected === null;
  if (selected === null) return;
  const id = selected;
  const node = sourceNode(id);
  panel.append(element("h2", sourceLabel(id)));
  if (node?.module) {
    panel.append(element("p", "Instance " + id));
    renderBoxInterface(panel, node);
  } else panel.append(element("p", id + " · " + displayType(sourceType(id))));
  const actions = element("div", "", "selection-actions");
  if (node?.module) actions.append(button("Enter box", () => graphPath([...boxPath, node.id])));
  if (boxPath.length) {
    if (node?.box && boxPath.length === 1) actions.append(button("Revise operation", () => openFormula(node)));
    panel.append(actions);
    if (node?.box) {
      const details = element("details", "", "contract-row");
      details.append(element("summary", "Inside this block"), element("pre", typedTerm(node.box.term)));
      panel.append(details);
    }
    if (lens === "inspect") renderContracts();
    return;
  }
  const options = node ? nodeOutputs(session.document, node) : [[null, sourceType(id)]];
  for (const [port] of options) {
    const reference = port === null ? id : {node: id, port};
    if (sameReference(singleOutput(session.document), reference)) continue;
    const action = options.length > 1 ? "Use " + port + " as result"
      : outputEntries(session.document).some(([name]) => name !== null) ? "Use as only result" : "Use as result";
    actions.append(button(action, () => {
      showNotice("");
      commit((data) => assignOutput(data.document, [[null, reference]]));
    }));
  }
  if (node?.module && options.length > 1) {
    actions.append(button("Use all box outputs as results", () => {
      commit((data) => assignOutput(data.document, options.map(([port]) => [port, {node: id, port}])));
    }));
  }
  actions.append(button("Remove block", deleteSelected));
  if (node) {
    if (node.box?.id.startsWith("formula_")) actions.append(button("Edit formula", () => openFormula(node)));
    if (node.module) {
      actions.append(button("Ungroup box", () => unpackBox(node)), button("Keep in library", () => exportBox(node.module, true)),
        button("Export box", () => exportBox(node.module)));
    }
    const earlier = button("Move earlier", () => moveBlock(id, -1));
    const later = button("Move later", () => moveBlock(id, 1));
    const index = session.document.nodes.indexOf(node);
    earlier.disabled = index === 0;
    later.disabled = index === session.document.nodes.length - 1;
    actions.append(earlier, later);
  }
  panel.append(actions);
  if (node && Object.keys(node.wires).length) {
    const wires = element("div", "", "selection-actions");
    for (const port of Object.keys(node.wires)) {
      wires.append(button("Disconnect " + port, () => disconnect(id, port)));
    }
    panel.append(wires);
  }
  if (node?.box) {
    const details = element("details", "", "contract-row");
    details.append(element("summary", "Inside this block"), element("pre", typedTerm(node.box.term)));
    panel.append(details);
  }
  if (lens === "inspect") renderContracts();
}

function plotNumber(value) {
  if (value == null || value === "") return NaN;
  const [numerator, denominator] = String(value).split("/");
  if (denominator === undefined) return Number(numerator);
  const direct = Number(numerator) / Number(denominator);
  if (Number.isFinite(direct) && direct !== 0) return direct;
  const first = numerator.replace(/^[-+]/, "");
  const leading = Number(first.slice(0, 15)) / Number(denominator.slice(0, 15));
  const exponent = first.length - Math.min(first.length, 15) -
    denominator.length + Math.min(denominator.length, 15);
  return (numerator.startsWith("-") ? -1 : 1) * leading * 10 ** exponent;
}

function rangeConfig(name, sort) {
  const declared = example()?.controls;
  const spec = declared && own(declared, name) ? declared[name] : null;
  if (spec?.min !== undefined) return spec;
  if (sort === "Q") return {min: -10, max: 10, step: .25};
  if (sort === "Nat" || sort === "PositiveNat" || sort === "OddPositive") {
    return {min: sort === "Nat" ? 0 : 1, max: sort === "OddPositive" ? 31 : 30,
      step: sort === "OddPositive" ? 2 : 1};
  }
  if (sort === "Int") return {min: -20, max: 20, step: 1};
  return null;
}

function setInputValue(name, value, origin, group = null) {
  commit((data) => { data.inputs[name] = value; }, {group, render: "values"});
  const editor = byId("input-" + name);
  const range = byId("slider-" + name);
  const quick = byId("plot-quick-slider");
  if (editor && editor !== origin && editor.type !== "checkbox") editor.value = exactText(value);
  if (range && range !== origin && Number.isFinite(plotNumber(value))) range.value = plotNumber(value);
  if (quick?.dataset.name === name) {
    if (quick !== origin && Number.isFinite(plotNumber(value))) quick.value = plotNumber(value);
    byId("plot-quick-value").textContent = displayValue(value);
  }
  if (name === "matrix") syncMatrixCells(value, origin);
}

const matrixType = {product: [{product: ["Q", "Q"]}, {product: ["Q", "Q"]}]};

function matrixCellValues(value) {
  try {
    const rows = typeof value === "string" ? parseExactJSON(value) : value;
    return Array.isArray(rows) && rows.length === 2 && rows.every((row) => Array.isArray(row) && row.length === 2)
      ? rows : null;
  } catch {
    return null;
  }
}

function syncMatrixCells(value, origin) {
  const rows = matrixCellValues(value);
  if (!rows) return;
  for (const [i, row] of rows.entries()) {
    for (const [j, entry] of row.entries()) {
      const field = byId("matrix-cell-" + i + "-" + j);
      if (field && field !== origin) field.value = displayValue(entry);
    }
  }
}

function renderMatrixCells(editor) {
  const grid = element("div", "", "matrix-cells");
  grid.setAttribute("role", "group");
  grid.setAttribute("aria-label", "Two by two matrix in the x-y basis");
  const rows = matrixCellValues(session.inputs.matrix) || [["", ""], ["", ""]];
  for (const [i, row] of rows.entries()) {
    for (const [j, entry] of row.entries()) {
      const field = element("input");
      field.id = "matrix-cell-" + i + "-" + j;
      field.type = "text";
      field.autocomplete = "off";
      field.value = displayValue(entry);
      field.setAttribute("aria-label", "Matrix row " + (i + 1) + " column " + (j + 1));
      field.addEventListener("input", () => {
        const next = [0, 1].map((r) => [0, 1].map((c) => byId("matrix-cell-" + r + "-" + c).value));
        setInputValue("matrix", next, field, field.id);
      });
      field.addEventListener("change", () => { lastGroup = null; });
      grid.append(field);
    }
  }
  const details = element("details", "", "matrix-json");
  details.append(element("summary", "Edit matrix as JSON"), editor);
  const content = element("div");
  content.append(grid, details);
  return content;
}

function renderInputs() {
  const area = byId("input-controls");
  area.replaceChildren();
  byId("inputs-title").textContent = boxPath.length ? "Box inputs" : "Inputs";
  byId("reset-inputs").hidden = !!boxPath.length;
  if (boxPath.length) {
    const {definition, node} = currentView().breadcrumb.at(-1);
    const values = latestRevision === revision ? latestResult?.values || {} : {};
    for (const [name, sort] of Object.entries(definition.inputs)) {
      const key = [...boxPath, name].join("/");
      const value = own(values, key) ? values[key] : undefined;
      const input = element("div", "", "control");
      input.append(element("h3", name), element("p", displayType(sort) + " · " + displayValue(value)));
      if (own(node.wires, name)) input.append(element("p", "Bound to " + sourceKey(node.wires[name])));
      area.append(input);
    }
    if (!area.childElementCount) area.append(element("p", "This box has no external inputs."));
    area.append(button("Return to bindings", () => graphPath(boxPath.slice(0, -1), node.id)));
    return;
  }
  for (const [name, sort] of Object.entries(session.document.inputs)) {
    const control = element("div", "", "control");
    const row = element("div", "", "control-top");
    const label = element("label", labelForInput(name));
    label.htmlFor = "input-" + name;
    row.append(label);
    const editor = element(isStructured(sort) ? "textarea" : "input");
    editor.id = label.htmlFor;
    editor.autocomplete = "off";
    editor.spellcheck = false;
    editor.dataset.inputName = name;
    if (sort === "Bool") {
      editor.type = "checkbox";
      editor.checked = session.inputs[name] === true;
    } else {
      editor.value = exactText(session.inputs[name]);
    }
    if (session.exampleId === "plane" && name === "matrix" && sameType(sort, matrixType)) {
      control.append(row, renderMatrixCells(editor));
    } else if (isStructured(sort)) control.append(row, editor);
    else {
      if (sort !== "Bool") editor.type = "text";
      row.append(editor);
      control.append(row);
    }
    const config = rangeConfig(name, sort);
    let range;
    if (config) {
      range = element("input");
      range.id = "slider-" + name;
      range.type = "range";
      range.min = config.min;
      range.max = config.max;
      range.step = config.step;
      const initial = plotNumber(session.inputs[name]);
      if (Number.isFinite(initial)) range.value = initial;
      range.setAttribute("aria-label", labelForInput(name) + " slider");
      range.addEventListener("input", () => {
        setInputValue(name, range.value, range, range.id);
      });
      range.addEventListener("change", () => { lastGroup = null; });
      control.append(range);
    }
    editor.addEventListener("input", () => {
      const value = sort === "Bool" ? editor.checked : editor.value;
      setInputValue(name, value, editor, editor.id);
    });
    editor.addEventListener("change", () => { lastGroup = null; });
    control.append(element("small", displayType(sort) + " · " + name));
    area.append(control);
  }
  if (!area.childElementCount) area.append(element("p", "This diagram has no external inputs."));
  if (["collatz", "carry_box"].includes(session.exampleId) && isInput("a") && isInput("k")) {
    const carrySummary = element("div", "", "control-note");
    carrySummary.id = "carry-summary";
    area.append(carrySummary);
    renderCarrySummary();
  }
  byId("reset-inputs").disabled = !example();
}

function renderCarrySummary() {
  const area = byId("carry-summary");
  if (!area) return;
  area.replaceChildren();
  let carries = session.inputs.a;
  if (typeof carries === "string") {
    try {
      carries = carries.replace(/^\s*\[|\]\s*$/g, "").split(",").map((item) => item.trim().replace(/^"|"$/g, ""));
      if (carries.length === 1 && !carries[0]) carries = [];
    } catch {
      return;
    }
  }
  if (!Array.isArray(carries)) return;
  const windowSize = /^[0-9]+$/.test(session.inputs.k) ? Number(session.inputs.k) : NaN;
  area.append(element("p", "The highlighted prefix is requested by the step window."));
  const pills = element("div", "", "carry-pills");
  carries.slice(0, 50).forEach((value, index) => {
    const item = element("span", displayValue(value), index < windowSize ? "used-carry" : "");
    item.setAttribute("aria-label", "Carry " + (index + 1) + ", " + displayValue(value) +
      (index < windowSize ? ", requested" : ", outside the window"));
    pills.append(item);
  });
  if (carries.length > 50) pills.append(element("span", "…"));
  area.append(pills);
}

function updateResult() {
  const status = byId("run-state");
  const output = byId("result");
  const caption = byId("result-caption");
  const issue = graphIssue();
  const fresh = latestRevision === revision;
  const exact = fresh && latestResult?.status === "completed" && !pending;
  const value = exact ? latestResult.output : lastExact?.output;
  const showing = value != null;
  status.dataset.kind = "pending";
  output.textContent = showing ? displayValue(value) : "—";
  output.dataset.stale = String(showing && !exact);
  byId("result-title").textContent = boxPath.length ? "Workspace result" : "Result";
  if (issue) {
    status.textContent = "Diagram draft";
    caption.textContent = issue + (showing ? " Showing previous exact result." : "");
  } else if (pending) {
    status.textContent = pending.cancelling ? "Cancelling…" : "Running…";
    caption.textContent = showing ? "Previous exact result" : "Computing with the local kernel.";
  } else if (!fresh) {
    status.textContent = "Waiting to run";
    caption.textContent = showing ? "Previous exact result" : "";
  } else if (latestResult?.status === "completed") {
    status.textContent = statusNames.completed;
    status.dataset.kind = "success";
    const single = singleOutput(session.document);
    caption.textContent = single ? displayType(workspaceType(single)) + " · " + sourceKey(single) : "Named exact results";
  } else if (latestResult) {
    status.textContent = statusNames[latestResult.status] || latestResult.status || "Run failed";
    status.dataset.kind = "error";
    const reason = latestResult.report?.error || latestResult.error || "";
    caption.textContent = [reason, showing ? "Showing previous exact result." : ""].filter(Boolean).join(" ");
  }
  byId("run").disabled = !!pending || !!issue;
  byId("cancel").hidden = !pending;
  byId("cancel").disabled = !!pending?.cancelling;
}

function stopRun(userInitiated) {
  clearTimeout(debounce);
  if (!pending) return;
  const current = pending;
  if (userInitiated) {
    current.cancelling = true;
    updateResult();
  } else {
    pending = null;
    current.controller.abort();
  }
  api("cancel", {run_id: current.id}).catch((error) => {
    if (userInitiated && pending === current) {
      current.cancelling = false;
      showNotice(error.message, "error");
      updateResult();
    }
  });
}

function scheduleRun() {
  clearTimeout(debounce);
  if (!graphIssue()) debounce = setTimeout(runGraph, 170);
  else if (lens === "inspect") renderContracts();
  updateResult();
}

function requestedPlot() {
  if (!session.plot || !own(session.document.inputs, session.plot.input) || workspaceType(session.plot.input) !== "Q") return null;
  const output = singleOutput(session.document);
  if (!output || !scalarTypes.has(workspaceType(output))) return null;
  return session.plot;
}

async function runGraph() {
  clearTimeout(debounce);
  if (pending || graphIssue()) return;
  const controller = new AbortController();
  const id = Array.from(crypto.getRandomValues(new Uint8Array(12)), (part) => part.toString(16).padStart(2, "0")).join("");
  const current = {id, controller, revision, cancelling: false, events: [], closures: [], liveScheduled: false, dropped: 0};
  pending = current;
  updateResult();
  if (lens === "inspect") renderObservatory();
  try {
    const payload = {document: session.document, inputs: requestInputs(), run_id: id};
    const plot = requestedPlot();
    if (plot) payload.plot = plot;
    if (session.watches !== null) payload.watches = session.watches;
    const response = await runStream(payload, controller.signal, (events, closures, dropped) => {
      if (pending !== current || current.revision !== revision) return;
      const room = (bootstrap.limits?.events || 512) - current.events.length;
      if (room > 0) current.events.push(...events.slice(0, room));
      current.closures.push(...closures.slice(0, Math.max(0, (bootstrap.limits?.events || 512) - current.closures.length)));
      current.dropped = Math.max(current.dropped, dropped);
      if (!current.liveScheduled) {
        current.liveScheduled = true;
        requestAnimationFrame(() => {
          current.liveScheduled = false;
          if (pending === current && current.revision === revision && lens === "inspect") renderObservatory();
        });
      }
    });
    if (pending !== current) return;
    latestResult = response;
    latestRevision = current.revision;
    if (response.status === "completed") lastExact = response;
    traceIndex = 0;
    watchEvent = 0;
  } catch (error) {
    if (pending !== current) return;
    const status = ["cancelled", "budget_exceeded", "backend_error"].includes(error.code) ? error.code
      : current.events.length ? "aborted" : "invalid";
    latestResult = {status, output: null, error: error.message};
    if (current.events.length) latestResult.report = {
      events: current.events, closures: current.closures, findings: [], error: error.message, interrupted_stream: true,
    };
    latestRevision = current.revision;
  } finally {
    if (pending === current) {
      pending = null;
      updateResult();
      updateNodeValues();
      if (boxPath.length) renderInputs();
      renderPlot();
      renderObservatory();
      if (lens === "inspect") checkGraph();
    }
  }
}

function traceValue() {
  if (!latestResult) return null;
  const complete = [latestResult.output, ...Object.values(latestResult.values || {})].find((item) =>
    item && Array.isArray(item.states) && Array.isArray(item.carries));
  if (complete || latestResult.status === "completed") return complete;
  const events = latestResult.report?.events || [];
  const starts = events.filter((event) => event.origin === "execution" && event.index === 0 && event.source.endsWith(".state"));
  const prefix = boxPath.length ? boxPath.join("/") + "/" : "";
  const source = starts.find((event) => event.source.startsWith(prefix))?.source;
  if (!source) return null;
  const stateEvents = events.filter((event) => event.origin === "execution" && event.source === source);
  const exponentSource = source.slice(0, -".state".length) + ".carry";
  const exponents = new Map(events.filter((event) => event.origin === "execution" && event.source === exponentSource)
    .map((event) => [event.index, event.value]));
  const states = [];
  const carries = [];
  for (const event of stateEvents) {
    if (event.index !== states.length || (event.index > 0 && !exponents.has(event.index))) break;
    states.push(event.value);
    if (event.index > 0) carries.push(exponents.get(event.index));
  }
  return {states, carries, observedPrefix: true};
}

function renderPlotControls() {
  const controls = byId("plot-controls");
  controls.replaceChildren();
  const rationalInputs = Object.keys(session.document.inputs).filter((name) => {
    return session.document.inputs[name] === "Q";
  });
  const output = singleOutput(session.document);
  if (!rationalInputs.length || !output || !scalarTypes.has(workspaceType(output))) return;
  const inputLabel = element("label", "Vary");
  inputLabel.htmlFor = "plot-input";
  const input = element("select");
  input.id = inputLabel.htmlFor;
  const noPlot = element("option", "None");
  noPlot.value = "";
  input.append(noPlot);
  for (const name of rationalInputs) {
    const option = element("option", name);
    option.value = name;
    input.append(option);
  }
  input.value = session.plot?.input || "";
  input.addEventListener("change", () => {
    commit((data) => {
      data.plot = input.value ? {input: input.value, min: "-6", max: "6", samples: 49} : null;
    }, {render: "plot"});
  });
  inputLabel.append(input);
  controls.append(inputLabel);
  if (!session.plot) return;
  const bounds = ["min", "max"].map((name) => {
    const label = element("label", name === "min" ? "From" : "To");
    label.htmlFor = "plot-" + name;
    const field = element("input");
    field.id = label.htmlFor;
    field.value = session.plot[name];
    field.type = "text";
    field.autocomplete = "off";
    label.append(field);
    controls.append(label);
    return field;
  });
  controls.append(button("Set range", () => {
    showNotice("");
    commit((data) => {
      [data.plot.min, data.plot.max] = bounds.map((field) => field.value);
    }, {render: "plot"});
  }));
}

function renderPlotQuickControl() {
  const area = byId("plot-quick");
  area.replaceChildren();
  const alternate = {line: "m", parabola: "a", collatz: "k", carry_box: "k", plane: "x"};
  const preferred = own(alternate, session.exampleId) ? alternate[session.exampleId] : null;
  const name = preferred && own(session.document.inputs, preferred) ? preferred : requestedPlot()?.input;
  if (!name) return;
  const config = rangeConfig(name, workspaceType(name));
  if (!config) return;
  const row = element("div", "", "plot-quick-top");
  const label = element("label", labelForInput(name));
  label.htmlFor = "plot-quick-slider";
  const value = element("output", displayValue(session.inputs[name]));
  value.id = "plot-quick-value";
  row.append(label, value);
  const range = element("input");
  range.id = label.htmlFor;
  range.dataset.name = name;
  range.type = "range";
  range.min = config.min;
  range.max = config.max;
  range.step = config.step;
  if (Number.isFinite(plotNumber(session.inputs[name]))) range.value = plotNumber(session.inputs[name]);
  range.addEventListener("input", () => setInputValue(name, range.value, range, range.id));
  range.addEventListener("change", () => { lastGroup = null; });
  area.append(row, range);
}

function tickLabel(value) {
  const n = Math.abs(value);
  if (n !== 0 && (n >= 10000 || n < .001)) return value.toExponential(1);
  return new Intl.NumberFormat("en", {maximumSignificantDigits: 4}).format(value);
}

function selectPlotPoint(point, isTrace) {
  if (latestRevision !== revision) return;
  if (isTrace) {
    traceIndex = Number(point.x);
    updateTracePlot(traceValue());
    return;
  }
  const name = latestResult?.plot?.input;
  if (!name || !own(session.document.inputs, name)) return;
  setInputValue(name, point.x, null);
}

function drawPlot(points, isTrace, selectedPoint, current, connectSamples = true) {
  const chart = svgElement("svg", {viewBox: "0 0 580 238", role: "img",
    "aria-label": isTrace ? "Trajectory by step number" : "Sampled output by input value"});
  chart.classList.toggle("interactive", current);
  const xValues = points.map((point) => plotNumber(point.x)).filter(Number.isFinite);
  const yValues = points.map((point) => plotNumber(point.y)).filter(Number.isFinite);
  if (!xValues.length || !yValues.length) return null;
  let minX = Math.min(...xValues);
  let maxX = Math.max(...xValues);
  let minY = Math.min(...yValues);
  let maxY = Math.max(...yValues);
  const extend = (min, max) => {
    if (min === max) {
      const pad = Math.max(1, Math.abs(min) * .05);
      return [min - pad, max + pad];
    }
    return [min, max];
  };
  [minX, maxX] = extend(minX, maxX);
  [minY, maxY] = extend(minY, maxY);
  const width = 480;
  const height = 184;
  const left = 73;
  const top = 16;
  const scaleX = (value) => left + ((value / 2 - minX / 2) / (maxX / 2 - minX / 2)) * width;
  const scaleY = (value) => top + height - ((value / 2 - minY / 2) / (maxY / 2 - minY / 2)) * height;
  if (![scaleX(minX), scaleX(maxX), scaleY(minY), scaleY(maxY)].every(Number.isFinite)) return null;
  for (let i = 0; i <= 5; i += 1) {
    const t = i / 5;
    const x = left + t * width;
    const y = top + (1 - t) * height;
    chart.append(
      svgElement("line", {x1: x, x2: x, y1: top, y2: top + height, class: "grid-line"}),
      svgElement("line", {x1: left, x2: left + width, y1: y, y2: y, class: "grid-line"}),
      svgElement("text", {x, y: top + height + 20, "text-anchor": "middle", class: "plot-label"},
        tickLabel((1 - t) * minX + t * maxX)),
      svgElement("text", {x: left - 10, y: y + 4, "text-anchor": "end", class: "plot-label"},
        tickLabel((1 - t) * minY + t * maxY)),
    );
  }
  if (minY < 0 && maxY > 0) chart.append(svgElement("line", {x1: left, x2: left + width,
    y1: scaleY(0), y2: scaleY(0), class: "plot-axis"}));
  if (minX < 0 && maxX > 0) chart.append(svgElement("line", {x1: scaleX(0), x2: scaleX(0),
    y1: top, y2: top + height, class: "plot-axis"}));
  let line = "";
  let gap = true;
  for (const point of points) {
    const x = scaleX(plotNumber(point.x));
    const y = scaleY(plotNumber(point.y));
    if (!Number.isFinite(x) || !Number.isFinite(y)) {
      gap = true;
      continue;
    }
    line += (gap ? "M " : " L ") + x + " " + y;
    gap = false;
  }
  if (line && connectSamples) chart.append(svgElement("path", {d: line, class: "plot-curve"}));
  for (const point of points) {
    if (connectSamples && !isTrace && points.length > 2) break;
    const cx = scaleX(plotNumber(point.x));
    const cy = scaleY(plotNumber(point.y));
    if (Number.isFinite(cx) && Number.isFinite(cy)) chart.append(svgElement("circle", {cx, cy, r: 3, class: "plot-sample"}));
  }
  if (selectedPoint) {
    const cx = scaleX(plotNumber(selectedPoint.x));
    const cy = scaleY(plotNumber(selectedPoint.y));
    if (Number.isFinite(cx) && Number.isFinite(cy) && cx >= left && cx <= left + width && cy >= top && cy <= top + height) {
      chart.append(svgElement("line", {x1: cx, x2: cx, y1: cy, y2: top + height, class: "plot-guide"}),
        svgElement("circle", {cx, cy, r: 5, class: "plot-point"}));
    }
  }
  if (current) {
    chart.addEventListener("click", (event) => {
      const matrix = chart.getScreenCTM();
      if (!matrix) return;
      const plotCoord = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
      if (plotCoord.x < left || plotCoord.x > left + width || plotCoord.y < top || plotCoord.y > top + height) return;
      const choices = points.filter((point) => Number.isFinite(plotNumber(point.x)));
      choices.sort((a, b) => Math.abs(scaleX(plotNumber(a.x)) - plotCoord.x) -
        Math.abs(scaleX(plotNumber(b.x)) - plotCoord.x));
      if (choices.length) selectPlotPoint(choices[0], isTrace);
    });
  }
  return chart;
}

function stopPlayback() {
  clearInterval(tracePlayback);
  tracePlayback = null;
}

function updateTracePlot(trace) {
  const currentChart = byId("plot-area").querySelector("svg");
  if (!trace) return;
  const index = Math.min(traceIndex, trace.states.length - 1);
  const points = trace.states.map((y, x) => ({x, y}));
  const chart = drawPlot(points, true, points[index], true);
  if (chart && currentChart) currentChart.replaceWith(chart);
  byId("trace-play").textContent = tracePlayback ? "Pause" : "Play";
  byId("trace-next").disabled = index >= points.length - 1;
  byId("trace-position").value = String(index);
  byId("trace-step-label").textContent = "Step " + index + " of " + (points.length - 1);
  byId("trace-step-value").textContent = index > 0
    ? "Carry " + trace.carries[index - 1] + " · state " + trace.states[index] : "Starting state " + trace.states[0];
}

function drawTraceControls(trace) {
  const controls = element("div", "", "trace-controls");
  const row = element("div", "", "trace-actions");
  const amount = trace.states.length;
  const shown = Math.min(traceIndex, amount - 1);
  const play = button(tracePlayback ? "Pause" : "Play", () => {
    if (tracePlayback) stopPlayback();
    else {
      if (traceIndex >= amount - 1) traceIndex = 0;
      tracePlayback = setInterval(() => {
        traceIndex += 1;
        if (traceIndex >= amount - 1) stopPlayback();
        updateTracePlot(trace);
      }, 470);
    }
    updateTracePlot(trace);
  });
  play.id = "trace-play";
  play.disabled = amount <= 1;
  const step = button("Next step", () => {
    traceIndex = Math.min(traceIndex + 1, amount - 1);
    updateTracePlot(trace);
  });
  step.id = "trace-next";
  step.disabled = shown >= amount - 1;
  const stepLabel = element("span", "Step " + shown + " of " + (amount - 1));
  stepLabel.id = "trace-step-label";
  row.append(play, step, stepLabel);
  const scrub = element("input");
  scrub.type = "range";
  scrub.id = "trace-position";
  scrub.min = "0";
  scrub.max = String(amount - 1);
  scrub.value = String(shown);
  scrub.setAttribute("aria-label", "Trajectory step");
  scrub.addEventListener("input", () => {
    stopPlayback();
    traceIndex = Number(scrub.value);
    updateTracePlot(trace);
  });
  controls.append(row, scrub);
  const stepValue = element("p", shown > 0
    ? "Carry " + trace.carries[shown - 1] + " · state " + trace.states[shown] : "Starting state " + trace.states[0], "section-note");
  stepValue.id = "trace-step-value";
  controls.append(stepValue);
  return controls;
}

function planeCoordinates() {
  if (session.exampleId !== "plane" || workspaceType("x") !== "Q" || workspaceType("y") !== "Q") return null;
  const outputs = outputEntries(session.document);
  if (outputs.length !== 2 || !["x", "y"].every((axis) => outputs.some(([name, reference]) =>
    name === axis && workspaceType(reference) === "Q"))) return null;
  const fresh = latestRevision === revision && !pending && latestResult?.status === "completed";
  const result = fresh ? latestResult : lastExact;
  const input = result?.values;
  const output = result?.output;
  return {
    fresh, points: input && output && own(input, "x") && own(input, "y") && own(output, "x") && own(output, "y")
      ? [{label: "Input point", x: input.x, y: input.y}, {label: "Transformed point", x: output.x, y: output.y}] : [],
  };
}

function drawPlane(points) {
  const coords = points.map(({x, y}) => [plotNumber(x), plotNumber(y)]);
  if (coords.some((point) => !point.every(Number.isFinite))) return null;
  const bound = Math.max(3, ...coords.flat().map(Math.abs));
  const chart = svgElement("svg", {viewBox: "0 0 380 236", role: "img",
    "aria-label": "Input and transformed point in the x-y plane"});
  const centerX = 190;
  const centerY = 111;
  const step = 28;
  const radius = step * 3;
  for (let i = -3; i <= 3; i += 1) {
    const dx = centerX + i * step;
    const dy = centerY - i * step;
    const style = i === 0 ? "plot-axis" : "grid-line";
    chart.append(svgElement("line", {x1: dx, x2: dx, y1: centerY - radius, y2: centerY + radius, class: style}),
      svgElement("line", {x1: centerX - radius, x2: centerX + radius, y1: dy, y2: dy, class: style}));
  }
  chart.append(svgElement("text", {x: centerX + radius + 13, y: centerY + 4, class: "plot-label"}, "x"),
    svgElement("text", {x: centerX + 7, y: centerY - radius - 10, class: "plot-label"}, "y"),
    svgElement("text", {x: centerX - radius, y: centerY + radius + 20, "text-anchor": "middle", class: "plot-label"}, tickLabel(-bound)),
    svgElement("text", {x: centerX + radius, y: centerY + radius + 20, "text-anchor": "middle", class: "plot-label"}, tickLabel(bound)));
  for (const [i, [u, v]] of coords.entries()) {
    const x = centerX + (u / bound) * radius;
    const y = centerY - (v / bound) * radius;
    const style = i === 0 ? "plane-input" : "plane-result";
    chart.append(svgElement("line", {x1: centerX, x2: x, y1: centerY, y2: y, class: style + " plane-ray"}));
    chart.append(i === 0 ? svgElement("circle", {cx: x, cy: y, r: 5, class: style + " plane-mark"})
      : svgElement("path", {d: "M " + x + " " + (y - 6) + " L " + (x + 6) + " " + y +
        " L " + x + " " + (y + 6) + " L " + (x - 6) + " " + y + " Z", class: style + " plane-mark"}));
  }
  return chart;
}

function renderPlane(plane) {
  const area = byId("plot-area");
  const label = byId("plot-label");
  const table = byId("plot-table");
  byId("plot-title").textContent = "Point transformation";
  byId("plot-description").textContent = "Coordinates are exact. The drawing uses approximate screen positions with equal x and y scales.";
  label.hidden = !plane.points.length;
  label.textContent = plane.fresh ? "Exact coordinates" : "Previous coordinates";
  byId("plot-table-content").replaceChildren();
  table.hidden = true;
  if (!plane.points.length) {
    area.append(element("p", "Coordinates appear after a run.", "plot-empty"));
    return;
  }
  const chart = drawPlane(plane.points);
  if (chart) area.append(chart);
  const values = element("ul", "", "plane-values");
  plane.points.forEach(({label: name, x, y}, index) => {
    const row = element("li");
    const mark = element("span", index === 0 ? "●" : "◆", index === 0 ? "plane-text-input" : "plane-text-result");
    mark.setAttribute("aria-hidden", "true");
    row.append(mark, element("span", name), element("code", "(" + x + ", " + y + ")"));
    values.append(row);
  });
  area.append(values);
}

function renderPlot() {
  const area = byId("plot-area");
  const focusId = area.contains(document.activeElement) ? document.activeElement.id : null;
  area.replaceChildren();
  const plane = planeCoordinates();
  if (plane) {
    renderPlane(plane);
    return;
  }
  const label = byId("plot-label");
  const description = byId("plot-description");
  const table = byId("plot-table");
  const fresh = latestRevision === revision && !pending;
  const trace = traceValue();
  const sampled = latestResult?.plot;
  const showTrace = !!trace && !sampled?.points?.length;
  const points = showTrace ? trace.states.map((y, x) => ({x, y})) : sampled?.points;
  byId("plot-title").textContent = showTrace ? "Trajectory" : "Plot";
  description.textContent = showTrace ? (trace.observedPrefix ? "Recorded states and carries before the run stopped."
    : "State after each step. Scrub to see the carry that lands there.")
    : sampled && requestedPlot() ? "Vary " + sampled.input + " with the other inputs held at their exact values."
      : "Sample how the result changes across a range.";
  label.hidden = !points?.length;
  label.textContent = fresh ? (trace?.observedPrefix && showTrace ? "Observed prefix" : "Exact samples") : "Previous samples";
  table.hidden = !points?.length;
  if (!points?.length || (!showTrace && !requestedPlot())) {
    label.hidden = true;
    table.hidden = true;
    if (sampled?.error && fresh) area.append(element("p", sampled.error, "plot-empty"));
    else area.append(element("p", requestedPlot() ? "Points appear after a run." :
      "Choose a rational input and a scalar result to sample a curve.", "plot-empty"));
    return;
  }
  const selectedPoint = showTrace ? points[Math.min(traceIndex, points.length - 1)]
    : fresh && own(session.inputs, sampled.input) && latestResult.output != null
      ? {x: session.inputs[sampled.input], y: latestResult.output} : null;
  const connectSamples = showTrace || sampled?.connection === "continuous-polynomial";
  if (!showTrace && !connectSamples) {
    description.textContent += " Showing points only: continuity between samples is not established.";
  }
  const chart = drawPlot(points, showTrace, selectedPoint, fresh, connectSamples);
  area.append(chart || element("p", "The exact values are available in the table below.", "plot-empty"));
  if (showTrace && fresh) area.append(drawTraceControls(trace));
  const tableElement = element("table", "", "plot-table");
  const head = element("thead");
  const headRow = element("tr");
  const labels = showTrace ? ["Step", "State", "Carry into state"] : [sampled.input, "Result"];
  for (const name of labels) {
    const cell = element("th", name);
    cell.scope = "col";
    headRow.append(cell);
  }
  head.append(headRow);
  const body = element("tbody");
  points.forEach((point, index) => {
    const row = element("tr");
    row.append(element("td", String(point.x)), element("td", point.y == null ? (point.error || "Undefined") : displayValue(point.y)));
    if (showTrace) row.append(element("td", displayValue(trace.carries[index - 1])));
    body.append(row);
  });
  tableElement.append(head, body);
  byId("plot-table-content").replaceChildren(tableElement);
  if (focusId) byId(focusId)?.focus({preventScroll: true});
}

function appendField(list, label, value) {
  list.append(element("dt", label), element("dd", displayValue(value)));
}

function renderAnalysis(container, analysis, title) {
  if (!analysis) return;
  const box = element("div", "", "contract-row");
  box.append(element("h3", title));
  const ledger = element("ul");
  const judgments = [["Affine", analysis.affine], ["Linear", analysis.linear], ["Constant", analysis.constant]];
  for (const [label, status] of judgments) {
    if (status) ledger.append(element("li", label + " · " + status));
  }
  if (analysis.domain_status) ledger.append(element("li", "Domain · " + analysis.domain_status));
  if (analysis.degree != null) ledger.append(element("li", "Polynomial degree · " + analysis.degree));
  box.append(ledger);
  if (analysis.variables?.length) box.append(element("p", "Varies " + analysis.variables.join(", ")));
  if (analysis.fixed_inputs && Object.keys(analysis.fixed_inputs).length) {
    box.append(element("p", "Fixed inputs " + displayValue(analysis.fixed_inputs)));
  }
  if (analysis.rationale) box.append(element("p", analysis.rationale));
  if (analysis.obligations?.length) {
    box.append(element("h3", "Domain obligations"));
    const list = element("ul");
    for (const item of analysis.obligations) list.append(element("li", item));
    box.append(list);
  }
  container.append(box);
}

function renderContracts() {
  const area = byId("contracts");
  area.replaceChildren();
  const node = selected && sourceNode(selected);
  if (node?.module) {
    const details = element("div", "", "contract-row");
    details.append(element("h3", sourceLabel(node.id)));
    renderBoxInterface(details, node);
    details.append(element("p", "Definition identifier"), element("pre", node.module.sha256),
      button("Enter box", () => graphPath([...boxPath, node.id])));
    area.append(details);
  } else if (node) {
    const details = element("div", "", "contract-row");
    const metadata = primitiveFor(node);
    const term = element("details");
    term.append(element("summary", "Typed expression"), element("pre", typedTerm(node.box.term)));
    details.append(element("h3", sourceLabel(node.id)),
      element("p", Object.entries(node.box.inputs).map(([key, value]) => key + " · " + displayType(value)).join(", ")
        + " → " + displayType(node.box.term.sort)));
    if (metadata?.law) details.append(element("p", metadata.law));
    if (metadata?.domain) details.append(element("p", "Domain · " + metadata.domain));
    if (metadata?.effects?.length) details.append(element("p", "Effects · " + metadata.effects.join(", ")));
    details.append(term);
    area.append(details);
  }
  if (!latestCheck) {
    area.append(element("p", graphIssue() || "Checking the typed diagram…"));
    return;
  }
  if (latestCheck.error) {
    area.append(element("p", latestCheck.error));
    return;
  }
  const {analysis, sha256} = latestCheck;
  if (analysis && typeof analysis.affine === "string") renderAnalysis(area, analysis, "Whole diagram");
  else if (analysis) {
    for (const [label, judgment] of Object.entries(analysis)) renderAnalysis(area, judgment, "Result · " + label);
  }
  if (latestRevision === revision && latestResult?.plot?.analysis) {
    renderAnalysis(area, latestResult.plot.analysis, "Plot slice");
  }
  if (latestCheck.effect_sites?.length) {
    const effects = element("details", "", "contract-row");
    const items = element("ul");
    for (const site of latestCheck.effect_sites) {
      const metadata = [site.domain !== "total" ? site.domain : null, ...(site.effects || [])].filter(Boolean);
      items.append(element("li", site.source + " · " + site.primitive + (metadata.length ? " · " + metadata.join(", ") : "")));
    }
    effects.append(element("summary", "Domain and effect sites"), items);
    area.append(effects);
  }
  const documentInfo = element("details", "", "contract-row");
  documentInfo.append(element("summary", "Semantic document v" + session.document.schema),
    element("p", "SHA-256 document identifier"), element("pre", sha256),
    button("Export semantic JSON", () => downloadJSON(latestCheck.document, "mathloom-diagram.json")));
  area.append(documentInfo);
}

async function checkGraph() {
  if (graphIssue()) {
    renderContracts();
    return;
  }
  if (latestCheck || checkingRevision === revision) return;
  const current = revision;
  checkingRevision = current;
  try {
    const response = await api("check", {document: session.document});
    if (current === revision) latestCheck = response;
  } catch (error) {
    if (current === revision) latestCheck = {error: error.message};
  } finally {
    if (checkingRevision === current) checkingRevision = null;
    if (current === revision && lens === "inspect") {
      renderContracts();
      renderObservatory();
    }
  }
}

function renderWitness(evidence) {
  const box = element("div", "", "event-detail");
  box.append(element("h3", "First counterexample"));
  const fields = element("dl");
  appendField(fields, "Event", evidence.event.key || evidence.event.source);
  appendField(fields, "Raw", evidence.event.value);
  appendField(fields, "Transported", evidence.transported);
  if (evidence.note) appendField(fields, "Reason", evidence.note);
  box.append(fields);
  return box;
}

function renderFinding(finding) {
  const box = element("article", "", "finding");
  box.dataset.watchId = finding.watch_id;
  const heading = element("div", "", "finding-title");
  const title = finding.label || watchNames[finding.property_id] || finding.watch_id;
  const names = {verified: "Verified (finite)", did_not_hold: "Did not hold", indeterminate: "Indeterminate"};
  const verdict = element("span", names[finding.verdict] || finding.verdict, "status-label");
  verdict.dataset.kind = finding.verdict === "verified" ? "success" : finding.verdict === "did_not_hold" ? "error" : "pending";
  heading.append(element("h3", title), verdict);
  box.append(heading, element("p", finding.explanation));
  const details = element("details", "", "event-detail");
  const provenance = finding.frame_provenance;
  const fields = element("dl");
  appendField(fields, "Subject", finding.source);
  appendField(fields, "Scope", finding.quantifier + " · " + finding.scope);
  if (finding.scope_selector) appendField(fields, "Closes at", scopeLabel(finding.scope_selector));
  appendField(fields, "Frame", finding.frame + " · " + finding.frame_kind);
  if (provenance?.transport) appendField(fields, "Transport", provenance.transport);
  if (provenance?.version) appendField(fields, "Version", provenance.version);
  if (provenance?.information_loss) appendField(fields, "Loss", provenance.information_loss);
  if (finding.coverage) appendField(fields, "Coverage", finding.coverage.selected + " selected · " + finding.coverage.conclusive + " conclusive");
  details.append(element("summary", "Scope and frame"), fields);
  box.append(details);
  if (finding.first_counterexample) box.append(renderWitness(finding.first_counterexample));
  return box;
}

function scopeLabel(scope) {
  return scope.kind === "run" ? "Whole run" : (scope.kind === "module" ? "Box " : "Source ") + scope.path;
}

function scopeSpec(scope) {
  return !scope || scope.kind === "run" ? {kind: "run"} : {kind: scope.kind, path: scope.path};
}

function renderTimeline(report, live = false) {
  const timeline = element("div", "", "event-detail");
  timeline.append(element("h3", "Event timeline"));
  const prefix = boxPath.length ? boxPath.join("/") + "/" : null;
  if (prefix) {
    const filter = element("input");
    filter.type = "checkbox";
    filter.id = "nested-events-only";
    filter.checked = nestedEventsOnly;
    const label = element("label", " Events inside this box");
    label.htmlFor = filter.id;
    label.prepend(filter);
    filter.addEventListener("change", () => {
      nestedEventsOnly = filter.checked;
      watchEvent = 0;
      renderObservatory();
    });
    timeline.append(label);
  }
  const scoped = prefix && nestedEventsOnly ? report.events.filter(({source}) => source.startsWith(prefix)) : report.events;
  if (!scoped.length) {
    timeline.append(element("p", "No retained events inside this box."));
    return timeline;
  }
  const sourceLabelEl = element("label", "Event source");
  sourceLabelEl.htmlFor = "event-source";
  const selector = element("select");
  selector.id = sourceLabelEl.htmlFor;
  const all = element("option", "All events");
  all.value = "";
  selector.append(all);
  const sources = new Set(scoped.map((event) => event.source));
  for (const source of sources) {
    const option = element("option", source);
    option.value = source;
    selector.append(option);
  }
  if (!sources.has(eventFilter)) eventFilter = "";
  selector.value = eventFilter;
  selector.addEventListener("change", () => {
    eventFilter = selector.value;
    watchEvent = 0;
    renderObservatory();
  });
  const controls = element("div", "", "trace-actions");
  controls.append(sourceLabelEl, selector);
  timeline.append(controls);
  const events = eventFilter ? scoped.filter((event) => event.source === eventFilter) : scoped;
  const eventIndex = live && !eventFilter ? events.length - 1 : Math.min(watchEvent, events.length - 1);
  const event = events[eventIndex];
  if (!event) return timeline;
  const scrub = element("input");
  scrub.id = "event-index";
  scrub.type = "range";
  scrub.min = "0";
  scrub.max = String(events.length - 1);
  scrub.value = String(eventIndex);
  scrub.setAttribute("aria-label", "Chronological event");
  const caption = element("p");
  const fields = element("dl");
  const showEvent = (index) => {
    const current = events[index];
    caption.textContent = "Event " + (index + 1) + " of " + events.length;
    fields.replaceChildren();
    appendField(fields, "Source", current.source);
    appendField(fields, "Key", current.key);
    appendField(fields, "Origin", current.origin);
    if (current.identity?.component) appendField(fields, "Component", current.identity.component.replaceAll("_", " "));
    if (current.sequence != null) appendField(fields, "Sequence", current.sequence);
    if (current.identity?.module_path?.length) appendField(fields, "Box path", current.identity.module_path.join(" / "));
    if (current.identity?.term_path?.length) appendField(fields, "Term path", current.identity.term_path.join(" / "));
    if (current.index != null) appendField(fields, "Step", current.index);
    appendField(fields, "Raw value", current.value?.states ? exactText(current.value) : current.value);
    for (const finding of report.findings || []) {
      const evidence = finding.evidence.find((item) => item.event.key === current.key);
      if (evidence) appendField(fields, finding.frame, evidence.transported?.states
        ? exactText(evidence.transported) : evidence.transported);
    }
  };
  scrub.addEventListener("input", () => {
    watchEvent = Number(scrub.value);
    showEvent(watchEvent);
  });
  showEvent(eventIndex);
  timeline.append(scrub, caption, fields);
  return timeline;
}

function renderDependencies(report) {
  const result = element("div");
  for (const rule of report.dependencies || []) {
    const details = element("details", "", "contract-row");
    const fields = element("dl");
    appendField(fields, "Premise watch", rule.premise_watch_id);
    appendField(fields, "Conclusion watch", rule.conclusion_watch_id);
    appendField(fields, "Scope", rule.scope);
    appendField(fields, "Status", rule.status);
    appendField(fields, "Version", rule.version);
    details.append(element("summary", "Rule · " + rule.rule_id), fields);
    const list = element("ul");
    for (const step of [...rule.assumptions, ...rule.proof_steps]) list.append(element("li", step));
    details.append(list);
    const match = rule.checks.find((check) => check.agrees === false) || rule.checks[0];
    if (match) {
      const evidence = element("dl");
      appendField(evidence, "Event", match.event_key);
      appendField(evidence, "Derived", match.derived);
      appendField(evidence, "Measured", match.measured);
      appendField(evidence, "Agrees", match.agrees);
      details.append(evidence);
    }
    result.append(details);
  }
  return result;
}

function watchField(label, id, entries) {
  const container = element("label", label);
  container.htmlFor = id;
  const field = element("select");
  field.id = id;
  for (const [value, text] of entries) {
    const option = element("option", text);
    option.value = value;
    field.append(option);
  }
  container.append(field);
  return [container, field];
}

let authorOpen = false;

function renderWatchAuthor(report) {
  const watchCatalog = latestCheck?.watch_catalog;
  if (!watchCatalog || !Object.keys(watchCatalog.sources).length) return null;
  const panel = element("details", "", "contract-row");
  panel.open = authorOpen;
  panel.addEventListener("toggle", () => { authorOpen = panel.open; });
  panel.append(element("summary", "Configure watches"));
  if (session.watches !== null) {
    panel.append(button("Restore default watches", () => {
      commit((data) => { data.watches = null; });
    }));
    for (const watch of session.watches) {
      const row = element("div", "", "selection-actions");
      row.append(element("p", watch.source + " · " + watch.predicate + " · " + watch.frame),
        button("Remove watch " + watch.id, () => {
          commit((data) => { data.watches = data.watches.filter((item) => item.id !== watch.id); });
        }));
      panel.append(row);
    }
  }
  const form = element("form", "", "watch-controls");
  const [sourceLabelEl, source] = watchField("Source", "watch-source", Object.entries(watchCatalog.sources)
    .map(([name, sort]) => [name, name + " · " + displayType(sort)]));
  const [frameLabel, frame] = watchField("Frame", "watch-frame", []);
  const [predicateLabel, predicate] = watchField("Property", "watch-predicate", []);
  const [quantifierLabel, quantifier] = watchField("Scope", "watch-quantifier",
    [["all", "All matching events"], ["terminal", "Terminal matching event"]]);
  const [originLabel, origin] = watchField("Origin", "watch-origin",
    (watchCatalog.origins || ["any"]).map((name) => [name, name.replaceAll("_", " ")]));
  const [closureLabel, closure] = watchField("Close scope", "watch-scope", []);
  const submit = element("button", "Add watch");
  submit.type = "submit";
  const fill = (control, entries) => {
    const previous = control.value;
    control.replaceChildren();
    for (const [value, description] of entries) {
      const option = element("option", description);
      option.value = value;
      control.append(option);
    }
    if (entries.some(([value]) => value === previous)) control.value = previous;
  };
  const updatePredicates = () => {
    const chosen = watchCatalog.frames.find((entry) => entry.id === frame.value);
    const sort = chosen?.output_sort || watchCatalog.sources[source.value];
    fill(predicate, watchCatalog.predicates.filter((prop) => prop.sorts.includes(sort)).map((prop) => [prop.id, prop.label]));
    submit.disabled = !predicate.value;
  };
  const updateFrames = () => {
    const sort = watchCatalog.sources[source.value];
    fill(frame, watchCatalog.frames.filter((item) => !item.input_sorts || item.input_sorts.includes(sort))
      .map((item) => [item.id, item.id + " · " + item.kind]));
    const scopes = watchCatalog.source_scopes && own(watchCatalog.source_scopes, source.value)
      ? watchCatalog.source_scopes[source.value] : [{kind: "run"}];
    fill(closure, scopes.map((scope) => [JSON.stringify(scope), scopeLabel(scope)]));
    updatePredicates();
  };
  source.addEventListener("change", updateFrames);
  frame.addEventListener("change", updatePredicates);
  updateFrames();
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const hasScopes = !!watchCatalog.source_scopes;
    const defaults = (report?.findings || []).map((finding) => ({
      schema: hasScopes ? 2 : 1, id: finding.watch_id, source: finding.source,
      predicate: finding.property_id, frame: finding.frame, quantifier: finding.quantifier, origin: finding.origin_selector,
      ...(hasScopes ? {scope: scopeSpec(finding.scope_selector)} : {}),
    }));
    const existing = session.watches || defaults;
    if (existing.length >= (bootstrap.limits?.watches || 16)) {
      showNotice("The watch limit is reached. Remove a watch to add another.", "error");
      return;
    }
    const used = new Set(existing.map(({id}) => id));
    let count = 1;
    while (used.has("watch_" + count)) count += 1;
    showNotice("");
    commit((data) => {
      data.watches = [...existing, {schema: hasScopes ? 2 : 1, id: "watch_" + count,
        source: source.value, frame: frame.value, predicate: predicate.value,
        quantifier: quantifier.value, origin: origin.value,
        ...(hasScopes ? {scope: JSON.parse(closure.value)} : {})}];
    });
  });
  form.append(sourceLabelEl, frameLabel, predicateLabel, quantifierLabel, originLabel);
  if (watchCatalog.source_scopes) form.append(closureLabel);
  form.append(submit);
  panel.append(form);
  return panel;
}

function renderObservatory() {
  const area = byId("observatory");
  const focusId = area.contains(document.activeElement) ? document.activeElement.id : null;
  area.replaceChildren();
  const live = pending?.revision === revision ? pending : null;
  const status = byId("observatory-live");
  status.hidden = !live;
  if (live) {
    status.textContent = "Recording " + live.events.length + " events" + (live.closures.length ? " · " + live.closures.length + " scope closures" : "") + ".";
    if (live.dropped) area.append(element("p", "The live display skipped " + live.dropped + " records. The completed report supplies the ledger."));
    if (live.events.length) area.append(renderTimeline(live, true));
    else area.append(element("p", "Waiting for the first observation."));
    if (focusId) byId(focusId)?.focus({preventScroll: true});
    return;
  }
  const report = latestRevision === revision ? latestResult?.report : null;
  if (report) {
    area.append(element("p", report.interrupted_stream
      ? "This stream stopped before its final ledger. Retained observations have an open scope."
      : "Watch verdicts apply to the recorded run."));
    if (report.dropped_events) area.append(element("p", report.dropped_events + " events exceeded retention."));
    if (report.dropped_boundary_events) area.append(element("p", report.dropped_boundary_events + " box-boundary events exceeded retention."));
    if (report.default_watch_selection?.omitted_sources.length) {
      area.append(element("p", "Default watches omitted for " + report.default_watch_selection.omitted_sources.join(", ") + "."));
    }
    if (report.events?.length) area.append(renderTimeline(report));
    if (report.findings?.length) for (const finding of report.findings) area.append(renderFinding(finding));
    else area.append(element("p", "No watches selected for this diagram."));
    if (report.closures?.length) {
      const scopes = element("details", "", "contract-row");
      scopes.append(element("summary", "Completed observation scopes"));
      const list = element("ul");
      for (const closure of report.closures) list.append(element("li", scopeLabel(closure) + " · event " + closure.sequence));
      scopes.append(list);
      area.append(scopes);
    }
    if (report.dependencies?.length) area.append(renderDependencies(report));
  } else {
    area.append(element("p", "Observations appear after a run."));
  }
  const author = renderWatchAuthor(report);
  if (author) area.append(author);
  if (focusId) byId(focusId)?.focus({preventScroll: true});
}

function safePosition(value) {
  return Array.isArray(value) && value.length === 2 &&
    value.every((coordinate) => Number.isSafeInteger(coordinate) && coordinate >= 0 && coordinate < 100_000);
}

function dataRecord(value) {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function hasDraftShape(diagram) {
  const nodes = (items) => Array.isArray(items) && items.length <= 128 &&
    items.every((node) => dataRecord(node) && typeof node.id === "string" && dataRecord(node.wires) &&
      (dataRecord(node.module) || (dataRecord(node.box) && typeof node.box.id === "string" &&
        dataRecord(node.box.inputs) && dataRecord(node.box.term))));
  return dataRecord(diagram) && [1, 2, 3].includes(diagram.schema) && dataRecord(diagram.inputs) && nodes(diagram.nodes) &&
    (typeof diagram.output === "string" || dataRecord(diagram.output) || diagram.output === null) &&
    (diagram.schema !== 3 || (Array.isArray(diagram.definitions) && diagram.definitions.every((definition) =>
      dataRecord(definition) && dataRecord(definition.inputs) && dataRecord(definition.outputs) && nodes(definition.nodes))));
}

function safeExactData(value) {
  if (typeof value === "number") return Number.isSafeInteger(value);
  if (Array.isArray(value)) return value.every(safeExactData);
  if (dataRecord(value)) return Object.values(value).every(safeExactData);
  return typeof value === "string" || typeof value === "boolean" || value === null;
}

function restoreWorkspace(file, diagram) {
  const inputValues = dataRecord(file.inputs) ? file.inputs : {};
  const positions = dataRecord(file.positions) ? file.positions : {};
  const formulas = dataRecord(file.formulas) ? file.formulas : {};
  const labels = dataRecord(file.boxLabels) ? file.boxLabels : {};
  const sources = new Set([...Object.keys(diagram.inputs), ...diagram.nodes.map(({id}) => id)]);
  const plot = dataRecord(file.plot) && typeof file.plot.input === "string" && typeof file.plot.min === "string" &&
    typeof file.plot.max === "string" && Number.isSafeInteger(file.plot.samples) ? file.plot : null;
  if (!safeExactData(inputValues)) throw new Error("Use strings for exact fractional or large integer inputs.");
  return {
    document: diagram,
    inputs: Object.fromEntries(Object.entries(diagram.inputs).map(([name, sort]) =>
      [name, own(inputValues, name) ? inputValues[name] : defaultValue(sort)])),
    positions: Object.fromEntries(Object.entries(positions).filter(([id, value]) => sources.has(id) && safePosition(value))),
    formulas: Object.fromEntries(Object.entries(formulas).filter(([id, value]) =>
      sources.has(id) && typeof value === "string" && value.length <= 4000)),
    boxLabels: Object.fromEntries(Object.entries(labels).filter(([, value]) => typeof value === "string" && value.length <= 80)),
    exampleId: examples().some((candidate) => candidate.id === file.exampleId) ? file.exampleId : null,
    plot,
    watches: Array.isArray(file.watches) ? file.watches : null,
  };
}

function downloadJSON(data, filename) {
  const blob = new Blob([JSON.stringify(data, null, 2) + "\n"], {type: "application/json"});
  const url = URL.createObjectURL(blob);
  const anchor = element("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function saveWorkspace() {
  if (graphIssue()) {
    showNotice(graphIssue(), "error");
    return;
  }
  const save = byId("save");
  save.disabled = true;
  const snapshot = clone(session);
  try {
    const result = await api("check", {document: snapshot.document});
    const name = examples().find((candidate) => candidate.id === snapshot.exampleId)?.id || "diagram";
    downloadJSON({kind: "mathloom-workbench", version, ...snapshot, document: result.document}, "mathloom-" + name + ".json");
    showNotice("Saved the diagram and its exact inputs.");
  } catch (error) {
    showNotice(error.message, "error");
  } finally {
    save.disabled = false;
  }
}

async function openWorkspace(file) {
  if (!file) return;
  try {
    const maxBytes = bootstrap.limits?.body_bytes || 512_000;
    if (file.size > maxBytes) throw new Error("Choose a Mathloom file no larger than " + maxBytes + " bytes.");
    const result = await api("open", {text: await file.text()});
    const next = restoreWorkspace(result.workspace || {}, result.document);
    selected = null;
    wireSource = null;
    resetGraphView();
    latestResult = null;
    lastExact = null;
    byId("graph-viewport").scrollTo(0, 0);
    commit((data) => Object.assign(data, next));
    showNotice("Opened " + file.name + ".");
  } catch (error) {
    showNotice(error.message, "error");
  } finally {
    byId("open-file").value = "";
  }
}

function setLens(next) {
  lens = next;
  byId("explore-tab").setAttribute("aria-pressed", String(next === "explore"));
  byId("inspect-tab").setAttribute("aria-pressed", String(next === "inspect"));
  byId("explore-panel").hidden = next !== "explore";
  byId("inspect-panel").hidden = next !== "inspect";
  if (next === "inspect") {
    renderContracts();
    renderObservatory();
    checkGraph();
  }
}

function draw() {
  const selectedExample = example();
  const entered = currentView().breadcrumb.at(-1);
  byId("example-select").value = selectedExample?.id || "";
  byId("diagram-title").textContent = entered ? friendlyDefinition(entered.node.module) : selectedExample?.label || "Workspace";
  byId("diagram-subtitle").textContent = entered ? "Version " + entered.node.module.version + " · instance " + entered.node.id
    : own(captions, session.exampleId)
    ? captions[session.exampleId] : "Explore your diagram or add more blocks.";
  byId("layout-reset").hidden = !!entered;
  byId("mobile-blocks").hidden = !!entered;
  byId("import-box").hidden = !!entered;
  renderBreadcrumb();
  renderPalette();
  drawGraph();
  renderInputs();
  renderSelection();
  renderPlotControls();
  renderPlotQuickControl();
  renderPlot();
  renderObservatory();
  updateResult();
  updateHistoryButtons();
  if (lens === "inspect") {
    renderContracts();
    checkGraph();
  }
}

function attachControls() {
  byId("undo").addEventListener("click", () => travel("undo"));
  byId("redo").addEventListener("click", () => travel("redo"));
  byId("run").addEventListener("click", runGraph);
  byId("cancel").addEventListener("click", () => stopRun(true));
  byId("palette-search").addEventListener("input", renderPalette);
  byId("example-select").addEventListener("change", (event) => loadExample(event.target.value));
  byId("group-mode").addEventListener("click", () => {
    selectionMode = !selectionMode;
    groupMembers = new Set();
    wireSource = null;
    showNotice("");
    drawGraph();
  });
  byId("group-selected").addEventListener("click", openGroupDialog);
  byId("layout-reset").addEventListener("click", () => {
    commit((data) => { data.positions = {}; }, {semantic: false});
  });
  byId("reset-inputs").addEventListener("click", () => {
    if (!example()) return;
    commit((data) => {
      const defaults = example().inputs;
      data.inputs = Object.fromEntries(Object.entries(data.document.inputs).map(([name, sort]) =>
        [name, own(defaults, name) ? clone(defaults[name]) : defaultValue(sort)]));
    });
  });
  byId("explore-tab").addEventListener("click", () => setLens("explore"));
  byId("inspect-tab").addEventListener("click", () => setLens("inspect"));
  byId("mobile-blocks").addEventListener("click", () => {
    const library = document.querySelector(".library");
    const open = library.classList.toggle("open");
    byId("mobile-blocks").setAttribute("aria-expanded", String(open));
    if (open) byId("palette-search").focus();
  });
  byId("save").addEventListener("click", saveWorkspace);
  byId("load").addEventListener("click", () => byId("open-file").click());
  byId("open-file").addEventListener("change", (event) => openWorkspace(event.target.files[0]));
  byId("import-box").addEventListener("click", () => byId("open-box-file").click());
  byId("open-box-file").addEventListener("change", (event) => importBoxFile(event.target.files[0]));
  window.addEventListener("resize", () => {
    if (session) drawGraph();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && wireSource) {
      wireSource = null;
      showNotice("");
      drawGraph();
      return;
    }
    if (event.target instanceof Element && event.target.closest("input, textarea, select, dialog, [contenteditable]")) return;
    if (event.key === "Escape" && selectionMode) {
      selectionMode = false;
      groupMembers = new Set();
      drawGraph();
      byId("group-mode").focus();
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
      event.preventDefault();
      travel(event.shiftKey ? "redo" : "undo");
    }
  });
}

async function initialize() {
  try {
    bootstrap = await api("bootstrap");
    if (!examples().length) throw new Error("The local kernel did not provide starter diagrams.");
    const blankOption = element("option", "Workspace");
    blankOption.value = "";
    blankOption.hidden = true;
    byId("example-select").append(blankOption);
    for (const item of examples()) {
      const option = element("option", item.label);
      option.value = item.id;
      byId("example-select").append(option);
    }
    session = exampleSession(examples()[0]);
    try {
      const storedBoxes = JSON.parse(localStorage.getItem(libraryKey) || "[]");
      if (Array.isArray(storedBoxes)) {
        boxLibrary = storedBoxes.filter((item) => typeof item?.label === "string" &&
          item.bundle?.kind === "mathloom-box-library" && dataRecord(item.bundle.root) && Array.isArray(item.bundle.definitions));
      }
      const saved = JSON.parse(localStorage.getItem(storageKey) || "null");
      if (saved?.kind === "mathloom-workbench" && saved.version === version && hasDraftShape(saved.document)) {
        session = restoreWorkspace(saved, saved.document);
      }
    } catch {
      // An unreadable browser snapshot does not prevent opening a file or starter.
    }
    attachControls();
    draw();
    scheduleRun();
  } catch (error) {
    byId("diagram-title").textContent = "Local kernel unavailable";
    byId("diagram-subtitle").textContent = "Start the Mathloom workbench server and reload this page.";
    byId("run-state").textContent = "Disconnected";
    byId("run").disabled = true;
    showNotice(error.message, "error");
  }
}

initialize();
