"""Reserve locks, reconcile saved evidence and launch exactly one Carbon-only worker."""
from pathlib import Path
from datetime import datetime,timezone
import fcntl,hashlib,json,os,shutil,subprocess,sys,time
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H))
import scheduled_quota_restart_v1 as old
import mac_parallel_v6 as run
def now():return datetime.now(timezone.utc).isoformat()
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
atomic=run.core.atomic_json
sha=run.stream_sha
def counts(model):
 states=[json.loads(f.read_text()) for f in (H/'results'/model).glob('shard_*/*__r*.json')]
 return {'units':sum(len(s['results'])==4 for s in states),'workflows':sum(len(s['results']) for s in states),'calls':sum(len(s['model_calls']) for s in states),'unresolved':sum(len(set(s['call_attempts'])-set(s['model_calls'])) for s in states)}
def verify(plan):
 for name,digest in plan['source_sha256'].items():assert sha(H/name)==digest,'Recovery source changed'
 run.transport.load_frozen()
 for a in plan['checkpoint_actions']:
  assert sha(H/a['checkpoint'])==a['checkpoint_sha256'],'Checkpoint changed'
  for name,digest in a['prior_file_hashes'].items():assert sha(name)==digest,'Error evidence changed'
 assert counts('neon')=={'units':192,'workflows':768,'calls':1920,'unresolved':0},'Neon status changed'

def main():
 plan=json.loads((H/'carbon_quota_recovery_plan_v6.json').read_text());verify(plan)
 single=(H/'carbon_quota_resume_v6.lock').open('a');fcntl.flock(single,fcntl.LOCK_EX|fcntl.LOCK_NB)
 scheduled=(H/'scheduled_quota_restart_v1.lock').open('a');fcntl.flock(scheduled,fcntl.LOCK_EX|fcntl.LOCK_NB)
 handles=old.acquire_locks()
 rid=stamp();archive=H/'recovery_history'/('carbon_quota_v6_'+rid);archive.mkdir()
 status={'pid':os.getpid(),'run_id':rid,'archive':str(archive),'status':'verifying','credit_overages':False,'memory_limit_bytes':2000000000}
 def update(**kw):status.update(kw,checked_utc=now());atomic(H/'carbon_resume_status_v6.json',status)
 try:
  update()
  deadline=datetime.fromisoformat(plan['not_before_utc']).timestamp()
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
    time.sleep(45)
  baseline={}
  for f in (H/'results').glob('*/shard_*/*__r*.json'):
   s=json.loads(f.read_text());baseline[str(f.relative_to(H))]={'file_sha256':sha(f),'model_calls':{k:hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest() for k,v in s['model_calls'].items()},'results':{k:hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest() for k,v in s['results'].items()}}
  atomic(archive/'pre_resume_success_hashes.json',baseline)
  for name in ['supervisor_status.json','scheduled_quota_restart_status_v1.json','parallel_status_v4.json']:
   if (H/name).exists():shutil.copy2(H/name,archive/name)
  verify(plan)
  for a in plan['checkpoint_actions']:
   dest=archive/'checkpoints'/a['checkpoint'];dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(H/a['checkpoint'],dest)
  atomic(archive/'reconciliation.json',{'at_utc':now(),'actions':plan['checkpoint_actions'],'reason':'User requested restart and finish Carbon','successful_calls_repeated':0,'generation_settings_changed':False,'prior_usage_kept_separate':True})
  for a in plan['checkpoint_actions']:
   p=H/a['checkpoint'];s=json.loads(p.read_text());assert s['call_attempts'][a['stage']]==a['prior_attempt'];del s['call_attempts'][a['stage']];atomic(p,s)
  tasks=run.model_tasks(*[json.loads((H/'frozen'/n).read_text()) for n in ['heldout_manifest.json','hosted_work_order_v1.json']],H/'results')
  assert len(tasks)==53 and all(t['model']=='carbon' for t in tasks)
  atomic(archive/'dispatch_check.json',{'pending_units':len(tasks),'pending_workflows':768-counts('carbon')['workflows'],'all_carbon':True})
  control=json.loads(run.CONTROL.read_text());control['target_concurrent_requests']=1;atomic(run.CONTROL,control)
  logfile=H/'logs'/('carbon_resume_v6_'+rid+'.log')
  env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1';env['MAC_STUDY_LOCK_FDS']=json.dumps([f.fileno() for f in handles])
  with logfile.open('xb') as log:
   child=subprocess.Popen([sys.executable,str(H/'mac_parallel_v6.py')],cwd=H,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,env=env,pass_fds=tuple(f.fileno() for f in handles))
  for f in handles:f.close()
  handles=[]
  awake=subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(child.pid)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
  update(status='running',worker_pid=child.pid,keep_awake_pid=awake.pid,worker_log=str(logfile),remote_proof=remote,initial_counts=counts('carbon'),target_concurrency=1)
  # The worker owns its guard heartbeat; never overwrite its boot-specific proof.
  ramped=False
  while child.poll() is None:
   time.sleep(10)
   p=H/'parallel_status_v6.json'
   if not p.exists():continue
   d=json.loads(p.read_text())
   if d.get('pid')!=child.pid:continue
   if not ramped and d['new_responses_recorded']>=1 and not d['blocked_models']:
    control['target_concurrent_requests']=5;atomic(run.CONTROL,control);ramped=True
   update(status='running',new_saved_responses=d['new_responses_recorded'],blocked_models=d['blocked_models'],peak_rss_mib=d['peak_total_rss_mib'],target_concurrency=5 if ramped else 1)
  c=counts('carbon');neon=counts('neon')
  update(status='completed' if c['workflows']==768 and not c['unresolved'] else 'stopped_requires_review',worker_exit_code=child.returncode,carbon=c,neon=neon)
 except Exception as e:
  update(status='blocked',error_type=type(e).__name__,error=str(e)[:500]);raise
 finally:
  for f in handles:f.close()
  scheduled.close();single.close()

if __name__=='__main__':main()
