#!/usr/bin/env python3
"""Offline dispatcher tests; never invoke live hosted inference."""
import hashlib
import json
from pathlib import Path
import tempfile
import sys
from concurrent.futures import ThreadPoolExecutor
import threading
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import mac_parallel_v3 as v2

bank,settings,order,hashes=v2.transport.load_frozen()
temp=Path(tempfile.mkdtemp(prefix='parallel_v3_offline_',dir=HERE))
tests=[]
sample=temp/'bytes.bin';sample.write_bytes(b'known test content'*100000)
assert v2.stream_sha(sample)==hashlib.sha256(sample.read_bytes()).hexdigest()
assert v2.stream_sha(v2.transport.BINARY)==v2.transport.BINARY_SHA
tests.append('Streaming hash matches SHA-256 and the pinned native CLI binary')
tasks=v2.model_tasks(bank,order,temp/'empty_results')
assert len(tasks)==384
assert len({(x['model'],x['case_id'],x['context'],x['repeat']) for x in tasks})==384
assert [x['model'] for x in tasks[:3]]==['carbon','carbon','neon']
assert all(x['shard']==x['original_order_index']%3 for x in tasks)
tests.append('384 unique model/unit assignments; original shard mapping preserved')
task=tasks[0];p=Path(task['path']);p.parent.mkdir(parents=True)
identity={k:task[k] for k in ('case_id','context','repeat')}
p.write_text(json.dumps({'identity':identity,'model_calls':{},'call_attempts':{},'results':{c:{} for c in 'ABCD'}}))
assert len(v2.model_tasks(bank,order,temp/'empty_results'))==383
tests.append('Completed units omitted from dispatch without any model call')
s=json.loads(p.read_text());s['results']={};s['call_attempts']={'A/care':{'status':'uncertain'}};p.write_text(json.dumps(s))
try:v2.model_tasks(bank,order,temp/'empty_results');raise AssertionError('Uncertain attempt accepted')
except RuntimeError as exc:assert 'Unresolved' in str(exc)
tests.append('Unresolved prior attempt blocks launch before dispatch')
for target in (1,3,6,8,16):
 for base in (40,100,250):
  for peak in (0,200,250,350):
   cap,reserve=v2.safe_capacity(target,1900,base,peak)
   assert cap<=target and cap*reserve+max(80,base)+160<=1900
tests.append('Memory admission never exceeds budgeted reservations in tested scenarios')
# Exercise concurrent claiming under the real condition/queue implementation.
engine=v2.Engine.__new__(v2.Engine)
engine.tasks=v2.deque(tasks);engine.cv=threading.Condition();engine.active={};engine.claimed=set();engine.blocked=set()
engine.memory={'total_rss_mib':40};engine.last_memory=v2.time.monotonic();engine.cli_peak=0;engine.base_peak=40
engine.control=lambda:{'target_concurrent_requests':6,'memory_budget_mib':1900}
engine.event=lambda *a,**k:None
v2.HERE=temp  # Test dispatch must not inherit the live run's pause marker.
claimed=[];record_lock=threading.Lock()
def drain(w):
 while True:
  task=engine.next_task(w)
  if task is None:return
  with record_lock:claimed.append((task['model'],task['case_id'],task['context'],task['repeat']))
  with engine.cv:engine.active.pop(w);engine.cv.notify_all()
with ThreadPoolExecutor(max_workers=16) as pool:list(pool.map(drain,range(16)))
assert len(claimed)==len(set(claimed))==384
tests.append('Sixteen competing dispatcher threads claim every unit exactly once')
# A synthetic timeout is isolated; an older timeout must not mask a later quota error.
from datetime import datetime, timezone
unit=temp/'fixture_results'/'HO-X__original__r1.json';unit.parent.mkdir()
started=datetime.now(timezone.utc).timestamp()
state={'identity':{'case_id':'HO-X','context':'original','repeat':1},'model_calls':{},'call_attempts':{'B/care':{'status':'uncertain','error':'CLI exited 3','started_at_utc':datetime.fromtimestamp(started,timezone.utc).isoformat()}},'results':{}}
unit.write_text(json.dumps(state))
event=unit.parent/'events'/'fake';event.mkdir(parents=True)
(event/'started.json').write_text(json.dumps({'started_unix':started}))
raw=event/'cli.stdout.jsonl';raw.write_text(json.dumps({'event':'result','result':{'status':'ERROR','finished_reason':'print_timeout','response':''}})+'\n')
record={'status':'execution_error','call_id':'prefix|HO-X|original|r1|B/care','raw_events_path':str(raw)}
(event/'result.json').write_text(json.dumps(record))
assert v2.confirmed_timeout(unit)['reason']=='frozen_cli_timeout'
state['call_attempts']['B/care']['started_at_utc']=datetime.fromtimestamp(started+30,timezone.utc).isoformat();unit.write_text(json.dumps(state))
assert v2.confirmed_timeout(unit) is None
tests.append('Only the current saved timeout is quarantined; stale timeout cannot hide a later access error')
proof=temp/'prior_result.json';proof.write_text('{}')
entry={'prior_file_hashes':{str(proof):v2.stream_sha(proof)}}
assert v2.retry_entry({'unit':entry},'unit')==entry
assert v2.retry_entry({'unit':entry},'other') is None
proof.write_text('{"changed":true}')
try:v2.retry_entry({'unit':entry},'unit');raise AssertionError('Changed evidence accepted')
except RuntimeError:pass
tests.append('Explicit retry is exact-call scoped and refuses changed prior evidence')
report={'status':'passed','hosted_calls':0,'checks':tests,'fixture_directory':str(temp)}
(HERE/'parallel_validation_v3.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
