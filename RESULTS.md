> Historical baseline. See [current evaluation](FINAL.md) and [test results](CHECK.md) for the revised scanner.

# NCHE Security verification

Windows, Python 3.12, portable text model, shadow mode. See TESTS.txt for pytest output. The reporting tests include log checks for synthetic message content, handles, contact address, credentials, invitation and code. These checks do not certify all possible logs.

The following are pooled, five-fold out-of-fold **development** results from evaluate.py. The cost search used those folds. These are not acceptance results.

| Version | TP | FP | FN | Precision % [Wilson 95%] | Recall % [Wilson 95%] | F1 | PR-AUC (AP) | Brier | False holds per 10,000 [Wilson 95%] |
|---|---|---|---|---|---|---|---|---|---|
| Initial |538|44|62|92.44 [90.00, 94.32]|89.67 [86.97, 91.86]|0.9103|0.9540|0.06325|366.67 [274.26, 488.64]|
| Updated |539|38|61|93.41 [91.09, 95.16]|89.83 [87.16, 92.00]|0.9159|0.9749|0.05922|316.67 [231.57, 431.65]|

The development mix was balanced. Its false holds per 10,000 are not comparable to an imbalanced payment stream. The cost search selected 0.57 in both displayed runs.

| challenge.py | Original-message recall | Altered-message recall | Drop in points | Hard negatives held |
|---|---|---|---|---|
| Baseline |100%|37.5%|62.5|83.33%|
| Updated |100%|100%|0|0%|

Eight message pairs and 24 legitimate combinations. This is a deliberately trained-on regression challenge. Three malformed URLs were rejected separately. Accepted brand variants were flagged. Baseline counters are archived in data/before.json. They cannot be reconstructed from the updated engines alone.

## Ablation scope

| Engine omitted | Evidence available |
|---|---|
| Lexical | No URL fields on outer development rows, zero effect by construction |
| Brand | Same coverage limitation |
| Message | Sole responding development engine. No substantive holds without it |
| RDAP, TLS, feed, redirect, page | No independent live labels, contribution unknown |

See CV.md for the numerical ablation and calibration tables.

# Final hold-out

Model portable. Frozen cost settings and threshold

{"threshold": 0.57, "miss": 50.0, "false_hold": 1.0, "expected_cost": 0.16373333333333334}

Set | N | TP/FP/FN | Precision % [95%] | Recall % [95%] | F1 | PR-AUC (AP) | Brier | False holds/10k [95%]
---|---|---|---|---|---|---|---|---
Locked hold-out | 5000 | 89/3/11 | 96.74 [90.85, 98.88] | 89.00 [81.37, 93.75] | 0.9271 | 0.9714 | 0.00305 | 6.00 [2.04, 17.63]

## Calibration curve

Interval | Count | Mean score | Observed % [95%]
---|---|---|---
0.0–0.1 | 4748 | 0.0081 | 0.02 [0.00, 0.12]
0.1–0.2 | 126 | 0.1343 | 1.59 [0.44, 5.60]
0.2–0.3 | 19 | 0.2383 | 15.79 [5.52, 37.57]
0.3–0.4 | 6 | 0.3548 | 33.33 [9.68, 70.00]
0.4–0.5 | 6 | 0.4417 | 16.67 [3.01, 56.35]
0.5–0.6 | 3 | 0.5252 | 66.67 [20.77, 93.85]
0.6–0.7 | 5 | 0.6419 | 80.00 [37.55, 96.38]
0.7–0.8 | 2 | 0.7682 | 100.00 [34.24, 100.00]
0.8–0.9 | 6 | 0.8582 | 83.33 [43.65, 96.99]
0.9–1.0 | 79 | 0.9757 | 98.73 [93.17, 99.78]

Acceptance gate FAIL

The false-hold point estimate passed, but recall missed the required 90%. No threshold changes were made after scoring. Keep shadow mode on. Collect additional consented multilingual positives and representative urgent negatives for development and reserve a new independent time split.

# Local HTTP timing (ms)

Stage | N | p50 | p95 | p99 | maximum
---|---|---|---|---|---
Tier 0 | 50 | 8.431 | 16.990 | 19.651 | 19.651
Tier 1 | 50 | 56.000 | 1515.000 | 1528.000 | 1528.000
Combined | 50 | 67.589 | 1530.554 | 1539.484 | 1539.484
Cache | 50 | 1.544 | 3.381 | 7.351 | 7.351

All final latency gates passed. TIMING-initial.md preserves the failed first run. Rebuilding a TLS certificate store on every local test request delayed event-loop work. The benchmark now reuses the same verified TLS context as the application. No scan deadlines or limits changed. These measurements use local HTTP servers and exclude external provider latency.

Linux, external provider delivery, SMS and production-scale accuracy remain unverified. Nothing here authorizes payment release.
