"""Prepare a bounded Carbon-only restart after the recorded account quota reset."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,re
H=Path(__file__).resolve().parent
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def put(name,value):
 p=H/name
 if p.exists():raise RuntimeError('Prepared file exists: '+name)
 p.write_text(json.dumps(value,indent=2)+'\n' if not isinstance(value,str) else value)
def main():
 now=datetime.now(timezone.utc).isoformat();due='2026-11-29T05:50:00+00:00'
 prior=json.loads((H/'execution_freeze_v5.json').read_text())
 assert sha(H/'mac_parallel_v5.py')==prior['dispatcher_sha256']
 status=json.loads((H/'carbon_resume_status_v5.json').read_text())
 assert status['status']=='stopped_requires_review' and status['carbon']=={'units':139,'workflows':565,'calls':1417,'unresolved':5}
 actions=[];entries=[]
 for path in sorted((H/'results/carbon').glob('shard_*/*__r*.json')):
  state=json.loads(path.read_text());i=state['identity']
  for stage,attempt in state['call_attempts'].items():
   if stage in state['model_calls']:continue
   assert attempt['status']=='uncertain'
   suffix='|'+i['case_id']+'|'+i['context']+'|r'+str(i['repeat'])+'|'+stage
   matches=[]
   for f in (path.parent/'events').rglob('started.json'):
    st=json.loads(f.read_text())
    if st.get('call_id','').endswith(suffix):matches.append((f,st))
   proof={};kind='not_dispatched';message=None
   if attempt['error']=='Affected model paused before request dispatch':assert not matches
   else:
    assert len(matches)==1
    f,st=matches[0];event=f.parent
    rows=[json.loads(x) for x in (event/'cli.stdout.jsonl').read_text().splitlines() if x.strip()]
    results=[r['result'] for r in rows if r.get('event')=='result']
    assert len(results)==1
    r=results[0];message=r.get('error','')
    assert r['status']=='ERROR' and not r.get('response') and 'Individual quota reached.' in message and 'Resets in 3h9m' in message
    assert not any(x.get('event') in ('text','tool_call') for x in rows)
    assert r['usage']['total_tokens']==0
    record=json.loads((event/'result.json').read_text());assert record['status']=='execution_error'
    proof={str(event/n):sha(event/n) for n in ['started.json','result.json','cli.stdout.jsonl','cli.stderr.txt']}
    entries.append({'call_id':st['call_id'],'model':'carbon','checkpoint':str(path.relative_to(H)),'stage':stage,'attempt_number':2,'max_recovery_attempts':1,'prior_result':str(event/'result.json'),'prior_file_hashes':proof,'recovery_event_dir':str(path.parent/'events/quota_retries_v6_20261129'),'reason':'Account quota exhausted; one exact-call retry after recorded reset; preserve original failed event','possible_extra_usage':True,'prior_reported_usage':r['usage']})
    kind='verified_account_quota_error'
   actions.append({'checkpoint':str(path.relative_to(H)),'checkpoint_sha256':sha(path),'stage':stage,'prior_attempt':attempt,'classification':kind,'prior_file_hashes':proof,'quota_message':message})
 assert len(actions)==5 and len(entries)==4
 source=(H/'mac_parallel_v5.py').read_text()
 for a,b in [('mac_parallel_v5','mac_parallel_v6'),('parallel_v5_runs','parallel_v6_runs'),('parallel_control_v5','parallel_control_v6'),('explicit_retries_v5','explicit_retries_v6'),('execution_freeze_v5','execution_freeze_v6'),('parallel_status_v5','parallel_status_v6'),('mac_summary_v5','mac_summary_v6')]:source=source.replace(a,b)
 put('mac_parallel_v6.py',source)
 coordinator=(H/'resume_carbon_500_v5.py').read_text().replace('carbon_500','carbon_quota').replace('_v5','_v6').replace('len(tasks)==85','len(tasks)==53')
 needle='  remote=old.remote_proof(plan,archive)'
 assert coordinator.count(needle)==1
 replacement='''  deadline=datetime.fromisoformat(plan['not_before_utc']).timestamp()
  while time.time()<deadline:
   if (H/'PAUSE_NEW_CALLS').exists():
    update(status='paused_by_marker');return
   try:
    run.transport.refresh_guard()
    update(status='waiting_for_quota_reset',scheduled_ist=plan['scheduled_ist'],guard_available=True)
   except Exception as exc:
    update(status='waiting_for_quota_reset',scheduled_ist=plan['scheduled_ist'],guard_available=False,last_guard_error_type=type(exc).__name__)
   time.sleep(min(45,max(0,deadline-time.time())))
  guard_deadline=deadline+1800
  while True:
   if (H/'PAUSE_NEW_CALLS').exists():
    update(status='paused_by_marker');return
   try:
    run.transport.refresh_guard();remote=old.remote_proof(plan,archive);break
   except Exception as exc:
    update(status='waiting_for_network_guard',last_guard_error_type=type(exc).__name__)
    if time.time()>=guard_deadline:raise RuntimeError('Ownership guard unavailable for 30 minutes after reset; connection required')
    time.sleep(45)'''
 coordinator=coordinator.replace(needle,replacement)
 put('resume_carbon_quota_v6.py',coordinator)
 put('explicit_retries_v6.json',{'version':6,'created_utc':now,'entries':entries,'automatic_retry_of_other_errors':False})
 freeze={**prior,'version':6,'frozen_at_utc':now,'dispatcher_sha256':sha(H/'mac_parallel_v6.py'),'explicit_retries_sha256':sha(H/'explicit_retries_v6.json'),'not_before_utc':due,'initial_observed_cli_peak_mib':250.71875,'allowed_models':['carbon'],'changes_from_v5':['One scheduled restart after observed account quota reset','Four exact quota-error retries; one never-dispatched marker cleared after archival','All completed calls retained; Neon already complete','Same scientific source hashes, model configuration, timeouts, parsing, seeds and memory admission'],'failure_policy_amendment':{'prior_policy':'execution_freeze_v5.json','explicit_current_retries':4,'post_reset_attempts_per_failed_call':1,'new_unknown_or_quota_error':'Pause for reconciliation','scientific_outcomes':'Never retry for a better answer'}}
 put('execution_freeze_v6.json',freeze)
 put('parallel_control_v6.json',{'target_concurrent_requests':1,'memory_budget_mib':1850,'user_allowed_up_to_2GB':True,'coordinator_memory_reserve_mib':50})
 plan={'version':6,'created_utc':now,'not_before_utc':due,'scheduled_ist':'29 November 2026, 11:20 AM IST','checkpoint_actions':actions,'remote_reference':'parallel_handover_remote_verification_v2.json','source_sha256':{n:sha(H/n) for n in ['mac_parallel_v6.py','explicit_retries_v6.json','execution_freeze_v6.json','resume_carbon_quota_v6.py']},'credit_overages':False,'memory_limit_bytes':2000000000,'start_concurrency':1,'target_after_verified_response':5,'repeat_completed_calls':False}
 put('carbon_quota_recovery_plan_v6.json',plan)
 print(json.dumps({'status':'prepared','scheduled_ist':plan['scheduled_ist'],'quota_retries':4,'never_dispatched':1,'model_calls_made':0}))
if __name__=='__main__':main()
