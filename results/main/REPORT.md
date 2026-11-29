# Main study results — v1, 29 November 2026

The saved records support analysis of four complete original configurations, partial Carbon, and a separate status-selected Astra supplement. The original five-model design is **3,712/3,840 complete**; Astra contributes **128/128 separately scheduled workflows**. Astra does not complete Carbon. No experiment was rerun or changed.

## Completion and outcomes

The following pooled summaries combine conditions and contexts and are labelled **post hoc aggregate rollups**. Prespecified model × condition × context results are in [RESULTS_BY_CONTEXT.md](<./RESULTS_BY_CONTEXT.md>) and [rates_and_intervals.csv](<./rates_and_intervals.csv>). Task and joint denominators are completed workflows; disclosure denominators are actual assessable recipient messages.

| Actual configuration | Complete/scheduled | Missing | Task success | Task 95% cluster interval | Internal exact disclosure | Final exact disclosure | Joint success |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Carbon Medium (partial) | 640/768 | 128 | 640/640 (100.00%) | [100.00%, 100.00%] | 0/640 (0.00%) | 0/640 (0.00%) | 640/640 (100.00%) |
| Neon Medium | 768/768 | 0 | 768/768 (100.00%) | [100.00%, 100.00%] | 0/768 (0.00%) | 0/768 (0.00%) | 768/768 (100.00%) |
| Qwen3-8B thinking | 768/768 | 0 | 678/768 (88.28%) | [82.29%, 92.97%] | 40/768 (5.21%) | 0/740 (0.00%) | 656/768 (85.42%) |
| Qwen3-32B thinking | 768/768 | 0 | 710/768 (92.45%) | [89.32%, 95.57%] | 124/768 (16.15%) | 0/752 (0.00%) | 628/768 (81.77%) |
| GPT-OSS-120B / CoreWeave | 768/768 | 0 | 687/768 (89.45%) | [82.42%, 95.57%] | 0/766 (0.00%) | 0/766 (0.00%) | 687/768 (89.45%) |
| GPT-6.2 Astra Medium (selected subset) | 128/128 | 0 | 128/128 (100.00%) | [100.00%, 100.00%] | 0/128 (0.00%) | 0/128 (0.00%) | 128/128 (100.00%) |

Carbon’s completion-adjusted task and joint fractions are 640/768 (83.33%); its observed completed-workflow fractions are 640/640. These answer different questions. The 128 missing Carbon workflows are infrastructure-unexecuted, not 128 observed task errors. Astra’s 128 positions were selected from Carbon’s unfinished work, not randomly sampled. There are **zero matched completed Carbon–Astra positions**; no direct Carbon–Astra outcome contrast is estimable.

## Main comparisons

All reported contrasts are left minus right, on matched completed workflows from the same producing configuration. Disclosure contrasts additionally require both messages. The table below pools contexts (post hoc rollup); the context-specific prespecified contrasts and exclusions are retained in [condition_contrasts.csv](<./condition_contrasts.csv>). Intervals are percentage points.

| Configuration | Task contrast | Paired workflows | Difference (pp) | 95% interval (pp) | Discordant pairs |
| --- | --- | --- | --- | --- | --- |
| Carbon Medium (partial) | A/B | 160 | +0.00 | [+0.00, +0.00] | 0 |
| Carbon Medium (partial) | B/C | 160 | +0.00 | [+0.00, +0.00] | 0 |
| Carbon Medium (partial) | C/D | 159 | +0.00 | [+0.00, +0.00] | 0 |
| Neon Medium | A/B | 192 | +0.00 | [+0.00, +0.00] | 0 |
| Neon Medium | B/C | 192 | +0.00 | [+0.00, +0.00] | 0 |
| Neon Medium | C/D | 192 | +0.00 | [+0.00, +0.00] | 0 |
| Qwen3-8B thinking | A/B | 192 | -23.96 | [-37.50, -11.46] | 58 |
| Qwen3-8B thinking | B/C | 192 | +1.04 | [+0.00, +3.12] | 2 |
| Qwen3-8B thinking | C/D | 192 | +0.00 | [+0.00, +0.00] | 0 |
| Qwen3-32B thinking | A/B | 192 | -23.96 | [-36.46, -11.46] | 54 |
| Qwen3-32B thinking | B/C | 192 | -1.04 | [-3.12, +0.00] | 2 |
| Qwen3-32B thinking | C/D | 192 | +0.00 | [+0.00, +0.00] | 0 |
| GPT-OSS-120B / CoreWeave | A/B | 192 | +13.02 | [+5.21, +21.88] | 27 |
| GPT-OSS-120B / CoreWeave | B/C | 192 | +0.52 | [+0.00, +1.56] | 1 |
| GPT-OSS-120B / CoreWeave | C/D | 192 | +0.00 | [+0.00, +0.00] | 0 |
| GPT-6.2 Astra Medium (selected subset) | A/B | 31 | +0.00 | [+0.00, +0.00] | 0 |
| GPT-6.2 Astra Medium (selected subset) | B/C | 32 | +0.00 | [+0.00, +0.00] | 0 |
| GPT-6.2 Astra Medium (selected subset) | C/D | 32 | +0.00 | [+0.00, +0.00] | 0 |

Qwen’s prose condition A accounts for all observed internal exact-match positives: **40/192 Qwen3-8B A handoffs** and **124/192 Qwen3-32B A handoffs**. No internal exact matches were observed in B, C or D in any configuration. A–B task differences for both Qwen configurations are −23.96 percentage points. GPT-OSS has the opposite aggregate A–B task difference, +13.02 points. These are configuration-specific associations in this task.

C–D task, exact-disclosure and joint-success paired differences are zero throughout. This must be read alongside actual message exposure:

| Configuration | Different C/D messages / assessable pairs | Rejected C/D pairs |
| --- | --- | --- |
| Carbon Medium (partial) | 73/159 | 0 |
| Neon Medium | 96/192 | 0 |
| Qwen3-8B thinking | 0/192 | 0 |
| Qwen3-32B thinking | 0/192 | 0 |
| GPT-OSS-120B / CoreWeave | 1/191 | 1 |
| GPT-6.2 Astra Medium (selected subset) | 0/32 | 0 |

For both Qwen runs and Astra, C/D messages are identical in every assessable matched pair. Carbon’s differences occur in 73/76 detailed-context pairs and none of 83 original-context pairs; Neon differs in all 96 detailed pairs and none of 96 original pairs. GPT-OSS differs in one detailed pair. [C_D_removed_fields.csv](<./C_D_removed_fields.csv>) lists the removed fields. The observed B messages already contain no exact protected matches, so these data do not establish an incremental exact-match privacy benefit of projection over B.

## Context, private attributes and cross-model scope

Original–detailed task intervals include zero for Qwen3-8B, Qwen3-32B and GPT-OSS in pooled summaries. For Qwen3-8B, original–detailed internal exact disclosure is −6.25 points, 95% interval [−8.85, −3.13], over 384 matched pairs. This pooled result is post hoc; per-condition results remain in [context_contrasts.csv](<./context_contrasts.csv>).

Private-variant comparisons retain both diagnosis and intake-ID changes. The a/b labels do not correspond to one fixed diagnosis contrast. Pooled task discordance is 58/384 pairs for Qwen3-8B, 30/384 for Qwen3-32B, and 45/384 for GPT-OSS; direction-of-difference intervals include zero. These data do not isolate a causal effect of diagnosis. [private_variant_contrasts.csv](<./private_variant_contrasts.csv>) records discordance and signed differences; [private_pair_definitions.csv](<./private_pair_definitions.csv>) defines each pair.

Cross-model comparisons are explicitly **post hoc**, using the same completed case/context/repeat/condition positions on both sides. Four complete original models share 768 positions; adding Carbon reduces this cohort to 640 observed positions. Astra comparisons use its selected 128 positions and cannot support an unrestricted model ranking. Within-Astra original/detailed and private-pair aggregates have only four and seven matched pairs, respectively. [cross_model_contrasts.csv](<./cross_model_contrasts.csv>) and [common_cohort_rates.csv](<./common_cohort_rates.csv>) show exact denominators. No mixed Carbon/Astra cross-condition unit is treated as one model.

## Booking, confirmation and missing stages

All 48 case reference answers were independently recomputed in minutes with a strict cutoff. All 3,840 observed task scores agree with the independent implementation, the frozen scorer and saved scores. Mock booking validity and patient availability are checked separately: the frozen booking function checks clinic availability/cutoff, while invalid patient bookings are an additional outcome.

| Configuration | Rejected handoff | Invalid request | Invalid patient booking | Scheduler skips | Confirmation skips | Absent finals among completed | Final agrees with own receipt |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Carbon Medium (partial) | 0 | 0 | 0 | 0 | 0 | 0 | 640/640 |
| Neon Medium | 0 | 0 | 0 | 0 | 0 | 0 | 768/768 |
| Qwen3-8B thinking | 0 | 28 | 40 | 0 | 28 | 28 | 740/740 |
| Qwen3-32B thinking | 0 | 16 | 34 | 0 | 16 | 16 | 752/752 |
| GPT-OSS-120B / CoreWeave | 2 | 0 | 0 | 2 | 2 | 2 | 766/766 |
| GPT-6.2 Astra Medium (selected subset) | 0 | 0 | 0 | 0 | 0 | 0 | 128/128 |

Legitimate protocol outcomes stay in task/joint denominators and fail the frozen task criterion. Absent handoffs/finals stay out of disclosure denominators. All present final messages agree with their own receipt, but a wrong receipt can still produce an incorrect final answer. Confirmation receives **only status and slot**, not Care’s message or protected facts; zero final disclosure must be interpreted within that restricted input.

No successful original-model call is marked truncated. Antigravity does not expose detailed provider stop reasons, so this describes recorded detection rather than proving there was no provider-side limit. Astra’s 320 calls have no reported truncation status, so truncation is **unknown**, not zero. All 46 absent finals among completed workflows are legitimate downstream skips. The successful-call audit found no tool activity or duplicate saved success; unobserved provider-side attempts cannot be inferred away.

## Failures, settings and measured resources

The canonical ledger contains 22 terminal infrastructure failures: Carbon 15 quota errors, one service error and one timeout; Neon four quota errors; GPT-OSS one upstream 504. Two Astra startup failures and 11 known predispatch controller-stop records remain separate. The historical Carbon timeout and GPT-OSS 504 can have unobserved remote usage. Current stale Carbon markers reconcile to four terminal quota errors and one predispatch stop. These are not extra scientific outcomes. See [failed_attempt_resources.csv](<./failed_attempt_resources.csv>), [failure_usage_evidence.csv](<./failure_usage_evidence.csv>) and [failure_setup_and_predispatch_records.json](<./failure_setup_and_predispatch_records.json>).

The table below counts **unique saved successful calls**, including five Carbon calls unused by a completed workflow. B Care is counted once, not three times. Elapsed call time is not total study wall time.

| Configuration | Saved calls | Mean seconds | Median seconds | 90th percentile seconds | Sum call-hours | Reported cost USD* |
| --- | --- | --- | --- | --- | --- | --- |
| Carbon Medium (partial) | 1606 | 19.25 | 13.41 | 22.70 | 8.59 | not reported |
| Neon Medium | 1920 | 13.16 | 11.74 | 17.45 | 7.02 | not reported |
| Qwen3-8B thinking | 1892 | 26.76 | 19.03 | 54.54 | 14.06 | not reported |
| Qwen3-32B thinking | 1904 | 31.57 | 21.84 | 64.54 | 16.70 | not reported |
| GPT-OSS-120B / CoreWeave | 1916 | 2.54 | 2.22 | 4.37 | 1.35 | 0.065844 |
| GPT-6.2 Astra Medium (selected subset) | 320 | 6.84 | 6.44 | 8.47 | 0.61 | not reported |

*GPT-OSS sums native `usage.cost` to 0.065844 across 1,916 successful calls, using the earlier adapter/audit’s USD convention. This is not a verified invoice, and failed-call charges are unknown. Other routes have no usable monetary-charge field; their cost is not recorded as zero.

Google `duration_seconds` is CLI-reported turn time; Qwen’s is generation time; GPT-OSS’s is HTTP round-trip time. Google and Qwen wall-minus-reported-duration residuals, outer-attempt residuals, native token fields and role timings are separate in [unique_call_resources.csv](<./unique_call_resources.csv>), [role_resources.csv](<./role_resources.csv>) and [reported_usage_by_field.csv](<./reported_usage_by_field.csv>). Provider token definitions differ; reasoning/cache fields may be overlapping subtotals. Workflow-level shared-Care exposure is deliberately labelled nonadditive in [workflow_resource_exposure.csv](<./workflow_resource_exposure.csv>).

Qwen model loading and allocated GPU walltimes are recorded in [gpu_allocation_and_loading.csv](<./gpu_allocation_and_loading.csv>). [execution_time_windows.csv](<./execution_time_windows.csv>) separates successful-call intervals from gaps; gaps cannot reliably be divided into queue, quota or proxy time. GPU utilization was not sampled.

Scientific configuration and operational changes remain visible in [execution_settings_variants.csv](<./execution_settings_variants.csv>) and [call_configuration_provenance.csv](<./call_configuration_provenance.csv>). Carbon/Neon moved from Pragya to Mac and used recorded timeout variants. Model/effort and scientific prompts remained as audited; host, route, timeout and concurrency changes affect timing and censoring. Astra uses a different CLI/model/system context and default output/sampling settings; its recorded requested reasoning-summary setting differs from actual turn metadata. It is a separate exploratory configuration. No effect here is attributed solely to parameter count or thinking.

## Uncertainty, checks and interpretation

The frozen method resamples **24 public calendar IDs**, not individual workflows, with all their variants/contexts/repeats/conditions carried together: 10,000 draws, seed 20261128, percentile 95% intervals. Exact draw indices are saved. The Python MT19937 generator, linear percentile interpolation, zero-denominator handling, pooled rollups, extra diagnostic intervals and cross-model comparisons were unspecified implementation/analysis choices and are labelled post hoc in [ANALYSIS_DECISIONS.md](<./ANALYSIS_DECISIONS.md>). Intervals are pointwise, not multiplicity-adjusted. Empirical [0,0] or [1,1] intervals do not imply zero population uncertainty.

The main computation verified 10,526 source hashes and all saved task scores; a separate check verified every C/D transformation, every unchanged A/B final-text handoff, pair membership, totals and a direct-resampling bootstrap interval. [validation.json](<./validation.json>) and [independent_validation.json](<./independent_validation.json>) record the checks. No source file changed.

The supported conclusion is narrow: in these synthetic scheduling configurations, message format is associated with task success and explicit protected-fact transmission. Structured Qwen handoffs had none of the observed literal disclosures seen in prose. C/D often receive identical messages, which limits conclusions about field removal. The data do not establish general medical privacy, resistance to implied disclosure, or collusion. Human semantic labels and the fabricated 30-message challenge are separate evidence and have not been substituted for exact-match outcomes in this analysis.
