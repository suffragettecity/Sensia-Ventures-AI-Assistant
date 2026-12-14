"""Join results -> response (record_id) and results -> catalog (offer_code). Both LEFT joins."""

import pandas as pd

from . import config as C

def build_base(results: pd.DataFrame, response: pd.DataFrame,
               catalog: pd.DataFrame):
    info = {
        "response_duplicate_ids": int(response[C.RECORD_KEY].duplicated().sum()),
        "catalog_duplicate_offers": int(catalog[C.OFFER_KEY].duplicated().sum()),
    }
    resp = response.drop_duplicates(C.RECORD_KEY)
    cat = catalog.drop_duplicates(C.OFFER_KEY)[[C.OFFER_KEY, "brand", "category"]
                                                + (["product_family"] if "product_family" in catalog else [])]

    base = results.merge(resp, on=C.RECORD_KEY, how="left", validate="one_to_one", indicator="_resp")
    base["response_matched"] = base.pop("_resp").eq("both")
    resp_cols = [c for c in resp.columns if c != C.RECORD_KEY]
    base[resp_cols] = base[resp_cols].fillna(0)

    base = base.merge(cat, on=C.OFFER_KEY, how="left", validate="many_to_one", indicator="_cat")
    base["catalog_matched"] = base.pop("_cat").eq("both")
    for col in ("brand", "category", "product_family"):
        if col in base:
            base[col] = base[col].astype("string").fillna(C.UNMATCHED_LABEL)

    base["mail_month"] = base["mail_date"].dt.strftime("%Y-%m").astype("string")
    base["segment_label"] = base["segment"].fillna(C.BLANK_SEGMENT_LABEL)

    if len(base) != len(results):
        raise RuntimeError("A join changed the row count - check for duplicate keys.")
    return base, info

def apply_filters(base: pd.DataFrame, brands=None, categories=None):
    """No filter = every result row, including rows without a catalog match.
    Once a brand or category is picked, unmatched rows drop out (they have neither)."""
    df = base
    if brands:
        df = df[df["brand"].isin(brands)]
    if categories:
        df = df[df["category"].isin(categories)]
    return df
    