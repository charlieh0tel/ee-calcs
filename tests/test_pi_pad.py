import math

import pytest

from ee_calcs import pi_pad
from ee_calcs.pi_pad import Pad, Position

# Ideal 50 ohm pi pads: dB, shunt, series, from the standard tables.
IDEAL_50 = [
    (3, 292.4, 17.61),
    (6, 150.5, 37.35),
    (10, 96.25, 71.15),
    (20, 61.11, 247.5),
]


def pad(shunt: float, series: float) -> Pad:
    return Pad(Position((shunt,)), Position((series,)))


@pytest.mark.parametrize(("db", "shunt", "series"), IDEAL_50)
def test_ideal_values(db: float, shunt: float, series: float) -> None:
    exact = pi_pad.ideal(50, db)
    assert exact.shunt.ohms == pytest.approx(shunt, rel=1e-3)
    assert exact.series.ohms == pytest.approx(series, rel=1e-3)


@pytest.mark.parametrize("db", [0.5, 1, 3, 6, 10, 20, 40])
@pytest.mark.parametrize("z0", [50, 75, 600])
def test_ideal_performance(z0: float, db: float) -> None:
    result = pi_pad.performance(pi_pad.ideal(z0, db), z0)
    assert result.insertion_loss_db == pytest.approx(db)
    assert result.return_loss_db == math.inf


@pytest.mark.parametrize("db", [0, -3])
def test_attenuation_must_be_positive(db: float) -> None:
    with pytest.raises(ValueError, match="must be positive"):
        pi_pad.ideal(50, db)


def test_ideal_small_attenuation() -> None:
    # For a small x = dB ln(10) / 20, series is z0 x and shunt is 2 z0 / x.
    x = 1e-16 * math.log(10) / 20
    exact = pi_pad.ideal(50, 1e-16)
    assert exact.series.ohms == pytest.approx(50 * x)
    assert exact.shunt.ohms == pytest.approx(2 * 50 / x)


@pytest.mark.parametrize(
    ("z0", "db"),
    [(0, 10), (-50, 10), (math.inf, 10), (math.nan, 10), (50, math.nan), (50, 7000)],
)
def test_ideal_rejects(z0: float, db: float) -> None:
    with pytest.raises(ValueError):
        pi_pad.ideal(z0, db)


def test_design_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        pi_pad.design(1e307, 20, "E24", tolerance_fraction=0.01, min_return_loss_db=25)
    with pytest.raises(ValueError):
        pi_pad.design(
            50, 20, "E24", tolerance_fraction=0.01, min_return_loss_db=math.nan
        )


@pytest.mark.parametrize(
    ("shunt", "series", "loss", "return_loss"),
    # Checked by hand: Zin = 47.71 for 91/68, 50.33 for 100/68.
    [(91, 68, 10.054, 32.6), (100, 68, 9.629, 49.6), (100, 75, 10.069, 34.2)],
)
def test_performance(
    shunt: float, series: float, loss: float, return_loss: float
) -> None:
    result = pi_pad.performance(pad(shunt, series), 50)
    assert result.insertion_loss_db == pytest.approx(loss, abs=5e-4)
    assert result.return_loss_db == pytest.approx(return_loss, abs=0.05)


def test_asymmetric_return_loss_is_the_worse_port() -> None:
    # With unequal shunts the ports differ; the worse one is reported.
    a = pi_pad._performance(91, 68, 110, 50)
    b = pi_pad._performance(110, 68, 91, 50)
    assert a.return_loss_db == pytest.approx(b.return_loss_db)
    assert a.insertion_loss_db == pytest.approx(b.insertion_loss_db)


def test_tolerance_zero_is_nominal() -> None:
    p = pad(91, 68)
    corners = pi_pad.tolerance(p, 50, 0.0)
    nominal = pi_pad.performance(p, 50)
    assert corners.insertion_loss_db == pytest.approx((nominal.insertion_loss_db,) * 2)
    assert corners.return_loss_db == pytest.approx(nominal.return_loss_db)


def test_tolerance_bounds_nominal() -> None:
    p = pad(91, 68)
    nominal = pi_pad.performance(p, 50)
    one = pi_pad.tolerance(p, 50, 0.01)
    five = pi_pad.tolerance(p, 50, 0.05)
    assert five.insertion_loss_db[0] < one.insertion_loss_db[0]
    assert one.insertion_loss_db[0] < nominal.insertion_loss_db
    assert nominal.insertion_loss_db < one.insertion_loss_db[1]
    assert one.insertion_loss_db[1] < five.insertion_loss_db[1]
    assert five.return_loss_db < one.return_loss_db < nominal.return_loss_db


def test_tolerance_of_ideal_10_db() -> None:
    # Ideal 10 dB pad, 1% parts: shunts high and series low is the least loss.
    corners = pi_pad.tolerance(pi_pad.ideal(50, 10), 50, 0.01)
    least = pi_pad._performance(96.25 * 1.01, 71.15 * 0.99, 96.25 * 1.01, 50)
    assert corners.insertion_loss_db[0] == pytest.approx(
        least.insertion_loss_db, abs=1e-3
    )


@pytest.mark.parametrize("fraction", [-0.01, 1.0])
def test_tolerance_range(fraction: float) -> None:
    with pytest.raises(ValueError, match="tolerance"):
        pi_pad.tolerance(pad(91, 68), 50, fraction)


@pytest.mark.parametrize("db", [3, 10, 20])
def test_dissipation_adds_up(db: float) -> None:
    p = pi_pad.ideal(50, db)
    watts = pi_pad.dissipation(p, 50, 2.0)
    load = 2.0 / 10 ** (db / 10)
    total = sum(watts.shunt_in) + sum(watts.series) + sum(watts.shunt_out) + load
    assert total == pytest.approx(2.0)


def test_dissipation_large_power() -> None:
    watts = pi_pad.dissipation(pad(150, 37.5), 50, 1e308)
    assert watts.shunt_in[0] == pytest.approx(1e308 / 3)
    assert watts.series[0] == pytest.approx(1e308 / 3)
    assert watts.shunt_out[0] == pytest.approx(1e308 / 12)


@pytest.mark.parametrize("watts", [0, -1, math.inf, math.nan])
def test_dissipation_rejects(watts: float) -> None:
    with pytest.raises(ValueError):
        pi_pad.dissipation(pad(150, 37.5), 50, watts)


def test_dissipation_10_db() -> None:
    # 1 W into an ideal 10 dB pad: 1 V^2 across the input is 50 V^2 ...
    watts = pi_pad.dissipation(pi_pad.ideal(50, 10), 50, 1.0)
    assert watts.shunt_in[0] == pytest.approx(50 / 96.25, rel=1e-3)
    # ... and a tenth of the power, 5 V^2, across the output.
    assert watts.shunt_out[0] == pytest.approx(5 / 96.25, rel=1e-3)
    assert watts.series[0] == pytest.approx(1 - 0.1 - 50 / 96.25 - 5 / 96.25, rel=1e-3)


def test_dissipation_splits_parallel_parts() -> None:
    p = Pad(Position((100.0, 2400.0)), Position((75.0, 1300.0)))
    watts = pi_pad.dissipation(p, 50, 1.0)
    assert watts.shunt_in[0] / watts.shunt_in[1] == pytest.approx(24.0)
    assert watts.series[0] / watts.series[1] == pytest.approx(1300 / 75)


def test_position() -> None:
    position = Position((100.0, 2400.0))
    assert position.ohms == pytest.approx(96.0)
    assert str(position) == "100 || 2.4k"


@pytest.mark.parametrize(
    ("ohms", "text"), [(68, "68"), (17.6148, "17.6"), (1500, "1.5k"), (2.2e6, "2.2M")]
)
def test_format_ohms(ohms: float, text: str) -> None:
    assert pi_pad.format_ohms(ohms) == text


def test_design_prefers_attenuation_within_spec() -> None:
    # 10 dB in E24: 91/68 has the least worst-case attenuation error.
    chosen = pi_pad.design(
        50, 10, "E24", tolerance_fraction=0.01, min_return_loss_db=25
    )
    assert chosen.meets_spec
    assert (chosen.pad.shunt.parts, chosen.pad.series.parts) == ((91.0,), (68.0,))


def test_design_return_loss_spec_wins() -> None:
    # Asking for 40 dB of return loss rules 91/68 out.
    chosen = pi_pad.design(
        50, 10, "E24", tolerance_fraction=0.01, min_return_loss_db=40
    )
    assert chosen.meets_spec
    assert chosen.tolerance.return_loss_db >= 40
    assert chosen.pad.shunt.parts != (91.0,)


def test_design_short_of_spec_takes_best_return_loss() -> None:
    chosen = pi_pad.design(50, 10, "E6", tolerance_fraction=0.05, min_return_loss_db=60)
    assert not chosen.meets_spec
    others = [
        pi_pad.tolerance(pad(shunt, series), 50, 0.05).return_loss_db
        for shunt in (68, 100)
        for series in (68, 100)
    ]
    assert chosen.tolerance.return_loss_db >= max(others)


def test_design_parallel_is_closer() -> None:
    single = pi_pad.design(50, 10, "E24", tolerance_fraction=0.0, min_return_loss_db=25)
    paired = pi_pad.design(
        50, 10, "E24", tolerance_fraction=0.0, min_return_loss_db=25, parallel=True
    )

    def error(chosen: pi_pad.Design) -> float:
        return abs(chosen.nominal.insertion_loss_db - 10)

    assert error(paired) < error(single) / 10


def test_design_parallel_in_a_sparse_series() -> None:
    # Both ideal resistances are 1.05 ohm.  E3 has no value from 1.05 to 2.1,
    # but 2.2 || 2.2 = 1.1 meets the spec where single parts cannot.
    z0 = 1.05 / math.sqrt(3)
    db = 20 * math.log10(2 + math.sqrt(3))
    chosen = pi_pad.design(
        z0, db, "E3", tolerance_fraction=0, min_return_loss_db=33, parallel=True
    )
    assert chosen.meets_spec
    assert chosen.pad == Pad(Position((2.2, 2.2)), Position((2.2, 2.2)))


def test_table_rows() -> None:
    rows = pi_pad.table(
        50,
        10,
        ["E96", "E6"],
        tolerance_fraction=0.01,
        min_return_loss_db=45,
        watts_in=2,
    )
    assert [row.label for row in rows] == ["ideal", "E96", "E6"]
    assert [row.meets_spec for row in rows] == [True, True, False]
    ideal, e96, _ = rows
    assert ideal.pad == pi_pad.ideal(50, 10)
    assert (
        e96.pad
        == pi_pad.design(
            50, 10, "E96", tolerance_fraction=0.01, min_return_loss_db=45
        ).pad
    )
    assert e96.nominal == pi_pad.performance(e96.pad, 50)
    assert e96.tolerance == pi_pad.tolerance(e96.pad, 50, 0.01)
    assert e96.dissipation == pi_pad.dissipation(e96.pad, 50, 2)


def test_table_ideal_can_miss_the_spec() -> None:
    # At 50%, even the ideal 6 dB pad's worst case is 11.8 dB of return loss.
    (row,) = pi_pad.table(
        50,
        20 * math.log10(2),
        [],
        tolerance_fraction=0.5,
        min_return_loss_db=25,
        watts_in=1,
    )
    assert row.tolerance.return_loss_db == pytest.approx(11.80, abs=0.01)
    assert not row.meets_spec


def test_table(capsys: pytest.CaptureFixture[str]) -> None:
    assert pi_pad.main(["--db", "10", "--series", "E24"]) == 0
    out = capsys.readouterr().out
    assert "parts +/-1%; spec: worst-case RL >= 25 dB; 1 W in." in out
    assert "  E24    shunt 91           series 68           IL 10.054 dB" in out
    assert "Pd W: shunt in 0.524, series 0.323, shunt out 0.0543" in out


def test_table_marks_missed_spec(capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["--db", "10", "--series", "E6", "--min-return-loss", "60"]
    assert pi_pad.main(argv) == 0
    assert "  E6!    shunt" in capsys.readouterr().out


@pytest.mark.parametrize(
    "option",
    [
        ["--db", "0"],
        ["--db", "-3"],
        ["--impedance", "0"],
        ["--power", "0"],
        ["--tolerance", "100"],
        ["--power", "nan"],
        ["--impedance", "inf"],
        ["--min-return-loss", "nan"],
        ["--db", "7000"],
    ],
)
def test_options_are_checked(
    option: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        pi_pad.main(option)
    assert "error:" in capsys.readouterr().err
