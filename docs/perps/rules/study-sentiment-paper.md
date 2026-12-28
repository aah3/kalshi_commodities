# Does a news score forecast crude oil? Replication design, fixed before any result

Written and committed on 2026-12-27, before any score was computed on real articles. Alfredo asked for a test of
[Jung and Kim (2025)](https://doi.org/10.1108/JDQS-12-2024-0050), "Predicting crude oil returns and trading position: evidence from news sentiment" (open access).
Code: `perps/sestm.py` (the method), `perps/oil_news.py` (data), `perps/study_sentiment.py` (tests). If this page and the code disagree, the run does not count.

## What the paper does and claims

A method called SESTM learns from 2014-2016 which words come with rising and falling oil, then scores each article of 2017-2019 between 0 and 1.

| Claim | Paper | Table |
|---|---|---|
| Weekly score goes with the same week's WTI return | correlation 0.44; t = 6.3 with month effects | 4, 5 |
| Past weeks' scores add nothing | t = 1.2 or less | 8 |
| Random picks of weeks: R-squared of forecasts | 6-17% without the score, 30-37% with it | 9 |
| Long above 0.5, short below, one day, no costs | **+0.8% a day**, t = 12 | 10 |
| Positive news: commercial traders cut longs, others add | t = -1.7 and 1.7 | 11 |

## The doubt

0.8% a day is about 200% a year before compounding, at a Sharpe ratio above 6. The score is trained on the return **of the day the article came out**, and the regressions
use the return of the same week. Headlines like "Crude oil drops as inventories rise" report a move that is over. The paper says it trades "at the moment the article is released",
but describes only daily prices. So the question is whether the score knows anything about the price **after** the article.

Two smaller points: 192 weeks and 926 days are about 3.7 years, more than the three years 2017-2019, so some training days seem to be in the test. And in Table 9 the error falls from 0.04
to 0.01 while R-squared rises only to 0.37, which cannot both be true on the same weeks.

## What is the same and what is not

| | Paper | Here |
|---|---|---|
| News | 8,605 articles on crude oil, 2014-2019: Wall Street Journal, Financial Times, RTTNews | Articles on nasdaq.com with crude, oil, WTI, Brent or OPEC in the headline, that also mention crude or WTI, from the free FNSPID archive. Many are about oil shares. Headline and text are used |
| Method | SESTM | The same, written from Ke, Kelly and Xiu (2019). Settings the paper does not give are chosen on the last year or so of the training years |
| Oil | Nearby WTI future | WTI future with at least 5 trading days left, returns inside one contract |
| Training, test | 2014-2016, 2017-2019 | The same. Then a second time: 2014-2019, 2020-2023, which the paper never saw |
| Day's signal | Not described for days with several articles | Average of the day's articles |
| Other scores | Harvard, Loughran-McDonald, VADER | The same three, information only. Centered on their training average, which is kinder than the paper's raw sign |
| Not done | | CatBoost, the EPU index, the fund benchmarks GSCI and USL |

The archive gives a date but no time of day. GDELT has the paper's own outlets with times from 2017, but let through 3 requests in 70 minutes, and about 1,000 are needed.

## Four ways to time the same trade

For an article dated day D:

| Name | Bought and sold | Possible? |
|---|---|---|
| Same day | settlement before D to settlement on D | No. Most of the move is over when the article appears |
| Next | settlement on D to the next settlement | Only for articles out by 2:30 PM New York |
| **After** | first open once D is over (8 PM New York, 7 PM in winter; Sunday evening for a Friday), held one trading day | **Yes. This one decides** |
| Morning | 9:30 AM on the next trading day to 9:30 AM a trading day later, fund USO less bills | Yes, with room to spare |

## Questions and marks

Ranges are 95%, from drawing whole weeks.

1. **Does our score behave like the paper's?** Yes if, in 2017-2019, the weekly link with the same week's return is positive with its range above zero, and the same-day trade earns more than zero
   with its range above zero. This is the control: if it fails, our articles are too poor to judge the paper, and I say so instead of calling the paper wrong.
2. **Is 0.8% a day really the same-day move?** Answered by comparing the four timings. If the claim were true for a trade made after the news, about 600 days with news would show it beyond doubt.
3. **Can it be traded?** All of these, in **both** periods, for "After":
   - net return above zero after Kalshi's costs, and also at 1.5 times the costs;
   - range of the average daily gain before costs above zero;
   - gains at least twice the costs;
   - net return above zero for "Morning" too.
4. **Trader positions.** Does the score go with the weekly change in positions as claimed (|t| above 2, corrected for overlapping weeks), and still when the same week's oil return is known? If not, it only repeats that positions follow prices.

That is one rule judged on two periods: 2 readings. The dictionary scores are shown and cannot pass.

**Costs:** taker fee 2.4 bp a side and Kalshi's 90th-percentile spread for WTI. $10,000, the whole account long or short, flat after days without news. An unchanged side is held, not traded again. No funding, no rolls: both would only lower the result.

## Known limits, stated in advance

- The article mix differs from the paper's, so a different size of the same-day link is expected. Only its sign and clarity are judged.
- 2024-2026 is not tested, since the archive ends in 2023. A pass would need newer, timed news before anything else.
- The archive is licensed for research, not commercial use. Trading on such a signal would need a paid or licensed feed.
- Prices of 2017-2023 were used by earlier strategies here, but no news text ever was.
- What I had seen: article counts, sample headlines, and that a day's oil return has no link with the next day's. No score or trade result.
- The code was first run on fake data. With articles shuffled across dates, every link vanished. With words planted that echo the day's move, "same day" earned 117 bp and "after" 0 bp, as it should.
- **No other word list, threshold, holding time or news filter will be tried to rescue the result.**

## Added after the results, 2026-12-27

The control in question 1 failed, so `explain` reads the same articles in two other ways: a standard classifier (logistic regression on words and word pairs) and a plain count
of up and down words in headlines. This was to see whether the articles or the method were at fault. It is information only and cannot pass. The marks and the rule above are unchanged.
