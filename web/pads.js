// Runs ee_calcs.pads in the browser: Pyodide and numpy from the CDN, the
// package from the wheel built beside this page (named in wheel.txt).

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const SERIES = ["E3", "E6", "E12", "E24", "E48", "E96", "E192"];
const DEFAULT_SERIES = ["E24", "E96"];
// The design runs on the page's thread; this keeps a long list from hanging it.
const MAX_ATTENUATIONS = 20;

// Rows as plain data; an infinite return loss (a perfect match) is None.
const GLUE = `
import json
import math

from ee_calcs import pads


def _db(value):
    return None if math.isinf(value) else value


def run(params):
    p = json.loads(params)
    tables = []
    for db in p["db"]:
        rows = pads.table(
            p["z0"],
            db,
            p["series"],
            tolerance_fraction=p["tol"],
            min_return_loss_db=p["rl"],
            watts_in=p["power"],
            parallel=p["parallel"],
            topologies=p["topologies"],
            min_pair_improvement_db=p["pair_improvement"],
            max_loss_error_db=(
                math.inf if p["il_error"] is None else p["il_error"]
            ),
        )
        tables.append({
            "db": db,
            "rows": [
                {
                    "label": row.label,
                    "topology": row.pad.topology,
                    "meets_spec": row.meets_spec,
                    "shunt_parts": list(row.pad.shunt.parts),
                    "series_parts": list(row.pad.series.parts),
                    "il": row.nominal.insertion_loss_db,
                    "il_range": list(row.tolerance.insertion_loss_db),
                    "rl": _db(row.nominal.return_loss_db),
                    "rl_worst": _db(row.tolerance.return_loss_db),
                    "pd": [
                        list(row.dissipation.first),
                        list(row.dissipation.middle),
                        list(row.dissipation.last),
                    ],
                }
                for row in rows
            ],
        })
    # allow_nan=False: a NaN or infinity here is a bug; say so, rather than
    # hand JavaScript JSON it cannot parse.
    return json.dumps(tables, allow_nan=False)
`;

const form = document.getElementById("inputs");
const status = document.getElementById("status");
const results = document.getElementById("results");

function seriesBoxes(checked) {
  const box = document.getElementById("series");
  for (const name of SERIES) {
    const label = document.createElement("label");
    label.className = "check";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.name = "series";
    input.value = name;
    input.checked = checked.includes(name);
    label.append(input, ` ${name}`);
    box.append(label);
  }
}

// The form's state, from and to the query string, so a design can be linked.
function readUrl() {
  const q = new URLSearchParams(location.search);
  for (const name of ["db", "z0", "tol", "rl", "ilerr", "power", "rating", "pairgain"]) {
    if (q.has(name)) form.elements[name].value = q.get(name);
  }
  form.elements.parallel.checked = q.get("parallel") === "1";
  if (["pi", "tee", "both"].includes(q.get("topology"))) {
    form.elements.topology.value = q.get("topology");
  }
  return q.has("series") ? q.get("series").split(",") : DEFAULT_SERIES;
}

function writeUrl() {
  const q = new URLSearchParams();
  for (const name of ["db", "z0", "tol", "rl", "ilerr", "power", "rating", "pairgain"]) {
    q.set(name, form.elements[name].value.trim());
  }
  q.set("series", checkedSeries().join(","));
  if (form.elements.parallel.checked) q.set("parallel", "1");
  q.set("topology", form.elements.topology.value);
  history.replaceState(null, "", `?${q}`);
}

function checkedSeries() {
  return [...form.querySelectorAll("input[name=series]:checked")].map((i) => i.value);
}

function number(name, check, message) {
  const text = form.elements[name].value.trim();
  const value = Number(text);
  if (text === "" || !Number.isFinite(value) || !check(value)) throw new Error(message);
  return value;
}

function params() {
  const db = form.elements.db.value.trim().split(/[\s,]+/).filter(Boolean).map(Number);
  if (db.length === 0 || db.some((v) => !Number.isFinite(v) || v <= 0)) {
    throw new Error("Attenuations must be positive numbers, in dB.");
  }
  if (db.length > MAX_ATTENUATIONS) {
    throw new Error(`At most ${MAX_ATTENUATIONS} attenuations at a time.`);
  }
  const series = checkedSeries();
  if (series.length === 0) throw new Error("Pick at least one series.");
  return {
    db,
    series,
    z0: number("z0", (v) => v > 0, "The impedance must be positive."),
    tol: number("tol", (v) => v >= 0 && v < 100, "The tolerance must be from 0 to 100%.") / 100,
    rl: number("rl", () => true, "The return loss spec must be a number."),
    // Blank: no limit.
    il_error:
      form.elements.ilerr.value.trim() === ""
        ? null
        : number("ilerr", (v) => v > 0, "The IL error spec must be positive, or blank."),
    power: number("power", (v) => v > 0, "The power in must be positive."),
    rating: number("rating", (v) => v > 0, "The part rating must be positive."),
    parallel: form.elements.parallel.checked,
    pair_improvement: number("pairgain", (v) => v >= 0, "A pair's needed cut in IL error must be 0 or more."),
    topologies: topologies(),
  };
}

// Engineering notation: 68, 1.5k, 2.2M, to `digits` significant figures.
function ohms(value, digits) {
  const trim = (x) => String(Number(x.toPrecision(digits)));
  for (const [scale, suffix] of [[1e12, "T"], [1e9, "G"], [1e6, "M"], [1e3, "k"]]) {
    if (value >= scale) {
      const scaled = value / scale;
      return scaled < 1000 ? `${trim(scaled)}${suffix}` : value.toExponential(digits - 1);
    }
  }
  return value >= 1e-3 ? trim(value) : value.toExponential(digits - 1);
}

// Ends a line of a cell listing several parts with `symbol`, as "110 ||"
// over "750"; the last line gets a hidden one, so the digits stay aligned.
function separate(line, symbol, last) {
  const tail = document.createElement("span");
  tail.className = last ? "sep hidden" : "sep";
  tail.textContent = ` ${symbol}`;
  if (last) tail.setAttribute("aria-hidden", "true");
  line.append(tail);
}

// Parts in parallel, one to a line, so a pair does not widen the column.
// Parts in parallel stack one per line, aligned at their left.
function position(td, parts, digits) {
  const stack = document.createElement("div");
  stack.className = "stack";
  parts.forEach((part, i) => {
    const line = document.createElement("div");
    line.textContent = ohms(part, digits);
    if (parts.length > 1) separate(line, "||", i === parts.length - 1);
    stack.append(line);
  });
  td.append(stack);
}

// Decimal places for the table's dissipations, a multiple of three, enough
// to give the largest three figures; then the points line up.
function wattsPlaces(tables) {
  const largest = Math.max(...tables.flatMap((t) => t.rows.flatMap((r) => r.pd.flat())));
  let places = 3;
  while (largest * 10 ** places < 100 && places < 12) places += 3;
  return places;
}

function cell(row, text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  row.append(td);
  return td;
}

// Out of spec: shaded, with why in a tooltip and for a screen reader.
function flag(element, why) {
  element.classList.add("bad");
  element.title = why;
  const said = document.createElement("span");
  said.className = "visually-hidden";
  said.textContent = ` (${why})`;
  element.append(said);
}

function topologies() {
  const value = form.elements.topology.value;
  return value === "both" ? ["pi", "tee"] : [value];
}

// Show the schematic of each topology on view.
function showSchematics() {
  const shown = topologies();
  for (const figure of document.querySelectorAll("figure[data-topology]")) {
    figure.hidden = !shown.includes(figure.dataset.topology);
  }
}

const NAMES = { pi: "\u03c0", tee: "T" };
const r = (sub) => `R<sub>${sub}</sub>`;
// Each topology's parts by position, input to output.
const POSITIONS = {
  pi: [r("shunt,in"), r("series"), r("shunt,out")],
  tee: [r("series,in"), r("shunt"), r("series,out")],
};

function rlText(value) {
  return value === null ? "\u221e" : value.toFixed(1);
}

// Signed to three places; an error that rounds to zero is "0.000".
function signed(value) {
  const rounded = Number(value.toFixed(3));
  if (rounded === 0) return "0.000";
  return `${rounded > 0 ? "+" : "\u2212"}${Math.abs(rounded).toFixed(3)}`;
}

function head(shown) {
  // With both topologies, each Pd column names its part in each.
  const pd = [0, 1, 2].map((i) =>
    shown
      .map((t) => (shown.length > 1 ? `${NAMES[t]} ${POSITIONS[t][i]}` : POSITIONS[t][i]))
      .join("<br>"),
  );
  return `
  <col><col><colgroup span="2"></colgroup><colgroup span="3"></colgroup>
  <colgroup span="2"></colgroup><colgroup span="3"></colgroup>
  <thead>
    <tr><th rowspan="2" scope="col"><span class="visually-hidden">Pad</span></th>
      <th rowspan="2" scope="col">spec</th>
      <th colspan="2" scope="colgroup">Resistors, &Omega;</th>
      <th colspan="3" scope="colgroup">IL, dB</th>
      <th colspan="2" scope="colgroup">RL, dB</th>
      <th colspan="3" scope="colgroup">Pd, W</th></tr>
    <tr><th scope="col">${r("shunt")}</th><th scope="col">${r("series")}</th>
      <th scope="col">nominal</th><th scope="col">error</th><th scope="col">range</th>
      <th scope="col">nominal</th><th scope="col">worst</th>
      ${pd.map((name) => `<th scope="col">${name}</th>`).join("")}</tr>
  </thead>`;
}

// Only a table too wide for the page needs its own scroll box.  The table's
// width does not depend on the box, so this settles.
const fit = new ResizeObserver(([{ target: wrap }]) => {
  wrap.classList.toggle("wide", wrap.firstChild.offsetWidth > wrap.clientWidth + 1);
});

function render(tables, p) {
  const { rl: spec, il_error: ilError, rating: limit, z0, topologies: shown } = p;
  const places = wattsPlaces(tables);
  // One table, a row group per attenuation, so the columns line up.
  const table = document.createElement("table");
  const caption = document.createElement("caption");
  caption.className = "visually-hidden";
  caption.textContent = `${shown.map((t) => NAMES[t]).join(" and ")} pads, ${z0} \u03a9`;
  table.append(caption);
  table.insertAdjacentHTML("beforeend", head(shown));
  for (const { db, rows } of tables) {
    const body = document.createElement("tbody");
    const heading = document.createElement("tr");
    heading.className = "group";
    const title = document.createElement("th");
    title.scope = "rowgroup";
    title.colSpan = 12;
    // The heading spans the table, so it is its text that sticks.
    const name = document.createElement("span");
    name.textContent = `${db} dB`;
    title.append(name);
    heading.append(title);
    body.append(heading);
    for (const r of rows) {
      const exact = r.label === "ideal";
      const tr = document.createElement("tr");
      if (exact) tr.classList.add("ideal");
      // A rule between the pi rows and the T rows.
      if (exact && r.topology === "tee" && shown.length > 1) tr.classList.add("second");
      if (!r.meets_spec) tr.classList.add("miss");
      const th = document.createElement("th");
      th.scope = "row";
      th.textContent = shown.length > 1 ? `${NAMES[r.topology]} ${r.label}` : r.label;
      tr.append(th);
      const [low, high] = r.il_range;
      const stray = Math.max(Math.abs(low - db), Math.abs(high - db));
      const ilMiss = ilError !== null && stray > ilError;
      const rlMiss = r.rl_worst !== null && r.rl_worst < spec;
      const verdict = cell(tr, "", "verdict");
      const mark = document.createElement("span");
      mark.setAttribute("aria-hidden", "true");
      mark.textContent = r.meets_spec ? "\u2713" : "\u2717";
      const said = document.createElement("span");
      said.className = "visually-hidden";
      said.textContent = r.meets_spec ? "meets the spec" : "misses the spec";
      verdict.append(mark, said);
      if (!r.meets_spec) {
        verdict.classList.add("bad");
        verdict.title = [rlMiss && "worst RL below the spec", ilMiss && "IL strays past the spec"]
          .filter(Boolean)
          .join("; ");
      }
      const digits = exact ? 4 : 3;
      position(cell(tr, "", "num"), r.shunt_parts, digits);
      position(cell(tr, "", "num"), r.series_parts, digits);
      cell(tr, r.il.toFixed(3), "num");
      cell(tr, signed(r.il - db), "num");
      const range = document.createElement("span");
      range.className = "value";
      range.textContent = `${low.toFixed(3)} to ${high.toFixed(3)}`;
      cell(tr, "", "num").append(range);
      if (ilMiss) flag(range, `strays ${stray.toFixed(3)} dB, past the ${ilError} dB spec`);
      cell(tr, rlText(r.rl), "num");
      const worst = document.createElement("span");
      worst.className = "value";
      worst.textContent = rlText(r.rl_worst);
      cell(tr, "", "num").append(worst);
      if (rlMiss) flag(worst, `below the ${spec} dB spec`);
      for (const parts of r.pd) {
        const td = cell(tr, "", "num");
        parts.forEach((watts, i) => {
          const line = document.createElement("div");
          td.append(line);
          const span = document.createElement("span");
          span.className = "value";
          span.textContent = watts.toFixed(places);
          if (watts > limit) flag(span, `over the ${limit} W rating`);
          line.append(span);
          // Every value keeps room for a "+", so the points line up.
          separate(line, "+", i === parts.length - 1);
        });
      }
      body.append(tr);
    }
    table.append(body);
  }
  const wrap = document.createElement("div");
  wrap.className = "scroll";
  wrap.append(table);
  results.replaceChildren(wrap);
  fit.disconnect();
  fit.observe(wrap);
}

let run = null;
let timer = 0;

function update() {
  clearTimeout(timer);
  timer = setTimeout(() => {
    if (!run) return;
    let p;
    try {
      p = params();
    } catch (error) {
      status.textContent = error.message;
      status.className = "error";
      results.classList.add("stale");
      return;
    }
    writeUrl();
    status.textContent = "Designing\u2026";
    status.className = "";
    results.classList.add("stale");
    // Let the status paint before the (blocking) Python call.
    requestAnimationFrame(() =>
      setTimeout(() => {
        try {
          render(JSON.parse(run(JSON.stringify(p))), p);
          status.textContent = "";
          results.classList.remove("stale");
        } catch (error) {
          status.textContent = String(error.message).trim().split("\n").pop();
          status.className = "error";
        }
      }),
    );
  }, 200);
}

// The inputs wait for Python; a pair's needed cut waits for pairs.
function enable(on) {
  for (const element of form.elements) element.disabled = !on;
  if (on) form.elements.pairgain.disabled = !form.elements.parallel.checked;
}

async function start() {
  seriesBoxes(readUrl());
  enable(false);
  showSchematics();
  form.addEventListener("input", update);
  form.addEventListener("change", showSchematics);
  form.elements.parallel.addEventListener("change", () => {
    form.elements.pairgain.disabled = !form.elements.parallel.checked;
  });
  form.addEventListener("submit", (event) => event.preventDefault());
  try {
    const { loadPyodide } = await import(`${PYODIDE}pyodide.mjs`);
    const pyodide = await loadPyodide({ indexURL: PYODIDE });
    const named = await fetch("wheel.txt", { cache: "no-cache" });
    if (!named.ok) throw new Error(`wheel.txt: ${named.status}`);
    const wheel = (await named.text()).trim();
    const [, archive] = await Promise.all([
      pyodide.loadPackage("numpy"),
      fetch(wheel).then((response) => {
        if (!response.ok) throw new Error(`${wheel}: ${response.status}`);
        return response.arrayBuffer();
      }),
    ]);
    pyodide.unpackArchive(archive, "wheel");
    pyodide.runPython(GLUE);
    run = pyodide.globals.get("run");
    enable(true);
    update();
  } catch (error) {
    status.textContent = `Could not load Python: ${error.message}`;
    status.className = "error";
  }
}

start();
