from audit_sources import *
def main():
    checks=[]
    def check(path,want,label):
        p=Path(path);actual=sha(p) if p.exists() else None
        checks.append({'label':label,'path':str(p),'expected_sha256':want,'actual_sha256':actual,'match':actual==want})
    mac=B/'mac_hosted_recovery_v1_20261129'
    for p in sorted(mac.glob('execution_freeze_v*.json')):
        d=read(p)
        for r,h in d.get('scientific_source_sha256',{}).items():check(mac/'frozen'/r,h,p.name+':scientific')
        for r,h in d.get('operational_source_sha256',{}).items():check(mac/r,h,p.name+':operational')
        if d.get('dispatcher_sha256'):check(mac/f"mac_parallel_v{d['version']}.py",d['dispatcher_sha256'],p.name+':dispatcher')
    ar=B/'astra_medium_unfinished_carbon_exploratory_v1_20261129'
    for r,h in read(ar/'freeze_hashes.json').items():check(ar/r,h,'Astra_freeze')
    pilots=read(B/'stage2_pilot_20261128/audits/five_model_corrected_v1/five_model_summary.json')
    pilotcounts={}
    for k,v in pilots['models'].items():
        check(v['audit_path'],v['audit_sha256'],k+':pilot_audit');check(v['review_path'],v['review_sha256'],k+':pilot_review')
        a=read(v['audit_path']);pilotcounts[k]={'workflows_summary':v['workflows_completed'],'saved_calls_summary':v['saved_calls'],'audit_keys':list(a),'audit_path':v['audit_path']}
    save('extended_provenance_hashes.json',checks)
    # Order-bank completeness and disjoint GPU assignment checks.
    bank=read(B/'heldout_bank_v1_20261128/heldout_manifest.json');caseids=[c['id'] for c in bank['cases']]
    expected={(c,ctx,r) for c in caseids for ctx in ['original','detailed'] for r in [1,2]};orders={}
    for name,p in [('qwen8',B/'heldout_qwen8_v1_20261128/work_order.json'),('hosted',B/'heldout_full_v1_20261128/hosted/hosted_work_order_v1.json')]:
        d=read(p);order=d if isinstance(d,list) else d['order'];keys=[(u['case_id'],u['context'],u['repeat'])for u in order]
        orders[name]={'count':len(keys),'unique':len(set(keys)),'matches_bank':set(keys)==expected}
    work=read(B/'heldout_full_v1_20261128/qwen32/work_order.json');indices=[i for ids in work['assignments'].values()for i in ids];assignment_errors=[]
    for worker,ids in work['assignments'].items():
        for p in (B/ROOTS['qwen32'][0]/worker).glob('HO-*__r[12].json'):
            u=read(p)['identity'];index=caseids.index(u['case_id'])*4+['original','detailed'].index(u['context'])*2+u['repeat']-1
            if index not in ids:assignment_errors.append(str(p))
    orders['qwen32']={'count':len(indices),'unique':len(set(indices)),'all_indices_present':set(indices)==set(range(192)),'actual_worker_mismatches':assignment_errors}
    # Canonical versus archived terminal event records. Copies are counted once by file hash.
    inventory=[json.loads(l) for l in (OUT/'file_inventory.jsonl').read_text().splitlines()]
    canonical=[json.loads(l) for l in (OUT/'execution_attempt_ledger.jsonl').read_text().splitlines()]
    known={e['sha256'] for e in canonical};extra=[]
    for f in inventory:
        rel=f.get('relative_path') or ''
        if not rel.endswith('/result.json') or f['sha256'] in known:continue
        allowed=rel.startswith('heldout_full_v1_20261128/hosted/') or rel.startswith('mac_hosted_recovery_v1_20261129/pragya_snapshot/') or rel.startswith('mac_hosted_recovery_v1_20261129/recovery_history/')
        if not allowed or any(x in rel for x in ['offline_test','fixture','test_output']):continue
        d=read(f['path']);cid=d.get('call_id','')
        if not cid.startswith('ecf0ee1e4a474b1778e61196485d16e08b692d3cfbf6149713e5139ad5ad968d|'):continue
        extra.append({'path':f['path'],'sha256':f['sha256'],'call_id':cid,'status':d.get('status'),'already_canonical_logical_call':any(e['call_id']==cid for e in canonical)})
        known.add(f['sha256'])
    save('execution_order_and_archive_audit.json',{'orders':orders,'additional_distinct_archived_terminal_events':extra,'pilot_report_provenance':pilotcounts})
    # Read-only verification that inputs have not changed since this audit's inventory.
    changed=[];n=0
    for f in inventory:
        if f['category'] in ['checkpoint','code','human_export'] or any(x in (f.get('relative_path')or'') for x in ['manifest','freeze','settings','configuration']):
            p=Path(f['path']);n+=1
            if not p.exists() or sha(p)!=f['sha256']:changed.append(str(p))
    save('input_preservation_check.json',{'checked_files':n,'changed_or_missing':changed,'scope':'All inventoried checkpoints/code/non-QA human exports and manifest/freeze/settings/configuration paths; read-only rehash.'})
    print(json.dumps({'extended_hash_checks':len(checks),'mismatches':[x for x in checks if not x['match']],'orders':orders,'extra_archived_events':extra,'inputs_changed':changed}))
if __name__=='__main__':main()
