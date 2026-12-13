import math

import pytest

from ee_calcs import pads
from ee_calcs.pads import Pad, Position

# Ideal 50 ohm pi pads: dB, shunt, series, from the standard tables.
IDEAL_50 = [
    (3, 292.4, 17.61),
    (6, 150.5, 37.35),
    (10, 96.25, 71.15),
    (20, 61.11, 247.5),
]


# Ideal 50 ohm T pads: dB, shunt, series (each arm), from the standard tables.
IDEAL_50_TEE = [
    (3, 141.9, 8.550),
    (6, 66.93, 16.61),
    (10, 35.14, 25.97),
    (20, 10.10, 40.91),
]


def pad(shunt: float, series: float, topology: pads.Topology = "pi") -> Pad:
    return Pad(Position((shunt,)), Position((series,)), topology)


@pytest.mark.parametrize(("db", "shunt", "series"), IDEAL_50_TEE)
def test_ideal_values_tee(db: float, shunt: float, series: float) -> None:
    exact = pads.ideal(50, db, "tee")
    assert exact.shunt.ohms == pytest.approx(shunt, rel=1e-3)
    assert exact.series.ohms == pytest.approx(series, rel=1e-3)


def test_outer_and_inner() -> None:
    assert pad(1, 2).outer.ohms == 1 and pad(1, 2).inner.ohms == 2
    assert pad(1, 2, "tee").outer.ohms == 2 and pad(1, 2, "tee").inner.ohms == 1


@pytest.mark.parametrize(("db", "shunt", "series"), IDEAL_50)
def test_ideal_values(db: float, shunt: float, series: float) -> None:
    exact = pads.ideal(50, db)
    assert exact.shunt.ohms == pytest.approx(shunt, rel=1e-3)
    assert exact.series.ohms == pytest.approx(series, rel=1e-3)


@pytest.mark.parametrize("db", [0.5, 1, 3, 6, 10, 20, 40])
@pytest.mark.parametrize("z0", [50, 75, 600])
@pytest.mark.parametrize("topology", pads.TOPOLOGIES)
def test_ideal_performance(topology: pads.Topology, z0: float, db: float) -> None:
    result = pads.performance(pads.ideal(z0, db, topology), z0)
    assert result.insertion_loss_db == pytest.approx(db)
    assert result.return_loss_db == math.inf


@pytest.mark.parametrize("db", [0, -3])
def test_attenuation_must_be_positive(db: float) -> None:
    with pytest.raises(ValueError, match="must be positive"):
        pads.ideal(50, db)


def test_ideal_small_attenuation() -> None:
    # For a small x = dB ln(10) / 20, series is z0 x and shunt is 2 z0 / x.
    x = 1e-16 * math.log(10) / 20
    exact = pads.ideal(50, 1e-16)
    assert exact.series.ohms == pytest.approx(50 * x)
    assert exact.shunt.ohms == pytest.approx(2 * 50 / x)


@pytest.mark.parametrize(
    ("z0", "db"),
    [(0, 10), (-50, 10), (math.inf, 10), (math.nan, 10), (50, math.nan), (50, 7000)],
)
def test_ideal_rejects(z0: float, db: float) -> None:
    with pytest.raises(ValueError):
        pads.ideal(z0, db)


def test_design_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        pads.design(1e307, 20, "E24", tolerance_fraction=0.01, min_return_loss_db=25)
    with pytest.raises(ValueError):
        pads.design(50, 20, "E24", tolerance_fraction=0.01, min_return_loss_db=math.nan)


@pytest.mark.parametrize(
    ("shunt", "series", "loss", "return_loss"),
    # Checked by hand: Zin = 47.71 for 91/68, 50.33 for 100/68.
    [(91, 68, 10.054, 32.6), (100, 68, 9.629, 49.6), (100, 75, 10.069, 34.2)],
)
def test_performance(
    shunt: float, series: float, loss: float, return_loss: float
) -> None:
    result = pads.performance(pad(shunt, series), 50)
    assert result.insertion_loss_db == pytest.approx(loss, abs=5e-4)
    assert result.return_loss_db == pytest.approx(return_loss, abs=0.05)


def test_asymmetric_return_loss_is_the_worse_port() -> None:
    # With unequal shunts the ports differ; the worse one is reported.
    a = pads._performance(91, 68, 110, 50)
    b = pads._performance(110, 68, 91, 50)
    assert a.return_loss_db == pytest.approx(b.return_loss_db)
    assert a.insertion_loss_db == pytest.approx(b.insertion_loss_db)


def test_tolerance_zero_is_nominal() -> None:
    p = pad(91, 68)
    corners = pads.tolerance(p, 50, 0.0)
    nominal = pads.performance(p, 50)
    assert corners.insertion_loss_db == pytest.approx((nominal.insertion_loss_db,) * 2)
    assert corners.return_loss_db == pytest.approx(nominal.return_loss_db)


def test_tolerance_bounds_nominal() -> None:
    p = pad(91, 68)
    nominal = pads.performance(p, 50)
    one = pads.tolerance(p, 50, 0.01)
    five = pads.tolerance(p, 50, 0.05)
    assert five.insertion_loss_db[0] < one.insertion_loss_db[0]
    assert one.insertion_loss_db[0] < nominal.insertion_loss_db
    assert nominal.insertion_loss_db < one.insertion_loss_db[1]
    assert one.insertion_loss_db[1] < five.insertion_loss_db[1]
    assert five.return_loss_db < one.return_loss_db < nominal.return_loss_db


def test_tolerance_of_ideal_10_db() -> None:
    # Ideal 10 dB pad, 1% parts: shunts high and series low is the least loss.
    corners = pads.tolerance(pads.ideal(50, 10), 50, 0.01)
    least = pads._performance(96.25 * 1.01, 71.15 * 0.99, 96.25 * 1.01, 50)
    assert corners.insertion_loss_db[0] == pytest.approx(
        least.insertion_loss_db, abs=1e-3
    )


@pytest.mark.parametrize("fraction", [-0.01, 1.0])
def test_tolerance_range(fraction: float) -> None:
    with pytest.raises(ValueError, match="tolerance"):
        pads.tolerance(pad(91, 68), 50, fraction)


@pytest.mark.parametrize("db", [3, 10, 20])
@pytest.mark.parametrize("topology", pads.TOPOLOGIES)
def test_dissipation_adds_up(topology: pads.Topology, db: float) -> None:
    p = pads.ideal(50, db, topology)
    watts = pads.dissipation(p, 50, 2.0)
    load = 2.0 / 10 ** (db / 10)
    total = sum(watts.first) + sum(watts.middle) + sum(watts.last) + load
    assert total == pytest.approx(2.0)


@pytest.mark.parametrize("topology", pads.TOPOLOGIES)
def test_dissipation_adds_up_mismatched(topology: pads.Topology) -> None:
    # Parts well off ideal: the pad and the load still take all the power in.
    p = pad(68, 39, topology)
    watts = pads.dissipation(p, 50, 1.0)
    a, b, c, d = pads._abcd(p.outer.ohms, p.inner.ohms, p.outer.ohms, topology)
    z_in = (a * 50 + b) / (c * 50 + d)
    load = z_in / 50 / (a + b / 50) ** 2
    total = sum(watts.first) + sum(watts.middle) + sum(watts.last) + load
    assert total == pytest.approx(1.0)


def test_dissipation_tee_by_hand() -> None:
    # A 10 dB T, 1 W in: the input arm carries I^2 = 1/50, so 25.97/50 W.
    watts = pads.dissipation(pads.ideal(50, 10, "tee"), 50, 1.0)
    assert watts.first[0] == pytest.approx(25.97 / 50, rel=1e-3)
    assert watts.last[0] == pytest.approx(0.1 * 25.97 / 50, rel=1e-3)


@pytest.mark.parametrize("topology", pads.TOPOLOGIES)
def test_tolerance_corners_bound_the_interior(topology: pads.Topology) -> None:
    p = pad(91, 68, topology) if topology == "pi" else pad(36, 27, topology)
    corners = pads.tolerance(p, 50, 0.05)
    low, high = corners.insertion_loss_db
    steps = [0.95, 0.97, 1.0, 1.03, 1.05]
    for f1 in steps:
        for f2 in steps:
            for f3 in steps:
                outer, inner = p.outer.ohms, p.inner.ohms
                result = pads._performance(
                    outer * f1, inner * f2, outer * f3, 50, topology
                )
                assert low - 1e-9 <= result.insertion_loss_db <= high + 1e-9
                assert result.return_loss_db >= corners.return_loss_db - 1e-9


def test_dissipation_large_power() -> None:
    watts = pads.dissipation(pad(150, 37.5), 50, 1e308)
    assert watts.first[0] == pytest.approx(1e308 / 3)
    assert watts.middle[0] == pytest.approx(1e308 / 3)
    assert watts.last[0] == pytest.approx(1e308 / 12)


@pytest.mark.parametrize("watts", [0, -1, math.inf, math.nan])
def test_dissipation_rejects(watts: float) -> None:
    with pytest.raises(ValueError):
        pads.dissipation(pad(150, 37.5), 50, watts)


def test_dissipation_10_db() -> None:
    # 1 W into an ideal 10 dB pad: 1 V^2 across the input is 50 V^2 ...
    watts = pads.dissipation(pads.ideal(50, 10), 50, 1.0)
    assert watts.first[0] == pytest.approx(50 / 96.25, rel=1e-3)
    # ... and a tenth of the power, 5 V^2, across the output.
    assert watts.last[0] == pytest.approx(5 / 96.25, rel=1e-3)
    assert watts.middle[0] == pytest.approx(1 - 0.1 - 50 / 96.25 - 5 / 96.25, rel=1e-3)


def test_dissipation_splits_parallel_parts() -> None:
    p = Pad(Position((100.0, 2400.0)), Position((75.0, 1300.0)))
    watts = pads.dissipation(p, 50, 1.0)
    assert watts.first[0] / watts.first[1] == pytest.approx(24.0)
    assert watts.middle[0] / watts.middle[1] == pytest.approx(1300 / 75)


def test_position() -> None:
    position = Position((100.0, 2400.0))
    assert position.ohms == pytest.approx(96.0)
    assert str(position) == "100 || 2.4k"


@pytest.mark.parametrize(
    ("ohms", "text"), [(68, "68"), (17.6148, "17.6"), (1500, "1.5k"), (2.2e6, "2.2M")]
)
def test_format_ohms(ohms: float, text: str) -> None:
    assert pads.format_ohms(ohms) == text


def test_design_prefers_attenuation_within_spec() -> None:
    # 10 dB in E24: 91/68 has the least worst-case attenuation error.
    chosen = pads.design(50, 10, "E24", tolerance_fraction=0.01, min_return_loss_db=25)
    assert chosen.meets_spec
    assert (chosen.pad.shunt.parts, chosen.pad.series.parts) == ((91.0,), (68.0,))


def test_design_return_loss_spec_wins() -> None:
    # Asking for 40 dB of return loss rules 91/68 out.
    chosen = pads.design(
        50,
        10,
        "E24",
        tolerance_fraction=0.01,
        min_return_loss_db=40,
        max_loss_error_db=math.inf,
    )
    assert chosen.meets_spec
    assert chosen.tolerance.return_loss_db >= 40
    assert chosen.pad.shunt.parts != (91.0,)


def test_design_loss_error_spec() -> None:
    # The only E24 pi pads with 40 dB of return loss stray 0.46 dB at 10 dB:
    # short of the spec, the least error among them.
    chosen = pads.design(50, 10, "E24", tolerance_fraction=0.01, min_return_loss_db=40)
    assert not chosen.meets_spec
    assert chosen.tolerance.return_loss_db >= 40
    assert (chosen.pad.shunt.parts, chosen.pad.series.parts) == ((100.0,), (68.0,))


def test_design_loss_error_spec_earns_a_pair() -> None:
    # E12 at 10 dB: single parts stray 0.46 dB.  A pair that meets the error
    # spec is used however little it improves.
    def chosen(max_error: float) -> pads.Design:
        return pads.design(
            50,
            10,
            "E12",
            tolerance_fraction=0.01,
            min_return_loss_db=25,
            parallel=True,
            min_pair_improvement_db=10,
            max_loss_error_db=max_error,
        )

    assert parts(chosen(math.inf)) == 2
    assert parts(chosen(0.3)) == 3
    assert chosen(0.3).meets_spec


@pytest.mark.parametrize("max_error", [0, -0.1, math.nan])
def test_design_rejects_loss_error_spec(max_error: float) -> None:
    with pytest.raises(ValueError):
        pads.design(
            50,
            10,
            "E24",
            tolerance_fraction=0.01,
            min_return_loss_db=25,
            max_loss_error_db=max_error,
        )


def test_table_ideal_misses_loss_error_spec() -> None:
    # 5% parts spread 40 dB by 0.85 dB: no pad can meet 0.3 dB.
    rows = pads.table(
        50, 40, ["E96"], tolerance_fraction=0.05, min_return_loss_db=25, watts_in=1
    )
    assert [row.meets_spec for row in rows] == [False, False]


def test_design_short_of_spec_takes_best_return_loss() -> None:
    chosen = pads.design(50, 10, "E6", tolerance_fraction=0.05, min_return_loss_db=60)
    assert not chosen.meets_spec
    others = [
        pads.tolerance(pad(shunt, series), 50, 0.05).return_loss_db
        for shunt in (68, 100)
        for series in (68, 100)
    ]
    assert chosen.tolerance.return_loss_db >= max(others)


def test_design_parallel_is_closer() -> None:
    single = pads.design(50, 10, "E24", tolerance_fraction=0.0, min_return_loss_db=25)
    paired = pads.design(
        50,
        10,
        "E24",
        tolerance_fraction=0.0,
        min_return_loss_db=25,
        parallel=True,
        min_pair_improvement_db=0,
    )

    def error(chosen: pads.Design) -> float:
        return abs(chosen.nominal.insertion_loss_db - 10)

    assert error(paired) < error(single) / 10


def paired(
    db: float, series: str, improvement: float = pads.DEFAULT_MIN_PAIR_IMPROVEMENT_DB
) -> pads.Design:
    return pads.design(
        50,
        db,
        series,
        tolerance_fraction=0.01,
        min_return_loss_db=25,
        parallel=True,
        min_pair_improvement_db=improvement,
    )


def parts(chosen: pads.Design) -> int:
    return len(chosen.pad.shunt.parts) + len(chosen.pad.series.parts)


def test_design_pair_must_improve_enough() -> None:
    # E96 at 2 dB: pairs cut the worst-case error by under 0.001 dB.
    assert parts(paired(2, "E96")) == 2
    assert parts(paired(2, "E96", improvement=0)) > 2


def test_design_pair_that_improves_is_kept() -> None:
    # E24 at 9 dB: pairs cut the worst-case error by about 0.15 dB.
    assert parts(paired(9, "E24")) > 2
    assert parts(paired(9, "E24", improvement=1)) == 2


@pytest.mark.parametrize("improvement", [-0.1, math.nan, math.inf])
def test_design_rejects_pair_improvement(improvement: float) -> None:
    with pytest.raises(ValueError):
        pads.design(
            50,
            10,
            "E24",
            tolerance_fraction=0.01,
            min_return_loss_db=25,
            min_pair_improvement_db=improvement,
        )


def test_design_parallel_in_a_sparse_series() -> None:
    # Both ideal resistances are 1.05 ohm.  E3 has no value from 1.05 to 2.1,
    # but 2.2 || 2.2 = 1.1 meets the spec where single parts cannot.
    z0 = 1.05 / math.sqrt(3)
    db = 20 * math.log10(2 + math.sqrt(3))
    chosen = pads.design(
        z0, db, "E3", tolerance_fraction=0, min_return_loss_db=33, parallel=True
    )
    assert chosen.meets_spec
    assert chosen.pad == Pad(Position((2.2, 2.2)), Position((2.2, 2.2)))


def test_table_rows() -> None:
    rows = pads.table(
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
    assert ideal.pad == pads.ideal(50, 10)
    assert (
        e96.pad
        == pads.design(
            50, 10, "E96", tolerance_fraction=0.01, min_return_loss_db=45
        ).pad
    )
    assert e96.nominal == pads.performance(e96.pad, 50)
    assert e96.tolerance == pads.tolerance(e96.pad, 50, 0.01)
    assert e96.dissipation == pads.dissipation(e96.pad, 50, 2)


def test_table_ideal_can_miss_the_spec() -> None:
    # At 50%, even the ideal 6 dB pad's worst case is 11.8 dB of return loss.
    (row,) = pads.table(
        50,
        20 * math.log10(2),
        [],
        tolerance_fraction=0.5,
        min_return_loss_db=25,
        watts_in=1,
    )
    assert row.tolerance.return_loss_db == pytest.approx(11.80, abs=0.01)
    assert not row.meets_spec


def test_design_tee() -> None:
    chosen = pads.design(
        50, 10, "E24", tolerance_fraction=0.01, min_return_loss_db=25, topology="tee"
    )
    assert chosen.pad.topology == "tee"
    assert chosen.meets_spec
    assert abs(chosen.nominal.insertion_loss_db - 10) < 0.2


def test_table_topologies() -> None:
    rows = pads.table(
        50,
        10,
        ["E24"],
        tolerance_fraction=0.01,
        min_return_loss_db=25,
        watts_in=1,
        topologies=["pi", "tee"],
    )
    assert [(row.label, row.pad.topology) for row in rows] == [
        ("ideal", "pi"),
        ("E24", "pi"),
        ("ideal", "tee"),
        ("E24", "tee"),
    ]


def test_table_tee(capsys: pytest.CaptureFixture[str]) -> None:
    assert pads.main(["--db", "10", "--series", "E24", "--topology", "pi", "tee"]) == 0
    out = capsys.readouterr().out
    assert "10 dB pi:" in out and "10 dB T:" in out
    assert "Pd W: series in" in out


def test_table(capsys: pytest.CaptureFixture[str]) -> None:
    assert pads.main(["--db", "10", "--series", "E24"]) == 0
    out = capsys.readouterr().out
    assert "parts +/-1%; spec: worst-case RL >= 25 dB, IL within 0.3 dB; 1 W in." in out
    assert "  E24    shunt 91           series 68           IL 10.054 dB" in out
    assert "Pd W: shunt in 0.524, series 0.323, shunt out 0.0543" in out


def test_table_without_loss_error_spec(capsys: pytest.CaptureFixture[str]) -> None:
    assert pads.main(["--db", "10", "--series", "E24", "--max-il-error", "inf"]) == 0
    assert "spec: worst-case RL >= 25 dB; 1 W in." in capsys.readouterr().out


def test_table_marks_missed_spec(capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["--db", "10", "--series", "E6", "--min-return-loss", "60"]
    assert pads.main(argv) == 0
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
        ["--min-pair-improvement", "nan"],
        ["--min-pair-improvement", "-1"],
        ["--max-il-error", "0"],
        ["--max-il-error", "nan"],
    ],
)
def test_options_are_checked(
    option: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        pads.main(option)
    assert "error:" in capsys.readouterr().err
