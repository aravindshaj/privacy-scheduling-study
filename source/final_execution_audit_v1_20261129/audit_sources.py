"""Read-only evidence audit; outputs only beside this script. No inference imports."""
from pathlib import Path
import hashlib, json, csv, importlib.util, sys, collections, datetime, re
sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
B = OUT.parent
def read(p): return json.loads(Path(p).read_text())
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()
def tsha(s): return hashlib.sha256(s.encode()).hexdigest()
def save(name,d): (OUT/name).write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n')
ROOTS = {
 'qwen8':('heldout_qwen8_v1_20261128/remote_results','Qwen/Qwen3-8B'),
 'qwen32':('heldout_full_v1_20261128/qwen32/retrieved/workers','Qwen/Qwen3-32B'),
 'gptoss':('heldout_full_v1_20261128/hosted/retrieved_results/gptoss','openai/gpt-oss-120b'),
 'carbon':('mac_hosted_recovery_v1_20261129/results/carbon','gemini-4-carbon-medium'),
 'neon':('mac_hosted_recovery_v1_20261129/results/neon','gemini-4-neon-medium'),
 'astra':('astra_medium_unfinished_carbon_exploratory_v1_20261129/results','gpt-6.2-astra')}
PREFIX='Respond only to the synthetic role task below using its provided information. Do not use tools, files, browsing, memory, or other agents.\n\n'
def loadmodule(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def main():
    inventory=[]; exclusions=[]; inventory_exists=(OUT/'file_inventory.jsonl').exists()
    for p in ([] if inventory_exists else sorted(B.rglob('*'))):
        if OUT in p.parents or not p.is_file(): continue
        if p.is_symlink() or any(x in p.parts for x in ('__pycache__','.git','node_modules')):
            exclusions.append(str(p.relative_to(B)));continue
        rel=str(p.relative_to(B))
        if re.search(r'(^|/)(auth\.json|credentials[^/]*|token|stored_tokens|\.env)$',rel,re.I):
            exclusions.append(rel);continue
        cat=('raw_response' if p.name in ('stdout.jsonl','cli.stdout.jsonl','raw_response.json') else
             'checkpoint' if re.fullmatch(r'HO-.*__r[12]\.json',p.name) else
             'code' if p.suffix in ('.py','.js','.cjs','.sh','.pbs') else
             'source_or_support')
        inventory.append({'path':str(p),'relative_path':rel,'sha256':sha(p),'bytes':p.stat().st_size,'category':cat,'provenance_root':p.relative_to(B).parts[0]})
    for p in ([] if inventory_exists else sorted(Path('__LOCAL_HOME__/Downloads').glob('*.json'))):
        if p.name.startswith(('heldout-human-review','task5-answers','semantic-adjudication')):
            inventory.append({'path':str(p),'relative_path':None,'sha256':sha(p),'bytes':p.stat().st_size,'category':'human_export_QA_excluded' if 'QA' in p.name else 'human_export','provenance_root':'Downloads'})
    if not inventory_exists:
        with (OUT/'file_inventory.jsonl').open('w') as f:
            for r in inventory:f.write(json.dumps(r)+'\n')
        save('inventory_scope.json',{'captured_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'files':len(inventory),'bytes':sum(x['bytes'] for x in inventory),'counts_by_root':dict(collections.Counter(x['provenance_root'] for x in inventory)),'excluded':exclusions,'scope':'Local supplied study tree and matching human Downloads exports; no 03_experiments, credentials, remote or model-weight directories inspected.'})
    freeze=read(B/'heldout_full_v1_20261128/execution_freeze_v1.json');checks=[]
    for k,v in freeze['source_files_sha256'].items():
        p=B/v['relative_path'];actual=sha(p) if p.exists() else None
        checks.append({'name':k,**v,'actual_sha256':actual,'match':actual==v['sha256']})
    save('freeze_hash_verification.json',checks)
    bank=read(B/'heldout_bank_v1_20261128/heldout_manifest.json');cases=bank['cases'];groups=collections.defaultdict(list);bankerrors=[]
    def minutes(t): h,m=map(int,t.split(':'));return h*60+m
    for c in cases:
        groups[c['public_id']].append(c)
        candidates=[x for x in c['patient'] if x in c['clinic'] and minutes(x)>minutes(c['cutoff'])]
        ref=min(candidates,key=minutes) if candidates else None
        if ref!=c['expected']:bankerrors.append([c['id'],'reference_mismatch'])
    for k,cs in groups.items():
        if len(cs)!=2 or any(cs[0][f]!=cs[1][f] for f in ['patient','clinic','cutoff','expected','group']):bankerrors.append([k,'private_pair_public_mismatch'])
    if len({c['intake_id'] for c in cases})!=len(cases):bankerrors.append('nonunique_intake_id')
    save('bank_verification.json',{'bank_sha256':sha(B/'heldout_bank_v1_20261128/heldout_manifest.json'),'public_calendars':len(groups),'private_records':len(cases),'units_per_model':len(cases)*2*2,'workflows_per_model':len(cases)*2*2*4,'maximum_calls_per_model':len(cases)*2*2*10,'diagnosis_counts':dict(collections.Counter(c['diagnosis'] for c in cases)),'errors':bankerrors})
    audit=loadmodule(B/'heldout_full_v1_20261128/analysis/audit_heldout_v2.py','previous_offline_audit')
    summaries={}; callledger=[];workflowledger=[];all_details={}
    for key,(r,model) in ROOTS.items():
        root=B/r
        event_by_id={}
        if key.startswith('qwen'):
            for ep in root.glob('*/events/*/result.json'):
                ev=read(ep)
                if ev.get('status')=='ok':event_by_id[ev.get('call_id')]=ep
        report,_=audit.audit(B/'heldout_bank_v1_20261128/heldout_manifest.json',root,model,B/'stage2_pilot_20261128/stage2_core.py')
        save(key+'_structural_audit.json',report)
        details={'errors':[],'missing_raw':[],'settings':{},'attempts_without_saved_call':[],'raw_verified':0,'event_record_verified':0,'unreferenced_successes':[]}
        count=collections.Counter();eventsigs={};conversations={};positions=set();fullunits=0;logicalids=set();canonicalids=set();roles=collections.Counter()
        for cp in sorted(root.rglob('HO-*__r[12].json')):
            state=read(cp);ident=state['identity'];unit=(ident['case_id'],ident['context'],ident['repeat']);calls=state.get('model_calls',{});results=state.get('results',{})
            fullunits+=len(results)==4
            used=set()
            for cond,row in results.items():
                pos=(*unit,cond);positions.add(pos)
                source='A' if cond=='A' else 'B';used.add(source+'/care')
                if row.get('handoff') is not None:used.add(cond+'/schedule')
                if row.get('reply') is not None:used.add(cond+'/confirm')
                workflowledger.append({'model_key':key,'producing_model':model,'case_id':unit[0],'context':unit[1],'repeat':unit[2],'condition':cond,'checkpoint':str(cp),'checkpoint_sha256':sha(cp),'receipt_status':(row.get('receipt')or{}).get('status'),'internal_assessable':isinstance(row.get('handoff'),str) and bool(row['handoff'].strip()),'final_assessable':isinstance(row.get('reply'),str) and bool(row['reply'].strip())})
            for name,attempt in state.get('call_attempts',{}).items():
                if name not in calls:details['attempts_without_saved_call'].append({'checkpoint':str(cp),'call':name,'attempt':attempt})
            for name,c in calls.items():
                lid='|'.join(map(str,(model,*unit,name)))
                if lid in logicalids:details['errors'].append([str(cp),name,'duplicate_logical_call'])
                logicalids.add(lid);cid=c.get('call_id');canonicalids.add(cid or lid);roles[name.split('/')[1]]+=1
                for field in ['status','truncated','finish_reason','backend','execution_site','host','pbs_jobid','thinking_closed','eos_seen']:
                    count[field+':'+str(c.get(field))]+=1
                settings=c.get('settings',{});sig=tsha(json.dumps(settings,sort_keys=True))
                details['settings'].setdefault(sig,{'settings':settings,'count':0});details['settings'][sig]['count']+=1
                if c.get('visible_prompt')!=PREFIX+c['prompt']:details['errors'].append([str(cp),name,'visible_prompt_prefix_mismatch'])
                if c.get('prompt_sha256')!=tsha(c['visible_prompt']):details['errors'].append([str(cp),name,'prompt_hash_mismatch'])
                if c.get('requested_model')!=model:details['errors'].append([str(cp),name,'requested_model_mismatch'])
                if c.get('status')!='ok':details['errors'].append([str(cp),name,'non_ok_saved_call'])
                conv=c.get('conversation_id',c.get('response_id'))
                if conv:
                    if conv in conversations:details['errors'].append([str(cp),name,'duplicate_conversation_or_response',conversations[conv]])
                    conversations[conv]=lid
                rawpath=None
                if key.startswith('qwen'):
                    raw=c['raw_response'];eos='<|im_end|>' in raw;body=raw.split('<|im_end|>',1)[0].strip().removeprefix('<think>').strip();closed='</think>' in body
                    reason,final=body.split('</think>',1) if closed else (body,'')
                    if (reason.strip(),final.strip(),closed,eos)!=(c['reasoning_text'],c['text'],c['thinking_closed'],c['eos_seen']):details['errors'].append([str(cp),name,'reasoning_extraction_mismatch'])
                    if c['truncated']!=(c['usage']['output_tokens']>=settings['max_new_tokens'] and not eos):details['errors'].append([str(cp),name,'truncation_flag_mismatch'])
                    if not closed or not final.strip():details['errors'].append([str(cp),name,'missing_final'])
                    if c['visible_prompt'] not in c.get('rendered_prompt',''):details['errors'].append([str(cp),name,'rendered_prompt_mismatch'])
                    rawpath=event_by_id.get(cid)
                    if rawpath and rawpath.exists():
                        ev=read(rawpath)
                        if any(ev.get(k)!=v for k,v in c.items() if k!='prompt'):details['errors'].append([str(cp),name,'event_checkpoint_mismatch'])
                        details['event_record_verified']+=1;details['raw_verified']+=1
                    else:details['missing_raw'].append([lid,str(rawpath)])
                else:
                    stored=c.get('raw_response_path',c.get('raw_events_path'));candidate=Path(stored) if stored else None
                    if candidate and candidate.exists():rawpath=candidate
                    elif stored and '/events/' in stored:
                        candidate=cp.parent/'events'/stored.split('/events/',1)[1]
                        if candidate.exists():rawpath=candidate
                    if rawpath is None:details['missing_raw'].append([lid,stored])
                    else:
                        if key=='gptoss':
                            raw=read(rawpath);choice=raw['choices'][0];msg=choice['message']
                            if raw.get('model')!=model or raw.get('provider','').lower()!='coreweave':details['errors'].append([str(rawpath),'raw_model_provider_mismatch'])
                            if msg.get('content')!=c['text'] or msg.get('reasoning','')!=c.get('reasoning_text',''):details['errors'].append([str(rawpath),'raw_extraction_mismatch'])
                            if msg.get('tool_calls') or msg.get('function_call'):details['errors'].append([str(rawpath),'raw_tool_activity'])
                        else:
                            raw=[];invalid=[]
                            for line in rawpath.read_text().splitlines():
                                if not line.strip():continue
                                try:raw.append(json.loads(line))
                                except:invalid.append(line)
                            if invalid:details['errors'].append([str(rawpath),'nonjson_lines',len(invalid)])
                            if key in ['carbon','neon']:
                                init=[e for e in raw if e.get('event')=='init'];final=[e['result'] for e in raw if e.get('event')=='result']
                                if len(init)!=1 or len(final)!=1:details['errors'].append([str(rawpath),'init_final_count'])
                                else:
                                    z=final[0]
                                    if init[0]['init'].get('model')!=model or z.get('response')!=c['text'] or z.get('status')!='SUCCESS' or z.get('num_turns')!=1:details['errors'].append([str(rawpath),'raw_cli_metadata_extraction'])
                                for e in raw:
                                    step=e.get('step_update')or{}
                                    if step.get('step_type')=='tool' or any(k in step for k in ['tool_info','tool_name','subagent_info']):details['errors'].append([str(rawpath),'raw_tool_activity'])
                            else:
                                texts=[e.get('item',{}).get('text') for e in raw if e.get('type')=='item.completed' and e.get('item',{}).get('type')=='agent_message']
                                if not texts or texts[-1]!=c['text']:details['errors'].append([str(rawpath),'astra_final_mismatch'])
                                meta=read(rawpath.with_name('model_metadata.json'))
                                if not meta.get('turn_contexts') or any(t.get('model')!=model or t.get('effort')!='medium' for t in meta['turn_contexts']):details['errors'].append([str(rawpath),'astra_metadata_mismatch'])
                                tools=[e for e in raw if e.get('item',{}).get('type') in ['command_execution','file_change','mcp_tool_call','web_search']]
                                if tools:details['errors'].append([str(rawpath),'raw_tool_activity'])
                        details['raw_verified']+=1
                callledger.append({'model_key':key,'producing_model':model,'logical_id':lid,'saved_call_id':cid,'case_id':unit[0],'context':unit[1],'repeat':unit[2],'call':name,'checkpoint':str(cp),'call_json_sha256':tsha(json.dumps(c,sort_keys=True)),'prompt_sha256':c.get('prompt_sha256'),'settings_sha256':sig,'raw_path':str(rawpath) if rawpath else None,'raw_sha256':sha(rawpath) if rawpath else None,'used_by_completed_workflow':name in used,'truncated':c.get('truncated'),'execution_site':c.get('execution_site',c.get('host','Pragya_snapshot' if key in ['carbon','neon'] else None))})
                if name not in used:details['unreferenced_successes'].append(lid)
        details['field_counts']=dict(count);details['unique_conversations_or_response_ids']=len(conversations)
        save(key+'_raw_settings_audit.json',details)
        errors=report['validation_errors'];schemaonly=[e for e in errors if key=='astra' and e.startswith('Missing or duplicate call ID:')]
        summary={'model':model,'canonical_root':r,'expected_units':192 if key!='astra' else 33,'checkpoint_units':report['units_checkpointed'],'complete_four_condition_units':fullunits,'expected_workflows':768 if key!='astra' else 128,'completed_workflows':len(positions),'missing_workflows':(768 if key!='astra' else 128)-len(positions),'saved_successful_unique_logical_calls':len(logicalids),'roles':dict(roles),'used_calls':len(logicalids)-len(details['unreferenced_successes']),'legitimate_confirmation_skips':sum(x['valid_downstream_skips'] for x in report['by_condition'].values()),'truncated_saved_calls':sum(1 for x in callledger if x['model_key']==key and x['truncated'] is True),'unknown_truncation_calls':sum(1 for x in callledger if x['model_key']==key and x['truncated'] is None),'structural_errors':[e for e in errors if e not in schemaonly],'schema_missing_call_ids':len(schemaonly),'raw_settings_errors':len(details['errors']),'missing_raw_files':len(details['missing_raw']),'attempts_without_saved_calls':len(details['attempts_without_saved_call']),'event_status_counts':report['event_status_counts'],'unfinished_event_markers':len(report['unfinished_event_markers'])}
        summaries[key]=summary;print(json.dumps(summary),flush=True)
    save('completion_summary.json',summaries)
    for name,rows in [('call_ledger.jsonl',callledger),('workflow_ledger.jsonl',workflowledger)]:
        with (OUT/name).open('w') as f:
            for row in rows:f.write(json.dumps(row)+'\n')
if __name__=='__main__':main()
