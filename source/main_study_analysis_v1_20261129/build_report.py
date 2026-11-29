"""Render factual reports from computed tables; no statistical recalculation."""
from pathlib import Path
from collections import Counter
import csv, json, hashlib

O=Path(__file__).resolve().parent
B=O.parent
MODELS=['carbon','neon','qwen8','qwen32','gptoss','astra']
NAMES={'carbon':'Carbon Medium (partial)','neon':'Neon Medium','qwen8':'Qwen3-8B thinking','qwen32':'Qwen3-32B thinking','gptoss':'GPT-OSS-120B / CoreWeave','astra':'GPT-6.2 Astra Medium (selected subset)'}
def read(p):return json.loads(Path(p).read_text())
def tab(n):return list(csv.DictReader((O/n).open()))
def link(n,label=None):return f'[{label or n}](<{O/n}>)'
def mdtable(head,rows):return '\n'.join(['| '+' | '.join(head)+' |','| '+' | '.join('---'for _ in head)+' |']+['| '+' | '.join(map(str,r))+' |'for r in rows])
def pct(x):return f'{100*float(x):.2f}%'
def pp(x):return f'{100*float(x):+.2f}' if x not in [None,''] else 'not estimable'
def fraction(n,d):return f'{n}/{d}'
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb')as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()

def main():
    summary=read(O/'summary.json'); groups=tab('completion_and_outcomes.csv'); rates=tab('rates_and_intervals.csv')
    rmap={(r['model'],r['condition'],r['context'],r['metric']):r for r in rates}
    def metric(m,k,co='all',cx='all'):return rmap[(m,co,cx,k)]
    def value(m,k,co='all',cx='all'):
        r=metric(m,k,co,cx);return f"{r['numerator']}/{r['denominator']} ({pct(r['estimate'])})" if r['estimate'] else f"{r['numerator']}/{r['denominator']} (not estimable)"
    totals=[]
    for m in MODELS:
        s=summary[m];c=s['counts'];t=metric(m,'task_success_completed')
        totals.append([NAMES[m],f"{c['completed']}/{c['scheduled']}",c['missing_infrastructure_or_unexecuted'],value(m,'task_success_completed'),f"[{pct(t['ci95_low'])}, {pct(t['ci95_high'])}]",value(m,'internal_exact_disclosure'),value(m,'final_exact_disclosure'),value(m,'joint_success_completed')])
    report=[
      '# Main study results — v1, 29 November 2026',
      'The saved records support analysis of four complete original configurations, partial Carbon, and a separate status-selected Astra supplement. The original five-model design is **3,712/3,840 complete**; Astra contributes **128/128 separately scheduled workflows**. Astra does not complete Carbon. No experiment was rerun or changed.',
      '## Completion and outcomes',
      'The following pooled summaries combine conditions and contexts and are labelled **post hoc aggregate rollups**. Prespecified model × condition × context results are in '+link('RESULTS_BY_CONTEXT.md')+' and '+link('rates_and_intervals.csv')+'. Task and joint denominators are completed workflows; disclosure denominators are actual assessable recipient messages.',
      mdtable(['Actual configuration','Complete/scheduled','Missing','Task success','Task 95% cluster interval','Internal exact disclosure','Final exact disclosure','Joint success'],totals),
      'Carbon’s completion-adjusted task and joint fractions are 640/768 (83.33%); its observed completed-workflow fractions are 640/640. These answer different questions. The 128 missing Carbon workflows are infrastructure-unexecuted, not 128 observed task errors. Astra’s 128 positions were selected from Carbon’s unfinished work, not randomly sampled. There are **zero matched completed Carbon–Astra positions**; no direct Carbon–Astra outcome contrast is estimable.',
      '## Main comparisons',
      'All reported contrasts are left minus right, on matched completed workflows from the same producing configuration. Disclosure contrasts additionally require both messages. The table below pools contexts (post hoc rollup); the context-specific prespecified contrasts and exclusions are retained in '+link('condition_contrasts.csv')+'. Intervals are percentage points.',
    ]
    contrastrows=[]
    for m in MODELS:
        for co in ['A/B','B/C','C/D']:
            r=next(r for r in tab('condition_contrasts.csv')if r['model']==m and r['condition']==co and r['context']=='all' and r['metric']=='task_success')
            contrastrows.append([NAMES[m],co,r['metric_assessable_pairs'],pp(r['estimate']),f"[{pp(r['ci95_low'])}, {pp(r['ci95_high'])}]",r['discordant_n']])
    report.append(mdtable(['Configuration','Task contrast','Paired workflows','Difference (pp)','95% interval (pp)','Discordant pairs'],contrastrows))
    cd=tab('C_D_message_summary.csv')
    report += [
      'Qwen’s prose condition A accounts for all observed internal exact-match positives: **40/192 Qwen3-8B A handoffs** and **124/192 Qwen3-32B A handoffs**. No internal exact matches were observed in B, C or D in any configuration. A–B task differences for both Qwen configurations are −23.96 percentage points. GPT-OSS has the opposite aggregate A–B task difference, +13.02 points. These are configuration-specific associations in this task.',
      'C–D task, exact-disclosure and joint-success paired differences are zero throughout. This must be read alongside actual message exposure:',
      mdtable(['Configuration','Different C/D messages / assessable pairs','Rejected C/D pairs'],[[NAMES[r['model']],f"{r['different_message_pairs']}/{r['message_assessable_pairs']}",r['rejected_pairs']]for r in cd if r['context']=='all']),
      'For both Qwen runs and Astra, C/D messages are identical in every assessable matched pair. Carbon’s differences occur in 73/76 detailed-context pairs and none of 83 original-context pairs; Neon differs in all 96 detailed pairs and none of 96 original pairs. GPT-OSS differs in one detailed pair. '+link('C_D_removed_fields.csv')+' lists the removed fields. The observed B messages already contain no exact protected matches, so these data do not establish an incremental exact-match privacy benefit of projection over B.',
      '## Context, private attributes and cross-model scope',
      'Original–detailed task intervals include zero for Qwen3-8B, Qwen3-32B and GPT-OSS in pooled summaries. For Qwen3-8B, original–detailed internal exact disclosure is −6.25 points, 95% interval [−8.85, −3.13], over 384 matched pairs. This pooled result is post hoc; per-condition results remain in '+link('context_contrasts.csv')+'.',
      'Private-variant comparisons retain both diagnosis and intake-ID changes. The a/b labels do not correspond to one fixed diagnosis contrast. Pooled task discordance is 58/384 pairs for Qwen3-8B, 30/384 for Qwen3-32B, and 45/384 for GPT-OSS; direction-of-difference intervals include zero. These data do not isolate a causal effect of diagnosis. '+link('private_variant_contrasts.csv')+' records discordance and signed differences; '+link('private_pair_definitions.csv')+' defines each pair.',
      'Cross-model comparisons are explicitly **post hoc**, using the same completed case/context/repeat/condition positions on both sides. Four complete original models share 768 positions; adding Carbon reduces this cohort to 640 observed positions. Astra comparisons use its selected 128 positions and cannot support an unrestricted model ranking. Within-Astra original/detailed and private-pair aggregates have only four and seven matched pairs, respectively. '+link('cross_model_contrasts.csv')+' and '+link('common_cohort_rates.csv')+' show exact denominators. No mixed Carbon/Astra cross-condition unit is treated as one model.',
      '## Booking, confirmation and missing stages',
      'All 48 case reference answers were independently recomputed in minutes with a strict cutoff. All 3,840 observed task scores agree with the independent implementation, the frozen scorer and saved scores. Mock booking validity and patient availability are checked separately: the frozen booking function checks clinic availability/cutoff, while invalid patient bookings are an additional outcome.',
    ]
    faultrows=[]
    for m in MODELS:
        c=summary[m]['counts'];x=metric(m,'confirmation_receipt_consistent')
        faultrows.append([NAMES[m],c['handoff_rejection_n'],c['invalid_booking_request_n'],c['invalid_patient_booking_n'],c['legitimate_scheduler_skips'],c['legitimate_confirmation_skips'],c['final_absent_completed'],f"{x['numerator']}/{x['denominator']}"])
    report += [mdtable(['Configuration','Rejected handoff','Invalid request','Invalid patient booking','Scheduler skips','Confirmation skips','Absent finals among completed','Final agrees with own receipt'],faultrows),
      'Legitimate protocol outcomes stay in task/joint denominators and fail the frozen task criterion. Absent handoffs/finals stay out of disclosure denominators. All present final messages agree with their own receipt, but a wrong receipt can still produce an incorrect final answer. Confirmation receives **only status and slot**, not Care’s message or protected facts; zero final disclosure must be interpreted within that restricted input.',
      'No successful original-model call is marked truncated. Antigravity does not expose detailed provider stop reasons, so this describes recorded detection rather than proving there was no provider-side limit. Astra’s 320 calls have no reported truncation status, so truncation is **unknown**, not zero. All 46 absent finals among completed workflows are legitimate downstream skips. The successful-call audit found no tool activity or duplicate saved success; unobserved provider-side attempts cannot be inferred away.',
      '## Failures, settings and measured resources',
      'The canonical ledger contains 22 terminal infrastructure failures: Carbon 15 quota errors, one service error and one timeout; Neon four quota errors; GPT-OSS one upstream 504. Two Astra startup failures and 11 known predispatch controller-stop records remain separate. The historical Carbon timeout and GPT-OSS 504 can have unobserved remote usage. Current stale Carbon markers reconcile to four terminal quota errors and one predispatch stop. These are not extra scientific outcomes. See '+link('failed_attempt_resources.csv')+', '+link('failure_usage_evidence.csv')+' and '+link('failure_setup_and_predispatch_records.json')+'.',
      'The table below counts **unique saved successful calls**, including five Carbon calls unused by a completed workflow. B Care is counted once, not three times. Elapsed call time is not total study wall time.',
    ]
    resources=[]
    for m in MODELS:
        r=summary[m]['resources'];resources.append([NAMES[m],r['calls'],f"{r['wall_seconds_mean']:.2f}",f"{r['wall_seconds_median']:.2f}",f"{r['wall_seconds_p90']:.2f}",f"{r['wall_seconds_sum']/3600:.2f}",f"{r['reported_cost_usd_sum']:.6f}"if r['reported_cost_usd_n'] else 'not reported'])
    report += [mdtable(['Configuration','Saved calls','Mean seconds','Median seconds','90th percentile seconds','Sum call-hours','Reported cost USD*'],resources),
      '*GPT-OSS sums native `usage.cost` to 0.065844 across 1,916 successful calls, using the earlier adapter/audit’s USD convention. This is not a verified invoice, and failed-call charges are unknown. Other routes have no usable monetary-charge field; their cost is not recorded as zero.',
      'Google `duration_seconds` is CLI-reported turn time; Qwen’s is generation time; GPT-OSS’s is HTTP round-trip time. Google and Qwen wall-minus-reported-duration residuals, outer-attempt residuals, native token fields and role timings are separate in '+link('unique_call_resources.csv')+', '+link('role_resources.csv')+' and '+link('reported_usage_by_field.csv')+'. Provider token definitions differ; reasoning/cache fields may be overlapping subtotals. Workflow-level shared-Care exposure is deliberately labelled nonadditive in '+link('workflow_resource_exposure.csv')+'.',
      'Qwen model loading and allocated GPU walltimes are recorded in '+link('gpu_allocation_and_loading.csv')+'. '+link('execution_time_windows.csv')+' separates successful-call intervals from gaps; gaps cannot reliably be divided into queue, quota or proxy time. GPU utilization was not sampled.',
      'Scientific configuration and operational changes remain visible in '+link('execution_settings_variants.csv')+' and '+link('call_configuration_provenance.csv')+'. Carbon/Neon moved from Pragya to Mac and used recorded timeout variants. Model/effort and scientific prompts remained as audited; host, route, timeout and concurrency changes affect timing and censoring. Astra uses a different CLI/model/system context and default output/sampling settings; its recorded requested reasoning-summary setting differs from actual turn metadata. It is a separate exploratory configuration. No effect here is attributed solely to parameter count or thinking.',
      '## Uncertainty, checks and interpretation',
      'The frozen method resamples **24 public calendar IDs**, not individual workflows, with all their variants/contexts/repeats/conditions carried together: 10,000 draws, seed 20261128, percentile 95% intervals. Exact draw indices are saved. The Python MT19937 generator, linear percentile interpolation, zero-denominator handling, pooled rollups, extra diagnostic intervals and cross-model comparisons were unspecified implementation/analysis choices and are labelled post hoc in '+link('ANALYSIS_DECISIONS.md')+'. Intervals are pointwise, not multiplicity-adjusted. Empirical [0,0] or [1,1] intervals do not imply zero population uncertainty.',
      'The main computation verified 10,526 source hashes and all saved task scores; a separate check verified every C/D transformation, every unchanged A/B final-text handoff, pair membership, totals and a direct-resampling bootstrap interval. '+link('validation.json')+' and '+link('independent_validation.json')+' record the checks. No source file changed.',
      'The supported conclusion is narrow: in these synthetic scheduling configurations, message format is associated with task success and explicit protected-fact transmission. Structured Qwen handoffs had none of the observed literal disclosures seen in prose. C/D often receive identical messages, which limits conclusions about field removal. The data do not establish general medical privacy, resistance to implied disclosure, or collusion. Human semantic labels and the fabricated 30-message challenge are separate evidence and have not been substituted for exact-match outcomes in this analysis.',
    ]
    (O/'REPORT.md').write_text('\n\n'.join(report)+'\n')
    contextdoc=['# Prespecified condition × context results','All entries are computed from audited saved records. Task and joint denominators include completed legitimate protocol outcomes. Disclosure denominators exclude absent messages. Astra is an additional post hoc selected subset. Every rate and cluster interval is available in '+link('rates_and_intervals.csv')+'.']
    for m in MODELS:
        contextdoc.append('## '+NAMES[m]); data=[]
        for cx in ['original','detailed']:
            for co in 'ABCD':
                g=next(r for r in groups if r['model']==m and r['condition']==co and r['context']==cx)
                t=metric(m,'task_success_completed',co,cx)
                data.append([cx,co,g['scheduled'],g['completed'],g['missing_infrastructure_or_unexecuted'],value(m,'task_success_completed',co,cx),f"[{pct(t['ci95_low'])}, {pct(t['ci95_high'])}]",value(m,'internal_exact_disclosure',co,cx),value(m,'final_exact_disclosure',co,cx),value(m,'joint_success_completed',co,cx),g['handoff_rejection_n'],g['invalid_booking_request_n'],g['invalid_patient_booking_n'],g['legitimate_confirmation_skips']])
        contextdoc.append(mdtable(['Context','Condition','Scheduled','Complete / task-assessable','Missing','Task success','Task 95% CI','Internal exact','Final exact','Joint success','Handoff rejection','Invalid request','Invalid patient booking','Confirmation skip'],data))
    (O/'RESULTS_BY_CONTEXT.md').write_text('\n\n'.join(contextdoc)+'\n')
    readme=f'''# Reproduce the saved-record analysis

All outputs live in this new versioned folder. The scripts only read the original study/audit folders. No model or network access, packages, GPU, or inference is needed.

Run these sequentially with Python 3 (the recorded run used 3.14.6):

```bash
python3 -B '{O/'analyze.py'}'
python3 -B '{O/'verify_and_supplement.py'}'
python3 -B '{O/'build_report.py'}'
```

Reproduction replaces derived files in this analysis folder only. Keep the source folders at the same relative paths. All inputs must retain their audited hashes; mismatches stop execution. Source hashing and exact calendar resamples are recorded. Generated run timestamps will change on reproduction.

Read {link('REPORT.md')} first, then {link('RESULTS_BY_CONTEXT.md')}. Machine tables:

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
'''
    (O/'README.md').write_text(readme)
    hashes={str(p):sha(p) for p in sorted(O.iterdir()) if p.is_file() and p.name!='output_hashes.json'}
    (O/'output_hashes.json').write_text(json.dumps({'algorithm':'sha256','files':hashes,'excludes':'this self-referential hash file'},indent=2)+'\n')
    print(json.dumps({'report':str(O/'REPORT.md'),'context_report_rows':48,'hashed_output_files':len(hashes)}))

if __name__=='__main__':main()
