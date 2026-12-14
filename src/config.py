"""Settings: file paths, column names etc."""

import os 

RESULTS_PATH = os.getenv("RESULTS_PATH", "data/raw/campaign_results.xlsx")
RESPONSE_PATH = os.getenv("RESPONSE_PATH", "data/raw/campaign_response.xlsx")
CATALOG_PATH = os.getenv("CATALOG_PATH", "data/raw/offer_catalog.xlsx")

# join keys:
RECORD_KEY = "record_id"
OFFER_KEY = "offer_code"

CHANNEL_COLS = {
    "Mail": "mail_orders",
    "Phone": "phone_orders",
    "Web": "web_orders",
    "Unknown": "unknown_orders",
}

SEGMENT_MIN_MAILED = 10_000

UNNAMED_SEGMENTS = {"", "unknown", "n/a", "na", "none", "null", "unassigned", "nan", "<na>"}

MERGE_CASE_VARIANTS = True

UNMATCHED_LABEL = "(no catalog match)"
BLANK_SEGMENT_LABEL = "(blank segment)"