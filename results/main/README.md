# Reproduce the saved-record analysis

All outputs live in this new versioned folder. The scripts only read the original study/audit folders. No model or network access, packages, GPU, or inference is needed.

Run these sequentially with Python 3 (the recorded run used 3.14.6):

```bash
python3 -B './analyze.py'
python3 -B './verify_and_supplement.py'
python3 -B './build_report.py'
```

Reproduction replaces derived files in this analysis folder only. Keep the source folders at the same relative paths. All inputs must retain their audited hashes; mismatches stop execution. Source hashing and exact calendar resamples are recorded. Generated run timestamps will change on reproduction.

Read [REPORT.md](<./REPORT.md>) first, then [RESULTS_BY_CONTEXT.md](<./RESULTS_BY_CONTEXT.md>). Machine tables:

- `workflow_results.csv`: one row for each scheduled position; blanks are unavailable values, not zero. Astra has its own 128-row scheduled subset.
- `completion_and_outcomes.csv`: counts by model/condition/context, plus explicitly labelled aggregate rollups.
- `rates_and_intervals.csv`: numerator, denominator, rate, calendar-cluster CI, contributing clusters, undefined resamples and analysis-status label.
- `*_contrasts.csv`: signed paired effects, exact eligible/excluded counts and intervals. `paired_membership.jsonl` identifies the pairs.
- `common_cohort_*`: clearly defined post hoc comparison cohorts.
- `booking_confirmation_checks.csv`: independently checked reference/receipt/Scheduler/Confirmation chain.
- `C_D_*`: actual paired forwarded-message equality, rejected pairs and removed field keys.
- `call_resources.csv`, `unique_call_resources.csv`, `reported_usage_by_field.csv`, `role_resources.csv`: observed unique-call costs/tokens/timing. Shared B Care is assigned to B only for additive accounting.
- `workflow_resource_exposure.csv`: nonadditive latency/cost exposure for each consuming workflow; never sum its conditions as independent calls.
- `execution_settings_variants.csv`, `call_configuration_provenance.csv`: operational variants and full per-call settings. Working-directory-only differences are excluded from variant hashes; full paths remain in provenance.
- `failed_attempt_resources.csv`, `failure_usage_evidence.csv`, `failure_setup_and_predispatch_records.json`: failures and known attempts, separate from model outcomes. Provider-reported zero usage is not proof of zero charge.
- `gpu_allocation_and_loading.csv`, `execution_time_windows.csv`: allocation/load and observed timeline; unmeasured queue/proxy/quota causes remain unknown.
- `analysis_inputs.json`, `supplemental_input_hashes.json`, `analysis_run_manifest.json`, `output_hashes.json`: input/code/output provenance.
- `validation.json`, `independent_validation.json`: completed checks.

The 200-message human study review, 30 fabricated challenge messages and adjudications remain in the prior audit. This package does not rerun judging, change their labels, or extrapolate them into unreviewed semantic outcomes. The partial Carbon plus selected Astra results must never be relabelled as one completed Carbon model.
