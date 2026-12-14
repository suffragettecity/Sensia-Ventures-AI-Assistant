"""Read-only query layer for the assistant.

The assistant can only call the methods listed in TOOLS below. They read the
loaded tables and return numbers; none of them writes, deletes or changes data.
They reuse the dashboard's own code (load -> build_base -> metrics), so the
assistant and the dashboard always use the same definitions.
"""
import hashlib
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import config as C
from .checks import run_checks
from .load import load_all
from .metrics import summarize, summarize_by
from .prepare import build_base

CHANNELS = C.CHANNEL_COLS  # {"Mail": "mail_orders", ...}
GROUPS = {"none": None, "month": "mail_month", "segment": "segment",
          "list_source": "list_source", "brand": "brand", "category": "category",
          "channel": "channel"}
SORTS = ["mailed", "net_pl", "net_pl_per_k", "orders_per_k"]

DEFINITIONS = {
    "month": "calendar month of mail_date",
    "mailed": "sum(mailed)",
    "net_pl": "sum(net_pl), actual (predicted_pl is not used)",
    "net_pl_per_k": "sum(net_pl) / sum(mailed) x 1,000",
    "orders_per_k": "sum(gross_orders) / sum(mailed) x 1,000",
    "channel orders": "mail_orders, phone_orders, web_orders, unknown_orders from Campaign Response",
    "segment threshold": f"named segments with >= {C.SEGMENT_MIN_MAILED:,} mailed after filters, per month",
}


def _file_hash(path) -> str:
    p = Path(path)
    return hashlib.md5(p.read_bytes()).hexdigest()[:10] if p.exists() else "missing"


def _r(x, nd=2):
    return None if pd.isna(x) else round(float(x), nd)


class DataStore:
    def __init__(self):
        self.base = None
        self.previous = None   # snapshot before the last refresh
        self.load()

    # ------------------------------------------------------------ loading
    def load(self):
        """Read the workbooks in data/raw. Called at start and by /refresh in the CLI."""
        if self.base is not None:
            self.previous = {"base": self.base, "files": self.files, "loaded_at": self.loaded_at}
        self.results, self.response, catalog = load_all()
        self.base, self.info = build_base(self.results, self.response, catalog)
        self.files = {name: _file_hash(path) for name, path in
                      (("Campaign_Results", C.RESULTS_PATH), ("Campaign_Response", C.RESPONSE_PATH),
                       ("Offer_Catalog", C.CATALOG_PATH))}
        self.loaded_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ------------------------------------------------------------ tool 1
    def list_options(self) -> dict:
        b = self.base
        named = b["segment"].dropna()
        return {
            "loaded_at": self.loaded_at,
            "months": sorted(b["mail_month"].dropna().unique().tolist()),
            "brands": sorted(b.loc[b["catalog_matched"], "brand"].unique().tolist()),
            "categories": sorted(b.loc[b["catalog_matched"], "category"].unique().tolist()),
            "list_sources": sorted(b["list_source"].dropna().unique().tolist()),
            "segment_count": int(named.nunique()),
            "channels": list(CHANNELS),
            "definitions": DEFINITIONS,
        }

    # ------------------------------------------------------------ tool 2
    def get_metrics(self, months=None, brands=None, categories=None, segments=None,
                    list_sources=None, group_by="none", sort_by="mailed", limit=25) -> dict:
        b = self.base
        notes = []
        filters = {}

        # Match filter values case-insensitively against what exists in the data.
        def resolve(name, values, column, pool=None):
            if not values:
                return None
            pool = pool if pool is not None else b[column].dropna().unique()
            lookup = {str(v).lower(): v for v in pool}
            found = [lookup[str(v).lower()] for v in values if str(v).lower() in lookup]
            missing = [v for v in values if str(v).lower() not in lookup]
            if missing:
                notes.append(f"{name} not found in the data: {missing}.")
            filters[name] = found
            return found

        m = resolve("months", months, "mail_month")
        br = resolve("brands", brands, "brand", b.loc[b["catalog_matched"], "brand"].unique())
        ca = resolve("categories", categories, "category", b.loc[b["catalog_matched"], "category"].unique())
        sg = resolve("segments", segments, "segment")
        ls = resolve("list_sources", list_sources, "list_source")

        df = b
        for col, vals in (("mail_month", m), ("brand", br), ("category", ca),
                          ("segment", sg), ("list_source", ls)):
            if vals is not None:
                df = df[df[col].isin(vals)]

        if br is not None or ca is not None:
            um = b[~b["catalog_matched"]]
            notes.append(f"Brand/category filter excludes {len(um)} rows with no catalog match "
                         f"({um['mailed'].sum():,.0f} mailed in all months).")

        all_months = sorted(b["mail_month"].dropna().unique())
        period = ", ".join(map(str, months)) if months else f"all months ({all_months[0]} to {all_months[-1]})"
        out = {"period": period, "filters": filters or "none", "group_by": group_by}

        if df.empty:
            notes.append("No rows match these filters, so there is nothing to report.")
            out.update(rows=[], totals=None, coverage_notes=notes)
            return out

        # Coverage checks on the rows actually used
        no_resp = df[~df["response_matched"]]
        if len(no_resp):
            notes.append(f"{len(no_resp)} rows ({no_resp['mailed'].sum():,.0f} mailed, months "
                         f"{sorted(no_resp['mail_month'].unique())}) have no Campaign Response record, "
                         "so their orders and channels count as 0. Order metrics are understated.")
        ch_sum = df[list(CHANNELS.values())].sum(axis=1)
        gap = df[ch_sum != df["gross_orders"]]
        if len(gap) and group_by == "channel":
            notes.append(f"{len(gap)} rows have channel orders that differ from gross_orders "
                         f"(net {(ch_sum - df['gross_orders']).sum():+,.0f} orders).")

        totals = summarize(df)
        out["totals"] = {k: _r(totals[k]) for k in
                         ("mailed", "net_pl", "net_pl_per_k", "gross_orders", "orders_per_k")}
        out["totals"]["rows"] = int(len(df))
        out["totals"]["channel_orders"] = {k: int(df[v].sum()) for k, v in CHANNELS.items()}

        col = GROUPS.get(group_by)
        if group_by == "channel":
            mailed = df["mailed"].sum()
            rows = [{"channel": k, "orders": int(df[v].sum()),
                     "orders_per_k": _r(df[v].sum() / mailed * 1000) if mailed else None}
                    for k, v in CHANNELS.items()]
            total = sum(r["orders"] for r in rows)
            for r in rows:
                r["share_of_orders"] = _r(r["orders"] / total, 4) if total else None
            out.update(rows=rows, coverage_notes=notes)
            return out

        if col is None:
            out.update(rows=[], coverage_notes=notes)
            return out

        keys = [col]
        if group_by == "segment":
            keys = ["mail_month", "segment"]          # threshold is checked per month
            df = df.assign(segment=df["segment"].fillna(C.BLANK_SEGMENT_LABEL))
        g = summarize_by(df, keys)
        for name, c in CHANNELS.items():
            g[f"{name.lower()}_orders"] = df.groupby(keys, observed=True)[c].sum().values
        if group_by == "segment":
            g["named"] = g["segment"] != C.BLANK_SEGMENT_LABEL
            g["meets_threshold"] = g["named"] & (g["mailed"] >= C.SEGMENT_MIN_MAILED)
            below = int((~g["meets_threshold"]).sum())
            if below:
                notes.append(f"{below} segment-month rows are blank or under {C.SEGMENT_MIN_MAILED:,} "
                             "mailed. Do not rank them; their per-1,000 rates are unreliable.")
            g = g.sort_values(["meets_threshold", sort_by], ascending=[False, False])
        else:
            g = g.sort_values(sort_by, ascending=False)

        keep = keys + ["mailed", "net_pl", "net_pl_per_k", "gross_orders", "orders_per_k"] + \
            [f"{n.lower()}_orders" for n in CHANNELS] + \
            (["meets_threshold"] if group_by == "segment" else [])
        g = g[keep]
        if len(g) > limit:
            notes.append(f"Showing {limit} of {len(g)} rows (sorted by {sort_by}).")
            g = g.head(limit)
        rows = []
        for rec in g.to_dict("records"):
            rows.append({k: (_r(v) if isinstance(v, float) else v) for k, v in rec.items()})
        out.update(rows=rows, coverage_notes=notes)
        return out

    # ------------------------------------------------------------ tool 3
    def what_changed(self) -> dict:
        if self.previous is None:
            return {"available": False, "note": "No refresh has happened in this session yet."}
        old, new = self.previous["base"], self.base
        changed_files = [f for f in self.files if self.files[f] != self.previous["files"].get(f)]

        def month_table(df):
            return summarize_by(df, "mail_month").set_index("mail_month")[
                ["mailed", "net_pl", "net_pl_per_k", "gross_orders"]]

        mt = month_table(old).join(month_table(new), how="outer", lsuffix="_before", rsuffix="_after")
        for c in ("mailed", "net_pl", "gross_orders"):
            mt[f"{c}_change"] = mt[f"{c}_after"].fillna(0) - mt[f"{c}_before"].fillna(0)
        months_rows = [{"month": k, **{c: _r(v) for c, v in r.items()}}
                       for k, r in mt.to_dict("index").items()]

        def movers(dim):
            o = summarize_by(old, ["mail_month", dim]).set_index(["mail_month", dim])
            n = summarize_by(new, ["mail_month", dim]).set_index(["mail_month", dim])
            j = o[["mailed", "net_pl"]].join(n[["mailed", "net_pl"]], how="outer",
                                             lsuffix="_before", rsuffix="_after").fillna(0)
            j["net_pl_change"] = j["net_pl_after"] - j["net_pl_before"]
            j["mailed_change"] = j["mailed_after"] - j["mailed_before"]
            j = j[(j["net_pl_change"].abs() > 0.5) | (j["mailed_change"] != 0)]
            j = j.reindex(j["net_pl_change"].abs().sort_values(ascending=False).index).head(8)
            return [{"month": k[0], dim: k[1], **{c: _r(v) for c, v in r.items()}}
                    for k, r in j.to_dict("index").items()]

        def coverage(df):
            return {"rows": int(len(df)),
                    "rows_without_response": int((~df["response_matched"]).sum()),
                    "rows_without_catalog_match": int((~df["catalog_matched"]).sum()),
                    "rows_with_blank_segment": int(df["segment"].isna().sum())}

        checks = run_checks(self.results, self.response, new, self.info)
        return {
            "available": True,
            "before_loaded_at": self.previous["loaded_at"], "after_loaded_at": self.loaded_at,
            "files_changed": changed_files,
            "totals": {"before": {k: _r(v) for k, v in summarize(old).items()
                                  if k in ("mailed", "net_pl", "net_pl_per_k", "gross_orders")},
                       "after": {k: _r(v) for k, v in summarize(new).items()
                                 if k in ("mailed", "net_pl", "net_pl_per_k", "gross_orders")}},
            "by_month": months_rows,
            "biggest_list_source_changes": movers("list_source"),
            "biggest_segment_changes": movers("segment"),
            "coverage_before": coverage(old), "coverage_after": coverage(new),
            "failed_checks": checks[checks["status"] == "FAIL"]["check"].tolist(),
        }


# Tool descriptions sent to Claude (JSON Schema).
_list = {"type": "array", "items": {"type": "string"}}
TOOLS = [
    {"name": "list_options",
     "description": "List the months, brands, categories, list sources and channels in the loaded data, "
                    "plus the metric definitions. Use it to check filter values exist.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_metrics",
     "description": "Read-only. Return volume mailed, actual Net P/L, Net P/L per 1,000 mailed, gross "
                    "orders, orders per 1,000 and orders by channel (Mail, Phone, Web, Unknown) for the "
                    "given filters, optionally grouped. Always returns period, filters and coverage notes. "
                    "group_by='segment' groups by month AND segment and flags meets_threshold.",
     "input_schema": {"type": "object", "properties": {
         "months": {**_list, "description": "YYYY-MM values, by month of mail_date. Omit for all months."},
         "brands": _list, "categories": _list, "segments": _list, "list_sources": _list,
         "group_by": {"type": "string", "enum": list(GROUPS)},
         "sort_by": {"type": "string", "enum": SORTS},
         "limit": {"type": "integer", "minimum": 1, "maximum": 100}}}},
    {"name": "what_changed",
     "description": "Compare the data before and after the latest /refresh: totals, each month, biggest "
                    "list source and segment changes, coverage counts and failed checks.",
     "input_schema": {"type": "object", "properties": {}}},
]


def run_tool(store: DataStore, name: str, args: dict) -> dict:
    if name == "list_options":
        return store.list_options()
    if name == "get_metrics":
        return store.get_metrics(**args)
    if name == "what_changed":
        return store.what_changed()
    return {"error": f"Unknown tool {name}"}