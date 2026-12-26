# Interpreting a scan

The response includes scam_scale, scale_reasons, action, shadow, probability, coverage and the original engine list. Unknown is a coverage verdict. A single suspicious message can independently warrant a hold even when too few engines respond to give a categorical verdict.

| Level | Evidence | Recommended action |
|---|---|---|
| 0 | No flags or reports | No signals among responding checks |
| 1 | One weak flag | Low concern |
| 2 | Substantive evidence, multiple weak flags or a recent report | Verify independently |
| 3 | At least one substantive signal and probability at or above the frozen threshold | Hold |
| 4 | Reputation hit, or a level 3 result with at least two substantive engines and probability at least 0.70 | Hold and alert |
| 5 | Two distinct provisioned reporters match the same exact indicator within the active window | Block and prepare private packet |

Urgency, threats, explicit protective wording, shorteners, hyphens, many subdomains, HTTP, certificate youth and suffix risk alone are weak. Other flags are substantive. Engine count is a heuristic for corroboration. Signals can be correlated. Feed evidence alone cannot establish a campaign.

The original prior and Platt mapping remain configurable through SCAM_PRIOR and training. Abstentions contribute zero. The local model was calibrated on roughly balanced synthetic examples. Reported probabilities are experimental, not population risk. The hold threshold is a separate cost decision. Its settings are in data/policy.json. The categorical verdict boundaries are independent.

## Case lifecycle

Shadow mode logs hashed input and decisions without creating payment cases. Anonymous scans have no associated contact. An authenticated member scan can create an alert-only case. Use POST /payments with an item and payment for an actual local case. Amounts are integer USD cents. A pending first-time payment, gift card, crypto ATM, wire or amount above USUAL_CENTS times AMOUNT_MULTIPLE also triggers an alert at level 3.

REVIEW can escalate to HELD and then BLOCKED. No route releases, transfers or settles money. A later lower score, a cleared appeal, a response, an outage, an expired code or a missing contact cannot release a hold. The local ledger cannot enforce a real bank hold. External integration would have to hold first and require an independent authorized manual review.

Confirmed contacts are tried in order. Delivery attempts count toward the three per member per hour limit except that level 5 bypasses the check. After ten minutes a nonresponse advances the queue. Each six-digit code uses a separate high-entropy reference, keyed digest and five-attempt ceiling. The contact must speak to the member before approving or denying. STOP works through the page or an authenticated inbound adapter.

## Reporting and review

Reporter identities are pre-provisioned aliases, not user-supplied identifiers. Hashes are HMAC-SHA256 with separate indicator namespaces. A report contributes once per account to exact corroboration, even if repeated. Repeated sightings count separately. A thirty-day cutoff expires evidence and a seven-day half-life weights the displayed history. Timestamps are day-granular in exports. Internal timestamps are used for rate limits and expiry. Similarity uses three-word shingle sets and Jaccard overlap. Shared domain, member-supplied registrar and similar wording are leads only. The system cannot establish that different provisioned accounts belong to independent humans.

POST /appeals requests review. An operator with REVIEW_SECRET submits indicator_hash and decision (cleared or upheld) to /review. Cleared indicators no longer contribute campaign corroboration. The member page exports a private JSON timeline with submission guidance. No screenshots, raw indicators or automated filings are included.
