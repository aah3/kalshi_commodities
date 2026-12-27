# Can we replicate "Machine Learning WTI Crude Oil Price Predictions"? Design, fixed before any result

Written and committed on 2026-12-27, before any forecast or error was computed. Alfredo asked for a replication of
[Jin and Xu (2025)](https://ideas.repec.org/a/wsi/jicepx/v16y2025i01ns1793993325500048.html), and whether it works.

**The claim.** Gaussian process regression (GPR), tuned with Bayesian optimization and cross-validation on daily WTI prices from April 2014,
forecasts April 2022 to April 2024 with a relative RMSE of 2.2743%. Relative RMSE is the RMSE divided by the average price.

**The doubt.** Oil moves about 2% on a normal day. A forecast that only repeats yesterday's price may have the same error. So the test is
not whether 2.27% can be reached, but whether it beats that guess, called "no change" here.

## What we know and what we had to assume

The full text is behind a paywall. The abstract page gives the method, the period and the error. Everything marked "corn" comes from the same authors'
open paper, [Machine Learning Corn Price Predictions](https://ojs.bonviewpress.com/index.php/FSI/article/download/10385/2232), read through a summary
tool, which has the same method and almost the same dates.

| Setting | Here | Source |
|---|---|---|
| Prices | Two series, both run: first futures month (Databento settlements) and spot at Cushing (EIA) | Assumed; the abstract does not say which |
| Forecast | One day ahead from the last 10 prices | Corn |
| Training | 11 April 2014 to 5 April 2022 | Abstract gives months, corn gives days |
| Test | 6 April 2022 to 10 April 2024, no refitting | The same |
| Choices searched | 5 kernels, one length scale or one per lag, 4 basis functions, standardized or not | Corn |
| Choosing | Lowest average RMSE over 10 folds, each trained on all blocks before the one it is judged on | Corn |
| Forecast used | Average of the 10 fold models | Corn |

**One known difference.** The paper samples the choices with Bayesian optimization. Here all 80 are tried, and length scales, height and noise are set by maximum likelihood
in each. That covers every combination of these choices their search could pick, so our result does not hang on the search being lucky. Their software may reach other length scales.

**Data notes.** The futures series jumps when the contract changes, as any such series does. The negative price of 20 April 2020 stays in. Databento repeats it on
17 April 2020; that day is set to the exchange's 18.27, as on Yahoo. Yahoo's series agrees with ours on all other days from 2014 to 2024.

## Questions and marks

Each is answered for both price series. Ranges are 95%, from drawing whole weeks.

1. **Same number?** Yes if our relative RMSE is within 0.15 points of 2.2743%.
2. **Better than no change?** Yes if the range of the squared error removed is above zero and the Diebold-Mariano test gives under 5%.
3. **Right direction?** Yes if the range of the share of days called correctly is above both 50% and the share of the commoner direction. For futures the move is that of the same contract, so
   a contract change cannot count as a correct call.
4. **Does it last?** The whole recipe again, trained on 11 April 2014 to 10 April 2024 and judged on 11 April 2024 to 24 December 2026, which the paper never saw. Marks 2 and 3 again.

**"It works" needs 2 and 3 in both periods on the same series.** Only then is a trading rule written, frozen and tested with Kalshi's costs, and only on futures, since spot cannot be traded.
If not, there is no trade to test, and no P&L chart, because nothing says when to buy or sell.

## Information only

- 1, 5, 15 and 20 lags, a single model fitted on all training days, and a plain linear regression on the same 10 prices.
- No-change error for other start and end days inside April 2022 and April 2024, since the exact days are assumed.
- The corn paper's own comparison with no change, checked against public corn prices.

## Known limits, stated in advance

- Without the full text this is a replication of the recipe, not of the authors' files.
- 2024 to 2026 has been used by earlier strategies in this project. Prices only enter here as a forecast to score, but a pass would still be a lead that needs data after 24 December 2026.
- No other kernel, lag, input or period will be tried to rescue the result.

## Changes after the first run, 2026-12-27

- **The first run was thrown away.** It showed 2.51% on futures and 2.47% on spot, worse than no change. A check against scikit-learn then showed the fits were wrong: a small number added
  for stability grew with the kernel and swamped the noise, and a fit could stop at a poor answer. This was judged by the likelihood of the fits, not by forecast error.
- **The fix:** that number is gone, length scales and height have limits, and every fit tries two or three starting points and keeps the most likely. Likelihood and forecasts now equal scikit-learn's at the same settings.
- **80 choices became 60.** With one length scale per lag, standardizing does nothing, so 20 were duplicates.
- **Question 4 reuses the choices picked for question 1**, refitted on the longer history, instead of searching again. This saves over an hour and was decided before any result for the later period was seen.
- **What I had seen by then:** besides the thrown-away run, the checking itself printed the test error of two corrected single fits (3.2% and 5.9% on futures) and one by scikit-learn (4.4%).

The questions, marks, prices, periods and lags are unchanged.
