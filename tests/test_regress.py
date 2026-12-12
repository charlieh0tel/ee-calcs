import numpy as np
import pytest
from scipy import stats

from ee_calcs.regress import ols_linregress, robust_linregress

X = np.arange(1.0, 11.0)
# A line with an outlier at the end.
Y = np.array([2, 4, 5, 4, 5, 8, 9, 10, 12, 30], dtype=np.float64)


def test_ols_matches_scipy() -> None:
    expected = stats.linregress(X, Y)
    slope, intercept, r, p, stderr = ols_linregress(X, Y)
    assert slope == pytest.approx(expected.slope)
    assert intercept == pytest.approx(expected.intercept)
    assert r == pytest.approx(expected.rvalue)
    assert p == pytest.approx(expected.pvalue)
    assert stderr == pytest.approx(expected.stderr)


def test_ols_exact_line() -> None:
    slope, intercept, r, _, _ = ols_linregress(X, 3.0 * X - 2.0)
    assert (slope, intercept, r) == pytest.approx((3.0, -2.0, 1.0))


def test_ols_through_origin() -> None:
    slope, intercept, r, _, _ = ols_linregress(X, 2.5 * X, force_origin=True)
    assert (slope, intercept, r) == pytest.approx((2.5, 0.0, 1.0))


def test_robust_resists_the_outlier() -> None:
    ols_slope = ols_linregress(X, Y)[0]
    robust_slope = robust_linregress(X, Y)[0]
    # Without the outlier the slope is about 1.05.
    clean_slope = stats.linregress(X[:-1], Y[:-1]).slope
    assert abs(robust_slope - clean_slope) < abs(ols_slope - clean_slope)


def test_robust_exact_line() -> None:
    slope, intercept, r, p, _ = robust_linregress(X, 3.0 * X - 2.0)
    assert (slope, intercept, r) == pytest.approx((3.0, -2.0, 1.0))
    assert p == pytest.approx(0.0, abs=1e-9)


def test_robust_through_origin() -> None:
    slope, intercept, _, _, _ = robust_linregress(X, 2.5 * X, force_origin=True)
    assert (slope, intercept) == pytest.approx((2.5, 0.0))
