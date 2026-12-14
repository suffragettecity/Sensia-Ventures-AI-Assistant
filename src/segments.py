"""Rankings with the volume threshold.

Order of operations:
  1. brand / category filters already applied to `df`
  2. keep one month (month of mail_date)
  3. segments only: drop blank / unnamed values
  4. group and sum
  5. keep groups with mailed >= threshold
The comparison month goes through the same steps on its own.
"""

import pandas as pd

from . import config as C
from .metrics import summarize_by

def is_named(s: pd.Series):
    low = s.astype("string").str.strip().str.lower()
    return low.notna() & ~low.isin(C.UNNAMED_SEGMENTS)


def rank_groups(df, month, dim, min_mailed=C.SEGMENT_MIN_MAILED, named_only=True):
    d = df[df["mail_month"] == month]
    if named_only:
        d = d[is_named(d[dim])]
    g = summarize_by(d, dim)
    g = g[g["mailed"] >= min_mailed]
    g = g.sort_values("net_pl_per_k", ascending=False).reset_index(drop=True)
    g.insert(0, "rank", range(1, len(g) + 1))
    return g

def compare_groups(df, month_a, month_b, dim, min_mailed=C.SEGMENT_MIN_MAILED, named_only=True):
    a = rank_groups(df, month_a, dim, min_mailed, named_only)
    b = rank_groups(df, month_b, dim, min_mailed, named_only)
    m = a.merge(b, on=dim, how="outer", suffixes=("_a", "_b"))
    m["per_k_change"] = m["net_pl_per_k_a"] - m["net_pl_per_k_b"]
    return m.sort_values(["rank_a", "rank_b"], na_position="last").reset_index(drop=True)


