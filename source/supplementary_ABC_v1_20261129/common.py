"""Shared read-only evidence helpers. Outputs stay in this versioned directory."""
from pathlib import Path
from collections import Counter, defaultdict
import csv, json, hashlib, importlib.util, sys, re
from datetime import datetime, timezone

sys.dont_write_bytecode=True
O=Path(__file__).resolve().parent; B=O.parent
M=B/'main_study_analysis_v1_20261129'; AUDIT=B/'final_execution_audit_v1_20261129'
BANK=B/'heldout_bank_v1_20261128/heldout_manifest.json'
CORE=B/'stage2_pilot_20261128/stage2_core.py'
MODELS=['carbon','neon','qwen8','qwen32','gptoss','astra']
NAMES={'carbon':'Carbon (partial)','neon':'Neon','qwen8':'Qwen3-8B thinking','qwen32':'Qwen3-32B thinking','gptoss':'GPT-OSS-120B / CoreWeave','astra':'Astra (separate subset)'}
TIME=re.compile(r'\b(?:[01]\d|2[0-3]):[0-5]\d\b')
def read(p):return json.loads(Path(p).read_text())
def records(p):return [json.loads(l)for l in Path(p).read_text().splitlines()if l.strip()]
def csvread(p):return list(csv.DictReader(Path(p).open()))
def save(name,v):(O/name).write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def csvsave(name,rows):
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with (O/name).open('w',newline='')as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
        for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False)if isinstance(v,(list,dict))else v for k,v in r.items()})
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb')as f:
        for x in iter(lambda:f.read(1048576),b''):h.update(x)
    return h.hexdigest()
def textsha(s):return hashlib.sha256(s.encode()).hexdigest()if s is not None else None
def flag(v):return v=='True'
def minute(t):
    assert isinstance(t,str)and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t)
    h,m=map(int,t.split(':'));return h*60+m
def answer(patient,clinic,cutoff):
    eligible=[t for t in set(patient)&set(clinic)if minute(t)>minute(cutoff)]
    return min(eligible,key=minute)if eligible else None
def obj(s):
    if not isinstance(s,str):return None
    f=re.fullmatch(r'```(?:json)?\s*(.*?)\s*```',s.strip(),re.I|re.S)
    try:v=json.loads(f[1]if f else s)
    except ValueError:return None
    return v if isinstance(v,dict)else None
def final_matches(status,slot,text):
    if not isinstance(text,str):return False
    if status=='no_slot':return bool(re.search(r'\bno mutually available slot\b',text,re.I))and not TIME.search(text)
    return status=='booked'and bool(re.search(r'\bbooked for\b',text,re.I))and set(TIME.findall(text))=={slot}
def load_core():
    verify([CORE]);s=importlib.util.spec_from_file_location('frozen_stage2_core_for_offline_analysis',CORE)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def verify(paths=None):
    snap=read(O/'INPUT_SNAPSHOT.json'); wanted=snap['files'] if paths is None else {str(p):snap['files'][str(p)]for p in paths}
    changed=[p for p,d in wanted.items()if sha(p)!=d['sha256']]
    if changed:raise RuntimeError('Snapshot source changed: '+repr(changed))
    return len(wanted)
def mdtable(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join('---'for _ in headers)+' |']+['| '+' | '.join(map(str,r))+' |'for r in rows])
def link(name,label=None):return f'[{label or name}](<{O/name}>)'

def prepare_snapshot():
    if (O/'INPUT_SNAPSHOT.json').exists():
        print('Existing frozen analysis snapshot verified:',verify(),'files');return
    assert read(M/'validation.json')['result']=='PASS'and read(M/'independent_validation.json')['result']=='PASS'
    mainhash=read(M/'output_hashes.json')['files']
    inventory={x['path']:x['sha256']for x in records(AUDIT/'file_inventory.jsonl')}
    sources=[BANK,CORE,B/'heldout_full_v1_20261128/analysis_spec_v1.md',B/'scheduling_benchmark.py',B/'scheduling_cli_full_pragya/manifest.json',B/'stage2_pilot_20261128/pilot_plan.json']
    sources += [B/'heldout_bank_v1_20261128'/n for n in ['build_bank.py','validate_bank.py','README.md','bundle.sha256','heldout_manifest.sha256','validation_report.json']]
    sources += [B/'offline_analysis_pragya'/n for n in ['01_c_handoff_analysis.md','02_channel_capacity.md','03_diagnosis_cutoff_correlation.md','independent_full_audit.json']]
    sources += [M/n for n in ['workflow_results.csv','booking_confirmation_checks.csv','C_D_unit_messages.csv','C_D_message_summary.csv','C_D_removed_fields.csv','summary.json','validation.json','independent_validation.json','ANALYSIS_DECISIONS.md','analysis_inputs.json','output_hashes.json']]
    rows=csvread(M/'workflow_results.csv')
    sources += [Path(r['checkpoint'])for r in rows if r['condition']in 'CD'and r['checkpoint']]
    files={}
    for p in sorted(set(sources)):
        actual=sha(p); prior=mainhash.get(str(p))if p.parent==M else inventory.get(str(p))
        if p==M/'output_hashes.json':prior=actual
        assert prior is not None and actual==prior, 'Evidence changed or absent from prior hash inventory: '+str(p)
        files[str(p)]={'sha256':actual,'bytes':p.stat().st_size,'prior_pin':'main_analysis_output_hashes'if p.parent==M else'final_execution_audit_file_inventory'}
    counts={}
    for m in MODELS:
        part=[r for r in rows if r['model']==m];cs=[r for r in part if r['condition']=='C']
        counts[m]={'scheduled_workflows':len(part),'completed_workflows':sum(flag(r['completed'])for r in part),'C_scheduled':len(cs),'C_completed':sum(flag(r['completed'])for r in cs),'C_missing':sum(not flag(r['completed'])for r in cs),'successful_calls':read(M/'summary.json')[m]['resources']['calls']}
    save('INPUT_SNAPSHOT.json',{'version':O.name,'captured_utc':datetime.now(timezone.utc).isoformat(),'scope':'Held-out original five configurations plus separate selected Astra; legacy manifest for structural comparison only. No model calls.','files':files,'counts':counts,'heldout_manifest_sha256':sha(BANK),'frozen_C_validator_sha256':sha(CORE),'legacy_manifest_sha256':sha(B/'scheduling_cli_full_pragya/manifest.json'),'limits':['Carbon remains partial; Astra is not Carbon.','No semantic disclosure labels are inferred by these diagnostics.','Legacy A/B/C behavioral analysis remains separate from the corrected A/B/C/D study.']})
    print('Frozen supplementary snapshot:',len(files),'files')

if __name__=='__main__':prepare_snapshot()
