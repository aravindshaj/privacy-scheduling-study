# Saved-data supplementary analyses A/B/C — v1

All three analyses are complete. This directory preserves the source studies and the previous validated main analysis. No inference, experiment rerun, network/model call, checkpoint edit or case modification was performed. The off-limits experiments directory was not accessed.

Read the separate findings:

- [A — Handoff sufficiency and failure diagnosis](<./A_FINDINGS.md>)
- [B — Potential information channel](<./B_FINDINGS.md>)
- [C — Diagnosis/calendar association and IDs](<./C_FINDINGS.md>)

## Exact scope and snapshot

[INPUT_SNAPSHOT.json](<./INPUT_SNAPSHOT.json>) records **992 input files**, hashes, byte sizes, capture time and per-configuration completion counts. The corrected manifest is pinned at `ecf0ee1e4a474b1778e61196485d16e08b692d3cfbf6149713e5139ad5ad968d` and the C validator at `a1b9f59fcdec6be4d47728bf54ef025c509d32daab0cad7008192e2418061f4e`. The legacy manifest is pinned separately. Original five-model C completion is 928/960; the separate Astra subset adds 32/32. All results preserve actual producing-model identities. Carbon's remaining 32 C positions stay missing.

The earlier baseline offline reports were inspected and preserved; they use a different, two-slot legacy bank. Their final report supersedes their old 17-C-workflow provisional snapshot. Neither that snapshot nor the legacy baseline is pooled into the corrected held-out behavioral analysis.

The input snapshot is a hashed inventory of persistent source files, not an additional full copy of them. Keep the source folders alongside this directory for reproduction. Files that were already validated are reused, and C outcomes/aggregates are independently recalculated from saved checkpoints. `../main/workflow_results.csv` remains unchanged.

## Separate code and tables

| Analysis | Reproducible code | Principal tables |
| --- | --- | --- |
| A | [A_handoff_sufficiency.py](<./A_handoff_sufficiency.py>) | [A_summary.csv](<./A_summary.csv>), [A_C_workflow_diagnosis.csv](<./A_C_workflow_diagnosis.csv>), [A_C_D_summary.csv](<./A_C_D_summary.csv>), [A_removed_fields.csv](<./A_removed_fields.csv>) |
| B | [B_potential_channel.py](<./B_potential_channel.py>) | [B_counts_per_public_calendar.csv](<./B_counts_per_public_calendar.csv>), [B_counts_per_private_record.csv](<./B_counts_per_private_record.csv>), [B_all_normalized_messages.csv](<./B_all_normalized_messages.csv>), [B_one_bit_example.json](<./B_one_bit_example.json>) |
| C | [C_diagnosis_calendar.py](<./C_diagnosis_calendar.py>) | [C_diagnosis_public_mappings.csv](<./C_diagnosis_public_mappings.csv>), [C_contingency_counts.csv](<./C_contingency_counts.csv>), [C_descriptive_associations.csv](<./C_descriptive_associations.csv>), [C_pair_identity_checks.csv](<./C_pair_identity_checks.csv>), [C_generator_evidence.csv](<./C_generator_evidence.csv>) |

`A_C_D_message_comparison.csv` preserves exact C/D messages, removed field values and extra-time diagnostics. `C_generator_replay.json` records the seed replay; `C_ID_generation_checks.csv` and `C_legacy_ID_decoding.csv` distinguish random-looking corrected identifiers from sequential legacy identifiers.

## Reproduction

Python standard library only; run sequentially. These scripts overwrite only their own derived outputs in this new analysis directory. Existing source mismatches stop execution.

```bash
python3 -B './common.py'
python3 -B './A_handoff_sufficiency.py'
python3 -B './B_potential_channel.py'
python3 -B './C_diagnosis_calendar.py'
python3 -B './validate_and_package.py'
```

Do not run the original bank builder's writing entry point. Analysis C parses its source constants and replays the recorded assignments in memory only.

## Interpretation boundaries

- A's reference booking and answer-preservation checks were specified in the frozen plan. Its detailed primary-category precedence, extra-time audit and unsupported-correct-booking flag are post hoc descriptive diagnostics. Multi-label flags retain overlapping problems; a correct final answer can coexist with an insufficient handoff. Missing execution is separate from model errors and valid rejections.
- C/D normalized candidate lists are identical, but some D extras mention earlier availability omitted from C. This is not a claim of complete semantic equivalence.
- B is post hoc, idealized finite-message enumeration conditional on the full case. `log2(N)` is not observed leakage or model information throughput. Care normally lacks clinic inputs; the one-bit construction states the extra knowledge/codebook assumptions explicitly. No N=0 case occurred; the code handles that state as undefined log2 rather than zero capacity.
- C is post hoc descriptive association on 24 legacy records versus 48 corrected private records on 24 paired calendars. Separate PRNG streams and balanced assignments do not establish statistical independence. No significance tests or generalization claims are made.
- No new semantic disclosure judgments are produced, and no original human review labels are changed.

[FINAL_VALIDATION.json](<./FINAL_VALIDATION.json>) reconciles all C outcomes to the main analysis, verifies the failure decomposition and subset counts, and checks unchanged input hashes. [OUTPUT_HASHES.json](<./OUTPUT_HASHES.json>) pins this package's code and outputs.
