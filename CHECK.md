# Feature 1 checkpoint · NCHE Security

The technical evidence is in TESTS.txt, BROWSER_TESTS.txt, TIMING.md and FINAL.md. The existing threshold and holdout were reused unchanged. The holdout is a regression check, not a new independent validation of the revised interface.

| Check | Observed | Interpretation |
|---|---|---|
| Python | 40 passed with warnings treated as errors | Includes Windows OCR, privacy, feedback, SSRF, input properties and alert replay/attempt checks |
| JavaScript | 17 passed | Includes parsing, disclosure logic, selected contrast pairs and single-use share handoff simulation |
| Local HTTP combined p95 | 1530.374 ms | Within the engine budget. Browser, image decoding and OCR excluded |
| Local HTTP tier 0 p95 | 20.170 ms | Within budget |
| Cache maximum | 6.079 ms | Within budget |
| One synthetic Windows OCR call | 931.0 ms | One observation, not a percentile |
| Synthetic holdout recall | 89.00%, 95% Wilson interval 81.37–93.75% | Unchanged, below 90% |
| False holds per 10,000 payments | 6.00, 95% Wilson interval 2.04–17.63 | Unchanged, within 100 |
| Participant success, time, SUS, helpfulness, annoyance | Unmeasured | See USABILITY.md |

The local HTTP benchmark uses controlled local HTTP servers, including timeouts and redirects. It does not measure live providers. The holdout contains 5,000 synthetic cases with 100 positives and 11 misses. The frozen evaluator exits with failure as designed. Investigate missed patterns on development data and reserve a fresh consented holdout before claiming improvement. No operating point was changed.

## Manual checks and limits

Browser paste produced STOP for the urgent code drill. A reserved link produced BE CAREFUL. Why? and Details showed the hidden evidence. Large text at 360 CSS pixels had no horizontal overflow in the observed view. LOOKS OK was tested with structured input. Message-only checks normally lack enough coverage for that result. Warnings on legitimate messages may be frequent. The real user impact requires participant testing.

The Windows OCR endpoint read the synthetic drill correctly. The browser file-selection permission was declined, so browser screenshot completion is unconfirmed. OS share-sheet installation, OS speech, Linux OCR, full WCAG 2.2 AA and real-user testing remain unverified. Clipboard prompts and OS pickers can add interactions. On Windows an English OCR language pack is needed. Linux needs a local Tesseract executable with English data. Browser text recognition varies. The share target uses a transient single-use worker handoff. A restarted worker can lose it. Paste is the fallback.

Run only on a trusted local computer. The offline launcher blocks external lookups. The full online service may contact websites or reputation providers for standalone links. The check screen does not initiate payments or release holds. Existing extension and shopping screens keep their previous design. Features 2–8 have not been upgraded at this checkpoint.
