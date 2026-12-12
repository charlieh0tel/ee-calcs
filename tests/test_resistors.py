import pytest

from ee_calcs import resistors


@pytest.mark.parametrize(
    ("value", "series", "expected"),
    [
        (4600, "E12", 4700),
        (1.0, "E24", 1.0),
        (1234, "E96", 1240),
        (68.1, "E96", 68.1),
        (2.5, "E3", 2.2),
        (3.0e6, "E6", 3.3e6),
    ],
)
def test_closest_value(value: float, series: str, expected: float) -> None:
    assert resistors.closest_value(value, series) == pytest.approx(expected)


def test_default_series_is_e48() -> None:
    assert resistors.closest_value(1234) == pytest.approx(1210)


@pytest.mark.parametrize(
    ("series", "count"),
    [
        ("E3", 3),
        ("E6", 6),
        ("E12", 12),
        ("E24", 24),
        ("E48", 48),
        ("E96", 96),
        ("E192", 192),
    ],
)
def test_series(series: str, count: int) -> None:
    values = resistors._E_SERIES[series]
    assert len(values) == count
    assert values[0] == 1.0
    assert all(a < b for a, b in zip(values, values[1:], strict=False))
    assert values[-1] < 10.0


def test_available_series() -> None:
    assert list(resistors.available_series()) == [
        "E3",
        "E6",
        "E12",
        "E24",
        "E48",
        "E96",
        "E192",
    ]


@pytest.mark.parametrize(
    ("value", "series", "expected"),
    [(0.5, "E12", 0.47), (0.047, "E12", 0.047), (0.0123, "E96", 0.0124)],
)
def test_below_one(value: float, series: str, expected: float) -> None:
    assert resistors.closest_value(value, series) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("value", "series", "expected"),
    [(9.9, "E24", 10.0), (9800, "E12", 10000), (9.5, "E24", 9.1)],
)
def test_rounds_up_a_decade(value: float, series: str, expected: float) -> None:
    assert resistors.closest_value(value, series) == pytest.approx(expected)
