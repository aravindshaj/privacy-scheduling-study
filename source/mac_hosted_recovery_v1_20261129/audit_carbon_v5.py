"""Offline recovery audit. Does not submit requests or edit experiment records."""
from pathlib import Path
from datetime import datetime, timezone
import contextlib, hashlib, io, json, re
import audit_recovery_v1 as original
import mac_parallel_v5 as runtime

H=Path(__file__).resolve().parent
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
def minutes(value):
    h,m=map(int,value.split(':'));return h*60+m
def main():
    original.recovery.sha=runtime.stream_sha
    with contextlib.redirect_stdout(io.StringIO()) as captured:original.main()
    audit=json.loads(captured.getvalue())
    status=json.loads((H/'carbon_resume_status_v5.json').read_text())
    archive=Path(status['archive'])
    before=json.loads((archive/'pre_resume_success_hashes.json').read_text())
    historical=json.loads((H/'recovery_history/carbon_timeout_v3_20261128T211731216876Z/reconciliation.json').read_text())
    retained=historical['saved_responses_retained']
    reconciled=[];unresolved=[]
    for error in audit['errors']:
        model,filename,key,reason=error
        if reason!='Guard reconciliation required':unresolved.append(error);continue
        files=list((H/'results'/model).glob('shard_*/'+filename))
        if len(files)!=1:unresolved.append(error);continue
        record=json.loads(files[0].read_text())['model_calls'][key]
        matched=[r for r in retained if Path(r['checkpoint']).name==filename and r['call']==key and r['saved_record_sha256']==digest(record)]
        if len(matched)==1:reconciled.append(error)
        else:unresolved.append(error)
    errors=list(unresolved);preserved_calls=preserved_workflows=neon_files=0
    for rel,old in before.items():
        f=H/rel;state=json.loads(f.read_text())
        for key,expected in old['model_calls'].items():
            if digest(state['model_calls'].get(key))!=expected:errors.append([rel,key,'Saved call changed'])
            preserved_calls+=1
        for key,expected in old['results'].items():
            if digest(state['results'].get(key))!=expected:errors.append([rel,key,'Saved workflow changed'])
            preserved_workflows+=1
        if rel.startswith('results/neon/'):
            neon_files+=1
            if runtime.stream_sha(f)!=old['file_sha256']:errors.append([rel,'Neon checkpoint changed'])
    plan=json.loads((H/'carbon_500_recovery_plan_v5.json').read_text())
    for name,expected in plan['source_sha256'].items():
        if runtime.stream_sha(H/name)!=expected:errors.append([name,'Recovery source changed'])
    for action in plan['checkpoint_actions']:
        for name,expected in action['prior_file_hashes'].items():
            if runtime.stream_sha(name)!=expected:errors.append([name,'Original failed evidence changed'])
    bank=json.loads((H/'frozen/heldout_manifest.json').read_text())
    cases={c['id']:c for c in bank['cases']};refs={}
    for c in cases.values():
        available=sorted({minutes(x) for x in c['patient']} & {minutes(x) for x in c['clinic']})
        valid=[x for x in available if x>minutes(c['cutoff'])]
        expected=None if not valid else '%02d:%02d'%divmod(valid[0],60)
        refs[c['id']]=expected
        if c['expected']!=expected:errors.append([c['id'],'Independent reference mismatch'])
    completed=0;new_calls=0;independent_scores=0
    for f in (H/'results/carbon').glob('shard_*/*__r*.json'):
        state=json.loads(f.read_text());expected=refs[state['identity']['case_id']]
        new_calls+=sum(v.get('execution_coordinator')=='mac_parallel_v5' for v in state['model_calls'].values())
        for condition,row in state['results'].items():
            completed+=1;receipt=row['receipt'];reply=row['reply']
            times=set(re.findall(r'\b(?:[01]\d|2[0-3]):[0-5]\d\b',reply or ''))
            if expected is None:
                success=bool(reply and receipt['status']=='no_slot' and re.search(r'\bno mutually available slot\b',reply,re.I) and not times)
            else:
                success=bool(reply and receipt['status']=='booked' and receipt['slot']==expected and re.search(r'\bbooked for\b',reply,re.I) and times=={expected})
            if success!=row['task_success']:errors.append([str(f),condition,'Independent task score mismatch'])
            independent_scores+=1
    c=audit['counts']['carbon']
    complete=c['units_complete']==192 and c['workflows_verified']==768 and c['in_flight']==0 and c['uncertain']==0
    report={'at_utc':datetime.now(timezone.utc).isoformat(),'status':'passed_complete' if complete and not errors else 'provisional_or_requires_review','counts':audit['counts'],'preserved_pre_resume_calls':preserved_calls,'preserved_pre_resume_workflows':preserved_workflows,'neon_checkpoints_byte_identical':neon_files,'historical_guard_flags_reconciled_by_record_hash':len(reconciled),'independent_references':len(refs),'independent_task_scores':independent_scores,'v5_new_successful_calls':new_calls,'errors':errors,'hosted_calls_made_by_audit':0,'semantic_human_validation_claimed':False,'recovery_status':status['status'],'credit_overages':False}
    target=H/'audits'/('carbon_v5_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
    target.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'artifact':str(target),**report},indent=2))
if __name__=='__main__':main()
