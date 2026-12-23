# 006: A logistic scorecard with protected characteristics excluded and checked for leakage

**Context.** 682 loans, 76 defaults. Retail credit decisions have to be explainable to the applicant and to a
regulator, and must not discriminate on protected characteristics.

**Decision.** Logistic regression on standardised features from the six months of account behaviour before each
loan ([`docs/credit_model.md`](../credit_model.md)). Owner gender and age are not inputs. A linear scorecard lets
the console show, input by input, how many points each feature added or removed.

**Consequences.** A boosted model might rank slightly better, but the gain would be hard to verify on 76 defaults
and every decision would be harder to explain.

**How it is checked.** Repeated cross-validation (AUC 0.88), an out-of-time test on 1997–98 loans the model never
saw (0.925), calibration by fifth of the book, and adverse impact ratios for gender (0.973) and age (0.919), all
computed by [`scripts/credit_report.py`](../../scripts/credit_report.py); CI fails if any of them move. A singular
dbt test, `assert_credit_features_use_only_the_past`, stops future data leaking into features.
