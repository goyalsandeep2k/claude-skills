# Forecast method (for manual calculation or explaining the model)

## Back-solve
- new_goal = ARR goal - (existing pipeline ARR x its win rate)
- deals = ceil(new_goal / avg ARR per won deal)
- MQLs = ceil(deals / MQL-to-won)
- opportunities = ceil(MQLs x MQL-to-opp)
- pipeline = opportunities x avg opportunity value; coverage = pipeline / ARR goal
- implied opp-to-won = MQL-to-won / MQL-to-opp (must be <= 1)
- validated MQLs = MQLs x validation rate (if an SDR acceptance step exists)
- With sources: blended rate = sum(share x source rate); MQLs by source = MQLs x share.

## Timing
Bookings in month m are fed by MQLs generated in month m - cycle. The first `cycle` booking months depend on MQLs that must already exist at the start. MQLs generated in the last `cycle` months feed the next period and are set to the period average.

## Tracking
- Variance = actual / plan - 1. Status: GREEN >= -5%, AMBER -5% to -15%, RED below -15%.
- Win-based rates use only MQLs/opps old enough to have closed (month index <= elapsed - cycle). Reliable only after 2 matured months; before that the forecast uses plan rates.
- Actual avg deal = bookings / won deals.

## Forecast
- Run-rate MQLs = average of the last up to 3 months.
- Remaining bookings for month j = MQLs from month j - cycle (actual if known, else run-rate) x conversion x avg deal, plus the plan's share of existing-pipeline credit.
- Low/base/high: conversion x 0.85 / 1.0 / 1.15, run-rate volume x 0.9 / 1.0 / 1.1.
- Catch-up: gap / (conversion x avg deal) spread across the months where new MQLs can still book in the period (months left minus cycle). If none, new MQLs cannot help this period.
