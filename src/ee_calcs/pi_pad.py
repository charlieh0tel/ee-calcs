import numpy as np

from ee_calcs import resistors


def K(amplitude_db):
    return np.power(10.0, amplitude_db / 20.0)


def R_shunt(z0, K):
    return z0 * (K + 1.0) / (K - 1.0)


def R_series(z0, K):
    return (z0 / 2.0) * (K - np.reciprocal(K))


def Z(resistors):
    r_shunt = resistors["r_shunt"]
    r_series = resistors["r_series"]
    return np.reciprocal(
        np.sqrt(np.reciprocal(np.square(r_shunt)) + 2.0 / (r_shunt * r_series))
    )


def L_dB(resistors):
    r_shunt = resistors["r_shunt"]
    r_series = resistors["r_series"]
    gamma = 2.0 * np.arcsinh(np.sqrt(r_series / (2.0 * r_shunt)))
    loss = np.exp(gamma)
    l_db = 20.0 * np.log10(loss)
    return l_db


def ComputePad(impedance, amplitude_db, series=None):
    k = K(amplitude_db)
    r_shunt = R_shunt(impedance, k)
    r_series = R_series(impedance, k)
    if series:
        r_shunt = resistors.closest_value(r_shunt, series)
        r_series = resistors.closest_value(r_series, series)
    return {"r_shunt": r_shunt, "r_series": r_series}




def _relative_error(target, value):
    return np.abs(target - value) / target


# TODO(charliehotel): pick up defaults from command line.
def main(
    impedance=50,
    pad_dbs=(1, 2, 3, 6, 9, 10, 20),
    series=("", "E24", "E48", "E96", "E192"),
):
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
        print(f"{pad_db} dB:")
        for s in series:
            resistors = ComputePad(impedance, pad_db, s)
            r_shunt = resistors["r_shunt"]
            r_series = resistors["r_series"]
            z = Z(resistors)
            z_error = _relative_error(z, impedance)
            l_db = L_dB(resistors)
            l_db_error = _relative_error(l_db, pad_db)
            print(
                f"  {s:4s} R_shunt={r_shunt:.3f} R_series={r_series:.3f};"
                f"  Z={z:.3f} Z_err={z_error * 100.0:.2f}%;",
                f"  L_dB={l_db:.3f} L_db_err={l_db_error * 100.0:.2f}%",
            )
        print()


if __name__ == "__main__":
    main()
