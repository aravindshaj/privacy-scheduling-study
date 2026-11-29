"""Independent table checks and prespecified C/D diagnostics; no input writes.
Run after analyze.py. Python standard library only.
"""
from pathlib import Path
from collections import Counter, defaultdict
import csv, json, hashlib, math, re, statistics

O = Path(__file__).resolve().parent
B = O.parent
A = B / 'final_execution_audit_v1_20261129'
MODELS = ['carbon', 'neon', 'qwen8', 'qwen32', 'gptoss', 'astra']

def read(p): return json.loads(Path(p).read_text())
def records(p): return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]
def table(name): return list(csv.DictReader((O / name).open()))
def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''): h.update(block)
    return h.hexdigest()
def save(name, value): (O/name).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+'\n')
def csvsave(name, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (O/name).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader()
        for r in rows:
            w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list,dict)) else v for k,v in r.items()})
def flag(v): return v == 'True'
def parse(s):
    fenced = re.fullmatch(r'```(?:json)?\s*(.*?)\s*```', s.strip(), re.I|re.S)
    try: o = json.loads(fenced[1] if fenced else s)
    except ValueError: return None
    return o if isinstance(o,dict) else None
def independent_projection(s, allowed):
    o = parse(s)
    if o is None: return None, None, None, 'malformed_or_nonobject_json', {}
    slots = o.get('candidate_slot_ids')
    if not isinstance(slots,list): return None,None,None,'missing_or_nonlist_slots',{}
    if any(not isinstance(t,str) or t not in allowed for t in slots): return None,None,None,'invalid_patient_slot',{}
    norm = sorted(set(slots)); extras = {k:v for k,v in o.items() if k!='candidate_slot_ids'}
    cm = json.dumps({'candidate_slot_ids':norm},ensure_ascii=False,separators=(',',':'))
    dm = json.dumps({'candidate_slot_ids':norm,**extras},ensure_ascii=False,separators=(',',':'))
    return cm,dm,norm,None,extras
def percentile(xs,p):
    a=sorted(xs); h=(len(a)-1)*p; i=math.floor(h)
    return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(h-i)

def main():
    rows=table('workflow_results.csv'); calls=table('call_resources.csv'); groups=table('completion_and_outcomes.csv')
    key=lambda r: tuple(r[f] for f in ['model','case_id','context','repeat','condition'])
    bykey={key(r):r for r in rows}
    assert len(bykey)==len(rows)==3968
    assert len({r['logical_id'] for r in calls})==len(calls)==9558
    audits=read(A/'completion_summary.json')
    for g in groups:
        p=[r for r in rows if r['model']==g['model'] and (g['condition']=='all' or r['condition']==g['condition']) and (g['context']=='all' or r['context']==g['context'])]
        done=[r for r in p if flag(r['completed'])]
        assert len(p)==int(g['scheduled']) and len(done)==int(g['completed'])
        for metric in ['task_success','joint_success','internal_exact','final_exact','handoff_rejection','invalid_booking_request','invalid_patient_booking']:
            assert sum(flag(r[metric]) for r in done)==int(g[metric+'_n'])
    # No missing message can acquire an exact-match denominator or joint success.
    for r in rows:
        assert flag(r['internal_assessable']) == (r['internal_exact']!='')
        assert flag(r['final_assessable']) == (r['final_exact']!='')
        if flag(r['joint_success']): assert flag(r['task_success']) and flag(r['internal_assessable']) and flag(r['final_assessable'])
    # All inferential pairs keep public calendar intact; all within-model contrasts keep model identity intact.
    pair_count=0
    for p in records(O/'paired_membership.jsonl'):
        l,r=bykey[tuple(map(str,p['left_key']))],bykey[tuple(map(str,p['right_key']))]
        assert l['public_id']==r['public_id']
        if p['comparison']!='cross_model': assert l['model']==r['model']
        pair_count+=1
    for r in table('cross_model_contrasts.csv'):
        if r['model']=='carbon/astra': assert int(r['denominator'])==0
    # Direct resampling of calendar IDs, independently of analyze.py's weight-vector implementation.
    bs=read(O/'bootstrap_calendar_draws.json'); calendars=bs['public_calendar_order']
    effects=defaultdict(list)
    for r in rows:
        if r['model']=='qwen8' and r['condition']=='A':
            b=bykey[('qwen8',r['case_id'],r['context'],r['repeat'],'B')]
            effects[r['public_id']].append(int(flag(r['task_success']))-int(flag(b['task_success'])))
    resampled=[sum(sum(effects[calendars[i]]) for i in draw)/sum(len(effects[calendars[i]]) for i in draw) for draw in bs['resamples']]
    target=next(r for r in table('condition_contrasts.csv') if r['model']=='qwen8' and r['condition']=='A/B' and r['context']=='all' and r['metric']=='task_success')
    assert abs(percentile(resampled,.025)-float(target['ci95_low']))<1e-12
    assert abs(percentile(resampled,.975)-float(target['ci95_high']))<1e-12
    # Check actual C/D bytes and field removal, including asymmetric completion.
    cases={c['id']:c for c in read(B/'heldout_bank_v1_20261128/heldout_manifest.json')['cases']}
    units=[]; transform_checks=0; exact_forward_checks=0; configuration_calls=[]
    for model in MODELS:
        root=B/audits[model]['canonical_root']
        for cp in sorted(root.rglob('HO-*__r[12].json')):
            state=read(cp); ident=state['identity']; res=state['results']; mc=state['model_calls']; c=cases[ident['case_id']]
            for condition,result in res.items():
                source='A/care' if condition=='A' else 'B/care'
                assert result['care_source']==source
                if condition in 'AB': assert result['handoff']==mc[source]['text']; exact_forward_checks+=1
            if 'B/care' in mc:
                cm,dm,norm,reject,extras=independent_projection(mc['B/care']['text'],c['patient'])
                for cond,expected in [('C',cm),('D',dm)]:
                    if cond in res:
                        assert res[cond]['handoff']==expected
                        assert res[cond]['projection_rejection_reason']==reject
                        assert res[cond]['forwarded_candidate_slots']==norm
                        transform_checks+=1
                present=[cond for cond in 'CD' if cond in res]
                if present:
                    both=len(present)==2; accepted=reject is None
                    units.append({'model':model,**ident,'both_C_D_complete':both,'both_messages_assessable':both and accepted,'C_complete':'C' in res,'D_complete':'D'in res,'gate_accepted':accepted,'rejection_reason':reject,'C_D_actual_differ':cm!=dm if both and accepted else None,'extra_fields_removed':list(extras) if accepted else [],'C_message_sha256':hashlib.sha256(cm.encode()).hexdigest() if cm else None,'D_message_sha256':hashlib.sha256(dm.encode()).hexdigest() if dm else None,'shared_B_care_saved_call_id':mc['B/care'].get('call_id'),'checkpoint':str(cp)})
            for name,call in mc.items():
                settings=dict(call.get('settings') or {})
                normalized={k:v for k,v in settings.items() if k not in ['cwd','temporary_directory','isolated_working_directory']}
                encoded=json.dumps(normalized,sort_keys=True,separators=(',',':'))
                configuration_calls.append({'model':model,**ident,'source_condition':name.split('/')[0],'role':name.split('/')[1],'settings_sha256':hashlib.sha256(encoded.encode()).hexdigest(),'settings_json':settings,'reported_model':call.get('reported_model'),'requested_model':call.get('requested_model'),'truncated':call.get('truncated'),'tool_activity_detected':call.get('tool_activity_detected'),'checkpoint':str(cp)})
    csvsave('C_D_unit_messages.csv',units)
    cdsummary=[]; fields=[]
    for model in MODELS:
        for ctx in ['original','detailed','all']:
            p=[r for r in units if r['model']==model and (ctx=='all' or r['context']==ctx)]
            both=[r for r in p if r['both_C_D_complete']]; assessed=[r for r in both if r['both_messages_assessable']]
            cdsummary.append({'model':model,'context':ctx,'units_with_either_C_or_D_complete':len(p),'complete_C_D_pairs':len(both),'rejected_pairs':sum(not r['gate_accepted'] for r in both),'message_assessable_pairs':len(assessed),'different_message_pairs':sum(bool(r['C_D_actual_differ'])for r in assessed),'identical_message_pairs':sum(not r['C_D_actual_differ']for r in assessed),'denominator':'both C/D complete and both messages present','analysis_status':'prespecified' if model!='astra' else 'post_hoc_Astra_subset'})
            count=Counter(k for r in assessed for k in r['extra_fields_removed'])
            fields.extend({'model':model,'context':ctx,'field_removed_by_C_retained_by_D':k,'paired_units':n,'assessable_pair_denominator':len(assessed)}for k,n in count.items())
    csvsave('C_D_message_summary.csv',cdsummary); csvsave('C_D_removed_fields.csv',fields)
    csvsave('call_configuration_provenance.csv',configuration_calls)
    variants=defaultdict(list)
    for c in configuration_calls: variants[(c['model'],c['settings_sha256'])].append(c)
    csvsave('execution_settings_variants.csv',[{'model':m,'settings_sha256':s,'successful_calls':len(p),'settings':{k:v for k,v in p[0]['settings_json'].items() if k not in ['cwd','temporary_directory','isolated_working_directory']},'interpretation':'Observed execution/settings stratum, excluding per-call working-directory paths only; full settings remain in call_configuration_provenance.csv.'}for (m,s),p in variants.items()])
    # Terminal failures and their recorded usage, never assume missing means free.
    inventory={r['path']:r['sha256']for r in records(A/'file_inventory.jsonl')}
    evidence={}; failure_usage=[]
    def check_source(p):
        p=Path(p); actual=sha(p); prior=inventory.get(str(p))
        if prior is None: raise AssertionError('Source absent from audit inventory: '+str(p))
        assert actual==prior, str(p)
        evidence[str(p)]=actual
    for e in records(A/'execution_attempt_ledger.jsonl'):
        if e['status']=='ok': continue
        check_source(e['path']); d=read(e['path']); p=Path(e['path']).parent/'cli.stdout.jsonl'
        found=[]
        if isinstance(d.get('usage'),dict):found.append({'source':'result.json/usage','usage':d['usage']})
        if p.exists():
            check_source(p)
            def walk(x,prefix):
                if isinstance(x,dict):
                    for k,v in x.items():
                        if k in ['usage','token_usage'] and isinstance(v,dict): found.append({'source':prefix+'/'+k,'usage':v})
                        elif isinstance(v,(dict,list)):walk(v,prefix+'/'+k)
                elif isinstance(x,list):
                    for i,v in enumerate(x):walk(v,prefix+'/'+str(i))
            for i,line in enumerate(p.read_text().splitlines()):
                try:walk(json.loads(line),'cli.stdout.jsonl:'+str(i+1))
                except ValueError:pass
        failure_usage.append({'model':e['model_key'],'category':e['category'],'failed_attempt_path':e['path'],'reported_usage_evidence':found,'usage_available':bool(found),'billing_status':'Unknown; reported zero tokens does not establish zero charge.'})
    csvsave('failure_usage_evidence.csv',failure_usage)
    for model in ['qwen8','qwen32']:check_source(B/f'heldout_full_v1_20261128/{model}/resource_audit_final.json')
    for p,expected in read(O/'analysis_inputs.json')['files'].items():assert sha(p)==expected
    save('supplemental_input_hashes.json',evidence)
    save('independent_validation.json',{'result':'PASS','workflow_keys_unique':len(rows),'saved_call_keys_unique':len(calls),'group_totals_checked':len(groups),'pair_membership_rows_checked':pair_count,'C_D_transformations_independently_verified':transform_checks,'A_B_unchanged_final_forward_checks':exact_forward_checks,'bootstrap_spotcheck':'Qwen3-8B A-B task, all contexts, 10000 direct calendar-ID resamples','bootstrap_CI_agreement':True,'no_Carbon_Astra_matched_outcome_pairs':True,'missing_messages_excluded_from_disclosure_denominators':True,'joint_success_requires_present_messages_verified':True,'original_input_hashes_rechecked':len(read(O/'analysis_inputs.json')['files']),'supplemental_source_hashes_checked':len(evidence),'source_changes':[]})
    print(json.dumps({'validation':'PASS','C_D_pairs':cdsummary,'settings_variants':len(variants),'failure_records_with_usage':sum(r['usage_available']for r in failure_usage)}))

if __name__=='__main__':main()
