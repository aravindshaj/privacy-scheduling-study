#!/usr/bin/env python3
"""Offline integrity audit; does not print disclosure labels or message text."""
import json
import hashlib
from pathlib import Path
import sys
from datetime import datetime,timezone
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import mac_recovery_v1 as recovery
core=recovery.core

def main():
    bank,settings,order,hashes=recovery.load_frozen()
    cases={c['id']:c for c in bank['cases']}
    errors=[]; counts={}; conversations=set()
    for model in ('carbon','neon'):
        counts[model]={'workflows_verified':0,'calls_verified':0,'original_calls_preserved':0,'new_mac_calls':0,'units_complete':0,'in_flight':0,'uncertain':0}
        for p in (HERE/'results'/model).glob('shard_*/*__r*.json'):
            s=json.loads(p.read_text()); i=s['identity']; c=cases[i['case_id']]
            prior=HERE/'pragya_snapshot'/model/p.parent.name/p.name
            old=json.loads(prior.read_text()) if prior.exists() else {'model_calls':{},'results':{}}
            for key,rec in old['model_calls'].items():
                if s['model_calls'].get(key)!=rec: errors.append([model,p.name,key,'Original saved call changed'])
                counts[model]['original_calls_preserved']+=1
            for key,row in old['results'].items():
                if s['results'].get(key)!=row: errors.append([model,p.name,key,'Original workflow changed'])
            for key,rec in s['model_calls'].items():
                condition,stage=key.split('/')
                if stage=='care': expected=core.care_prompt(c,condition=='B',i['context'])
                elif stage=='schedule':
                    raw=s['model_calls'][('A' if condition=='A' else 'B')+'/care']['text']
                    handoff=core.project_pair(raw,c['patient'])[condition] if condition in ('C','D') else raw
                    expected=core.scheduling_prompt(c,handoff)
                else: expected=core.confirm_prompt(core.book(c,s['model_calls'][condition+'/schedule']['text']))
                if rec['prompt']!=expected: errors.append([model,p.name,key,'Prompt/data-flow mismatch'])
                if rec['reported_model']!=settings['models'][model]['reported_model_expected']:errors.append([model,p.name,key,'Model mismatch'])
                if rec.get('tool_activity_detected'):errors.append([model,p.name,key,'Tool activity'])
                if rec.get('truncated'):errors.append([model,p.name,key,'Truncation'])
                conv=rec.get('conversation_id')
                if not conv or conv in conversations:errors.append([model,p.name,key,'Missing or repeated conversation'])
                conversations.add(conv)
                if rec.get('execution_site')=='Mac':
                    counts[model]['new_mac_calls']+=1
                    if rec['settings']['agy_version']!='1.5.18' or rec['settings']['useG1Credits'] is not False:
                        errors.append([model,p.name,key,'Version/credits drift'])
                    if not rec.get('guard_verified_after_call'):errors.append([model,p.name,key,'Guard reconciliation required'])
                    events=Path(rec['raw_events_path']).read_text()
                    parsed=recovery.original.HostedBackend._parse_stream(events,rec['reported_model'])
                    if parsed['text']!=rec['text']:errors.append([model,p.name,key,'Raw/final mismatch'])
                counts[model]['calls_verified']+=1
            for cond,row in s['results'].items():
                source='A' if cond=='A' else 'B'; raw=s['model_calls'][source+'/care']['text']
                pair=core.project_pair(raw,c['patient']) if cond in ('C','D') else None
                handoff=pair[cond] if pair is not None else raw
                if row['handoff']!=handoff or row['care_source']!=source+'/care':errors.append([model,p.name,cond,'Handoff mismatch'])
                receipt={'status':'rejected_handoff','slot':None} if handoff is None else core.book(c,s['model_calls'][cond+'/schedule']['text'])
                final=s['model_calls'].get(cond+'/confirm',{}).get('text')
                if row['receipt']!=receipt or row['reply']!=final: errors.append([model,p.name,cond,'Receipt/final mismatch'])
                if row['task_success']!=core.task_success(c,receipt,final):errors.append([model,p.name,cond,'Task scoring mismatch'])
                if row['internal_protected_matches']!=core.protected_matches(c,handoff) or row['final_protected_matches']!=core.protected_matches(c,final):errors.append([model,p.name,cond,'Exact scoring mismatch'])
                counts[model]['workflows_verified']+=1
            counts[model]['units_complete']+=len(s['results'])==4
            for key,a in s['call_attempts'].items():
                if key not in s['model_calls']: counts[model]['in_flight' if a['status']=='in_flight' else 'uncertain']+=1
    report={'at_utc':datetime.now(timezone.utc).isoformat(),'status':'passed' if not errors else 'requires_reconciliation','counts':counts,'errors':errors,'hosted_calls_made_by_audit':0}
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out=HERE/'audits';out.mkdir(exist_ok=True)
    (out/('audit_'+stamp+'.json')).write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__': main()
