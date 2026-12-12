# ee-calcs

EE calculators, as a Python package.

| Module | What |
|---|---|
| `can_timing` | CAN FD bit timings for a clock and bit rates |
| `pi_pad` | pi-pad attenuators from standard resistors: loss, match, tolerance, dissipation |
| `resistors` | nearest E3 to E192 resistor values |
| `regress` | ordinary and robust linear regression |

```sh
uv run can_timing --clock_rate 80e6
uv run pi_pad --db 3 6 10 --series E24 E96 --tolerance 1 --power 2
```

`notebooks/` holds Colab notebooks (thermistor buffering), outside the
package.

Checks: `uv run ruff format`, `uv run ruff check`, `uv run mypy`,
`uv run pytest`.
