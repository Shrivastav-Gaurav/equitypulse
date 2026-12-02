"""Within-sector percentile ranks, 0 (lowest) to 100 (highest)."""

import pandas as pd

MIN_SECTOR_SIZE = 8  # params v1 factors.min_sector_size


def percentile(values: pd.Series) -> pd.Series:
    """0 for the lowest, 100 for the highest; ties share the average; NaN stays NaN."""
    valid = values.dropna()
    out = pd.Series(float("nan"), index=values.index)
    if len(valid) == 1:
        out[valid.index] = 50.0
    elif len(valid) > 1:
        ranks = valid.rank(method="average")
        out[valid.index] = (ranks - 1) / (len(valid) - 1) * 100.0
    return out


UNKNOWN_SECTOR = "UNKNOWN"


def _peer_groups(values: pd.Series, sectors: pd.Series, min_size: int) -> pd.Series:
    """True where a value is ranked within its sector; False where it falls back to the whole
    cross-section: a sector with fewer than `min_size` valid values (no parent group yet), or
    no sector at all (missing or UNKNOWN is not a peer group, however many share it)."""
    sectors = sectors.reindex(values.index)
    known = sectors.notna() & (sectors != UNKNOWN_SECTOR)
    sizes = values.notna().groupby(sectors.where(known)).transform("sum")
    return known & (sizes.reindex(values.index) >= min_size)


def sector_percentiles(
    values: pd.Series, sectors: pd.Series, *, min_size: int = MIN_SECTOR_SIZE
) -> pd.Series:
    """Percentile of each value within its sector, or against the whole cross-section where
    `sector_sources` says "fallback" (so a tiny sector never hands out 0s and 100s on two or
    three stocks, and stocks without a sector are never ranked only among themselves)."""
    sectors = sectors.reindex(values.index)
    within = _peer_groups(values, sectors, min_size)
    out = percentile(values)
    for _sector, idx in values[within].groupby(sectors[within]).groups.items():
        out.loc[idx] = percentile(values.loc[idx])
    return out


def sector_sources(
    values: pd.Series, sectors: pd.Series, *, min_size: int = MIN_SECTOR_SIZE
) -> pd.Series:
    """"sector" or "fallback" (ranked against the whole universe) per valid value; missing (NaN)
    where the value is missing."""
    within = _peer_groups(values, sectors, min_size)
    out = pd.Series(None, index=values.index, dtype=object)
    out[values.notna() & within] = "sector"
    out[values.notna() & ~within] = "fallback"
    return out
