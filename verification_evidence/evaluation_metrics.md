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

_Rater score CSVs (`evaluation/rater1_scores.csv`, `evaluation/rater2_scores.csv`) are not populated yet; IRR and Wilcoxon tests skipped._
