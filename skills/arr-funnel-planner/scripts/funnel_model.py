#!/usr/bin/env python3
"""ARR funnel planner: back-solve MQLs from an ARR goal, then track actuals and forecast.

Usage:
  python funnel_model.py plan  inputs.json  [--out plan.json]   -> markdown plan to stdout, plan.json saved
  python funnel_model.py track plan.json actuals.(json|csv)      -> markdown scorecard + forecast

Standard library only.
"""
import argparse, csv, json, math, sys

GREEN_T, AMBER_T = -0.05, -0.15   # variance thresholds vs plan


def labels(start, n):
    y, m = map(int, start.split("-"))
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out


def money(x): return f"${x:,.0f}"
def num(x): return f"{x:,.0f}"
def pct(x): return "n/a" if x is None else f"{x*100:.1f}%"
def var(a, p): return None if not p else a / p - 1
def rag(v):
    if v is None: return "n/a"
    return "GREEN" if v >= GREEN_T else ("AMBER" if v >= AMBER_T else "RED")


def build_plan(inp):
    n = int(inp["period_months"])
    goal = float(inp["arr_goal"])
    deal = float(inp["avg_deal_arr"])
    opp_val = float(inp.get("avg_opp_value", deal))
    lag = int(inp.get("sales_cycle_months", 0))
    start = inp.get("start_month", "2026-01")
    flags = []

    # blended rates (optionally from per-source data: the "moneyball" view)
    sources = inp.get("sources") or []
    if sources:
        tot = sum(s["share"] for s in sources)
        if abs(tot - 1) > 0.01:
            flags.append(f"Source shares sum to {tot:.2f}, not 1.00; normalized.")
        m2o = sum(s["share"] / tot * s["mql_to_opp"] for s in sources)
        m2w = sum(s["share"] / tot * s["mql_to_won"] for s in sources)
    else:
        m2o, m2w = float(inp["mql_to_opp"]), float(inp["mql_to_won"])
    if m2w > m2o:
        raise SystemExit("mql_to_won cannot exceed mql_to_opp (every win starts as an opportunity).")
    o2w = m2w / m2o
    val = float(inp.get("mql_validation_rate", 1.0))
    if val < m2o:
        flags.append("Validation rate is below MQL-to-opp rate; check the definitions.")
    if o2w >= 0.5:
        flags.append(f"Implied opp-to-won rate is {pct(o2w)}; confirm against your history.")

    credit = float(inp.get("existing_pipeline_arr", 0)) * float(inp.get("existing_pipeline_win_rate", 0))
    new_goal = max(goal - credit, 0)

    w = inp.get("seasonality") or [1] * n
    if len(w) != n:
        raise SystemExit("seasonality must have one weight per month.")
    sw = sum(w); w = [x / sw for x in w]

    deals_needed = math.ceil(new_goal / deal)
    mqls_needed = math.ceil(deals_needed / m2w)
    opps_needed = math.ceil(mqls_needed * m2o)
    pipeline_needed = opps_needed * opp_val

    deals_new = [new_goal * wi / deal for wi in w]
    mql_for_booking = [d / m2w for d in deals_new]            # MQLs feeding each booking month
    avg_sustain = sum(mql_for_booking) / n
    pre_period = sum(mql_for_booking[:lag])                    # must already be in funnel at start
    months = labels(start, n)
    rows = []
    for g in range(n):
        mq = mql_for_booking[g + lag] if g + lag < n else avg_sustain
        rows.append({
            "month": months[g],
            "bookings_plan": goal * w[g],
            "deals_plan": goal * w[g] / deal,
            "mql_plan": mq,
            "validated_plan": mq * val,
            "opp_plan": mq * m2o,
        })

    sens = []
    for rf in (0.8, 1.0, 1.2):
        line = []
        for df in (0.8, 1.0, 1.2):
            line.append(math.ceil(new_goal / (deal * df) / (m2w * rf)))
        sens.append(line)

    per_source = []
    for s in sources:
        per_source.append({"name": s["name"], "mqls": math.ceil(mqls_needed * s["share"] / (sum(x["share"] for x in sources)))})

    plan = {
        "inputs": {**inp, "mql_to_opp": m2o, "mql_to_won": m2w, "avg_opp_value": opp_val,
                   "sales_cycle_months": lag, "start_month": start},
        "derived": {"opp_to_won": o2w, "existing_pipeline_credit": credit, "new_arr_from_new_mqls": new_goal,
                    "deals_needed": deals_needed, "mqls_needed": mqls_needed, "opps_needed": opps_needed,
                    "pipeline_needed": pipeline_needed, "pipeline_coverage": pipeline_needed / goal,
                    "pre_period_mqls": pre_period, "validated_needed": math.ceil(mqls_needed * val)},
        "monthly": rows, "sensitivity": sens, "per_source": per_source, "flags": flags,
    }
    return plan


def plan_md(p):
    i, d = p["inputs"], p["derived"]
    o = []
    o.append("## Funnel plan\n")
    o.append("| Assumption | Value |\n|---|---|")
    o.append(f"| ARR goal | {money(i['arr_goal'])} over {i['period_months']} months from {i['start_month']} |")
    o.append(f"| Avg ARR per won deal | {money(i['avg_deal_arr'])} |")
    o.append(f"| Avg opportunity value | {money(i['avg_opp_value'])} |")
    o.append(f"| MQL to opportunity | {pct(i['mql_to_opp'])} |")
    o.append(f"| MQL to won (conversion) | {pct(i['mql_to_won'])} |")
    o.append(f"| Implied opp to won | {pct(d['opp_to_won'])} |")
    o.append(f"| Sales cycle (MQL to booking) | {i['sales_cycle_months']} months |")
    if d["existing_pipeline_credit"]:
        o.append(f"| Credit from existing pipeline | {money(d['existing_pipeline_credit'])} |")
    o.append("\n## What it takes to hit the goal\n")
    o.append(f"- Won deals needed: **{num(d['deals_needed'])}**")
    o.append(f"- MQLs needed: **{num(d['mqls_needed'])}**" + (f" ({num(d['validated_needed'])} validated)" if i.get('mql_validation_rate') else ""))
    o.append(f"- Opportunities needed: **{num(d['opps_needed'])}** (about {money(d['pipeline_needed'])} of pipeline, {d['pipeline_coverage']:.1f}x coverage of the goal)")
    if i["sales_cycle_months"]:
        o.append(f"- About {num(d['pre_period_mqls'])} MQLs feeding the first {i['sales_cycle_months']} booking month(s) must already be in the funnel at the start.")
    if p["per_source"]:
        o.append("- MQLs by source: " + ", ".join(f"{s['name']} {num(s['mqls'])}" for s in p["per_source"]))
    o.append("\n## Monthly plan\n")
    o.append("| Month | Bookings plan | Won deals | MQLs to generate | Validated | Opps to create |\n|---|---|---|---|---|---|")
    for r in p["monthly"]:
        o.append(f"| {r['month']} | {money(r['bookings_plan'])} | {r['deals_plan']:.1f} | {num(r['mql_plan'])} | {num(r['validated_plan'])} | {num(r['opp_plan'])} |")
    if i["sales_cycle_months"]:
        o.append(f"\n_MQLs generated in the last {i['sales_cycle_months']} month(s) feed next period's bookings, so they are set to the period average._")
    o.append("\n## Sensitivity: MQLs needed\n")
    o.append("| Conversion vs plan \\ Deal size vs plan | -20% | plan | +20% |\n|---|---|---|---|")
    for lab, line in zip(("-20% conversion", "plan conversion", "+20% conversion"), p["sensitivity"]):
        o.append(f"| {lab} | " + " | ".join(num(x) for x in line) + " |")
    if p["flags"]:
        o.append("\n## Flags\n" + "\n".join(f"- {f}" for f in p["flags"]))
    return "\n".join(o)


def load_actuals(path):
    if path.lower().endswith(".csv"):
        rows = list(csv.DictReader(open(path, newline="")))
    else:
        rows = json.load(open(path))
    out = []
    for r in rows:
        d = {"month": r["month"]}
        for k in ("mqls", "validated", "opps", "won", "bookings_arr", "atr", "churned_arr"):
            v = r.get(k)
            d[k] = None if v in (None, "") else float(v)
        out.append(d)
    return out


def track(plan, act):
    i, mp = plan["inputs"], plan["monthly"]
    n, lag = int(i["period_months"]), int(i["sales_cycle_months"])
    goal, deal = float(i["arr_goal"]), float(i["avg_deal_arr"])
    k = len(act)
    if not 1 <= k <= n:
        raise SystemExit("Need between 1 and period_months months of actuals.")
    S = lambda key: sum((a[key] or 0) for a in act)
    P = lambda key: sum(r[key] for r in mp[:k])
    mq, op, won, bk = S("mqls"), S("opps"), S("won"), S("bookings_arr")
    o = [f"## Monthly scorecard through {act[-1]['month']}\n"]

    o.append("| Metric | Type | Plan to date | Actual to date | Variance | Status |\n|---|---|---|---|---|---|")
    stat = {}
    for name, typ, p_, a_ in (("MQLs", "Leading", P("mql_plan"), mq), ("Opportunities", "Leading", P("opp_plan"), op),
                              ("Won deals", "Lagging", P("deals_plan"), won), ("Bookings (ARR)", "Lagging", P("bookings_plan"), bk)):
        v = var(a_, p_); stat[name] = v
        f = money if "ARR" in name else num
        o.append(f"| {name} | {typ} | {f(p_)} | {f(a_)} | {pct(v)} | {rag(v)} |")

    m2o_a = op / mq if mq else None
    matured = max(k - lag, 0)                       # months old enough to have closed
    mq_m = sum((a["mqls"] or 0) for a in act[:matured])
    op_m = sum((a["opps"] or 0) for a in act[:matured])
    o2w_a = won / op_m if op_m else None            # cycle-adjusted approximation
    m2w_adj = won / mq_m if mq_m else None
    reliable = matured >= 2
    deal_a = bk / won if won else None
    o.append("\n| Rate | Target | Actual | Variance |\n|---|---|---|---|")
    o.append(f"| MQL to opp | {pct(i['mql_to_opp'])} | {pct(m2o_a)} | {pct(var(m2o_a, i['mql_to_opp']) if m2o_a else None)} |")
    o2w_t = i["mql_to_won"] / i["mql_to_opp"]
    o.append(f"| Opp to won (cycle-adjusted) | {pct(o2w_t)} | {pct(o2w_a)} | {pct(var(o2w_a, o2w_t) if o2w_a else None)} |")
    if any(a["validated"] for a in act) and i.get("mql_validation_rate"):
        vr = S("validated") / mq if mq else None
        o.append(f"| MQL validation rate | {pct(i['mql_validation_rate'])} | {pct(vr)} | {pct(var(vr, i['mql_validation_rate']) if vr else None)} |")
    o.append(f"| MQL to won (lag-adjusted) | {pct(i['mql_to_won'])} | {pct(m2w_adj)} | {pct(var(m2w_adj, i['mql_to_won']) if m2w_adj else None)} |")
    o.append(f"| Avg ARR per won deal | {money(deal)} | {money(deal_a) if deal_a else 'n/a'} | {pct(var(deal_a, deal) if deal_a else None)} |")
    if not reliable:
        o.append(f"\n_Note: with a {lag}-month sales cycle only {matured} month(s) of MQLs have had time to close, so won-based rates are not yet reliable. The forecast uses plan rates and win-rate diagnosis is deferred._")

    # lead / lag diagnosis
    lead_worst = min([v for v in (stat["MQLs"], stat["Opportunities"]) if v is not None], default=None)
    lag_v = stat["Bookings (ARR)"]
    o.append("\n## Are we leading or lagging?\n")
    o.append(f"- Leading indicators (MQLs, opps): **{rag(lead_worst)}**. Lagging (bookings): **{rag(lag_v)}**.")
    dx = []
    if stat["MQLs"] is not None and stat["MQLs"] < GREEN_T:
        dx.append(f"MQL volume is {pct(stat['MQLs'])} vs plan: a lead-generation gap (campaigns, events, conferences). Check which sources are under-delivering.")
    qv = var(m2o_a, i["mql_to_opp"]) if m2o_a else None
    if qv is not None and qv < GREEN_T:
        dx.append(f"MQL-to-opp is {pct(m2o_a)} vs {pct(i['mql_to_opp'])} target: a lead-quality or follow-up gap. Review validation rejects and reason codes, and SDR speed-to-lead.")
    wv = var(o2w_a, o2w_t) if (o2w_a and reliable) else None
    if wv is not None and wv < GREEN_T:
        dx.append(f"Opp-to-won is {pct(o2w_a)} vs {pct(o2w_t)}: a win-rate gap. Run the Anatomy of a Deal review on recent losses.")
    sv = var(deal_a, deal) if deal_a else None
    if sv is not None and sv < GREEN_T:
        dx.append(f"Average deal is {money(deal_a)} vs {money(deal)} plan: check ICP fit, packaging, and discounting.")
    if lag_v is not None and lead_worst is not None and lag_v < GREEN_T and lag_v < lead_worst - 0.10:
        dx.append("Bookings are further behind than the funnel inputs explain: the shortfall likely sits in pipeline that was already open at the start (existing-pipeline conversion or slipped close dates). Review the open pipeline deal by deal.")
    if lag_v is not None and lag_v < GREEN_T and not dx:
        dx.append("Leading indicators are on plan but bookings are behind: likely sales-cycle timing. Expect catch-up within the cycle length; recheck next month.")
    if not dx:
        dx.append("On or ahead of plan on volume, conversion, and deal size.")
    o += [f"- {x}" for x in dx]

    # forecast
    rate = m2w_adj if (m2w_adj and reliable) else i["mql_to_won"]
    deal_f = deal_a if deal_a else deal
    recent = [a["mqls"] or 0 for a in act[-3:]]
    runrate = sum(recent) / len(recent)
    credit = plan["derived"]["existing_pipeline_credit"]
    w_rem = {j: mp[j]["bookings_plan"] / goal for j in range(n)}

    def landing(rm, vm):
        tot = bk
        for j in range(k, n):
            g = j - lag
            if g < 0:
                tot += mp[j]["bookings_plan"]            # pre-period funnel: keep plan
            else:
                mqs = (act[g]["mqls"] or 0) if g < k else runrate * vm
                tot += mqs * rate * rm * deal_f
            tot += credit * w_rem[j]
        return tot

    lo, ba, hi = landing(0.85, 0.9), landing(1.0, 1.0), landing(1.15, 1.1)
    o.append("\n## Forecast landing\n")
    o.append("| Scenario | Landing ARR | vs goal |\n|---|---|---|")
    for name, v in (("Low", lo), ("Base", ba), ("High", hi)):
        o.append(f"| {name} | {money(v)} | {pct(v / goal - 1)} |")
    o.append(f"\n_Assumes recent MQL run-rate ({num(runrate)}/month), {pct(rate)} MQL-to-won, and {money(deal_f)} per deal. Low/high flex rate by 15% and volume by 10%._")
    gap = goal - ba
    if gap > 0:
        c = max(n - lag - k, 0)
        o.append(f"\n**Gap to goal (base): {money(gap)}.**")
        need = gap / (rate * deal_f)
        if c:
            o.append(f"To close it with new MQLs, generate about **{num(need / c)} extra MQLs per month** for the next {c} month(s) (only MQLs created in that window can still book this period).")
        else:
            o.append("It is too late for new MQLs to book in this period; the levers are conversion of open pipeline, deal size, and pull-forward.")
    else:
        o.append("\nBase case meets or exceeds the goal.")

    if any(a["atr"] for a in act):
        atr, ch = S("atr"), S("churned_arr")
        o.append(f"\n## Retention lens\n\n- ATR to date {money(atr)}; churned {money(ch)} ({pct(ch / atr if atr else None)}).")
        t = i.get("target_churn_rate")
        if t is not None:
            o.append(f"- Target churn rate {pct(t)}; variance {pct(var(ch / atr, t) if atr and t else None)} (positive means worse).")
        o.append(f"- Net new ARR to date (bookings minus churn): {money(bk - ch)}.")
    return "\n".join(o)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("plan"); a.add_argument("inputs"); a.add_argument("--out", default="plan.json")
    b = sub.add_parser("track"); b.add_argument("plan"); b.add_argument("actuals")
    args = ap.parse_args()
    if args.cmd == "plan":
        p = build_plan(json.load(open(args.inputs)))
        json.dump(p, open(args.out, "w"), indent=2)
        print(plan_md(p))
        print(f"\n(Plan saved to {args.out}. Keep it: upload it next month with actuals.)", file=sys.stderr)
    else:
        print(track(json.load(open(args.plan)), load_actuals(args.actuals)))


if __name__ == "__main__":
    main()
