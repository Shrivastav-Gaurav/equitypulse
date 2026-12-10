"""T26: factor percentiles to composites (spec, "Phase 1a horizon weights").

A composite is the weighted mean of a stock's factor percentiles. A factor the stock lacks has
its weight spread over the factors it has (never scored as zero); with fewer than MIN_FACTORS
it gets no composite. `scored_on` says how many factors a composite used.

The two composites recorded in docs/research/hypotheses.md (operational definitions, 2026-12-09):
value with growth, with the bottom 20% by 6m momentum filtered out, and the 6m momentum-led
composite. Their weights come from the params file's 6m row.
"""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

from equitypulse.factors.ranking import sector_percentiles

MIN_FACTORS = 2
MOMENTUM_FILTER_PCT = 20.0
COLUMN = {"momentum": "pct_momentum", "volume_delivery": "pct_volume_delivery",
          "reported_growth": "pct_reported_growth", "quality": "pct_quality",
          "valuation": "pct_valuation"}
VALUE_GROWTH = ("valuation", "reported_growth", "quality")


def composite(factors: pd.DataFrame, weights: Mapping[str, float], *,
              min_factors: int = MIN_FACTORS) -> pd.Series:
    """`weights` by column name; zero weights are ignored."""
    used = {c: w for c, w in weights.items() if w > 0}
    values = factors.reindex(columns=list(used))
    w = pd.Series(used, dtype=float)
    present = values.notna()
    total = present.mul(w, axis=1).sum(axis=1)
    score = values.fillna(0).mul(w, axis=1).sum(axis=1) / total.where(total > 0)
    return score.where(present.sum(axis=1) >= min_factors)


def scored_on(factors: pd.DataFrame, weights: Mapping[str, float]) -> pd.Series:
    used = [c for c, w in weights.items() if w > 0]
    return factors.reindex(columns=used).notna().sum(axis=1)


def column_weights(weights: Mapping[str, float], keep: tuple[str, ...] | None = None
                   ) -> dict[str, float]:
    """Params weights (by factor name) to column weights, optionally only `keep`."""
    return {COLUMN[f]: w for f, w in weights.items()
            if w > 0 and (keep is None or f in keep)}


def momentum_filter(ret_6m: pd.Series, sectors: pd.Series, *,
                    floor: float = MOMENTUM_FILTER_PCT) -> pd.Series:
    """True for stocks kept: at or above the floor percentile of 6m return within sector.
    A stock with no 6m return (a demerger in the window) is not filtered out on it."""
    pct = sector_percentiles(ret_6m, sectors)
    return pct.isna() | (pct >= floor)
