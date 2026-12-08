"use strict";
const $ = (id) => document.getElementById(id);
const SVGNS = "http://www.w3.org/2000/svg";
const LABEL = { ucs: "Uniform Cost Search", greedy: "Greedy Best-First", astar: "A* Search" };
const state = { graph: null, params: null, result: null, timer: null };

function mapParams() {
  return {
    size: parseInt($("size").value, 10),
    density: $("density").value,
    cost_dist: $("cost_dist").value,
    variation: parseFloat($("variation").value),
    seed: parseInt($("seed").value, 10),
    barrier: $("barrier").value,
  };
}

async function api(path, body) {
  const res = await fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

function setError(msg) { $("error").textContent = msg || ""; }

async function busy(fn) {
  const buttons = document.querySelectorAll("button");
  buttons.forEach((b) => (b.disabled = true));
  setError("");
  try { await fn(); } catch (e) { setError(e.message); }
  finally { buttons.forEach((b) => (b.disabled = false)); }
}

// ------------------------------------------------------------------ map
async function generate() {
  const params = mapParams();
  const g = await api("/api/generate", { ...params, distance: $("distance").value });
  state.graph = g; state.params = params; state.result = null;
  fillSelect($("start"), g); fillSelect($("goal"), g);
  $("start").value = g.suggested.start; $("goal").value = g.suggested.goal;
  const s = g.stats;
  $("mapStats").textContent = `${s.num_nodes} nodes · ${s.num_edges} walkways · avg degree ${s.average_degree} · ` +
    `${s.components} component${s.components > 1 ? "s" : ""} · map id ${s.fingerprint}`;
  $("mapTitle").textContent = `Campus graph (seed ${params.seed}, ${params.density} density, ${params.cost_dist} costs)`;
  clearResults();
  draw($("map"), g, null, { big: true });
}

function fillSelect(sel, g) {
  sel.innerHTML = "";
  for (const n of g.nodes) {
    const o = document.createElement("option");
    o.value = n.id; o.textContent = `${n.id} · ${n.name}`;
    sel.appendChild(o);
  }
}

async function ensureMap() {
  if (!state.graph || JSON.stringify(mapParams()) !== JSON.stringify(state.params)) await generate();
}

async function pickPair() {
  await ensureMap();
  const r = await api("/api/endpoints", { ...state.params, distance: $("distance").value,
    query_seed: Math.floor(Math.random() * 1e6) });
  $("start").value = r.start; $("goal").value = r.goal;
  clearResults(); draw($("map"), state.graph, null, { big: true });
}

function query() {
  return { ...state.params, start: parseInt($("start").value, 10), goal: parseInt($("goal").value, 10),
    heuristic: $("heuristic").value };
}

// --------------------------------------------------------------- search
async function runSearch() {
  await ensureMap();
  const r = await api("/api/search", { ...query(), algorithm: $("algorithm").value });
  state.result = r;
  renderCards(r);
  draw($("map"), state.graph, r, { big: true, animate: $("animate").checked });
}

async function compareAll() {
  await ensureMap();
  const data = await api("/api/compare", query());
  const sec = $("compareSection");
  sec.hidden = false;
  const minis = $("minis"); minis.innerHTML = "";
  const optimal = data.results.ucs.success ? data.results.ucs.cost : null;
  const tbody = document.querySelector("#compareTable tbody"); tbody.innerHTML = "";
  for (const alg of ["ucs", "greedy", "astar"]) {
    const r = data.results[alg];
    const div = document.createElement("div"); div.className = "mini"; div.dataset.testid = `mini-${alg}`;
    div.innerHTML = `<h3 style="color:var(--${alg})">${LABEL[alg]}</h3>`;
    const svg = document.createElementNS(SVGNS, "svg"); div.appendChild(svg);
    const meta = document.createElement("div"); meta.className = "meta";
    meta.textContent = r.success ? `cost ${r.cost.toFixed(2)} min · ${r.nodes_explored} explored` : `no path · ${r.nodes_explored} explored`;
    div.appendChild(meta); minis.appendChild(div);
    draw(svg, state.graph, r, { big: false });
    const gap = r.success && optimal !== null ? r.cost - optimal : null;
    const tr = document.createElement("tr");
    tr.innerHTML = `<td><b style="color:var(--${alg})">${LABEL[alg]}</b></td><td>${r.heuristic}</td>
      <td class="${r.success ? "ok" : "bad"}">${r.success ? "Path found" : "No path"}</td>
      <td>${r.success ? r.cost.toFixed(3) : "—"}</td>
      <td>${gap === null ? "—" : gap < 1e-9 ? "optimal" : `+${gap.toFixed(3)} (+${(100 * gap / optimal).toFixed(1)}%)`}</td>
      <td>${r.nodes_explored}</td><td>${r.nodes_generated}</td><td>${r.runtime_ms.toFixed(3)}</td>
      <td class="${r.path_valid ? "ok" : "bad"}">${r.path_valid ? "yes" : "NO"}</td>`;
    tbody.appendChild(tr);
  }
  const s = data.summary;
  $("compareSummary").textContent = data.results.ucs.success
    ? `A* ${s.astar_matches_ucs ? "matched" : "did NOT match"} the optimal UCS cost and explored ` +
      `${s.astar_expansion_reduction_pct}% fewer nodes. Greedy explored ${s.greedy_expansion_reduction_pct}% fewer nodes than UCS ` +
      `but its route cost ${s.greedy_cost_penalty_pct}% more. (Heuristic: ${s.heuristic}; map id ${s.fingerprint})`
    : `No route exists between these nodes: all three algorithms report failure after exhausting the reachable component.`;
  // main map shows the currently selected algorithm's result from the comparison
  state.result = data.results[$("algorithm").value];
  renderCards(state.result);
  draw($("map"), state.graph, state.result, { big: true });
  sec.scrollIntoView({ behavior: "smooth", block: "start" });
}

function clearResults() {
  state.result = null;
  $("resultCards").innerHTML = `<div class="card wide"><div class="k">Status</div><div class="v">Not run yet</div></div>`;
  $("pathList").innerHTML = "";
  $("compareSection").hidden = true;
}

function card(k, v, cls = "", wide = false) {
  return `<div class="card${wide ? " wide" : ""}"><div class="k">${k}</div><div class="v ${cls}">${v}</div></div>`;
}

function renderCards(r) {
  $("resultCards").innerHTML =
    card("Algorithm", `${LABEL[r.algorithm]}<br><small>heuristic: ${r.heuristic} (×${r.heuristic_weight})</small>`, "", true) +
    card("Status", r.success ? "Success" : "Failure: no path", r.success ? "ok" : "bad", true) +
    card("Path cost (min)", r.success ? r.cost.toFixed(3) : "—") +
    card("Nodes explored", r.nodes_explored) +
    card("Runtime (ms)", `${r.runtime_ms.toFixed(3)}<br><small>median of ${r.runtime_repeats}</small>`) +
    card("Path edges", r.success ? r.path_edges : "—") +
    card("Nodes generated", r.nodes_generated) +
    card("Path valid", r.path_valid ? "yes" : "NO", r.path_valid ? "ok" : "bad");
  $("pathList").innerHTML = r.path_names.map((n, i) => `<li>${r.path[i]} · ${n}</li>`).join("");
}

// ------------------------------------------------------------------ draw
function el(name, attrs, parent) {
  const e = document.createElementNS(SVGNS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}

function draw(svg, g, result, opts) {
  if (opts.big && state.timer) { clearInterval(state.timer); state.timer = null; }
  svg.innerHTML = "";
  const side = g.params.side_m, pad = side * 0.04;
  svg.setAttribute("viewBox", `${-pad} ${-pad} ${side + 2 * pad} ${side + 2 * pad}`);
  const r = Math.max(side / Math.sqrt(g.nodes.length) / 7, side / 260);
  const byId = g.nodes;
  const edgeLayer = el("g", {}, svg);
  for (const e of g.edges) {
    const a = byId[e.a], b = byId[e.b];
    const ln = el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: "edge", "stroke-width": r * 0.35 }, edgeLayer);
    el("title", {}, ln).textContent = `${e.a}–${e.b}: ${e.cost.toFixed(3)} min (${e.length} m)`;
  }
  if (g.params.wall_x !== null && g.params.wall_x !== undefined) {
    const yEnd = g.params.barrier === "wall" ? g.params.gap_from_y : side;
    el("line", { x1: g.params.wall_x, y1: 0, x2: g.params.wall_x, y2: yEnd, class: "wall", "stroke-width": r * 0.8 }, svg);
  }
  const pathLayer = el("g", {}, svg);
  const nodeLayer = el("g", {}, svg);
  const start = parseInt($("start").value, 10), goal = parseInt($("goal").value, 10);
  const shapes = [];
  for (const n of g.nodes) {
    let shape;
    if (n.kind === "building") shape = el("rect", { x: n.x - r, y: n.y - r, width: 2 * r, height: 2 * r, class: "node building" }, nodeLayer);
    else shape = el("circle", { cx: n.x, cy: n.y, r: r * 0.75, class: "node" }, nodeLayer);
    el("title", {}, shape).textContent = `${n.id} · ${n.name}`;
    shapes[n.id] = shape;
    if (opts.big) {
      const hit = el("circle", { cx: n.x, cy: n.y, r: r * 1.8, class: "hit" }, nodeLayer);
      el("title", {}, hit).textContent = `${n.id} · ${n.name}`;
      hit.addEventListener("click", () => onNodeClick(n.id));
    }
  }
  const mark = (id, cls) => {
    const n = byId[id];
    el("circle", { cx: n.x, cy: n.y, r: r * 1.6, class: `node ${cls}`, stroke: "#fff", "stroke-width": r * 0.3 }, nodeLayer);
  };
  const finish = () => {
    if (result && result.success && result.path.length > 1) {
      const pts = result.path.map((id) => `${byId[id].x},${byId[id].y}`).join(" ");
      el("polyline", { points: pts, class: "pathline", "stroke-width": r * 1.1 }, pathLayer);
    }
  };
  mark(start, "start"); mark(goal, "goal");
  if (!result) return;
  const order = result.explored_order || [];
  const paint = (id) => { if (id !== start && id !== goal) shapes[id].classList.add("explored"); };
  if (opts.animate && opts.big && order.length) {
    let i = 0; const step = Math.max(1, Math.ceil(order.length / 90));
    state.timer = setInterval(() => {
      for (let k = 0; k < step && i < order.length; k++, i++) paint(order[i]);
      if (i >= order.length) { clearInterval(state.timer); state.timer = null; finish(); }
    }, 25);
  } else {
    order.forEach(paint); finish();
  }
}

function onNodeClick(id) {
  const mode = document.querySelector("input[name=clickmode]:checked").value;
  $(mode).value = id;
  if (mode === "start") document.querySelector("input[name=clickmode][value=goal]").checked = true;
  else document.querySelector("input[name=clickmode][value=start]").checked = true;
  clearResults();
  draw($("map"), state.graph, null, { big: true });
}

// --------------------------------------------------------------- wiring
$("generate").addEventListener("click", () => busy(generate));
$("run").addEventListener("click", () => busy(runSearch));
$("compare").addEventListener("click", () => busy(compareAll));
$("pickPair").addEventListener("click", () => busy(pickPair));
$("randomSeed").addEventListener("click", () => { $("seed").value = Math.floor(Math.random() * 100000); });
for (const id of ["start", "goal"]) {
  $(id).addEventListener("change", () => { clearResults(); draw($("map"), state.graph, null, { big: true }); });
}
busy(generate);
