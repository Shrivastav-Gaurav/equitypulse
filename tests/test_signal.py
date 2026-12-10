"""T26 composites: weights, missing-factor spreading, the momentum filter."""

import pandas as pd
import pytest

from equitypulse.params import load_params
from equitypulse.signal import (
    VALUE_GROWTH,
    column_weights,
    composite,
    momentum_filter,
    scored_on,
)


def test_a_missing_factor_spreads_its_weight_and_never_scores_zero():
    f = pd.DataFrame({"a": [80.0, 80.0, None], "b": [20.0, None, None], "c": [50.0, 40.0, 90.0]},
                     index=["X", "Y", "Z"])
    w = {"a": 50.0, "b": 30.0, "c": 20.0}
    got = composite(f, w)
    assert got["X"] == pytest.approx((80 * 50 + 20 * 30 + 50 * 20) / 100)
    assert got["Y"] == pytest.approx((80 * 50 + 40 * 20) / 70)  # b's weight spread
    assert pd.isna(got["Z"])  # one factor is not enough
    assert scored_on(f, w).tolist() == [3, 2, 1]


def test_the_value_growth_weights_are_the_params_6m_row_without_momentum():
    weights = load_params().params.factors.weights["6m"]
    got = column_weights(weights, VALUE_GROWTH)
    assert got == {"pct_reported_growth": 17.2, "pct_quality": 34.5, "pct_valuation": 20.7}
    assert sum(column_weights(weights).values()) == pytest.approx(100.0)


def test_the_momentum_filter_drops_the_bottom_fifth_within_sector_and_keeps_unknowns():
    ret = pd.Series([float(i) for i in range(10)] + [None], index=list("ABCDEFGHIJK"))
    sectors = pd.Series("S", index=ret.index)
    keep = momentum_filter(ret, sectors)
    # percentiles 0, 11.1, 22.2, ...: A and B are below 20
    assert keep[~keep].index.tolist() == ["A", "B"]
    assert bool(keep["K"])
