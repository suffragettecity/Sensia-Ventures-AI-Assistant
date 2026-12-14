import numpy as np
import pandas as pd


PER = 1_000

def _div(a, b, scale=1.0):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(b > 0, a / b * scale, np.nan)
    return out if out.ndim else float(out)

def per_thousand(net_pl, mailed):
    return _div(net_pl, mailed, PER)


SUM_COLS = ["mailed", "net_pl", "gross_orders", "net_orders", "refund_orders", "net_sales"]


def _add_ratios(d): 
    d["net_pl_per_k"] = per_thousand(d["net_pl"], d["mailed"])
    d["orders_per_k"] = _div(d["gross_orders"], d["mailed"], PER)
    d["sales_per_order"] = _div(d["net_sales"], d["net_orders"])
    d["refund_rate"] = _div(d["refund_orders"], d["gross_orders"])
    return d

def summarize(df: pd.DataFrame):
    d = {c: float(df[c].sum()) for c in SUM_COLS}
    d["rows"] = int(len(df))
    return _add_ratios(d)


def summarize_by(df: pd.DataFrame, by) -> pd.DataFrame:
    g = df.groupby(by, dropna=False, observed=True)[SUM_COLS].sum().reset_index()
    return _add_ratios(g)
