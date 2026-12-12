// Runs ee_calcs.pi_pad in the browser: Pyodide and numpy from the CDN, the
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

from ee_calcs import pi_pad


def _db(value):
    return None if math.isinf(value) else value


def run(params):
    p = json.loads(params)
    tables = []
    for db in p["db"]:
        rows = pi_pad.table(
            p["z0"],
            db,
            p["series"],
            tolerance_fraction=p["tol"],
            min_return_loss_db=p["rl"],
            watts_in=p["power"],
            parallel=p["parallel"],
        )
        tables.append({
            "db": db,
            "rows": [
                {
                    "label": row.label,
                    "meets_spec": row.meets_spec,
                    "shunt": str(row.pad.shunt),
                    "series": str(row.pad.series),
                    "shunt_ohms": row.pad.shunt.ohms,
                    "series_ohms": row.pad.series.ohms,
                    "il": row.nominal.insertion_loss_db,
                    "il_range": list(row.tolerance.insertion_loss_db),
                    "rl": _db(row.nominal.return_loss_db),
                    "rl_worst": _db(row.tolerance.return_loss_db),
                    "pd": [
                        list(row.dissipation.shunt_in),
                        list(row.dissipation.series),
                        list(row.dissipation.shunt_out),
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
  for (const name of ["db", "z0", "tol", "rl", "power", "rating"]) {
    if (q.has(name)) form.elements[name].value = q.get(name);
  }
  form.elements.parallel.checked = q.get("parallel") === "1";
  return q.has("series") ? q.get("series").split(",") : DEFAULT_SERIES;
}

function writeUrl() {
  const q = new URLSearchParams();
  for (const name of ["db", "z0", "tol", "rl", "power", "rating"]) {
    q.set(name, form.elements[name].value.trim());
  }
  q.set("series", checkedSeries().join(","));
  if (form.elements.parallel.checked) q.set("parallel", "1");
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
    power: number("power", (v) => v > 0, "The power in must be positive."),
    rating: number("rating", (v) => v > 0, "The part rating must be positive."),
    parallel: form.elements.parallel.checked,
  };
}

function ohms(value, exact) {
  if (!exact) return value;
  for (const [scale, suffix] of [[1e6, "M"], [1e3, "k"]]) {
    if (value >= scale) return `${(value / scale).toPrecision(4)}${suffix}`;
  }
  return value.toPrecision(4);
}

function cell(row, text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  row.append(td);
  return td;
}

function rlText(value) {
  return value === null ? "\u221e" : value.toFixed(1);
}

function render(tables, spec, limit) {
  results.replaceChildren();
  for (const { db, rows } of tables) {
    const section = document.createElement("section");
    section.className = "pad";
    const h2 = document.createElement("h2");
    h2.textContent = `${db} dB`;
    const table = document.createElement("table");
    table.innerHTML = `
      <col><colgroup span="2"></colgroup><colgroup span="2"></colgroup>
      <colgroup span="2"></colgroup><colgroup span="3"></colgroup>
      <thead>
        <tr><th rowspan="2"></th><th colspan="2">Resistors, &Omega;</th>
          <th colspan="2">IL, dB</th><th colspan="2">RL, dB</th>
          <th colspan="3">Pd, W</th></tr>
        <tr><th>shunt</th><th>series</th><th>nominal</th><th>range</th>
          <th>nominal</th><th>worst</th><th>shunt in</th><th>series</th>
          <th>shunt out</th></tr>
      </thead>`;
    const body = document.createElement("tbody");
    for (const r of rows) {
      const exact = r.label === "ideal";
      const tr = document.createElement("tr");
      if (exact) tr.className = "ideal";
      if (!r.meets_spec) tr.className = "miss";
      const label = cell(tr, r.label, "label");
      if (!r.meets_spec) {
        const tag = document.createElement("span");
        tag.className = "miss-tag";
        tag.textContent = "!";
        tag.title = "No pad from this series meets the return loss spec.";
        label.append(tag);
      }
      cell(tr, exact ? ohms(r.shunt_ohms, true) : r.shunt, "num");
      cell(tr, exact ? ohms(r.series_ohms, true) : r.series, "num");
      cell(tr, r.il.toFixed(3), "num");
      cell(tr, `${r.il_range[0].toFixed(3)} to ${r.il_range[1].toFixed(3)}`, "num");
      cell(tr, rlText(r.rl), "num");
      const worst = cell(tr, rlText(r.rl_worst), "num");
      if (r.rl_worst !== null && r.rl_worst < spec) worst.classList.add("bad");
      for (const parts of r.pd) {
        const td = cell(tr, "", "num");
        parts.forEach((watts, i) => {
          if (i) td.append(" + ");
          const span = document.createElement("span");
          span.textContent = watts.toPrecision(3);
          if (watts > limit) {
            span.className = "bad";
            span.title = "Over the part rating.";
          }
          td.append(span);
        });
      }
      body.append(tr);
    }
    table.append(body);
    const wrap = document.createElement("div");
    wrap.className = "scroll";
    wrap.append(table);
    section.append(h2, wrap);
    results.append(section);
  }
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
      return;
    }
    writeUrl();
    status.textContent = "Designing\u2026";
    status.className = "";
    // Let the status paint before the (blocking) Python call.
    requestAnimationFrame(() =>
      setTimeout(() => {
        try {
          render(JSON.parse(run(JSON.stringify(p))), p.rl, p.rating);
          status.textContent = "";
        } catch (error) {
          status.textContent = String(error.message).trim().split("\n").pop();
          status.className = "error";
        }
      }),
    );
  }, 200);
}

async function start() {
  seriesBoxes(readUrl());
  form.addEventListener("input", update);
  form.addEventListener("submit", (event) => event.preventDefault());
  try {
    const { loadPyodide } = await import(`${PYODIDE}pyodide.mjs`);
    const pyodide = await loadPyodide({ indexURL: PYODIDE });
    const named = await fetch("wheel.txt");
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
    update();
  } catch (error) {
    status.textContent = `Could not load Python: ${error.message}`;
    status.className = "error";
  }
}

start();
