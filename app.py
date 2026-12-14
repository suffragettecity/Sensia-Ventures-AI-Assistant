"""One screen

Run:  streamlit run app.py
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import config as C
from src.actions import money, money2, pick_actions
from src.channels import channel_gap, channel_table
from src.checks import run_checks
from src.load import load_all
from src.metrics import summarize, summarize_by
from src.prepare import apply_filters, build_base
from src.segments import compare_groups, rank_groups

BLUE = "#257de0"        # selected month / gain
LIGHT_BLUE = "#b6d5f8"  # other months
ORANGE = "#f47230"      # loss
GRAY = "#9c9c9c"        # comparison month
GRID = "rgba(128,128,128,0.18)"

st.set_page_config(page_title="Campaign performance", layout="wide")


@st.cache_data(show_spinner="Loading data...")
def get_data(results_path, response_path, catalog_path):
    results, response, catalog = load_all(results_path, response_path, catalog_path)
    base, info = build_base(results, response, catalog)
    return results, response, base, info


try:
    results, response, base, info = get_data(C.RESULTS_PATH, C.RESPONSE_PATH, C.CATALOG_PATH)
except FileNotFoundError as e:
    st.error(f"Data file not found: {e}. Put the three Excel files in data/raw/ "
             "(names are set in src/config.py).")
    st.stop()


def style(fig, height=300):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10),
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0), bargap=0.35)
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="rgba(128,128,128,0.5)")
    return fig


money_col = st.column_config.NumberColumn(format="dollar")
int_col = st.column_config.NumberColumn(format="localized")
dec_col = st.column_config.NumberColumn(format="%.1f")
pct_col = st.column_config.NumberColumn(format="percent")

# ---------------------------------------------------------------- filters
months = sorted(base["mail_month"].dropna().unique())
brands = sorted(base.loc[base["catalog_matched"], "brand"].unique())
categories = sorted(base.loc[base["catalog_matched"], "category"].unique())

st.title("Campaign performance")
f1, f2, f3, f4, f5 = st.columns([1, 1, 1.4, 1.4, 1])
month_a = f1.selectbox("Month (by mail date)", months, index=len(months) - 1)
others = [m for m in months if m != month_a]
earlier = [m for m in others if m < month_a]
default_b = others.index(earlier[-1]) + 1 if earlier else 0
month_b_choice = f2.selectbox("Compare with", ["(none)"] + others, index=default_b)
month_b = None if month_b_choice == "(none)" else month_b_choice
sel_brands = f3.multiselect("Catalog brand", brands, placeholder="All brands")
sel_cats = f4.multiselect("Category", categories, placeholder="All categories")
src_min = f5.number_input("Min mailed, list sources", min_value=0,
                          value=C.SEGMENT_MIN_MAILED, step=1_000)

filtered = apply_filters(base, sel_brands, sel_cats)
fa = filtered[filtered["mail_month"] == month_a]
fb = filtered[filtered["mail_month"] == month_b] if month_b else None

um = base[~base["catalog_matched"]]
if sel_brands or sel_cats:
    st.caption(f"Filtered view. The {len(um):,} result rows with no catalog match "
               "are excluded because they have no brand or category.")
else:
    st.caption(f"Unfiltered view: all {len(base):,} result rows, including {len(um):,} with no "
               f"catalog match ({um['mailed'].sum():,.0f} mailed, {money(um['net_pl'].sum())} Net P/L).")

# ---------------------------------------------------------------- KPIs
sa = summarize(fa)
sb = summarize(fb) if fb is not None else None


def delta(key, fmt):
    if sb is None or pd.isna(sb[key]) or pd.isna(sa[key]):
        return None
    return f"{fmt(sa[key] - sb[key])} vs {month_b}"


def show(v, fmt):
    return "-" if pd.isna(v) else fmt(v)


k = st.columns(5)
k[0].metric("Volume mailed", f"{sa['mailed']:,.0f}",
            delta("mailed", lambda x: f"{x:+,.0f}"), delta_color="off")
k[1].metric("Actual Net P/L", money(sa["net_pl"]), delta("net_pl", money))
k[2].metric("Net P/L per 1,000 mailed", show(sa["net_pl_per_k"], money2), delta("net_pl_per_k", money2))
k[3].metric("Orders per 1,000 mailed", show(sa["orders_per_k"], lambda v: f"{v:.2f}"),
            delta("orders_per_k", lambda x: f"{x:+.2f}"))
k[4].metric("Net sales per net order", show(sa["sales_per_order"], money2),
            delta("sales_per_order", money2))

# ---------------------------------------------------------------- actions
seg_a = rank_groups(filtered, month_a, "segment", C.SEGMENT_MIN_MAILED, named_only=True)
src_a = rank_groups(filtered, month_a, "list_source", src_min, named_only=False)
actions = pick_actions(seg_a, src_a, month_a)

st.subheader("Recommended actions")
if not actions:
    st.info("No segment or list source clears the volume threshold with these filters.")
else:
    for col, a in zip(st.columns(len(actions)), actions):
        box = col.success if a["kind"] == "Scale up" else col.warning
        extra = ""
        if fb is not None:
            dim = "segment" if a["dimension"] == "segment" else "list_source"
            prev = summarize(fb[fb[dim] == a["name"]])
            if prev["mailed"] > 0:
                extra = (f"\n\nSame {a['dimension']} in {month_b}: {money2(prev['net_pl_per_k'])} per 1,000 "
                         f"on {prev['mailed']:,.0f} mailed.")
            else:
                extra = f"\n\nNot mailed in {month_b}."
        box(f"**{a['kind']}: {a['headline']}**\n\n{a['detail']}{extra}")

# ---------------------------------------------------------------- trend
st.subheader("Month by month")
trend = summarize_by(filtered, "mail_month").sort_values("mail_month")
t1, t2 = st.columns(2)

colors = [BLUE if m == month_a else (GRAY if m == month_b else LIGHT_BLUE) for m in trend["mail_month"]]
fig = go.Figure(go.Bar(x=trend["mail_month"], y=trend["mailed"], marker_color=colors,
                       hovertemplate="%{x}<br>%{y:,.0f} mailed<extra></extra>"))
fig.update_layout(title="Volume mailed")
fig = style(fig)
fig.update_xaxes(type="category")
t1.plotly_chart(fig, width="stretch")

fig = go.Figure(go.Bar(
    x=trend["mail_month"], y=trend["net_pl_per_k"],
    marker_color=[ORANGE if v < 0 else BLUE for v in trend["net_pl_per_k"].fillna(0)],
    customdata=np.c_[trend["mailed"], trend["net_pl"]],
    hovertemplate="%{x}<br>$%{y:,.2f} per 1,000 mailed<br>%{customdata[0]:,.0f} mailed"
                  "<br>Net P/L $%{customdata[1]:,.0f}<extra></extra>"))
fig.update_layout(title="Actual Net P/L per 1,000 mailed (orange = loss)")
fig = style(fig)
fig.update_xaxes(type="category")
fig.update_yaxes(tickprefix="$", tickformat=",.0f")
t2.plotly_chart(fig, width="stretch")


# ---------------------------------------------------------------- rankings
def ranking_table(dim, label, min_mailed, named_only):
    if month_b:
        t = compare_groups(filtered, month_a, month_b, dim, min_mailed, named_only)
        cols = {dim: label, "rank_a": f"Rank {month_a}", "mailed_a": f"Mailed {month_a}",
                "net_pl_a": f"Net P/L {month_a}", "net_pl_per_k_a": f"Per 1,000 {month_a}",
                "orders_per_k_a": f"Orders/1,000 {month_a}",
                "rank_b": f"Rank {month_b}", "mailed_b": f"Mailed {month_b}",
                "net_pl_per_k_b": f"Per 1,000 {month_b}", "per_k_change": "Change per 1,000"}
    else:
        t = rank_groups(filtered, month_a, dim, min_mailed, named_only)
        cols = {"rank": "Rank", dim: label, "mailed": "Mailed", "net_pl": "Net P/L",
                "net_pl_per_k": "Per 1,000", "orders_per_k": "Orders/1,000"}
    t = t[list(cols)].rename(columns=cols)
    cfg = {}
    for c in t.columns:
        if c.startswith(("Per 1,000", "Change", "Net P/L")):
            cfg[c] = money_col
        elif c.startswith(("Mailed", "Rank")):
            cfg[c] = int_col
        elif c.startswith("Orders"):
            cfg[c] = dec_col
    return t, cfg


st.subheader("Segments")
st.caption(f"Named segments with at least {C.SEGMENT_MIN_MAILED:,} mailed after filters, checked "
           "separately for each month. Empty rank = did not qualify that month. Blank segments "
           "stay in the totals but are never ranked.")
t, cfg = ranking_table("segment", "Segment", C.SEGMENT_MIN_MAILED, True)
st.dataframe(t, column_config=cfg, hide_index=True, width="stretch", height=380)

r1, r2 = st.columns([1.2, 1])
with r1:
    st.subheader("List sources")
    st.caption(f"List sources with at least {src_min:,} mailed after filters, per month.")
    t, cfg = ranking_table("list_source", "List source", src_min, False)
    st.dataframe(t, column_config=cfg, hide_index=True, width="stretch")
with r2:
    st.subheader(f"Brands, {month_a}")
    st.caption("All rows for the month; unmatched rows appear as their own line.")
    bt = summarize_by(fa, "brand").sort_values("net_pl")[
        ["brand", "mailed", "net_pl", "net_pl_per_k"]].rename(
        columns={"brand": "Brand", "mailed": "Mailed", "net_pl": "Net P/L", "net_pl_per_k": "Per 1,000"})
    st.dataframe(bt, hide_index=True, width="stretch", column_config={
        "Mailed": int_col, "Net P/L": money_col, "Per 1,000": money_col})

# ---------------------------------------------------------------- channel view
st.subheader("Order channel")
gap = channel_gap(fa)
st.caption("Orders per 1,000 mailed by the channel the order came in through. Net P/L is "
           "reported per mailing, not per channel, so this view explains performance through "
           f"response. In {month_a}, {gap['rows']:,} rows have channel counts that differ from "
           f"gross orders (net difference {gap['net_orders']:+,.0f} orders).")

ch = pd.concat([channel_table(fa, month_a)] + ([channel_table(fb, month_b)] if fb is not None else []),
               ignore_index=True)
c1, c2 = st.columns([1.3, 1])
fig = go.Figure()
for m, color in ((month_b, GRAY), (month_a, BLUE)):
    if m is None:
        continue
    d = ch[ch["month"] == m]
    fig.add_bar(x=d["channel"], y=d["orders_per_k"], name=m, marker_color=color,
                customdata=np.c_[d["orders"], d["share"] * 100],
                hovertemplate="%{x}<br>%{y:.2f} orders per 1,000 mailed<br>%{customdata[0]:,.0f} orders"
                              "<br>%{customdata[1]:.1f}% of orders<extra>" + m + "</extra>")
fig.update_layout(title="Orders per 1,000 mailed, by order channel", barmode="group")
fig = style(fig, height=340)
fig.update_layout(margin=dict(t=80), title=dict(y=0.97), legend=dict(y=1.04))
c1.plotly_chart(fig, width="stretch")
c2.dataframe(ch.rename(columns={"channel": "Channel", "orders": "Orders",
                                "orders_per_k": "Orders/1,000 mailed", "share": "Share of orders",
                                "month": "Month"}),
             hide_index=True, width="stretch",
             column_config={"Orders": int_col, "Orders/1,000 mailed": st.column_config.NumberColumn(format="%.2f"),
                            "Share of orders": pct_col})

# ---------------------------------------------------------------- checks
with st.expander("How the numbers are defined and checked"):
    st.markdown(
        "- **Month** is the calendar month of `mail_date`.\n"
        "- **Volume mailed** = sum of `mailed`. **Actual Net P/L** = sum of `net_pl` "
        "(not `predicted_pl`).\n"
        "- **Net P/L per 1,000 mailed** = sum(Net P/L) / sum(mailed) x 1,000. "
        "It's a ratio of sums, never an average of rates.\n"
        "- **Orders per 1,000 mailed** = sum(gross_orders) / sum(mailed) x 1,000. "
        "**Net sales per net order** = sum(net_sales) / sum(net_orders).\n"
        "- **Joins**: Results -> Response on `record_id` (1:1) and Results -> Catalog on "
        "`offer_code`. Both are left joins, so every result row stays in the unfiltered totals.\n"
        f"- **Segment ranking**: filters, then month, then named segments only, then at least "
        f"{C.SEGMENT_MIN_MAILED:,} mailed. The comparison month is checked on its own. "
        "Spellings that differ only by capitalisation are merged.\n"
        "- **Actions**: Scale up = highest per-1,000 among qualifying segments and list sources. "
        "Cut = largest total loss among them."
    )
    st.dataframe(run_checks(results, response, base, info), hide_index=True, width="stretch")
    if not seg_a.empty:
        top = seg_a.iloc[0]
        st.markdown(f"**Hand check, top segment '{top['segment']}' in {month_a}:** "
                    f"{money(top['net_pl'])} / {top['mailed']:,.0f} mailed x 1,000 = "
                    f"{money2(top['net_pl'] / top['mailed'] * 1000)} per 1,000.")
