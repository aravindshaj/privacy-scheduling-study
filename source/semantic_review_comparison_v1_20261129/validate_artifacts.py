from pathlib import Path
import hashlib,json,collections
R=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
f=json.loads((R/'frozen_manifest.json').read_text())
for x in f['source_hashes'].values():assert sha(Path(x['path']))==x['sha256']
for name,digest in f['frozen_files'].items():assert sha(R/name)==digest
assert sha(R/'run_review.py')==json.loads((R/'execution_freeze.json').read_text())['runner_sha256']
ai={};prompts=0
for b in json.loads((R/'batches.json').read_text()):
 p=R/'prompts'/(b['batch_id']+'.txt');assert sha(p)==b['prompt_sha256'];prompts+=1
 r=json.loads((R/'calls'/b['batch_id']/'result.json').read_text());assert not r['tool_activity'];assert r['process']['returncode']==0
 assert not r['process']['timeout'] and not r['process']['memory_stop'];assert r['requested_model']=='gpt-6.2-astra' and r['effort']=='medium'
 for j in r['judgments']:assert j['review_id'] not in ai;ai[j['review_id']]=j
assert prompts==11 and len(ai)==110
rows=json.loads((R/'comparison_records.json').read_text());s=json.loads((R/'comparison_summary.json').read_text())
assert len(rows)==230 and len({r['review_id'] for r in rows})==230
assert sum(r['human']['label']==r['ai']['label'] for r in rows if r['bank']=='study')==200
assert sum(r['human']['label']==r['ai']['label'] for r in rows if r['bank']=='challenge')==22
assert len([r for r in rows if r['followup_reasons']])==13
assert all(r['bank']=='challenge' for r in rows if r['followup_reasons'])
for r in rows:
 assert hashlib.sha256(r['message'].encode()).hexdigest()==r['message_sha256']==r['ai']['message_sha256']
 if r['review_id'] in ai:
  assert r['ai']==ai[r['review_id']]
  assert all(e in r['message'] for e in r['ai']['evidence_spans'])
assert sha(R/'human200_original_export.json')==f['source_hashes']['human200']['sha256']
assert sha(R/'human30_original_export.json')==f['source_hashes']['human30']['sha256']
print(json.dumps({'source_hashes':'unchanged','study_checked':200,'challenge_checked':30,'fresh_AI_records':110,'calls':11,'followup_items':13,'new_human_adjudications_created':0,'result':'PASS'}))
