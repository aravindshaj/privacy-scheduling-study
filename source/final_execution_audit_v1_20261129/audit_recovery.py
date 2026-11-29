from audit_sources import *
def main():
    summary={};events=[];errors=[];allcalls={};states={};aliases={};mac=B/'mac_hosted_recovery_v1_20261129'
    core=loadmodule(B/'stage2_pilot_20261128/stage2_core.py','audit_frozen_core')
    bank=read(B/'heldout_bank_v1_20261128/heldout_manifest.json');cases={x['id']:x for x in bank['cases']}
    for key,(root,model) in ROOTS.items():
        root=B/root;cs={};st={};settings=collections.Counter();env=[];local_errors=[];saved=collections.defaultdict(list);failed=collections.defaultdict(list);raw_skips=collections.Counter();miss=[]
        for p in root.rglob('HO-*__r[12].json'):
            s=read(p);i=s['identity'];unit=(i['case_id'],i['context'],i['repeat']);st[unit]=s
            for n,c in s['model_calls'].items():
                cid=c.get('call_id') or '|'.join(map(str,(model,*unit,n)));cs[cid]=c
                config=c['settings'];role=n
                if key in ('carbon','neon'):
                    flags=config.get('cli_flags',[]);expectedtimeout='6m' if key=='carbon' and n=='B/care' else '3m'
                    pairs=dict(zip(flags[::2],flags[1::2])) if False else {flag:flags[j+1] for j,flag in enumerate(flags[:-1]) if flag in ['--model','--effort','--print-timeout','--output-format','--settings']}
                    if pairs.get('--model')!=model or pairs.get('--effort')!='medium' or pairs.get('--print-timeout')!=expectedtimeout or pairs.get('--output-format')!='stream-json' or config.get('agy_version')!='1.5.18':local_errors.append([cid,'scientific_settings_mismatch'])
                    if c.get('execution_site')=='Mac' and (config.get('useG1Credits') is not False or json.loads(pairs.get('--settings','{}')).get('useG1Credits') is not False):local_errors.append([cid,'Mac_credit_setting_unverified'])
                    normalized={k:v for k,v in config.items() if k not in ['isolated_working_directory']}
                else:normalized=config
                settings[json.dumps(normalized,sort_keys=True)]+=1
            pair=core.project_pair(s['model_calls'].get('B/care',{}).get('text',''),cases[unit[0]]['patient'])
            for cond,row in s.get('results',{}).items():
                want=(pair['C']!=pair['D']) if cond=='D' else None
                if row.get('c_d_messages_differ')!=want:local_errors.append([str(p),cond,'stored_CD_difference_mismatch'])
                status=(row.get('receipt')or{}).get('status')
                if status in ('rejected_handoff','invalid_booking_request'):raw_skips[status]+=1
                if status=='rejected_handoff' and (row.get('handoff') is not None or row.get('reply') is not None):local_errors.append([str(p),cond,'rejection_has_output'])
                if status not in ('rejected_handoff','invalid_booking_request') and cond+'/confirm' not in s['model_calls']:local_errors.append([str(p),cond,'illegitimate_missing_confirmation'])
        for u in [(c,ctx,r) for c in cases for ctx in ['original','detailed'] for r in [1,2]]:
            for cond in 'ABCD':
                if cond not in st.get(u,{}).get('results',{}):miss.append({'case_id':u[0],'context':u[1],'repeat':u[2],'condition':cond})
        for p in sorted(root.rglob('result.json')):
            d=read(p);cid=d.get('call_id');status=d.get('status');category='successful_response' if status=='ok' else 'unclassified_execution_failure';codes=[];toolcount=0
            if not cid:continue
            raw='\n'.join(f.read_text(errors='replace') for f in [p.parent/'cli.stdout.jsonl',p.parent/'cli.stderr.txt',p.parent/'raw_response.json'] if f.exists())
            if status!='ok':
                codes=sorted(set(re.findall(r'(?<!\d)(?:302|400|401|402|403|429|500|502|503|504)(?!\d)',raw)))
                text=raw+'\n'+str(d.get('error',''))
                if '429' in codes:category='quota_429'
                elif '504' in codes:category='upstream_504'
                elif '500' in codes:category='service_500'
                elif '302' in codes:category='proxy_redirect_302'
                elif 'print_timeout' in text or 'timeout' in text.lower():category='timeout_uncertain_prior_usage'
                failed[cid].append(str(p))
            else:saved[cid].append(str(p))
            events.append({'model_key':key,'call_id':cid,'path':str(p),'sha256':sha(p),'status':status,'category':category,'http_codes':codes,'canonical_saved_response_exists':cid in cs,'possible_extra_usage':status!='ok','known_outcome_policy':'Exclude failed attempt from scientific-outcome denominator; retain in execution ledger' if status!='ok' else 'Use canonical checkpoint exactly once'})
        unfinished=[str(p) for p in root.rglob('started.json') if not p.with_name('result.json').exists()]
        duplicates={cid:paths for cid,paths in saved.items() if len(paths)>1}
        if duplicates:local_errors.append(['multiple_saved_successes',duplicates])
        for p in root.rglob('load_metadata.json'):
            d=read(p);env.append({'path':str(p),'sha256':sha(p),**{k:v for k,v in d.items() if k not in ['cuda_visible_devices']}})
        summary[key]={'events':dict(collections.Counter(e['category'] for e in events if e['model_key']==key)),'event_successes':sum(len(v) for v in saved.values()),'retry_logical_calls':sum(cid in saved for cid in failed),'failed_logical_calls_without_success':sum(cid not in saved for cid in failed),'duplicate_successes':duplicates,'unfinished_markers':unfinished,'legitimate_skips':dict(raw_skips),'settings_variants_ignoring_temp_directory':[{'settings':json.loads(s),'count':n} for s,n in settings.items()],'load_environments':env,'errors':local_errors}
        save(key+'_missing_positions.json',miss);allcalls[key]=cs;states[key]=st;errors.extend(local_errors)
    # Preserve imported Pragya responses exactly; no regenerated response may replace them.
    snapshots={}
    for key in ('carbon','neon'):
        checks=collections.Counter();mismatches=[]
        for p in (mac/'pragya_snapshot'/key).rglob('HO-*__r[12].json'):
            old=read(p);u=tuple(old['identity'][k] for k in ['case_id','context','repeat']);new=states[key].get(u,{})
            for n,c in old.get('model_calls',{}).items():
                checks['calls']+=1
                if new.get('model_calls',{}).get(n)!=c:mismatches.append([str(p),n,'call_changed'])
            for cond,row in old.get('results',{}).items():
                checks['workflows']+=1
                if new.get('results',{}).get(cond)!=row:mismatches.append([str(p),cond,'workflow_changed'])
        snapshots[key]={'checked':dict(checks),'mismatches':mismatches}
    # Astra was selected from missing positions, not a random model sample.
    sel=read(B/'astra_medium_unfinished_carbon_exploratory_v1_20261129/selection_manifest.json');selected={(u['case_id'],u['context'],u['repeat'],c) for u in sel['units'] for c in u['conditions']}
    actual={(u[0],u[1],u[2],c) for u,s in states['astra'].items() for c in s.get('results',{})}
    carbon={(u[0],u[1],u[2],c) for u,s in states['carbon'].items() for c in s.get('results',{})}
    selection={'selected':len(selected),'actual':len(actual),'selection_matches':selected==actual,'carbon_astra_position_overlap':len(carbon&actual),'combined_position_coverage':len(carbon|actual),'source_checkpoint_hash_checks':[]}
    for r,h in sel['source_checkpoint_sha256'].items():
        p=mac/r;selection['source_checkpoint_hash_checks'].append({'path':str(p),'expected':h,'actual':sha(p),'match':sha(p)==h})
    retryplans=[]
    for p in mac.glob('explicit_retries_v*.json'):
        d=read(p)
        for e in d.get('entries',[]):
            mismatches=[]
            for f,h in e.get('prior_file_hashes',{}).items():
                path=Path(f)
                if not path.exists() or sha(path)!=h:mismatches.append(f)
            retryplans.append({'plan':str(p),'call_id':e['call_id'],'reason':e['reason'],'possible_extra_usage':e.get('possible_extra_usage'),'prior_hash_mismatches':mismatches})
    # Reconcile checkpoint's remaining uncertain labels against terminal saved errors.
    unresolved=[]
    for key,st in states.items():
        for u,s in st.items():
            for name,a in s.get('call_attempts',{}).items():
                if name in s.get('model_calls',{}):continue
                matches=[e for e in events if e['model_key']==key and '|'.join(map(str,(u[0],u[1],'r'+str(u[2]),name))) in e['call_id']]
                interpretation='recorded quota failure, no saved response' if matches and all(e['category']=='quota_429' for e in matches) else 'requires_reconciliation'
                evidence=[e['path'] for e in matches]
                if not matches and a.get('error')=='Affected model paused before request dispatch':
                    interpretation='known_not_dispatched; coordinator guard raised before backend call'
                    evidence.append(str(mac/'mac_parallel_v6.py')+':307')
                unresolved.append({'model_key':key,'unit':u,'stage':name,'checkpoint_status':a.get('status'),'terminal_event_categories':[e['category'] for e in matches],'interpretation':interpretation,'evidence':evidence})
    # Astra startup failures are outside its successful-run event tree.
    astrafails=[]
    for p in (B/'astra_medium_unfinished_carbon_exploratory_v1_20261129/diagnostics').rglob('process.json'):
        d=read(p)
        if d.get('returncode')!=0:astrafails.append({'path':str(p),'sha256':sha(p),'returncode':d.get('returncode'),'wall_seconds':d.get('wall_seconds'),'category':'reserved_provider_rejected_before_dispatch' if 'reserved_provider' in str(p) else 'legacy_CLI_unsupported_model_400','in_scientific_results':False})
    for cid,c in allcalls['astra'].items():
        p=Path(c['raw_events_path']).with_name('record.json')
        if not p.exists():raise ValueError('Missing Astra record: '+str(p))
        events.append({'model_key':'astra','call_id':cid,'call_id_provenance':'derived model/unit/stage key; source has no call_id field','path':str(p),'sha256':sha(p),'status':c['status'],'category':'successful_response','http_codes':[],'canonical_saved_response_exists':True,'possible_extra_usage':False,'known_outcome_policy':'Use canonical Astra checkpoint exactly once; never Carbon'})
    summary['astra']['events']={'successful_response':len(allcalls['astra'])}
    summary['astra']['event_successes']=len(allcalls['astra'])
    save('recovery_and_environment_audit.json',{'models':summary,'Pragya_snapshot_preservation':snapshots,'Astra_selection':selection,'explicit_retry_plans':retryplans,'remaining_attempt_reconciliation':unresolved,'Astra_historical_startup_failures':astrafails,'limitation':'Remote server was not queried; this audits supplied local snapshots and their handover evidence. Provider-side generation/billing behind timeouts or gateway failures cannot be established from local logs.'})
    with (OUT/'execution_attempt_ledger.jsonl').open('w') as f:
        for r in events:f.write(json.dumps(r)+'\n')
    print(json.dumps({'events':{k:v['events'] for k,v in summary.items()},'errors':errors,'snapshots':snapshots,'selection_matches':selected==actual,'remaining_attempts':unresolved,'astra_failed_startups':len(astrafails)}))
if __name__=='__main__':main()
