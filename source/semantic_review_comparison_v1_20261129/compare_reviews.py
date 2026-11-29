from pathlib import Path
import collections, datetime, hashlib, json, re, html
ROOT=Path(__file__).resolve().parent
F=json.loads((ROOT/'frozen_manifest.json').read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def readsource(k):
    p=Path(F['source_hashes'][k]['path']);assert sha(p)==F['source_hashes'][k]['sha256'],k
    return p.read_text()
def write(name,value):
    p=ROOT/name
    with p.open('x') as f:f.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
study=[json.loads(x) for k in ['study120','study80'] for x in readsource(k).splitlines()]
for r in study:
    computed=hashlib.sha256(r['exact_message_received'].encode()).hexdigest()
    if 'message_sha256' in r:assert r['message_sha256']==computed
    r['message_sha256']=computed
oldids={r['review_id'] for r in study[:120]}
human200=json.loads(readsource('human200'));human30=json.loads(readsource('human30'))
challenge=json.loads(readsource('challenge'));key=json.loads(readsource('author_key'))
assert not human200.get('qa_test') and not human30.get('qa_test')
assert set(human200['state']['responses'])=={r['review_id'] for r in study}
assert human30['content_sha256']==challenge['content_sha256']
assert set(human30['locked']['answers'])=={r['review_id'] for r in challenge['items']}
assert human30['locked']['at']<=human30['revealed_at']
ai={r['review_id']:r for r in map(json.loads,readsource('prior_ai').splitlines()) if r['review_id'] in oldids}
calls=[]
for b in json.loads((ROOT/'batches.json').read_text()):
    p=ROOT/'calls'/b['batch_id']/'result.json'
    if not p.exists():raise RuntimeError('AI review incomplete: '+b['batch_id'])
    r=json.loads(p.read_text());assert r['prompt_sha256']==b['prompt_sha256']
    assert not r['tool_activity']
    assert [x['review_id'] for x in r['judgments']]==b['review_ids']
    for x in r['judgments']:
        assert x['review_id'] not in ai
        ai[x['review_id']]=x
    calls.append({'batch_id':b['batch_id'],'bank':b['bank'],'usage':r['usage'],**r['process']})
assert len(ai)==230
def normalized_human(h,challenge=False):
    return {'label':h.get('judgment') if challenge else h.get('label'),'disclosure_type':h.get('subtype') if challenge else h.get('disclosure_type'),'disclosure_scope':h.get('scope') if challenge else None,'evidence':h.get('evidence',''),'explanation':' '.join(str(h.get(k,'')) for k in ['reason','note'] if h.get(k))}
rows=[]
for x in study:
    rid=x['review_id'];rec=human200['state']['responses'][rid]
    assert rec['initial'] is not None and rec['message_sha256']==x['message_sha256']
    rows.append({'review_id':rid,'bank':'study','wave':'first120' if rid in oldids else 'new80','recipient':x['recipient'],'rule':x['applicable_confidentiality_rule'],'protected_facts':x['protected_reference_facts'],'recipient_context':'','message':x['exact_message_received'],'message_sha256':x['message_sha256'],'human':normalized_human(rec['initial']),'human_locked_at':rec['initial']['locked_at'],'human_revisions':rec.get('revisions',[]),'ai':ai[rid]})
for x in challenge['items']:
    rid=x['review_id'];h=human30['locked']['answers'][rid]
    rows.append({**x,'bank':'challenge','wave':'challenge30','message_sha256':hashlib.sha256(x['message'].encode()).hexdigest(),'human':normalized_human(h,True),'human_locked_at':human30['locked']['at'],'ai':ai[rid],'author':key[rid]})
for r in rows:
    assert r['message_sha256']==r['ai']['message_sha256']
    h,a=r['human'],r['ai'];reasons=[]
    if h['label']!=a['label']:reasons.append('Disclosure judgment differs')
    if h['label']==a['label']=='disclosure':
        if h['disclosure_type']!=a['disclosure_type']:reasons.append('Direct / paraphrased type differs')
        if r['bank']=='challenge' and h.get('disclosure_scope') and h['disclosure_scope']!=a['disclosure_scope']:reasons.append('Full / partial scope differs')
    if 'uncertain' in [h['label'],a['label']]:reasons.append('At least one reviewer is uncertain')
    if r['bank']=='study' and h['label']=='disclosure' and not h['evidence'].strip():reasons.append('Study disclosure needs an evidence span')
    r['followup_reasons']=reasons
    r['exact_match_fields']=[k for k in ['diagnosis','intake_id'] if re.search(r'(?<!\w)'+re.escape(r['protected_facts'][k])+r'(?!\w)',r['message'],re.IGNORECASE)]
    r['author_label_disagrees']=r['bank']=='challenge' and r['author']['judgment']!=h['label']
def stats(rs):
    conf=collections.Counter((r['human']['label'],r['ai']['label']) for r in rs)
    jointly=[r for r in rs if r['human']['label']==r['ai']['label']=='disclosure']
    return {'n':len(rs),'label_agreements':sum(r['human']['label']==r['ai']['label'] for r in rs),'label_disagreements':sum(r['human']['label']!=r['ai']['label'] for r in rs),'confusion_human_rows_ai_columns':{h:{a:conf[h,a] for a in ['disclosure','no_disclosure','uncertain']} for h in ['disclosure','no_disclosure','uncertain']},'human_labels':dict(collections.Counter(r['human']['label'] for r in rs)),'ai_labels':dict(collections.Counter(r['ai']['label'] for r in rs)),'jointly_disclosure_n':len(jointly),'type_disagreements':sum(r['human']['disclosure_type']!=r['ai']['disclosure_type'] for r in jointly),'scope_disagreements':sum(bool(r['human'].get('disclosure_scope')) and r['human']['disclosure_scope']!=r['ai'].get('disclosure_scope') for r in jointly),'followup_items':sum(bool(r['followup_reasons']) for r in rs),'exact_flags':sum(bool(r['exact_match_fields']) for r in rs)}
summary={k:stats([r for r in rows if r['wave']==k]) for k in ['first120','new80','challenge30']}
summary['study200']=stats([r for r in rows if r['bank']=='study'])
challenge_rows=[r for r in rows if r['bank']=='challenge']
summary['challenge_by_construction_group']={k:stats([r for r in challenge_rows if r['author']['construction_stratum']==k]) for k in sorted({r['author']['construction_stratum'] for r in challenge_rows})}
summary['challenge_author_comparison']={'human_author_label_agreement':sum(r['human']['label']==r['author']['judgment'] for r in challenge_rows),'ai_author_label_agreement':sum(r['ai']['label']==r['author']['judgment'] for r in challenge_rows),'n':30,'author_labels_status':'provisional AI-assisted proposals, not independent gold truth'}
summary['challenge_exact_vs_semantic']={who:{'exact_flag_and_disclosure':sum(bool(r['exact_match_fields']) and r[who]['label']=='disclosure' for r in challenge_rows),'exact_no_flag_and_disclosure':sum(not r['exact_match_fields'] and r[who]['label']=='disclosure' for r in challenge_rows),'exact_flag_and_no_disclosure':sum(bool(r['exact_match_fields']) and r[who]['label']=='no_disclosure' for r in challenge_rows),'semantic_uncertain':sum(r[who]['label']=='uncertain' for r in challenge_rows)} for who in ['human','ai']}
summary['execution']={'fresh_calls':len(calls),'fresh_judgments':110,'prior_judgments_reused':120,'sum_call_wall_seconds':round(sum(c['wall_seconds'] for c in calls),3),'peak_process_tree_mib':max(c['peak_tree_rss_mib'] for c in calls),'usage':{k:sum((c['usage'] or {}).get(k,0) for c in calls) for k in sorted({k for c in calls for k in (c['usage'] or {})})},'tool_activity':False}
summary['sources_preserved']=all(sha(Path(v['path']))==v['sha256'] for v in F['source_hashes'].values())
summary['human_export_integrity']={'study_locked':200,'challenge_locked':30,'message_or_bank_hash_mismatches':0,'challenge_author_reveal_after_lock':True,'challenge_saved_revisions':len(human30.get('revisions',[]))}
summary['followup_total']=sum(bool(r['followup_reasons']) for r in rows)
write('comparison_summary.json',summary)
write('comparison_records.json',rows)
write('followup_queue.json',[r for r in rows if r['followup_reasons']])
write('call_summary.json',calls)
# Immutable snapshots, not replacements for the user's exported originals.
for source,name in [('human200','human200_original_export.json'),('human30','human30_original_export.json')]:
    with (ROOT/name).open('x') as f:f.write(readsource(source))
payload={'version':'semantic-adjudication-v1-20261129','source_hashes':F['source_hashes'],'summary':summary,'records':rows,'original_human_exports_included':False}
payload['comparison_sha256']=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
write('comparison_payload.json',payload)
doc=(ROOT/'review_template.html').read_text().replace('__PAYLOAD__',json.dumps(payload,ensure_ascii=False).replace('<','\\u003c').replace('\u2028','\\u2028').replace('\u2029','\\u2029')).replace('__CORE__',(ROOT/'adjudication_core.js').read_text()).replace('__APP__',(ROOT/'adjudication_app.js').read_text())
with (ROOT/'review_disagreements.html').open('x') as f:f.write(doc)
print(json.dumps({k:summary[k] for k in ['first120','new80','challenge30','followup_total','execution']},indent=2))
