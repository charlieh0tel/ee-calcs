"""Pi-pad attenuators, as built from standard resistors.

          series
  o---+--/\\/\\/--+---o
      |          |
    shunt      shunt
      |          |
  o---+----------+---o

A pad is judged as built, between a source and a load of the system
impedance `z0`:

- insertion loss, against connecting the source straight to the load;
- return loss, the worse of the two ports;
- both again at every corner of the resistors' tolerance, each part at its
  low or high limit independently (insertion loss and the port impedances are
  monotonic in each resistance, so the corners bound them);
- the power each part dissipates, for a given power into the pad.

`design` picks standard values for a spec: among a few values either side of
each ideal resistance (and, optionally, pairs of values in parallel), the pad
whose worst-case return loss meets the spec with the least worst-case
attenuation error.

    uv run pi_pad --db 3 6 10 --series E24 E96 --tolerance 1 --power 2
"""

import argparse
import itertools
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from ee_calcs import resistors

# An ABCD (transmission) matrix, (A, B, C, D), of a resistive two-port.
_Abcd = tuple[float, float, float, float]

# Candidate standard values on each side of an ideal resistance.
_NEIGHBORS = 2
# Parallel pairs kept per position, the closest to the ideal resistance.
_PAIRS = 6


def K(amplitude_db: float) -> float:
    """The voltage ratio of an attenuation in dB."""
    return float(10.0 ** (amplitude_db / 20.0))


def R_shunt(z0: float, K: float) -> float:
    return z0 * (K + 1.0) / (K - 1.0)


def R_series(z0: float, K: float) -> float:
    return (z0 / 2.0) * (K - 1.0 / K)


@dataclass(frozen=True)
class Position:
    """One resistor of the pad: a part, or parts in parallel (ohms)."""

    parts: tuple[float, ...]

    @property
    def ohms(self) -> float:
        return 1.0 / sum(1.0 / part for part in self.parts)

    def __str__(self) -> str:
        return " || ".join(format_ohms(part) for part in self.parts)


@dataclass(frozen=True)
class Pad:
    """A symmetric pi pad; both shunt positions are built alike."""

    shunt: Position
    series: Position


@dataclass(frozen=True)
class Performance:
    """A pad between a source and a load of the system impedance."""

    insertion_loss_db: float
    # The worse of the two ports; infinite for a perfect match.
    return_loss_db: float


@dataclass(frozen=True)
class Tolerance:
    """A pad's performance over the corners of its parts' tolerance."""

    insertion_loss_db: tuple[float, float]  # (least, most)
    return_loss_db: float  # the worst


@dataclass(frozen=True)
class Dissipation:
    """Watts in each part, for a given power into the pad."""

    shunt_in: tuple[float, ...]
    series: tuple[float, ...]
    shunt_out: tuple[float, ...]


@dataclass(frozen=True)
class Design:
    """A pad picked for a spec, with how it does."""

    pad: Pad
    nominal: Performance
    tolerance: Tolerance
    # Whether the worst-case return loss meets the spec; when no candidate
    # does, the design is the candidate with the best worst-case return loss.
    meets_spec: bool


def format_ohms(ohms: float) -> str:
    """68, 1.5k, 2.2M: three significant figures, SI prefix."""
    for scale, suffix in ((1e6, "M"), (1e3, "k")):
        if ohms >= scale:
            return f"{ohms / scale:.3g}{suffix}"
    return f"{ohms:.3g}"


def ideal(z0: float, amplitude_db: float) -> Pad:
    """The exact pad for an attenuation in a system impedance."""
    if not (math.isfinite(z0) and z0 > 0):
        raise ValueError(f"an impedance must be positive, not {z0} ohm")
    if not (math.isfinite(amplitude_db) and amplitude_db > 0):
        raise ValueError(f"a pad's attenuation must be positive, not {amplitude_db} dB")
    # R_shunt and R_series with K - 1 from expm1, which keeps its precision
    # for a small attenuation, where K - 1 itself would round to 0.
    try:
        k_less_1 = math.expm1(amplitude_db * math.log(10.0) / 20.0)
    except OverflowError:
        raise ValueError(f"{amplitude_db} dB is too large an attenuation") from None
    shunt = z0 * (k_less_1 + 2.0) / k_less_1
    series = (z0 / 2.0) * k_less_1 * (k_less_1 + 2.0) / (k_less_1 + 1.0)
    if not (math.isfinite(shunt) and math.isfinite(series) and series > 0):
        raise ValueError(f"no pad for {amplitude_db} dB in {z0} ohm: out of range")
    return Pad(Position((shunt,)), Position((series,)))


def _shunt(ohms: float) -> _Abcd:
    return (1.0, 0.0, 1.0 / ohms, 1.0)


def _series(ohms: float) -> _Abcd:
    return (1.0, ohms, 0.0, 1.0)


def _cascade(first: _Abcd, second: _Abcd) -> _Abcd:
    a1, b1, c1, d1 = first
    a2, b2, c2, d2 = second
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
    )


def _abcd(shunt_in: float, series: float, shunt_out: float) -> _Abcd:
    return _cascade(_cascade(_shunt(shunt_in), _series(series)), _shunt(shunt_out))


# A reflection this small (200 dB of return loss) is rounding error: a match.
_PERFECT = 1e-10


def _return_loss_db(z: float, z0: float) -> float:
    reflection = abs((z - z0) / (z + z0))
    return math.inf if reflection < _PERFECT else -20.0 * math.log10(reflection)


def _performance(
    shunt_in: float, series: float, shunt_out: float, z0: float
) -> Performance:
    a, b, c, d = _abcd(shunt_in, series, shunt_out)
    insertion_loss_db = 20.0 * math.log10((a + b / z0 + c * z0 + d) / 2.0)
    z_in = (a * z0 + b) / (c * z0 + d)
    z_out = (d * z0 + b) / (c * z0 + a)
    return Performance(
        insertion_loss_db,
        min(_return_loss_db(z_in, z0), _return_loss_db(z_out, z0)),
    )


def performance(pad: Pad, z0: float) -> Performance:
    """The pad at its nominal values."""
    return _performance(pad.shunt.ohms, pad.series.ohms, pad.shunt.ohms, z0)


def _corners(position: Position, fraction: float) -> Iterable[float]:
    """The position's resistance with each part at its low or high limit."""
    limits = [(part * (1 - fraction), part * (1 + fraction)) for part in position.parts]
    for parts in itertools.product(*limits):
        yield 1.0 / sum(1.0 / part for part in parts)


def tolerance(pad: Pad, z0: float, fraction: float) -> Tolerance:
    """The pad over every corner of its parts' tolerance (0.01 is 1%)."""
    if not 0 <= fraction < 1:
        raise ValueError(f"a tolerance must be from 0 to 1, not {fraction}")
    results = [
        _performance(shunt_in, series, shunt_out, z0)
        for shunt_in in _corners(pad.shunt, fraction)
        for series in _corners(pad.series, fraction)
        for shunt_out in _corners(pad.shunt, fraction)
    ]
    losses = [result.insertion_loss_db for result in results]
    return Tolerance(
        (min(losses), max(losses)),
        min(result.return_loss_db for result in results),
    )


def dissipation(pad: Pad, z0: float, watts_in: float) -> Dissipation:
    """Watts in each part, at nominal values, for `watts_in` into the pad."""
    if not (math.isfinite(watts_in) and watts_in > 0):
        raise ValueError(f"the power in must be positive, not {watts_in} W")
    shunt, series = pad.shunt.ohms, pad.series.ohms
    a, b, c, d = _abcd(shunt, series, shunt)
    z_in = (a * z0 + b) / (c * z0 + d)
    # V_in squared is watts_in * z_in; each part's power is that times the
    # square of its voltage relative to V_in, over its resistance.  Kept as
    # products of ratios, so a large power does not overflow on the way.
    # V1 = A V2 + B I2, with I2 = V2 / z0 into the load.
    gain = 1.0 / (a + b / z0)
    return Dissipation(
        tuple(watts_in * (z_in / part) for part in pad.shunt.parts),
        # Parallel parts share the series voltage.
        tuple(
            watts_in * (z_in / part) * (1.0 - gain) ** 2 for part in pad.series.parts
        ),
        tuple(watts_in * (z_in / part) * gain**2 for part in pad.shunt.parts),
    )


def _candidates(ohms: float, series: str, parallel: bool) -> list[Position]:
    """Standard values either side of `ohms`; and, if `parallel`, the pairs
    of standard values whose parallel resistance is closest to it."""
    singles = [
        Position((value,)) for value in resistors.neighbors(ohms, series, _NEIGHBORS)
    ]
    if not parallel:
        return singles
    pairs = set()
    # For an exact pair the smaller part is from `ohms` to twice it, and the
    # larger is then 1 / (1/ohms - 1/smaller).  The first value above twice
    # `ohms` is tried too: in a sparse series there may be none in between,
    # and two of it in parallel can still come close (E3: 2.2 || 2.2 for 1.05).
    beyond = resistors.neighbors(2.0 * ohms, series, 1)[-1]
    for smaller in resistors.values_between(ohms, beyond, series):
        if smaller == ohms:
            continue
        exact = 1.0 / (1.0 / ohms - 1.0 / smaller)
        for larger in resistors.neighbors(exact, series, 1):
            if larger >= smaller:
                pairs.add(Position((smaller, larger)))
    closest = sorted(pairs, key=lambda pair: abs(pair.ohms - ohms))[:_PAIRS]
    return singles + closest


def design(
    z0: float,
    amplitude_db: float,
    series: str,
    *,
    tolerance_fraction: float,
    min_return_loss_db: float,
    parallel: bool = False,
) -> Design:
    """The best pad from `series` values for a spec; see the module."""
    if math.isnan(min_return_loss_db):
        raise ValueError("the return loss spec must be a number, not NaN")
    exact = ideal(z0, amplitude_db)
    best: tuple[tuple[float, float, int], Design] | None = None
    for shunt, series_position in itertools.product(
        _candidates(exact.shunt.ohms, series, parallel),
        _candidates(exact.series.ohms, series, parallel),
    ):
        pad = Pad(shunt, series_position)
        corners = tolerance(pad, z0, tolerance_fraction)
        meets_spec = corners.return_loss_db >= min_return_loss_db
        worst_error = max(
            abs(loss - amplitude_db) for loss in corners.insertion_loss_db
        )
        parts = len(shunt.parts) * 2 + len(series_position.parts)
        # Meeting the spec first; then the least worst-case attenuation error,
        # or, short of the spec, the best return loss; then the fewest parts.
        rank = (
            (0.0, worst_error, parts)
            if meets_spec
            else (1.0, -corners.return_loss_db, parts)
        )
        if best is None or rank < best[0]:
            best = (rank, Design(pad, performance(pad, z0), corners, meets_spec))
    assert best is not None
    return best[1]


@dataclass(frozen=True)
class Row:
    """One pad of a table: the ideal pad, or the design from one series."""

    # "ideal", or the series' name.
    label: str
    pad: Pad
    # Whether the worst-case return loss meets the spec.  A design misses it
    # only when no candidate from its series meets it; the ideal pad misses
    # it when the tolerance is too loose for any pad.
    meets_spec: bool
    nominal: Performance
    tolerance: Tolerance
    dissipation: Dissipation


def table(
    z0: float,
    amplitude_db: float,
    series: Sequence[str],
    *,
    tolerance_fraction: float,
    min_return_loss_db: float,
    watts_in: float,
    parallel: bool = False,
) -> list[Row]:
    """The ideal pad for an attenuation, then the design from each series."""
    pads = [("ideal", ideal(z0, amplitude_db))]
    for name in series:
        chosen = design(
            z0,
            amplitude_db,
            name,
            tolerance_fraction=tolerance_fraction,
            min_return_loss_db=min_return_loss_db,
            parallel=parallel,
        )
        pads.append((name, chosen.pad))
    rows = []
    for label, pad in pads:
        corners = tolerance(pad, z0, tolerance_fraction)
        rows.append(
            Row(
                label,
                pad,
                corners.return_loss_db >= min_return_loss_db,
                performance(pad, z0),
                corners,
                dissipation(pad, z0, watts_in),
            )
        )
    return rows


def _format_row(row: Row) -> list[str]:
    label = row.label if row.meets_spec else f"{row.label}!"
    low, high = row.tolerance.insertion_loss_db
    watts = row.dissipation

    def power(parts: tuple[float, ...]) -> str:
        return "+".join(f"{part:.3g}" for part in parts)

    first = (
        f"  {label:6s} shunt {row.pad.shunt!s:12s} series {row.pad.series!s:12s}"
        f" IL {row.nominal.insertion_loss_db:6.3f} dB ({low:.3f} to {high:.3f})"
        f"  RL {row.nominal.return_loss_db:5.1f} dB"
        f" (worst {row.tolerance.return_loss_db:.1f})"
    )
    second = (
        f"        Pd W: shunt in {power(watts.shunt_in)},"
        f" series {power(watts.series)}, shunt out {power(watts.shunt_out)}"
    )
    return [first, second]


def _print_table(
    z0: float,
    pad_dbs: Sequence[float],
    series: Sequence[str],
    *,
    tolerance_fraction: float,
    min_return_loss_db: float,
    watts_in: float,
    parallel: bool,
) -> None:
    print(
        f"{z0:g} ohm; parts +/-{tolerance_fraction * 100:g}%;"
        f" spec: worst-case RL >= {min_return_loss_db:g} dB; {watts_in:g} W in."
    )
    print("IL is insertion loss and RL return loss, nominal (worst case over")
    print("tolerance); Pd is each part's dissipation at nominal values.")
    print()
    for pad_db in pad_dbs:
        print(f"{pad_db:g} dB:")
        for row in table(
            z0,
            pad_db,
            series,
            tolerance_fraction=tolerance_fraction,
            min_return_loss_db=min_return_loss_db,
            watts_in=watts_in,
            parallel=parallel,
        ):
            for line in _format_row(row):
                print(line)
        print()


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError(f"must be a finite number, not {text}")
    return value


def _positive(text: str) -> float:
    value = _finite(text)
    if value <= 0:
        raise argparse.ArgumentTypeError(f"must be positive, not {text}")
    return value


def _percent(text: str) -> float:
    value = float(text)
    if not 0 <= value < 100:
        raise argparse.ArgumentTypeError(f"must be from 0 to 100, not {text}")
    return value / 100.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Design pi pads from standard resistors.",
        epilog="A row marked ! misses the return loss spec.  For a series, no"
        " candidate meets it, and the row shows the one with the best worst-case"
        " return loss.",
    )
    parser.add_argument(
        "--impedance", type=_positive, default=50.0, help="ohms (default: 50)"
    )
    parser.add_argument(
        "--db",
        type=_positive,
        nargs="+",
        default=[1, 2, 3, 6, 9, 10, 20],
        help="attenuations, dB (default: 1 2 3 6 9 10 20)",
    )
    parser.add_argument(
        "--series",
        nargs="+",
        default=["E24", "E96"],
        choices=list(resistors.available_series()),
        help="E series to design from (default: E24 E96)",
    )
    parser.add_argument(
        "--tolerance",
        type=_percent,
        default=0.01,
        help="the parts' tolerance, percent (default: 1)",
    )
    parser.add_argument(
        "--min-return-loss",
        type=_finite,
        default=25.0,
        help="worst-case return loss to meet, dB (default: 25)",
    )
    parser.add_argument(
        "--power", type=_positive, default=1.0, help="watts into the pad (default: 1)"
    )
    parser.add_argument(
        "--parallel",
        action="store_true",
        help="also consider two parts in parallel for each position",
    )
    args = parser.parse_args(argv)
    try:
        _print_table(
            args.impedance,
            args.db,
            args.series,
            tolerance_fraction=args.tolerance,
            min_return_loss_db=args.min_return_loss,
            watts_in=args.power,
            parallel=args.parallel,
        )
    except ValueError as error:
        parser.error(str(error))
    return 0
