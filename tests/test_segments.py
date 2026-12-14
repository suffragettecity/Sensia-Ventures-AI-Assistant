from src.actions import pick_actions
from src.prepare import apply_filters
from src.segments import compare_groups, rank_groups


def test_threshold_named_only_and_case_merge(built):
    _, _, base, _ = built
    r = rank_groups(base, "2026-07", "segment").set_index("segment")
    assert set(r.index) == {"Alpha", "Beta"}
    assert r.loc["Alpha", "mailed"] == 13000
    assert abs(r.loc["Alpha", "net_pl_per_k"] - 5950 / 13000 * 1000) < 1e-9


def test_threshold_applied_after_filters(built):
    _, _, base, _ = built
    r = rank_groups(apply_filters(base, brands=["BrandB"]), "2026-07", "segment")
    assert "Beta" not in set(r["segment"])


def test_threshold_applied_separately_per_month(built):
    _, _, base, _ = built
    c = compare_groups(base, "2026-08", "2026-07", "segment").set_index("segment")
    assert c.loc["Alpha", "rank_a"] != c.loc["Alpha", "rank_a"]  
    assert c.loc["Alpha", "rank_b"] >= 1                          
    assert c.loc["Beta", "rank_a"] >= 1 and c.loc["Beta", "rank_b"] >= 1


def test_actions_carry_rate_and_volume(built):
    _, _, base, _ = built
    seg = rank_groups(base, "2026-07", "segment")
    src = rank_groups(base, "2026-07", "list_source", named_only=False)
    actions = pick_actions(seg, src, "2026-07")
    assert len(actions) == 2
    for a in actions:
        assert "per 1,000 mailed on" in a["detail"] and " mailed (" in a["detail"]
