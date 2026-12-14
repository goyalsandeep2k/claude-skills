---
name: arr-funnel-planner
description: Plans and tracks an ARR growth funnel. Interviews the user for the ARR goal, average deal and opportunity value in dollars, target MQL-to-opportunity and MQL-to-conversion rates, and sales cycle; back-solves how many MQLs, opportunities, and pipeline are needed and builds a monthly plan; then each month takes actuals, scores leading vs lagging indicators, and forecasts where ARR will land. Use this whenever the user mentions ARR or bookings targets, MQLs, funnel or conversion rates, pipeline coverage, demand generation planning, "how many leads do we need", forecasting, or a monthly funnel/GTM review, even if they never name the skill.
---

# ARR Funnel Planner

Two modes. Work out which one the user is in:

- **Plan mode:** no plan exists yet. Interview, back-solve, produce the monthly plan.
- **Monthly check-in mode:** the user brings a saved `plan.json` (or the key inputs) plus actuals. Score, diagnose, forecast.

## Plan mode

### 1. Interview (short batches, skip what's already known)

Ask conversationally, a few questions at a time, never a wall of fifteen. Use tappable-choice tools if available; otherwise plain questions.

**A. Goal**
- What ARR do you need to book (net new ARR), over what period (start month, number of months)?

**B. Deal economics**
- What does an average closed-won deal represent in ARR dollars?
- What does an average opportunity represent in dollars (pipeline value), if different?
- How long from MQL to closed-won (months)?

**C. Funnel rates**
- Target MQL-to-opportunity rate.
- Target MQL-to-conversion rate (closed-won).
- If SDRs validate MQLs: what share of MQLs are accepted?
- What are today's actual rates? If targets are well above the baseline, say so, plan on the baseline, and show the target as a stretch scenario (run the model twice).

**D. Optional refinements (ask once; accept "skip")**
- Open pipeline already in flight (ARR and expected win rate).
- Seasonality or back-loaded months.
- Lead sources (email campaigns, events, conferences) with each source's share and conversion, so the plan shows MQLs by source.
- ATR (available to renew) and target churn rate, for the retention lens.

Confirm the assumptions in a short table before computing.

### 2. Compute

Write an `inputs.json` (fields in `assets/inputs.example.json`; rates as decimals, e.g. 0.20) and run:

```
python3 scripts/funnel_model.py plan inputs.json --out plan.json
```

Fields: `arr_goal`, `period_months`, `start_month` (YYYY-MM), `avg_deal_arr`, `avg_opp_value`, `sales_cycle_months`, `mql_to_opp`, `mql_to_won`, optional `mql_validation_rate`, `seasonality` (one weight per month), `existing_pipeline_arr`, `existing_pipeline_win_rate`, `sources` (name, share, mql_to_opp, mql_to_won), `target_churn_rate`.

If the script isn't available (for example, only this SKILL.md was installed) or code can't run, do the math by hand and say so:
- new goal = ARR goal - (open pipeline ARR x its win rate)
- won deals = new goal / avg ARR per deal; MQLs = deals / MQL-to-won; opportunities = MQLs x MQL-to-opp
- pipeline = opportunities x avg opportunity value; coverage = pipeline / ARR goal
- implied opp-to-won = MQL-to-won / MQL-to-opp (must not exceed 100%)
- MQLs for a booking month are generated `sales cycle` months earlier
- sensitivity: recompute MQLs with conversion and deal size at -20% and +20%

Monthly tracking math (variance, cycle-adjusted rates, forecast) is in `references/forecast-method.md` when available.

### 3. Rationalize the result

Present the script's output, then interpret it:
- How many MQLs, opportunities, and pipeline dollars the goal requires, and the monthly generation schedule.
- What must already be in the funnel at the start, because of the sales cycle.
- The three levers (more MQLs, higher conversion, bigger deals) and which is cheapest, using the sensitivity table.
- Sanity checks: does the required MQL volume exceed what the team has ever generated? Is the implied opp-to-won rate believable against their history? Do not cite industry benchmarks as fact; ask the user to compare with their own data.

### 4. Hand over the plan

Claude does not remember between conversations. Give the user `plan.json` and `assets/actuals.example.csv` (the template to fill monthly), and tell them to upload both next month.

## Monthly check-in mode

1. Get the plan (`plan.json`) and actuals for every month so far: MQLs, validated MQLs, opportunities created, won deals, bookings ARR; optionally ATR and churned ARR. Accept CSV, a pasted table, or a CRM export; map the columns for the user.
2. Run `python3 scripts/funnel_model.py track plan.json actuals.csv`.
3. Write the readout in this order:
   1. **Headline:** leading vs lagging, and where ARR lands vs goal.
   2. **Scorecard:** plan vs actual with status.
   3. **Diagnosis:** the script's findings, in plain language.
   4. **Forecast:** low/base/high landing and the gap, with the catch-up MQLs needed per month if it is still closable.
   5. **Actions:** three, each with an owner (Marketing/Product Marketing, SDR, Sales, Enablement, Customer Success) tied to the diagnosis.
   6. **Data caveats:** small samples, missing months, cycle-length effects.

Reading leading vs lagging:
- Leading (MQLs, opps) behind: volume problem, upstream demand generation.
- Volume fine, MQL-to-opp low: quality or follow-up; review validation rejects and reason codes.
- Opps fine, opp-to-won low: win rate; run the Anatomy of a Deal review on losses.
- Deal size low: ICP fit, packaging, discounting.
- Leading on plan, bookings behind: usually cycle timing or slipped existing pipeline.

## Rules

- Never invent actuals, rates, or benchmarks. If a month is missing, ask.
- Say when the sample is small. The forecast is a run-rate projection, not a commitment.
- Keep the user's own terms (e.g. what counts as an MQL or a validated lead).
- After the readout, offer the program operating model (rhythm, handoff SLAs, reason codes) from `references/program-blueprint.md`.
