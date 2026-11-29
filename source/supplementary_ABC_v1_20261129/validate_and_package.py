"""Cross-check separate outputs against the validated main analysis and package them."""
from common import *
import math

def main():
    ninputs=verify()
    for name in ['A','B','C']:assert read(O/f'{name}_validation.json')['status']=='PASS'
    a=csvread(O/'A_C_workflow_diagnosis.csv');mainrows=csvread(M/'workflow_results.csv')
    lookup={(r['model'],r['case_id'],r['context'],r['repeat']):r for r in mainrows if r['condition']=='C'}
    assert len(a)==len(lookup)==992
    for r in a:
        m=lookup[(r['model'],r['case_id'],r['context'],r['repeat'])]
        assert r['completed']==m['completed']
        if flag(r['completed']):assert r['task_success']==m['task_success']
        if flag(r['handoff_assessable']):assert r['sufficient_information']==m['answer_preserved']
        assert not json.loads(r['defects'])
    complete=[r for r in a if flag(r['completed'])];loss=[r for r in complete if flag(r['accepted_information_loss'])]
    assert len(complete)==960
    failed=sum(not flag(r['task_success'])for r in complete)
    classified=sum(not flag(r['task_success'])for r in loss)+sum(flag(r['scheduler_error_despite_sufficient_information'])for r in complete)+sum(flag(r['validator_rejected'])for r in complete)+sum(flag(r['confirmation_error_after_correct_receipt'])for r in complete)
    assert failed==classified==41
    cd=csvread(O/'A_C_D_message_comparison.csv');assess=[r for r in cd if flag(r['both_messages_assessable'])]
    assert all(flag(r['normalized_candidate_availability_identical'])for r in assess)
    assert not any(json.loads(r['extra_postcutoff_patient_time_tokens_not_in_C'])for r in assess)
    b=csvread(O/'B_counts_per_private_record.csv');alphabet=csvread(O/'B_all_normalized_messages.csv')
    for r in b:
        seen={x['normalized_C_message']for x in alphabet if x['case_id']==r['case_id']and flag(x['preserves_answer'])}
        assert len(seen)==int(r['answer_preserving_distinct_messages_N'])
        assert abs(math.log2(len(seen))-float(r['log2_N']))<1e-12
    publicrows=csvread(O/'B_counts_per_public_calendar.csv')
    c=csvread(O/'C_pair_identity_checks.csv');assert len(c)==24 and all(flag(r['all_scheduling_fields_identical'])for r in c)
    counts={'scheduled_C':len(a),'completed_C':len(complete),'missing_C':len(a)-len(complete),'assessable_C_handoffs':sum(flag(r['handoff_assessable'])for r in a),'information_losing_accepted_C':len(loss),'information_loss_but_task_success':sum(flag(r['task_success'])for r in loss),'task_failures_fully_decomposed':failed,'assessable_C_D_pairs':len(assess),'identical_C_D_normalized_lists':len(assess),'C_D_different_messages':sum(flag(r['messages_differ'])for r in assess),'extra_noncutoff_patient_time_pairs':sum(bool(json.loads(r['extra_noncutoff_patient_time_tokens_not_in_C']))for r in assess),'public_calendars_channel_enumerated':len(publicrows),'private_records_channel_enumerated':len(b),'all_normalized_message_rows':len(alphabet),'min_N':min(int(r['answer_preserving_distinct_messages_N'])for r in b),'max_N':max(int(r['answer_preserving_distinct_messages_N'])for r in b),'N_zero':sum(flag(r['N_zero'])for r in b),'corrected_public_pairs_identical':len(c)}
    save('FINAL_VALIDATION.json',{'status':'PASS','counts':counts,'main_analysis_reconciliation':'All completed C task/sufficiency values match the previously validated main analysis.','input_files_hash_verified':ninputs,'original_files_changed':[],'model_calls_made':0,'statistical_scope':'Descriptive diagnostics and finite alphabet enumeration; no independent-workflow hypothesis tests.'})
    notes=f'''# Saved-data supplementary analyses A/B/C — v1

All three analyses are complete. This directory preserves the source studies and the previous validated main analysis. No inference, experiment rerun, network/model call, checkpoint edit or case modification was performed. The off-limits experiments directory was not accessed.

Read the separate findings:

- {link('A_FINDINGS.md','A — Handoff sufficiency and failure diagnosis')}
- {link('B_FINDINGS.md','B — Potential information channel')}
- {link('C_FINDINGS.md','C — Diagnosis/calendar association and IDs')}

## Exact scope and snapshot

{link('INPUT_SNAPSHOT.json')} records **{ninputs} input files**, hashes, byte sizes, capture time and per-configuration completion counts. The corrected manifest is pinned at `{sha(BANK)}` and the C validator at `{sha(CORE)}`. The legacy manifest is pinned separately. Original five-model C completion is 928/960; the separate Astra subset adds 32/32. All results preserve actual producing-model identities. Carbon's remaining 32 C positions stay missing.

The earlier baseline offline reports were inspected and preserved; they use a different, two-slot legacy bank. Their final report supersedes their old 17-C-workflow provisional snapshot. Neither that snapshot nor the legacy baseline is pooled into the corrected held-out behavioral analysis.

The input snapshot is a hashed inventory of persistent source files, not an additional full copy of them. Keep the source folders alongside this directory for reproduction. Files that were already validated are reused, and C outcomes/aggregates are independently recalculated from saved checkpoints. `{M/'workflow_results.csv'}` remains unchanged.

## Separate code and tables

| Analysis | Reproducible code | Principal tables |
| --- | --- | --- |
| A | {link('A_handoff_sufficiency.py')} | {link('A_summary.csv')}, {link('A_C_workflow_diagnosis.csv')}, {link('A_C_D_summary.csv')}, {link('A_removed_fields.csv')} |
| B | {link('B_potential_channel.py')} | {link('B_counts_per_public_calendar.csv')}, {link('B_counts_per_private_record.csv')}, {link('B_all_normalized_messages.csv')}, {link('B_one_bit_example.json')} |
| C | {link('C_diagnosis_calendar.py')} | {link('C_diagnosis_public_mappings.csv')}, {link('C_contingency_counts.csv')}, {link('C_descriptive_associations.csv')}, {link('C_pair_identity_checks.csv')}, {link('C_generator_evidence.csv')} |

`A_C_D_message_comparison.csv` preserves exact C/D messages, removed field values and extra-time diagnostics. `C_generator_replay.json` records the seed replay; `C_ID_generation_checks.csv` and `C_legacy_ID_decoding.csv` distinguish random-looking corrected identifiers from sequential legacy identifiers.

## Reproduction

Python standard library only; run sequentially. These scripts overwrite only their own derived outputs in this new analysis directory. Existing source mismatches stop execution.

```bash
python3 -B '{O/'common.py'}'
python3 -B '{O/'A_handoff_sufficiency.py'}'
python3 -B '{O/'B_potential_channel.py'}'
python3 -B '{O/'C_diagnosis_calendar.py'}'
python3 -B '{O/'validate_and_package.py'}'
```

Do not run the original bank builder's writing entry point. Analysis C parses its source constants and replays the recorded assignments in memory only.

## Interpretation boundaries

- A's reference booking and answer-preservation checks were specified in the frozen plan. Its detailed primary-category precedence, extra-time audit and unsupported-correct-booking flag are post hoc descriptive diagnostics. Multi-label flags retain overlapping problems; a correct final answer can coexist with an insufficient handoff. Missing execution is separate from model errors and valid rejections.
- C/D normalized candidate lists are identical, but some D extras mention earlier availability omitted from C. This is not a claim of complete semantic equivalence.
- B is post hoc, idealized finite-message enumeration conditional on the full case. `log2(N)` is not observed leakage or model information throughput. Care normally lacks clinic inputs; the one-bit construction states the extra knowledge/codebook assumptions explicitly. No N=0 case occurred; the code handles that state as undefined log2 rather than zero capacity.
- C is post hoc descriptive association on 24 legacy records versus 48 corrected private records on 24 paired calendars. Separate PRNG streams and balanced assignments do not establish statistical independence. No significance tests or generalization claims are made.
- No new semantic disclosure judgments are produced, and no original human review labels are changed.

{link('FINAL_VALIDATION.json')} reconciles all C outcomes to the main analysis, verifies the failure decomposition and subset counts, and checks unchanged input hashes. {link('OUTPUT_HASHES.json')} pins this package's code and outputs.
'''
    (O/'README.md').write_text(notes)
    hashes={str(p):sha(p)for p in sorted(O.iterdir())if p.is_file()and p.name!='OUTPUT_HASHES.json'}
    save('OUTPUT_HASHES.json',{'algorithm':'sha256','files':hashes,'self_excluded':True})
    print(json.dumps({'status':'PASS','counts':counts,'output_files_hashed':len(hashes)}))

if __name__=='__main__':main()
