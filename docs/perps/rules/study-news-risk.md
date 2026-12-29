# News risk indices for commodities: design, fixed before any price was compared

Written and committed on 2026-12-28, before any index was set against any price. Alfredo asked for a framework that turns headlines
into daily risk indices and tests them against commodity returns. Code: `perps/headlines.py` (news), `perps/news_factors.py` (what each
factor is), `perps/news_index.py` (index), `perps/news_markets.py` (prices), `perps/news_tests.py` (statistics),
`perps/study_news_risk.py` (this study). If this page and the code disagree, the run does not count.

**Scope.** One supply factor first, `mideast_war_escalation`. No other factor is built until it passes the two gates below.

## News

GDELT 2.0: every English news page it saw in the world, in files of 15 minutes, 2015-02-19 to today, free. Taking all of it is 3 TB, so
eight files a day are read, at 2, 5, 8 and 11 AM and 2, 5, 8 and 11 PM New York. A headline is the words in the page address, because titles exist only from late 2019.

- **Day.** News seen by 2 PM New York belongs to that day, which leaves half an hour before oil settles. Later news, weekends and holidays go to the next session.
- **Filter.** The headline must name a Middle East place or group, and no sport, film or similar.
- **Missing.** A session with under half of its files has no index. Under 20 headlines is flagged, and averages are pulled toward the usual.

## Score and index

- **Score:** average cosine similarity to three sentences describing the factor, model all-MiniLM-L6-v2. Kept in separate columns: best sentence, distance, similarity to easing sentences, direction.
- **Strong mark:** the 75th percentile of scores in 2015. That year is used for nothing else, and every index starts in 2016.
- **Attention:** total score above the strong mark for each 10,000 pages of all news. Mean, median, standard deviation, skewness and count are kept beside it.
- **Standardized:** distance from the average of the 120 sessions before, in their standard deviations, limited to 5. Regressions use its daily change.

Six candidates: `mean`, `attention`, `surprise` (attention against its fading average), `shocks` (surprises adding up, half gone after
5 sessions), `moments` (mean, standard deviation and skewness averaged) and `component` (first principal component, weights from 2015-2016).

## Gate 1: is the index sound? No prices

| Check | Mark |
|---|---|
| Two rewordings of the sentences: lowest correlation with the index | 0.9 |
| Two other embedding models: lowest correlation | 0.7 |
| Index from half the files against the other half | 0.6 |
| Weekly correlation with the published geopolitical risk index of Caldara and Iacoviello, before 2024 | 0.3 |
| Correlation with the size of all news, either sign | at most 0.3 |
| 16 known shocks listed in the code: index above 2 within three sessions | 70% |
| 100 random strong headlines read by hand: about conflict or threat to supply in the region | 80% |

Among candidates that pass, the one closest to the published index is used; a simpler one wins if within 0.05. **The choice uses no price.**

## Tests against prices

19 series: WTI, Brent, gas, gasoline, diesel, gold, silver, copper, wheat, corn; energy and defense shares; Brent less WTI, near less far WTI and
Brent, gasoline and diesel less WTI, European less US gas, gold less silver. Energy is dated futures, the rest funds, copper and European gas Yahoo futures with roll jumps.

- **Same period:** return on the index change with shares, dollar, 10-year yield and VIX held fixed. 19 x daily, weekly, monthly = 57 tests. Explains, cannot be traded.
- **Forecast:** return on the change 1, 2 or 3 days, 1 or 2 weeks, or 1 month before. 114 tests. Standard errors allow for overlap (Newey-West).
- **Many tries:** Benjamini-Hochberg at 5% within each group. The number expected by chance is shown.
- **Periods:** all tests on 2016-2023. Only survivors, and oil's same-day link, are looked at in 2024-2025 and in 2026.
- **Walk forward:** each day's or week's forecast from a line fitted to all earlier ones, against the plain average.
- **Other choices:** two rewordings, two models, best sentence, distance, 60 and 250 days, fading average, the other candidates, escalation less easing. A link whose sign or significance turns is called fragile.
- **Shocks:** price paths after the index passes 2 following 20 quiet sessions, against random days.
- The broad commodity index is mostly oil, so it is not a control in the main test. It is added as a check.

## Gate 2: does it measure something prices care about?

WTI or Brent rises with the index on the same day, survives the correction in 2016-2023, and has the same sign in 2024-2025 and in 2026, with p below 0.05 in 2024-2026 as a whole.

## Three trading rules, 3 readings

Kalshi's costs: taker fee and 90th-percentile spread, rolls charged. Orders go in after the settlement and fill at the next open (that evening for futures, next morning for funds). Each leg 40% yearly volatility over the number of legs, at most 2x.
Markets: WTI, Brent, gas, gasoline, diesel, gold, silver, copper.

- **P.** Every week, long the two markets that gain most when the index rises and short the two that lose most, from the past 250 sessions.
- **T.** The same book, turned round when the index fell over the past five sessions.
- **O.** WTI and Brent, long for five sessions after a one-day rise of 1 or more, short after such a fall.

Pass, all required: before 2024 the price gain is at least twice the costs, else stop; 2024-2025 net above zero, else stop; then 2026 above zero, 2024-2026 range above zero,
still positive at 1.5 times costs and without the best month. One and three markets a side are shown for P and T and cannot pass.

## What is still a fair test?

- No index from these headlines has been seen against a price. But the prices of 2016-2026 have been used by about 20 strategies here, and I know oil rose on the Iran shock of February 2026 and what it did after four risk spikes in 2024-2026.
- So 2024-2026 is fair for the forecasts and rules P and T, weaker for rule O, and **not** a surprise for the same-day link. Only news after today is a clean test.
- The embedding models were trained on text up to about 2021-2023, so they know of events the early headlines describe. They cannot know that day's price, but the test cannot rule out a small advantage.
- The sentences were written knowing which conflicts happened. That is hindsight, and it flatters the known-shocks check most.

**No other sentence, threshold, holding time or market will be tried to rescue a result.**

## Added after the index check, still before any price, 2026-12-28

- **Index used: `attention`.** It is the only candidate that meets every numeric mark: rewordings 0.90, models 0.87, halves 0.80, published index 0.34, all news 0.17, all 16 known shocks (13% by chance).
- **One mark is missed.** Reading 100 strong headlines, 75 were clearly about conflict or threat to supply; the mark is 80. The misses are mostly nuclear talks, ordinary Saudi news and Ukraine talks held in the Gulf.
- **One change was tried:** a stricter strong mark, the 90th percentile. About 95 of 100 new headlines fit, but rewordings fall to 0.83, under the mark of 0.9. So neither version passes gate 1 in full.
- The original version is kept, since it was fixed first. The stricter one joins the list of other choices. The price tests go ahead for this factor. **Gate 1 is recorded as not met, so no other factor is built without Alfredo's say.**
