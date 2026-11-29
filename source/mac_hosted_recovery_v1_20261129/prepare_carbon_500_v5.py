"""Prepare one exact-call Carbon recovery; no inference and no checkpoint edits."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json

H=Path(__file__).resolve().parent
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def write(name,obj):
 p=H/name
 if p.exists():raise RuntimeError('Refusing existing prepared artifact: '+name)
 p.write_text(json.dumps(obj,indent=2)+'\n')

def main():
 now=datetime.now(timezone.utc).isoformat()
 old=json.loads((H/'execution_freeze_v4.json').read_text())
 assert sha(H/'mac_parallel_v4.py')==old['dispatcher_sha256']
 event=H/'results/carbon/shard_0/events/0c4b90d64946fdee2a5af6543e4c241502cdfdb1753c10df696efa15a21d6f01'
 started=json.loads((event/'started.json').read_text());result=json.loads((event/'result.json').read_text())
 stream=[json.loads(line) for line in (event/'cli.stdout.jsonl').read_text().splitlines() if line.strip()]
 assert len(stream)==1 and stream[0]['event']=='result'
 r=stream[0]['result'];assert r['status']=='ERROR' and not r.get('response')
 assert r['error']=='Eligibility check failed: failed to fetch user info: 500 Internal Server Error'
 assert result['status']=='execution_error' and started['call_id'].endswith('|HO-17-b|original|r2|C/schedule')
 proof={str(event/name):sha(event/name) for name in ('started.json','result.json','cli.stdout.jsonl','cli.stderr.txt')}
 actions=[]
 for rel,stage,kind in [('results/carbon/shard_0/HO-17-b__original__r2.json','C/schedule','explicit_eligibility_http500'),('results/carbon/shard_2/HO-11-a__detailed__r2.json','B/schedule','not_dispatched')]:
  p=H/rel;s=json.loads(p.read_text());a=s['call_attempts'][stage]
  assert stage not in s['model_calls'] and a['status']=='uncertain'
  if kind=='not_dispatched':
   assert a['error']=='Affected model paused before request dispatch'
   suffix='|HO-11-a|detailed|r2|B/schedule'
   for f in (p.parent/'events').rglob('started.json'):
    assert not json.loads(f.read_text()).get('call_id','').endswith(suffix),'Unexpected dispatched evidence'
  actions.append({'checkpoint':rel,'checkpoint_sha256':sha(p),'stage':stage,'prior_attempt':a,'classification':kind,'prior_file_hashes':proof if kind.startswith('explicit') else {}})
 source=(H/'mac_parallel_v4.py').read_text()
 for a,b in [('mac_parallel_v4','mac_parallel_v5'),('parallel_v4_runs','parallel_v5_runs'),('parallel_control_v4','parallel_control_v5'),('explicit_retries_v4','explicit_retries_v5'),('execution_freeze_v4','execution_freeze_v5'),('parallel_status_v4','parallel_status_v5'),('mac_summary_v4','mac_summary_v5')]:source=source.replace(a,b)
 needle="self.tasks = deque(model_tasks(self.bank, self.order, HERE / 'results'))"
 assert source.count(needle)==1
 source=source.replace(needle,needle+"\n        if any(t['model'] != 'carbon' for t in self.tasks):\n            raise RuntimeError('This recovery authorizes Carbon only; Neon must already be complete')")
 path=H/'mac_parallel_v5.py';assert not path.exists();path.write_text(source)
 entry={'call_id':started['call_id'],'model':'carbon','checkpoint':actions[0]['checkpoint'],'stage':'C/schedule','attempt_number':2,'max_recovery_attempts':1,'prior_result':str(event/'result.json'),'prior_file_hashes':proof,'recovery_event_dir':str(event.parent/'eligibility500_retries_v5_20261129'),'reason':'User-authorized recovery after saved HTTP500 eligibility failure; zero response and no step events; preserve failed evidence and possible extra usage','possible_extra_usage':True}
 write('explicit_retries_v5.json',{'version':5,'created_utc':now,'entries':[entry],'automatic_retry_of_other_errors':False})
 freeze={**old,'version':5,'frozen_at_utc':now,'dispatcher_sha256':sha(path),'explicit_retries_sha256':sha(H/'explicit_retries_v5.json'),'not_before_utc':now,'initial_observed_cli_peak_mib':250.71875,'coordinator_memory_reserve_mib':50,'allowed_models':['carbon'],'changes_from_v4':['Separate operational version and event roots','One exact-call retry of reconciled HTTP500 eligibility failure','Remove archived never-dispatched marker','Fail if any Neon work is pending','Preserve scientific settings, timeouts, parsing, memory admission and all successful responses']}
 write('execution_freeze_v5.json',freeze)
 write('parallel_control_v5.json',{'target_concurrent_requests':1,'memory_budget_mib':1850,'user_allowed_up_to_2GB':True,'coordinator_memory_reserve_mib':50})
 plan={'version':5,'created_utc':now,'checkpoint_actions':actions,'remote_reference':'parallel_handover_remote_verification_v2.json','source_sha256':{n:sha(H/n) for n in ['mac_parallel_v5.py','explicit_retries_v5.json','execution_freeze_v5.json','resume_carbon_500_v5.py']},'credit_overages':False,'memory_limit_bytes':2000000000,'start_concurrency':1,'target_after_verified_response':5,'repeat_completed_calls':False}
 write('carbon_500_recovery_plan_v5.json',plan)
 print(json.dumps({'status':'prepared','checkpoint_actions':2,'explicit_retries':1,'new_model_calls':0,'neon_authorized':False}))

if __name__=='__main__':main()
