# EE calcs by charlieh0tel@

Electrical engineering calculators and instrument tools,
split out of [ee_stuff](https://github.com/charlieh0tel/ee_stuff) with
history.

| Path | What |
|---|---|
| `calculators/` | design calculators (CAN bit timing, pi pads, thermistors, ...) |
| `tools/` | instrument tools |

Each script is standalone: it carries its own [PEP 723](https://peps.python.org/pep-0723/)
dependency header and runs as `uv run --script SCRIPT`.  `pyproject.toml`
only pins the dev tooling (ruff).

The derivations (`math/`) stay in ee_stuff, which publishes their PDFs at
https://charlieh0tel.github.io/ee_stuff/.
