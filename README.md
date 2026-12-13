# ee-calcs

EE calculators, as a Python package.

On the web: [pi and T pad attenuators](https://charlieh0tel.github.io/ee-calcs/pads.html),
running this package in the browser.

| Module | What |
|---|---|
| `can_timing` | CAN FD bit timings for a clock and bit rates |
| `pads` | pi and T pad attenuators from standard resistors: loss, match, tolerance, dissipation |
| `resistors` | nearest E3 to E192 resistor values |
| `regress` | ordinary and robust linear regression |

```sh
uv run can_timing --clock_rate 80e6
uv run pads --db 3 6 10 --series E24 E96 --topology pi tee --power 2
```

`web/` holds the pages; `web/build.sh` assembles them in `_site`.

`notebooks/` holds Colab notebooks (thermistor buffering), outside the
package.

Checks: `uv run ruff format`, `uv run ruff check`, `uv run mypy`,
`uv run pytest`.
