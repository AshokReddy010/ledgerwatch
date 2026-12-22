# Credit model

Probability that a loan defaults (status B: finished, not paid; or D: running, in debt), for all 682 loans, 76 of which defaulted. Built by [`credit_loan_scores.py`](../models/marts/credit/credit_loan_scores.py), a dbt Python model that runs in-process on DuckDB and as Snowpark inside Snowflake. Every number on this page is computed by [`scripts/credit_report.py`](../scripts/credit_report.py) from the build, and CI fails if they move.

## Features, and what is not a feature

Every feature is measured from the account's postings in the six months before the month the loan was granted (a singular test, `assert_credit_features_use_only_the_past`, enforces it), so the model only sees what the bank knew when it decided. Owner gender and age are protected characteristics in lending; they are not inputs, and the fairness section below checks whether they leak in through other features.

Logistic regression on standardised features, L2 penalty C = 0.3 (mean repeated-CV AUC by C: 0.01 → 0.873, 0.03 → 0.882, 0.1 → 0.885, 0.3 → 0.884, 1.0 → 0.882, 3.0 → 0.88). The optimum is flat from 0.1 to 1.0; any C there gives the same ranking to within noise. A linear scorecard is the norm in retail credit because every decline can be explained.

## How well it ranks

| Test | AUC |
|---|---|
| Repeated cross-validation, 5 folds × 20 repeats | **0.882** (95% of folds 0.802–0.953) |
| Out of time: trained on 328 loans to 1996, tested on 354 loans from 1997–98 (30 defaults) | **0.925** |
| Baseline: payment to income only | 0.681 |
| Baseline: balance only | 0.701 |

The out-of-time score is higher than cross-validation, which is a warning rather than a win: loans from 1998 have had little time to go bad (4 defaults among 158 loans), so the test set is right-censored and its late defaults are the easy, early ones. Treat 0.882 as the estimate and the out-of-time result as evidence the model does not decay.

## Is a 10% PD really 10%?

![Calibration](figures/credit_calibration.png)

| Loans | Mean predicted PD | Observed default rate |
|---|---|---|
| 137 | 0.5% | 0.7% |
| 136 | 1.8% | 0.7% |
| 136 | 4.2% | 2.9% |
| 136 | 9.6% | 13.2% |
| 137 | 38.6% | 38.0% |

Brier score 0.0663 against 0.099 for predicting the base rate for everyone.

## Risk bands

Scorecard points: 600 at odds of 30 good to 1 bad, 20 points to double the odds, clipped to 300–850. Bands: A above 640, B 601–640, C 561–600, D 560 and below.

![Bands](figures/credit_bands.png)

The production band comes from the model fitted on every loan, so it has seen each loan's outcome and flatters itself. The out-of-fold band applies the same cut-offs to the probability from a model that never saw the loan; that is the column to judge the bands by, and the one the fairness test uses.

| Band | Loans (out of fold) | Defaults | Default rate | Production band: loans | Default rate |
|---|---|---|---|---|---|
| A | 110 | 1 | 0.9% | 111 | 0.0% |
| B | 185 | 1 | 0.5% | 191 | 1.0% |
| C | 219 | 17 | 7.8% | 206 | 6.3% |
| D | 168 | 57 | 33.9% | 174 | 35.1% |

## What drives the score

![Coefficients](figures/credit_coefficients.png)

The strongest signals are days closed negative (+1.259), lowest balance (CZK) (-1.004) and cash share of debits (+0.789), in log-odds per standard deviation; positive raises the probability of default. How an account was run before the loan says far more than the size of the loan.

## Fairness

If the bank declined band D, would one group be declined more than another? The adverse impact ratio is the lower approval rate divided by the higher; the four-fifths rule used in US fair-lending and employment reviews treats a ratio below 0.80 as a flag for review.

**Gender of the account owner** — adverse impact ratio 0.973

| Group | Loans | Default rate | Mean predicted PD | AUC within group | Approved if D declined |
|---|---|---|---|---|---|
| F | 348 | 11.8% | 11.4% | 0.891 | 76.4% |
| M | 334 | 10.5% | 10.5% | 0.875 | 74.3% |

**Age of the account owner when the loan was granted** — adverse impact ratio 0.919

| Group | Loans | Default rate | Mean predicted PD | AUC within group | Approved if D declined |
|---|---|---|---|---|---|
| under 30 | 208 | 11.1% | 11.2% | 0.872 | 79.3% |
| 30-44 | 240 | 10.4% | 11.5% | 0.871 | 72.9% |
| 45 and over | 234 | 12.0% | 10.1% | 0.902 | 74.4% |

Groups are small (each has a few dozen defaults at most), so differences of a few points are noise. Mean predicted PD tracks each group's actual default rate, so the model is not systematically harder on one group than its record supports. Any ratio under 0.80 above would need a review of which features drive it before the model could be used.

## Limits

- 76 defaults is a small sample; the CV interval above is the honest uncertainty.
- Only loans that were granted are in the data, so the model has never seen a declined applicant (reject inference is not possible here).
- The data ends in December 1998; recent loans are right-censored, as noted above.
