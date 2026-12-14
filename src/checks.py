"""Reconcilation checks shown in the app"""
import numpy as np
import pandas as pd

from .channels import channel_gap
from .metrics import per_thousand, summarize_by


def run_checks(results: pd.DataFrame, response: pd.DataFrame, base: pd.DataFrame,
               info: dict | None = None) -> pd.DataFrame:
    rows = []

    def check(name, expected, actual, tol=0.01):
        ok = abs(float(expected) - float(actual)) <= tol
        rows.append({"check": name, "expected": float(expected), "actual": float(actual),
                     "status": "pass" if ok else "FAIL"})

    def note(name, value):
        rows.append({"check": name, "expected": np.nan, "actual": float(value), "status": "info"})

    check("Rows kept after both joins", len(results), len(base), tol=0)
    check("Total mailed = Campaign Results sum", results["mailed"].sum(), base["mailed"].sum())
    check("Total Net P/L = Campaign Results sum", results["net_pl"].sum(), base["net_pl"].sum())
    check("Gross orders = Campaign Response sum", response["gross_orders"].sum(), base["gross_orders"].sum())

    by_month = summarize_by(base, "mail_month")
    check("Months add up to total mailed", base["mailed"].sum(), by_month["mailed"].sum())
    check("Months add up to total Net P/L", base["net_pl"].sum(), by_month["net_pl"].sum())
    by_brand = summarize_by(base, "brand")
    check("Brands + unmatched add up to total Net P/L", base["net_pl"].sum(), by_brand["net_pl"].sum())

    hand = base["net_pl"].sum() * 1000 / base["mailed"].sum()
    check("Per 1,000 = sum(Net P/L) / sum(mailed) x 1,000", hand,
          per_thousand(base["net_pl"].sum(), base["mailed"].sum()), tol=1e-6)

    um = base[~base["catalog_matched"]]
    note("Rows without a catalog match (kept in totals)", len(um))
    note("Mailed without a catalog match", um["mailed"].sum())
    note("Net P/L without a catalog match", um["net_pl"].sum())
    note("Rows without a response record", int((~base["response_matched"]).sum()))
    note("Rows with a blank segment (kept in totals, never ranked)", int(base["segment"].isna().sum()))
    if "segment_raw" in base:
        note("Segment spellings merged by case", base["segment_raw"].nunique() - base["segment"].nunique())
    gap = channel_gap(base)
    note("Rows where channel orders != gross_orders", gap["rows"])
    note("Channel orders minus gross_orders (all rows)", gap["net_orders"])
    if info:
        note("Duplicate catalog offer codes dropped", info.get("catalog_duplicate_offers", 0))
        note("Duplicate response record_ids dropped", info.get("response_duplicate_ids", 0))
    return pd.DataFrame(rows)
