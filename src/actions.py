import pandas as pd


def money (x:float):
    sign = "-" if x < 0 else ""
    return f"{sign}&{abs(x):,.0f}"

def money2(x: float):
    sign = "-" if x < 0 else ""
    return f"{sign}&{abs(x):,.0f}"


def _numbers(row, month):
     return (f"{money2(row['net_pl_per_k'])} Net P/L per 1,000 mailed on {row['mailed']:,.0f} mailed "
             f"({money(row['net_pl'])} total, {row['orders_per_k']:.1f} orders per 1,000) in {month}")
    

def pick_actions(seg_rank: pd.DataFrame, src_rank: pd.DataFrame, month: str):
    frames = []
    for label, dim, r in (("segment", "segment", seg_rank), ("list source", "list_source", src_rank)):
        if r is not None and not r.empty:
            t = r[[dim, "mailed", "net_pl", "net_pl_per_k", "orders_per_k"]].rename(columns={dim: "name"})
            t["dimension"] = label
            frames.append(t)
    if not frames:
            return []
    c = pd.concat(frames, ignore_index=True).dropna(subset=["net_pl_per_k"])
    if c.empty:
        return []

    actions = []
    best = c.loc[c["net_pl_per_k"].idxmax()]
    if best["net_pl_per_k"] > 0:
        actions.append({"kind": "Scale up",
                        "headline": f"Mail more of the {best['dimension']} '{best['name']}'",
                        "detail": f"Highest qualifying rate: {_numbers(best, month)}.",
                        **best.to_dict()})
    else:
        actions.append({"kind": "Hold",
                        "headline": "No qualifying group made money this month",
                        "detail": f"Best is the {best['dimension']} '{best['name']}': {_numbers(best, month)}.",
                        **best.to_dict()})

    rest = c.drop(index=best.name)
    if not rest.empty:
        worst = rest.loc[rest["net_pl"].idxmin()]
        if worst["net_pl"] < 0:
            actions.append({"kind": "Cut or rework",
                            "headline": f"Cut or rework the {worst['dimension']} '{worst['name']}'",
                            "detail": (f"Largest qualifying loss: {_numbers(worst, month)}. "
                                        f"Not mailing it would have avoided a {money(-worst['net_pl'])} loss."),
                            **worst.to_dict()})
        else:
            low = rest.loc[rest["net_pl_per_k"].idxmin()]
            actions.append({"kind": "Review",
                            "headline": f"Review the {low['dimension']} '{low['name']}'",
                            "detail": f"Lowest qualifying rate, still profitable: {_numbers(low, month)}.",
                            **low.to_dict()})
    return actions
    