import pytest

from ee_calcs import pi_pad

# Ideal 50 ohm pi pads: dB, R_shunt, R_series, from the standard tables.
IDEAL_50 = [
    (3, 292.4, 17.61),
    (6, 150.5, 37.35),
    (10, 96.25, 71.15),
    (20, 61.11, 247.5),
]


@pytest.mark.parametrize(("db", "r_shunt", "r_series"), IDEAL_50)
def test_ideal_values(db: float, r_shunt: float, r_series: float) -> None:
    pad = pi_pad.ComputePad(50, db)
    assert pad["r_shunt"] == pytest.approx(r_shunt, rel=1e-3)
    assert pad["r_series"] == pytest.approx(r_series, rel=1e-3)


@pytest.mark.parametrize("db", [1, 3, 6, 10, 20, 40])
@pytest.mark.parametrize("z0", [50, 75, 600])
def test_ideal_round_trip(z0: float, db: float) -> None:
    pad = pi_pad.ComputePad(z0, db)
    assert pi_pad.Z(pad) == pytest.approx(z0)
    assert pi_pad.L_dB(pad) == pytest.approx(db)


def test_series_values() -> None:
    assert pi_pad.ComputePad(50, 3, "E24") == pytest.approx(
        {"r_shunt": 300.0, "r_series": 18.0}
    )
    assert pi_pad.ComputePad(50, 3, "E96") == pytest.approx(
        {"r_shunt": 294.0, "r_series": 17.8}
    )


def test_table(capsys: pytest.CaptureFixture[str]) -> None:
    assert pi_pad.main([]) == 0
    out = capsys.readouterr().out
    assert "3 dB:\n       R_shunt=292.402 R_series=17.615;" in out
    assert "  E24  R_shunt=300.000 R_series=18.000;" in out


def test_options(capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["--impedance", "75", "--db", "6", "--series", "", "E12"]
    assert pi_pad.main(argv) == 0
    out = capsys.readouterr().out
    assert "6 dB:\n       R_shunt=225.7" in out
    assert "  E12  R_shunt=220.000 R_series=56.000;" in out
    assert "3 dB:" not in out


@pytest.mark.parametrize("db", [0, -3])
def test_attenuation_must_be_positive(db: float) -> None:
    with pytest.raises(ValueError, match="must be positive"):
        pi_pad.ComputePad(50, db)


@pytest.mark.parametrize(
    "option", [["--db", "0"], ["--db", "-3"], ["--impedance", "0"]]
)
def test_options_must_be_positive(
    option: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        pi_pad.main(option)
    assert "must be positive" in capsys.readouterr().err
