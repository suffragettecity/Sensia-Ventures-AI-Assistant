import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.load import clean_catalog, clean_response, clean_results  # noqa: E402
from src.prepare import build_base  # noqa: E402


@pytest.fixture
def frames():
    """Small hand-built data in the real file layout, with answers worked out by hand."""
    results = pd.DataFrame([
        # id, mail_date,   offer,   segment,            list_source, mailed, net_pl
        (1, "2026-07-05", "OF-A", "Alpha",             "Internal", 12000,  6000.0),
        (2, "2026-07-05", "OF-B", "Beta",              "Coops",     6000, -1200.0),
        (3, "2026-07-06", "OF-C", "Beta",              "Coops",     6000,   600.0),
        (4, "2026-07-07", "OF-X", "alpha",             "Internal",  1000,   -50.0),  # no catalog match, case variant
        (5, "2026-07-07", "OF-A", None,                "Internal", 20000,  1000.0),  # blank segment
        (6, "2026-08-03", "OF-A", "Alpha",             "Internal",  8000,  2000.0),  # below threshold in Aug
        (7, "2026-08-03", "OF-B", "Beta",              "Coops",    15000,  4500.0),
    ], columns=["record_id", "mail_date", "offer_code", "segment", "list_source", "mailed", "net_pl"])
    response = pd.DataFrame({
        "record_id": [1, 2, 3, 4, 5, 6, 7],
        "mail_orders": [100, 40, 50, 5, 100, 60, 200],
        "phone_orders": [150, 50, 60, 5, 90, 80, 180],
        "web_orders": [50, 10, 10, 0, 10, 10, 20],
        "unknown_orders": [0, 0, 0, 0, 0, 0, 0],
        "gross_orders": [300, 100, 120, 10, 200, 150, 400],
        "net_orders": [290, 95, 118, 10, 195, 148, 390],
        "refund_orders": [10, 5, 2, 0, 5, 2, 10],
        "gross_sales": [30000.0, 9000, 11000, 900, 18000, 14000, 36000],
        "refund_amount": [1000.0, 400, 200, 0, 500, 200, 900],
        "net_sales": [29000.0, 8600, 10800, 900, 17500, 13800, 35100],
    })
    catalog = pd.DataFrame({
        "offer_code": ["OF-A", "OF-B", "OF-C"],
        "brand": ["House Of Man", "BrandB", "House of man"],   # case variants of one brand
        "category": ["HOME", "HOME", "GARDEN"],
        "product_family": ["X", "Y", "Z"],
    })
    return clean_results(results), clean_response(response), clean_catalog(catalog)


@pytest.fixture
def built(frames):
    results, response, catalog = frames
    base, info = build_base(results, response, catalog)
    return results, response, base, info
