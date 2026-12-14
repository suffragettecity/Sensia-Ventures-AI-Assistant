"""Order channel view: from the mail/phone/web and unknown columns.

Net P/L is only reported per result row, not per channel, so this view explains
performance through response: orders per 1,000 mailed and share of orders by channel.
"""

import numpy as np
import pandas as pd

from . import config as C


def channel_table(df: pd.DataFrame, label:str):
    mailed = df["mailed"].sum()
    rows = []
    for name, col in C.CHANNEL_COLS.items():
        rows.append({"channel": name, "orders": float(df[col].sum())})
    t = pd.DataFrame(rows)
    total = t["orders"].sum()
    t["orders_per_k"] = t["orders"] / mailed * 1000 if mailed else np.nan
    t["share"] = t["orders"] / total if total else np.nan
    t["month"] = label
    return t

def channel_gap(df: pd.DataFrame):
    """Rows where the channel columns don't add up to gross_orders"""
    ch = df[list(C.CHANNEL_COLS.values())].sum(axis=1)
    diff = ch - df["gross_orders"]
    return {"rows": int((diff != 0).sum()), "net_orders": float(diff.sum()),
            "gross_orders": float(df["gross_orders"].sum())}