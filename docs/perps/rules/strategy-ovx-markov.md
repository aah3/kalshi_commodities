# OVX regimes from a Markov switching model. Frozen rule

Asked for by Alfredo on 2026-12-26, after the [median rule](strategy-ovx.md) failed. Written
and committed before any energy return was split by these regimes. Code: `perps/regimes.py`
(model) and `perps/strategy_ovx_markov.py` (test).

## The model

- **Input:** OVX's daily log changes. Two states, calm and stressed, each with its own average and spread, and a chance of staying in the same state (Hamilton 1989). Stressed is the state with the wider spread.
- **Window:** the past 1,000 trading days, refitted on the last trading day of each month and used for the next month. First signal: May 2011.
- **Only the past:** the signal is the chance that tomorrow is stressed, from data up to today's close. Chances that use the whole history look ahead, so they appear only as description.
- **Regime:** stressed when that chance is above one half.

Two versions, chosen by looking at OVX alone:

| Version | Errors | What it finds before 2024 |
|---|---|---|
| Lasting | Fat-tailed (Student t, 5 degrees of freedom) | Stressed 38% of days, in stretches that can last months |
| Spikes | Normal, the textbook model | Stressed 7% of days, usually one day at a time |

Windows of 500 days were also fitted on OVX alone and set aside. They will not be tested on returns.

## Step 1: do energy markets behave differently? Data before 2024 only

From the next morning's open to the following one, at equal risk (40% / 60-day volatility), before costs:

- **Held:** the return from being long.
- **Followed:** the return from going with the sign of the past 21 trading days.

For each version, on oil (WTI, Brent) and energy (plus gas and gasoline): **8 comparisons**.
Also shown but not deciding: each market alone, the difference in risk, and same-day returns
with regimes drawn in hindsight.

**Gate:** the 95% range of the gap between regimes (whole weeks resampled) excludes zero in at
least one of the 8. This is lenient: with no real difference, up to one time in three
something would still get through. If nothing does, no strategy is built. A difference in risk
alone does not open the gate, because it says how much to hold and not which way.

## Step 2: the strategy, only for comparisons that open the gate

- Held: in each regime, long if its average before 2024 was positive, short if negative.
- Followed: in each regime, go with the past month if that paid before 2024, against it if not.
- Decided daily and on Fridays: two readings for each gate opened. Sizes, costs, data and order of testing as in the median rule.

Pass mark: the same five conditions. The allowance for many tries counts **18 earlier OVX
readings plus 8 comparisons here, plus the readings built**.

## How much untouched data is left

- 2024-2025 was already used for the median rules. The new regimes differ, but I know that oil was falling and choppy then, so a pass there counts for less.
- 2026 is closed for OVX rules except 2026-10-14 to 12-24 on WTI. About nine months are clean. That is too short to prove anything: even a true Sharpe ratio of 1 would give a t-statistic of about 0.9.
- So a pass could justify only recording new data, not trading.

## Amendment, after step 1 and before any strategy result

Two of the 8 comparisons opened the gate, both "followed" in the spikes version: oil and
energy. The average was positive in **both** regimes, much larger under stress. Read literally,
step 2 then follows the past month every day, so the regime changes nothing. That is a gap in
my rule. Both of these are run:

- **Always:** step 2 as written. Go with the past month in both regimes.
- **Spikes only:** go with the past month while stress is likelier than not, flat otherwise.

Two gates, two rules, daily and Friday decisions: **8 readings.** The count of tries is now
18 + 8 + 8 = **34**. Each market follows its own past month. The comparison with the same
sequence started at a random date moves the regime days for "spikes only" and the sides for
"always".
