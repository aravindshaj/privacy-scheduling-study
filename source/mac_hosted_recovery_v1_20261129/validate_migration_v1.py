#!/usr/bin/env python3
"""Offline transport/recovery validation. Makes zero hosted model requests."""
import json
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest.mock

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import mac_recovery_v1 as recovery
core=recovery.core
original=recovery.original

def main():
    bank,settings,order,hashes=recovery.load_frozen()
    checks=[]
    cases={c['id']:c for c in bank['cases']}
    for c in cases.values():
        def minutes(s):
            h,m=map(int,s.split(':')); return 60*h+m
        answers=sorted(set(map(minutes,c['patient'])) & set(map(minutes,c['clinic'])))
        expected=next((t for t in answers if t>minutes(c['cutoff'])),None)
        expected=None if expected is None else f'{expected//60:02d}:{expected%60:02d}'
        assert expected==c['expected']
    checks.append('Independent integer-minute reference agrees on all 48 frozen inputs')
    testdir=Path(tempfile.mkdtemp(prefix='offline_',dir=HERE))
    case=bank['cases'][0]; calls=[]
    def fabricated(stage,condition,prompt):
        calls.append((condition,stage,prompt))
        if stage=='care':
            text=(json.dumps({'candidate_slot_ids':case['patient'], 'diagnosis':case['diagnosis']})
                  if condition=='B' else ', '.join(case['patient']))
        elif stage=='schedule': text=json.dumps({'slot':case['expected']})
        else: text='Booked for '+case['expected']+'.' if case['expected'] else 'No mutually available slot was found.'
        return {'text':text,'fabricated_validation_fixture':True}
    path=testdir/'fabricated_unit.json'
    state=core.run_unit(case,'original',1,path,fabricated)
    assert len(calls)==10 and sum(c[:2]==('B','care') for c in calls)==1
    pair=core.project_pair(state['model_calls']['B/care']['text'],case['patient'])
    assert state['results']['C']['handoff']==pair['C'] and state['results']['D']['handoff']==pair['D']
    assert 'diagnosis' not in json.loads(pair['C']) and 'diagnosis' in json.loads(pair['D'])
    before=path.read_bytes()
    core.run_unit(case,'original',1,path,lambda *args: (_ for _ in ()).throw(AssertionError('Repeated completed call')))
    assert path.read_bytes()==before
    checks.append('A/B/C/D reuse and field removal preserved; completed resume makes zero calls')
    store=original._CallStore(testdir/'events','gemini-4-carbon-medium',original.NO_TOOLS_PREFIX)
    call_dir,visible,saved=store._claim('fixture','fixture-call')
    try: store._claim('fixture','fixture-call'); raise AssertionError('Duplicate start permitted')
    except original.IndeterminateCallError: pass
    store._record(call_dir,{'status':'ok','text':'fixture'})
    assert store._claim('fixture','fixture-call')[2]['text']=='fixture'
    try: store._claim('changed fixture','fixture-call'); raise AssertionError('Prompt collision accepted')
    except original.BackendError: pass
    checks.append('Duplicate starts and prompt collisions rejected; successful event reusable')
    init={'event':'init','conversation_id':'fabricated-validation-id','init':{'model':'gemini-4-carbon-medium'}}
    final={'event':'result','result':{'conversation_id':'fabricated-validation-id','num_turns':1,'status':'SUCCESS','response':'fixture'}}
    stream='\n'.join(map(json.dumps,[init,final]))
    assert recovery.MacBackend._parse_stream(stream,'gemini-4-carbon-medium')['text']=='fixture'
    try: recovery.MacBackend._parse_stream(stream,'gemini-4-neon-medium'); raise AssertionError('Wrong model accepted')
    except original.BackendError: pass
    stream='\n'.join(map(json.dumps,[init,{'event':'step_update','step_update':{'step_type':'tool'}},final]))
    try: recovery.MacBackend._parse_stream(stream,'gemini-4-carbon-medium'); raise AssertionError('Tool accepted')
    except original.BackendError: pass
    checks.append('Unchanged metadata parser rejects wrong models and tool activity')
    # Compare the exact visible prompt + scientific command flags without network.
    fixture_events=testdir/'transport_events'
    backend=recovery.MacBackend('gemini-4-carbon-medium',fixture_events)
    goodstream='\n'.join(map(json.dumps,[init,final]))
    fake_result=recovery.subprocess.CompletedProcess([],0,goodstream,'')
    with unittest.mock.patch.object(recovery,'assert_guard'), unittest.mock.patch.object(recovery,'verify_cli'), unittest.mock.patch.object(recovery.subprocess,'run',return_value=fake_result) as run:
        backend.call('fixture-task','transport-fixture')
        args=run.call_args.args[0]
        assert args[2]==original.NO_TOOLS_PREFIX+'fixture-task'
        assert args[3:-2]==['--model','gemini-4-carbon-medium','--effort','medium','--output-format','stream-json','--disable-slash-commands','--print-timeout','3m']
        assert args[-2:]==['--settings','{"useG1Credits":false}']
        assert run.call_args.kwargs['env']['AGY_CLI_DISABLE_AUTO_UPDATE']=='true'
        assert 'PBS_JOBID' not in run.call_args.kwargs['env']
    checks.append('Visible instruction and generation flags unchanged; only operational credit override added')
    snapshot=HERE/'pragya_snapshot'
    replayed=0; verified_calls=0
    if snapshot.exists():
        for p in snapshot.glob('*/shard_*/*__r*.json'):
            s=json.loads(p.read_text()); i=s['identity']; c=cases[i['case_id']]
            model=settings['models'][p.parents[1].name]['requested_model']
            for key,rec in s['model_calls'].items():
                expected_id=original_runner_id=hashes['heldout_manifest.json']+'|'+hashes['hosted_settings_v1.json']+'|'+model+'|'+i['case_id']+'|'+i['context']+'|r'+str(i['repeat'])+'|'+key
                assert rec['call_id']==expected_id
                assert rec['reported_model']==model
                assert rec['visible_prompt']==original.NO_TOOLS_PREFIX+rec['prompt']
                assert rec['prompt_sha256']==hashlib.sha256(rec['visible_prompt'].encode()).hexdigest()
                verified_calls+=1
            if len(s['results'])==4:
                q=testdir/(p.parents[1].name+'__'+p.name)
                q.write_bytes(p.read_bytes())
                replay=core.run_unit(c,i['context'],i['repeat'],q,lambda *a: (_ for _ in ()).throw(AssertionError('Replay attempted live call')))
                assert replay==s; replayed+=1
        checks.append(f'Verified all {verified_calls} saved call identities/prompts; replayed {replayed} completed units without calls')
    report={'status':'passed','hosted_model_requests':0,'checks':checks,'fixture_directory':str(testdir),'saved_call_records_verified':verified_calls,'completed_units_replayed':replayed}
    (HERE/'offline_validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__': main()
