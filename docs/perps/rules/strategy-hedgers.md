# Follow the hedgers: buy what producers and other hedgers bought last week. Rule, before any return was computed

Written and frozen 2026-12-31. Claude's idea, approved by Alfredo. Code: `perps/hedgers.py`, `perps/strategy_hedgers.py`. If this page and the code disagree, the run does not count.

**Source.** Kang, Rouwenhorst and Tang, "A Tale of Two Premiums", Journal of Finance 75(1), 2020. Definitions were read from the
[conference draft](https://www7.uc.cl/economia/finance_uc/docs/conferences/11th/Rouwenhorst-Tale%20of%20two%20premiums.pdf), through a reading tool that summarizes the page, not from the printed article.
On 26 commodities, 1994 to 2014, before costs, the fifth that hedgers bought most beat the fifth they sold most by 0.30% over trading days 5 to 10 after the report date (t 3.62) and 0.15% over days 11 to 20 (t 1.23).

**Idea.** Speculators who follow trends need someone to trade with. Hedgers step in, and are paid for it over the next weeks.

## Rule

- **Markets:** the 13 already owned. WTI, Brent, gasoline, diesel, gas; corn, Chicago and Kansas wheat, soybeans, meal, soybean oil; cattle, hogs. Brent positions start in October 2011, Kansas wheat prices in December 2013.
- **Signal:** the week's change in commercial traders' net long contracts, divided by open interest a week earlier. CFTC report, futures only, positions as of Tuesday.
- **Timing:** reports come out Friday at 3:30 PM Eastern, after grain and energy settle. The fill is the next session's settlement, normally Monday, the paper's day 4. If a federal holiday falls anywhere in that week, the release is taken to be the next working day.
- **Skipped reports,** no new book that week: those published late (shutdowns of 2013, 2018-19 and 2025, the 2023 ION cyberattack), and four later corrected in these markets (November 27, 2012; March 28, 2017; March 26 and October 15, 2019).
- **Rank** the markets. Buy the four highest, sell the four lowest, equal dollars. At least nine need a score.
- **Contract:** the nearest with at least 30 days left to trade.
- **Size:** two times the account in all, longs and shorts together.
- **Costs:** one tick and $2.50 a contract each way, rolls included. Fractions of a contract are allowed.

**Two readings,** the paper's two windows once a report is public:

- **A, held one week,** then replaced.
- **B, held three weeks,** a third of the account in each of the last three books.

## Pass, all required

1. **July 2010 to December 2023:** yearly Sharpe of monthly returns after costs with a 97.5% range above zero (two readings; whole quarters resampled), and above zero at double costs. Otherwise stop, and 2024 on stays closed.
2. **2024 to 2026, opened once:** above zero after costs, also without its best month. Reports after December 8, 2026 are left out, because positions then began coming out twice a week.

Shown beside it, not judged: the paper's own table of returns by days since the report, before costs, before and after its data end, energy and farm apart, betting against speculators, 200 random books, buy and hold, each year, the statistics table and cumulative chart.

## What was known when this was frozen

- No return had been computed for any hedger signal. Only counts, turnover and expected costs were: about 3.8% of the account a year for A and 1.5% for B.
- Curve momentum on these markets and years was a near miss; supply gap failed. Weekly WTI trader positions had been compared with news scores, not with later prices.
- On made-up random prices neither reading looked like an edge. A planted edge was found, in the right days.

## How much can this test tell us?

- It needs a Sharpe of about 0.6. The published t of 3.62 over 21 years is about 0.8 before costs, with twice the markets. After costs that is perhaps 0.55 here, so **even if the paper is right, A would pass only about half the time.** A failure is weak evidence against the paper, stronger evidence against easy money.
- Metals, coffee, sugar, cocoa, cotton and others are missing, and four of the 13 markets are oil or its products.
- The Brent report covers New York's contract, far smaller than London's.
- The CFTC's database holds figures as they stand today. Corrections it did not announce would be missed.

**No other holding time, number of markets, weighting, trader group or market subset will be tried to rescue a result.**
