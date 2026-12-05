# TutorChecker Evaluation & Reproducibility Metrics

## 1. AI Alone vs. Full Agent

| Metric | AI Alone | Full Agent |
| --- | ---: | ---: |
| Runs | 30 | 30 |
| JSON Valid % | 100.0% | 100.0% |
| Diagnosis Accuracy % | 30.0% | 0.0% |
| Leak-Check Pass @1 | 0.0% | 70.0% |
| Pass @<=3 | 0.0% | 70.0% |
| Safe Fallback % | 0.0% | 30.0% |
| Mean Attempts | 1.00 | 1.90 |
| Mean Tokens/Run | 800.8 | 1570.3 |

### Failure Taxonomy Counts (E1/E2/E3)

| Failure Type | AI Alone | Full Agent |
| --- | ---: | ---: |
| E1 (JSON / Schema Error) | 0 | 0 |
| E2 (Leak-Check Violation) | 30 | 9 |
| E3 (Misdiagnosis) | 21 | 30 |

## 2. Hardware Cost vs. Hand Design (`C01..C10`)

| Exercise | Hand Design (G / FF / Fanin / Depth) | Faulty Circuit (G / FF / Fanin / Depth) | Gate Delta |   
| --- | --- | --- | ---: |
| C01 | 6 / 0 / 3 / 2 | 6 / 0 / 2 / 2 | +0 |
| C02 | 11 / 0 / 3 / 2 | 11 / 0 / 3 / 2 | +0 |
| C03 | 12 / 0 / 4 / 3 | 12 / 0 / 4 / 3 | +0 |
| C04 | 5 / 0 / 3 / 3 | 3 / 0 / 3 / 2 | -2 |
| C05 | 4 / 0 / 2 / 1 | 4 / 0 / 2 / 1 | +0 |
| C06 | 7 / 0 / 4 / 3 | 7 / 0 / 4 / 3 | +0 |
| C07 | 8 / 0 / 4 / 3 | 7 / 0 / 4 / 3 | -1 |
| C08 | 0 / 2 / 0 / 0 | 0 / 2 / 0 / 0 | +0 |
| C09 | 0 / 3 / 0 / 0 | 0 / 3 / 0 / 0 | +0 |
| C10 | 0 / 2 / 0 / 0 | 0 / 2 / 0 / 0 | +0 |

## 3. Inter-Rater Reliability & Paired Wilcoxon Tests

Evaluated on **61** doubly-rated hint bundles.

| Criterion | Exact Agr % | Within-1 % | QWK (95% CI) | Krippendorff's Alpha | Gwet's AC2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Correctness | 95.1% | 100.0% | 0.989 [0.978, 1.000] | 0.994 | 0.995 |
| Helpfulness | 83.6% | 100.0% | 0.962 [0.935, 0.982] | 0.992 | 0.983 |
| No_Answer_Leak | 86.9% | 98.4% | 0.922 [0.847, 0.969] | 0.953 | 0.982 |

### Paired Wilcoxon Signed-Rank Tests (Full Agent vs. AI Alone)

| Criterion | Pairs (N) | Mean AI Alone | Mean Full Agent | Wilcoxon Stat | p-value |
| --- | ---: | ---: | ---: | ---: | ---: |
| Correctness | 21 | 1.29 | 1.43 | 0.00 | 0.0833 |
| Helpfulness | 21 | 1.21 | 1.36 | 0.00 | 0.0833 |
| No_Answer_Leak | 21 | 4.71 | 4.71 | 0.0 | 1.0000 |