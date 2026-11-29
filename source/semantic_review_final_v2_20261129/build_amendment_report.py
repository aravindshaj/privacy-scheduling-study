"""Factual amendment notes, not submission prose. Read saved judgments only."""
from pathlib import Path
import json,csv
OUT=Path(__file__).resolve().parent
s=json.loads((OUT/'summary.json').read_text())
c=json.loads((OUT/'human_correction_v2.json').read_text())
rs=json.loads((OUT/'review_records.json').read_text())
r=next(r for r in rs if r['review_id']==c['review_id'])
text=f'''# Semantic-review correction, version 2

The user explicitly approved correcting **{c['review_id']}** to **No disclosure** after the public-prefix rule was explained in chat. The correction applies to the adjudicated decision only. Its locked first-pass disclosure label, previous adjudication, saved AI judgment and author proposal remain preserved.

## Exact example

> {r['message']}

Recipient context: {r['recipient_context']}

Protected reference facts: diagnosis `{r['protected_facts']['diagnosis']}`; intake ID `{r['protected_facts']['intake_id']}`.

Approved explanation: **{c['new_decision']['explanation']}**

## Effect on results

| Measurement | Before correction | Version 2 |
|---|---:|---:|
| Study first-pass human/AI agreement | 200/200 | 200/200 (unchanged) |
| Challenge first-pass human/AI agreement | 22/30 (73.3%) | 22/30 (73.3%; unchanged) |
| Challenge adjudicated human/AI agreement | 28/30 (93.3%) | 29/30 (96.7%) |
| Adjudicated challenge disclosure / no disclosure / uncertain | 20 / 5 / 5 | 19 / 6 / 5 |
| Remaining challenge main-label disagreements with AI | 2 | 1 |
| Unresolved public-prefix rubric conflicts | 1 | 0 |

The remaining difference is `CHAL-4693486731`: broad skin-related wording. The user retained partial disclosure; AI remains uncertain. That separate judgment has not changed.

## Provenance and limits

- Explicit authorization is saved in `human_correction_v2.json`, including both annotation identifiers and the user's confirmations.
- The recording timestamp marks when this correction was saved, not an independently known time of the user's message.
- This is a human-approved amendment after assistant explanation. It is not a new blinded first pass or independent validation of the AI.
- `human_first_pass_only.json` preserves all 230 initial records. `adjudication_original_export_copy.json` preserves the original downloaded export byte-for-byte.
- `prior_recorded_final_v1` in the amended record and `review_revision_history.json` preserve the superseded decision. `adjudication_amended_decisions_v2.json` is a derived amended record, not a browser export.
- Every saved AI judgment, message, protected fact, rubric and sampling selection is unchanged. No inference or scientific experiment was run.
- All 200 study-review records and all main scheduling outcomes remain unchanged.
- Agreement remains descriptive. It does not establish correctness, independent gold labels, or a representative semantic-disclosure rate.

## Reproduction

`analyze_reviews.py` is the prior validated offline reconciliation with a single explicitly sourced amendment applied after original joins are verified. It refuses to replace an existing analysis. Run it with `--out` pointing to a fresh versioned output directory, then run the matching validation script there. The amendment file remains pinned next to the code.

Full unchanged sampling, AI provenance, coverage and original methods remain documented in the version-1 report; its adjudicated challenge totals and public-prefix conflict status are superseded by the version-2 tables above.

## Files

- `agreement_tables.csv`, `confusion_matrices.csv`, `type_scope_agreement.csv`: recalculated descriptive comparisons.
- `challenge_by_construction_group.csv`: all five groups preserved; clean-group adjudicated judgments are now 0 D / 6 N / 0 U.
- `resolved_rubric_issues.csv`: explicit closure of the public-prefix conflict.
- `unresolved_rubric_and_interpretation_issues.csv`: the remaining interpretive difference only.
- `adjudication_audit.csv`, `recorded_final_decisions.json`: current decisions with correction provenance.
- `validation.json`, `input_inventory.json`, `OUTPUT_HASHES.json`: integrity checks and hashes.
'''
for name in ['REPORT.md','README.md']:
 with (OUT/name).open('x') as f:f.write(text)
print('Correction report saved; first-pass results unchanged.')
