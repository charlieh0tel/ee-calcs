"""Pi-pad attenuators: the ideal resistors, and the nearest E-series values.

uv run pi_pad
"""

import argparse
import math
from collections.abc import Sequence

from ee_calcs import resistors

# A pad's two resistor values, in ohms, keyed "r_shunt" and "r_series".
Pad = dict[str, float]


def K(amplitude_db: float) -> float:
    return float(10.0 ** (amplitude_db / 20.0))


def R_shunt(z0: float, K: float) -> float:
    return z0 * (K + 1.0) / (K - 1.0)


def R_series(z0: float, K: float) -> float:
    return (z0 / 2.0) * (K - 1.0 / K)


def Z(resistors: Pad) -> float:
    r_shunt = resistors["r_shunt"]
    r_series = resistors["r_series"]
    return 1.0 / math.sqrt(1.0 / r_shunt**2 + 2.0 / (r_shunt * r_series))


def L_dB(resistors: Pad) -> float:
    r_shunt = resistors["r_shunt"]
    r_series = resistors["r_series"]
    gamma = 2.0 * math.asinh(math.sqrt(r_series / (2.0 * r_shunt)))
    loss = math.exp(gamma)
    return 20.0 * math.log10(loss)


def ComputePad(impedance: float, amplitude_db: float, series: str | None = None) -> Pad:
    if amplitude_db <= 0:
        raise ValueError(f"a pad's attenuation must be positive, not {amplitude_db} dB")
    k = K(amplitude_db)
    r_shunt = R_shunt(impedance, k)
    r_series = R_series(impedance, k)
    if series:
        r_shunt = resistors.closest_value(r_shunt, series)
        r_series = resistors.closest_value(r_series, series)
    return {"r_shunt": r_shunt, "r_series": r_series}


def _relative_error(target: float, value: float) -> float:
    return abs(target - value) / target


def _print_table(
    impedance: float, pad_dbs: Sequence[float], series: Sequence[str]
) -> None:
    print("                                   ")
    print("          R_series                 ")
    print(r"  --------/\/\/\/\---------        ")
    print("      |              |             ")
    print(r"      \              \             ")
    print("      / R_shunt      / R_shunt     ")
    print(r"      \              \             ")
    print("      |              |             ")
    print("      _              _             ")
    print()
    for pad_db in pad_dbs:
        print(f"{pad_db:g} dB:")
        for s in series:
            pad = ComputePad(impedance, pad_db, s)
            r_shunt = pad["r_shunt"]
            r_series = pad["r_series"]
            z = Z(pad)
            z_error = _relative_error(z, impedance)
            l_db = L_dB(pad)
            l_db_error = _relative_error(l_db, pad_db)
            print(
                f"  {s:4s} R_shunt={r_shunt:.3f} R_series={r_series:.3f};"
                f"  Z={z:.3f} Z_err={z_error * 100.0:.2f}%;",
                f"  L_dB={l_db:.3f} L_db_err={l_db_error * 100.0:.2f}%",
            )
        print()


def _positive(text: str) -> float:
    value = float(text)
    if value <= 0:
        raise argparse.ArgumentTypeError(f"must be positive, not {text}")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print a table of pi pads.")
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
        default=["", "E24", "E48", "E96", "E192"],
        help='E series; "" is the ideal values (default: "" E24 E48 E96 E192)',
    )
    args = parser.parse_args(argv)
    _print_table(args.impedance, args.db, args.series)
    return 0
