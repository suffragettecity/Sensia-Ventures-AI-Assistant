"""Read the three .xlsx files and tidy text values"""
from pathlib import Path
import pandas as pd

from . import config as C

def _read(path):
    path = Path(path)
    if path.suffix.lower() in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path, low_memory=False)


def _strip(s: pd.Series):
    s = s.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    return s.mask(s == "")

def canonical_case(s: pd.Series):
    """Map case variants to the most frequent spelling ('House of man' -> 'House Of Man')."""
    key = s.str.lower()
    counts = pd.DataFrame({"key": key, "val": s}).dropna().value_counts().reset_index()
    best = counts.sort_values("count", ascending=False).drop_duplicates("key")
    mapping = dict(zip(best["key"], best["val"]))
    return key.map(mapping).astype("string").where(s.notna())


def clean_results(df: pd.DataFrame):
    df = df.copy()
    df["mail_date"] = pd.to_datetime(df["mail_date"], errors="coerce")
    for col in ("mailed", "net_pl", "predicted_pl"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["mailed"] = df["mailed"].fillna(0)
    df["net_pl"] = df["net_pl"].fillna(0)
    for col in ("offer_code", "segment", "list_source", "campaign_group", "source_code"):
        if col in df.columns:
            df[col] = _strip(df[col])
    df["offer_code"] = df["offer_code"].str.upper()
    df["segment_raw"] = df["segment"]
    if C.MERGE_CASE_VARIANTS:
        df["segment"] = canonical_case(df["segment"])
    return df


def clean_response(df: pd.DataFrame):
    df = df.copy()
    for col in df.columns:
        if col != C.RECORD_KEY:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


def clean_catalog(df: pd.DataFrame):
    df = df.copy()
    for col in ("offer_code", "brand", "category", "product_family"):
        if col in df.columns:
            df[col] = _strip(df[col])
    df["offer_code"] = df["offer_code"].str.upper()
    df["brand"] = canonical_case(df["brand"])
    df["category"] = canonical_case(df["category"])
    return df[df["offer_code"].notna()]


def load_all(results_path=None, response_path=None, catalog_path=None):
    return (clean_results(_read(results_path or C.RESULTS_PATH)),
            clean_response(_read(response_path or C.RESPONSE_PATH)),
            clean_catalog(_read(catalog_path or C.CATALOG_PATH)))
