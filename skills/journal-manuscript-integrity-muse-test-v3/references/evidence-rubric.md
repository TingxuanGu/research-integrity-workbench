# Evidence and action rubric

Keep the four tracks separate. Never emit a single AI or fraud probability.

## Action states

- `TECHNICAL_FAILURE`: extraction, dependency or lookup failure prevents a valid check.
- `NO_ACTION`: no actionable finding in completed checks.
- `MANUAL_REVIEW`: a human editor should inspect located evidence.
- `AUTHOR_QUERY`: an editor has confirmed a disclosure or factual clarification is needed.
- `INTEGRITY_ESCALATION`: independent, verified evidence supports formal research-integrity review.

## Maximum automatic action

| Signal | Maximum automatic action |
|---|---|
| Excess-vocabulary reference output | `NO_ACTION` |
| One or more statistical AI-text signals | `MANUAL_REVIEW` |
| Context-unresolved chatbot residue | `MANUAL_REVIEW` |
| Missing or internally inconsistent AI declaration | `MANUAL_REVIEW` |
| Citation metadata mismatch or not found | `MANUAL_REVIEW` |
| Numeric or Benford lead alone | `MANUAL_REVIEW` |
| PaperConan high/medium source-data lead | `MANUAL_REVIEW` |
| PaperConan partial scan with no retained lead | `MANUAL_REVIEW`; no negative conclusion |
| PaperConan failed or incompatible scan | `TECHNICAL_FAILURE` |
| Verified image-identity conflict plus independent numeric evidence | Recommend `INTEGRITY_ESCALATION` for editor confirmation |

Network errors, unavailable dependencies and low-quality extraction must never
be converted to `NO_ACTION`.
