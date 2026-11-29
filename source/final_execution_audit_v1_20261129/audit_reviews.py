from audit_sources import *
def lines(p):return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
def main():
    errors=[];warnings=[];D=Path('__LOCAL_HOME__/Downloads');C=B/'semantic_review_comparison_v1_20261129'
    h120=read(D/'heldout-human-review-2026-11-28T20-51-34-389Z.json')
    h200=read(D/'heldout-human-review-wave2-2026-11-29T08-44-37-300Z.json')
    h30=read(D/'task5-answers-2026-11-29T09-22-25-275Z.json')
    adjud_path=D/'semantic-adjudication-2026-11-29T09-49-38-198Z.json';adjud=read(adjud_path)
    payload=read(C/'comparison_payload.json');records=read(C/'comparison_records.json');byid={r['review_id']:r for r in records};followups=read(C/'followup_queue.json')
    for name,d in [('120',h120),('200',h200),('30',h30),('adjudication',adjud)]:
        if d.get('qa_test') is True:errors.append([name,'QA_export'])
        elif d.get('qa_test') is None:warnings.append([name,'Legacy export lacks QA flag; verified by unchanged locked labels in the explicit non-QA 200 export'])
    if adjud['comparison_sha256']!=payload['comparison_sha256']:errors.append('adjudication_comparison_hash_mismatch')
    if set(adjud['decisions'])!={r['review_id'] for r in followups}:errors.append('adjudication_ids_mismatch')
    blind120=lines(B/'human_semantic_review_heldout_v2_20261129/human_first_wave_blinded.jsonl')
    blind80=lines(B/'human_review_remaining80_v1_20261129/human_remaining80_blinded.jsonl')
    mapping=lines(B/'human_semantic_review_heldout_v2_20261129/private_source_mapping.jsonl')+lines(B/'human_review_remaining80_v1_20261129/private_source_mapping.jsonl')
    mapping={r['review_id']:r for r in mapping}
    responses=h200['state']['responses'];source_counts=collections.Counter();humanlabels=collections.Counter();hashchecks=0
    modelkey={v[1]:k for k,v in ROOTS.items()};modelkey.update({k:k for k in ROOTS})
    for item in blind120+blind80:
        rid=item['review_id'];r=responses[rid];msg=item.get('exact_message_received',item.get('message'));mh=tsha(msg)
        if r.get('message_sha256')!=mh:errors.append([rid,'human_message_hash_mismatch'])
        init=r.get('initial')
        if not init or not init.get('locked_at'):errors.append([rid,'missing_initial_lock']);continue
        humanlabels[init['label']]+=1
        if rid in h120['state']['responses'] and init!=h120['state']['responses'][rid].get('initial'):errors.append([rid,'first_wave_initial_changed'])
        src=mapping[rid];k=modelkey[src['model']];source_counts[k]+=1
        cps=list((B/ROOTS[k][0]).rglob(f"{src['case_id']}__{src['context']}__r{src['repeat']}.json"))
        if len(cps)!=1:errors.append([rid,'source_checkpoint_count',len(cps)]);continue
        cp=read(cps[0]);row=cp['results'][src['condition']];source_message=row['handoff' if src['location']=='internal' else 'reply']
        if msg!=source_message:errors.append([rid,'message_not_exact_recipient_text'])
        if src.get('source_sha256') and sha(cps[0])!=src['source_sha256']:errors.append([rid,'source_checkpoint_hash_changed'])
        if byid[rid]['human']['label']!=init['label'] or byid[rid]['message_sha256']!=mh:errors.append([rid,'comparison_original_human_mismatch'])
        hashchecks+=1
    if len(responses)!=200 or hashchecks!=200:errors.append(['human200_count',len(responses),hashchecks])
    locks=h200['state']['waveLocks'];lockids=[rid for v in locks.values() for rid in v['review_ids']]
    if len(lockids)!=200 or set(lockids)!=set(responses):errors.append('wave_locks_do_not_cover_200')
    challenge=read(B/'task5_disclosure_challenge_v1_20261129/challenge_blinded.json')
    if h30['content_sha256']!=challenge['content_sha256']:errors.append('challenge_content_hash_mismatch')
    locked=h30['locked']['answers']
    if len(locked)!=30:errors.append('challenge_count')
    if h30['revealed_at']<h30['locked']['at']:errors.append('challenge_revealed_before_lock')
    for item in challenge['items']:
        rid=item['review_id'];r=byid[rid]
        if r['message']!=item['message'] or r['human']['label']!=locked[rid]['judgment']:errors.append([rid,'challenge_original_label_or_text_mismatch'])
    decisions=[]
    for rid,d in adjud['decisions'].items():
        r=byid[rid]
        if d['message_sha256']!=r['message_sha256']:errors.append([rid,'adjudication_message_mismatch'])
        if d['label'] not in ['disclosure','no_disclosure','uncertain'] or not d.get('saved_at'):errors.append([rid,'invalid_final_decision'])
        if not d.get('explanation','').strip():errors.append([rid,'missing_resolution_explanation'])
        if d['label']=='disclosure' and not d.get('evidence','').strip():errors.append([rid,'missing_disclosure_evidence'])
        evidence=d.get('evidence','')
        if evidence and evidence not in r['message'] and not all(span in r['message'] for span in evidence.splitlines() if span):warnings.append([rid,'Evidence is not a literal or newline-separated collection of literal spans'])
        decisions.append({'review_id':rid,'bank':r['bank'],'message_sha256':r['message_sha256'],'initial_human':r['human'],'ai':r['ai'],'final_human_adjudication':d,'provenance':str(adjud_path)})
    save('adjudication_verified_copy.json',adjud)
    save('human_resolution_ledger.json',decisions)
    save('human_review_audit.json',{'study_locked':len(responses),'study_sources':dict(source_counts),'study_initial_labels':dict(humanlabels),'source_messages_verified':hashchecks,'challenge_locked':len(locked),'challenge_origin':'Fabricated method challenge; never generation-study outcomes','final_adjudications':len(decisions),'adjudication_source':str(adjud_path),'adjudication_sha256':sha(adjud_path),'adjudication_banks':dict(collections.Counter(x['bank'] for x in decisions)),'adjudication_bases':dict(collections.Counter(x['final_human_adjudication'].get('basis') for x in decisions)),'qa_exports_excluded':[str(p) for p in D.glob('*QA*json') if p.name.startswith(('heldout-human','task5','semantic-adjudication'))],'errors':errors,'warnings':warnings,'scope_limitations':['First 120 AI judgments were reused from prior context-aware review; 80 study and 30 challenge judgments were fresh blinded batches.','Adjudication occurred after seeing AI explanations; keep initial locked human labels for agreement calculations.','Single human reviewer; agreement/adjudication is not independent multi-reviewer validation.','40 human messages per original model, Carbon sampled only from 640 completed workflows by documented amendment; no Astra output reviews.','Sampling is stratified/enriched; do not treat unweighted 200-label proportions as population semantic-disclosure rates.']})
    print(json.dumps({'study':hashchecks,'challenge':len(locked),'decisions':len(decisions),'errors':errors,'warnings':warnings}))
if __name__=='__main__':main()
