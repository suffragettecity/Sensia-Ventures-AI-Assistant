import math

import pandas as pd

from src.channels import channel_table
from src.checks import run_checks
from src.metrics import per_thousand, summarize
from src.prepare import apply_filters


def test_joins_keep_every_row(built):
    results, _, base, _ = built
    assert len(base) == len(results)
    assert (~base["catalog_matched"]).sum() == 1
    assert base["response_matched"].all()


def test_unfiltered_totals_include_unmatched_rows(built):
    results, _, base, _ = built
    s = summarize(apply_filters(base))
    assert s["mailed"] == results["mailed"].sum() == 68000
    assert s["net_pl"] == results["net_pl"].sum()


def test_filter_drops_unmatched_rows(built):
    _, _, base, _ = built
    f = apply_filters(base, brands=["House Of Man"])
    assert f["catalog_matched"].all()
    assert set(f["offer_code"]) == {"OF-A", "OF-C"}  # both brand spellings merged


def test_per_thousand_is_ratio_of_sums_not_average_of_rates():
    df = pd.DataFrame({"mailed": [1000, 100000], "net_pl": [100.0, -1000.0],
                       "gross_orders": 0, "net_orders": 0, "refund_orders": 0, "net_sales": 0.0})
    got = summarize(df)["net_pl_per_k"]
    assert math.isclose(got, -900 / 101000 * 1000)
    assert not math.isclose(got, (100 + -10) / 2)


def test_zero_mailed_gives_nan():
    assert math.isnan(per_thousand(50.0, 0))


def test_month_comes_from_mail_date(built):
    _, _, base, _ = built
    assert set(base["mail_month"]) == {"2026-07", "2026-08"}


def test_orders_per_thousand(built):
    _, _, base, _ = built
    s = summarize(base[base["mail_month"] == "2026-08"])
    assert math.isclose(s["orders_per_k"], 550 / 23000 * 1000)


def test_channel_table_orders_per_thousand(built):
    _, _, base, _ = built
    t = channel_table(base[base["mail_month"] == "2026-08"], "2026-08").set_index("channel")
    assert t.loc["Mail", "orders"] == 260
    assert math.isclose(t.loc["Mail", "orders_per_k"], 260 / 23000 * 1000)
    assert math.isclose(t["share"].sum(), 1.0)


def test_all_checks_pass(built):
    results, response, base, info = built
    checks = run_checks(results, response, base, info)
    assert (checks["status"] != "FAIL").all(), checks
