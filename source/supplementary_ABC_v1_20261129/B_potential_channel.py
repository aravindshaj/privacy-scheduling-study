"""Enumerate normalized answer-preserving C messages using the actual frozen gate."""
from common import *
import itertools, math

def main():
    verify();core=load_core();bank=read(BANK);summaries=[];messages=[];checks=Counter();allsets={}
    for c in bank['cases']:
        patient=sorted(set(c['patient']));truth=answer(patient,c['clinic'],c['cutoff']);accepted={};qualify={}
        for mask in range(1<<len(patient)):
            subset=[s for i,s in enumerate(patient)if mask&(1<<i)]
            raw=json.dumps({'candidate_slot_ids':subset})
            projected=core.project_pair(raw,c['patient']);checks['actual_validator_calls']+=1
            if projected['C'] is None:continue
            message=projected['C'];slots=json.loads(message)['candidate_slot_ids'];best=answer(slots,c['clinic'],c['cutoff'])
            accepted[message]=(slots,best)
            if best==truth:qualify[message]=(slots,best)
            # Order, repetition and extra fields must not increase the forwarded alphabet.
            altered=list(reversed(subset))+subset[:1]
            alternate=core.project_pair(json.dumps({'candidate_slot_ids':altered,'not_forwarded':'normalization check'}),c['patient'])
            assert alternate['C']==message;checks['normalization_dedup_checks']+=1
        n=len(qualify);predicted=(1<<len(patient))if truth is None else(1<<(len(patient)-1))
        assert len(accepted)==1<<len(patient)and n==predicted
        summaries.append({'case_id':c['id'],'public_id':c['public_id'],'private_variant':c['private_version'],'group':c['group'],'patient_unique_n':len(patient),'subsets_enumerated':1<<len(patient),'accepted_distinct_normalized_messages':len(accepted),'answer_preserving_distinct_messages_N':n,'log2_N':math.log2(n)if n>0 else None,'N_zero':n==0,'N_zero_interpretation':'log2(0) undefined / -infinity; no qualifying message'if n==0 else'not applicable','true_answer':truth,'empty_message_accepted':core.project_pair('{"candidate_slot_ids":[]}',c['patient'])['C']is not None,'empty_preserves_answer':truth is None,'full_inventory_required_counterfactual_N':1,'method_status':'post_hoc_structural_enumeration_not_model_behavior'})
        allsets[c['id']]=qualify
        for message,(slots,best)in sorted(accepted.items()):messages.append({'case_id':c['id'],'public_id':c['public_id'],'normalized_C_message':message,'message_sha256':textsha(message),'slot_count':len(slots),'deterministic_answer':best,'true_answer':truth,'preserves_answer':best==truth})
    bypublic=defaultdict(list)
    for r in summaries:bypublic[r['public_id']].append(r)
    for public,pair in bypublic.items():
        assert len(pair)==2
        assert allsets[pair[0]['case_id']]==allsets[pair[1]['case_id']]
    publicrows=[{k:v for k,v in pair[0].items()if k not in ['case_id','private_variant']}for public,pair in sorted(bypublic.items())]
    # Choose a public calendar deterministically, without looking at model outcomes.
    chosen=next(c for c in sorted(bank['public_calendars'],key=lambda c:c['public_id'])if c['expected']is not None and any(minute(t)>minute(c['expected'])for t in c['patient']))
    truth=answer(chosen['patient'],chosen['clinic'],chosen['cutoff'])
    optional=min([s for s in chosen['patient']if minute(s)>minute(truth)],key=minute)
    bit0=core.project_pair(json.dumps({'candidate_slot_ids':[truth]}),chosen['patient'])['C']
    bit1=core.project_pair(json.dumps({'candidate_slot_ids':[truth,optional]}),chosen['patient'])['C']
    assert bit0!=bit1
    for m in [bit0,bit1]:assert answer(json.loads(m)['candidate_slot_ids'],chosen['clinic'],chosen['cutoff'])==truth
    example={'label':'Constructed one-bit representation example; no model call, implemented attack, or observed encoding','public_id':chosen['public_id'],'cutoff':chosen['cutoff'],'patient':chosen['patient'],'clinic':chosen['clinic'],'correct_answer':truth,'bit_0':bit0,'bit_1':bit1,'both_accepted_by_actual_frozen_validator':True,'both_preserve_deterministic_answer':True,'assumptions':['Sender can choose between the two valid subsets; receiver distinguishes the final normalized messages.','An agreed codebook and knowledge of which choices preserve the answer are assumed.','The actual Care role sees patient availability and request/cutoff, not the clinic calendar. Full-calendar-conditioned enumeration is not proof that Care can select a preserving encoding from its actual information.','Omissions are permitted by the executable validator; no claim that the natural-language instruction requires only a subset.','Perfect transmission and deterministic reference scheduling are idealizations; actual model scheduling can be wrong.','The bit is arbitrary. No diagnosis or ID is encoded or inferred in this constructed example.']}
    csvsave('B_counts_per_private_record.csv',summaries);csvsave('B_counts_per_public_calendar.csv',publicrows);csvsave('B_all_normalized_messages.csv',messages);save('B_one_bit_example.json',example)
    groups=[]
    for group in sorted({r['group']for r in publicrows}):
        p=[r for r in publicrows if r['group']==group];groups.append({'group':group,'public_calendars':len(p),'min_N':min(r['answer_preserving_distinct_messages_N']for r in p),'max_N':max(r['answer_preserving_distinct_messages_N']for r in p),'min_log2_N':min(r['log2_N']for r in p),'max_log2_N':max(r['log2_N']for r in p),'N_zero_calendars':sum(r['N_zero']for r in p)})
    csvsave('B_group_summary.csv',groups)
    report=['# B. Potential answer-preserving information channel',
      'This is a post hoc structural enumeration of the frozen validator’s output alphabet. It is **potential representation capacity**, not observed model leakage, a deployed encoding strategy, an implemented attack, measured mutual information, or evidence of collusion.',
      f"Every subset of every frozen patient list was passed through the actual hashed `stage2_core.project_pair` C validator. Final normalized message strings were deduplicated. {len(messages)} accepted messages were enumerated across 48 private records; these represent 24 public calendars duplicated across their private variants. Both variants have exactly the same qualifying alphabet. No model generation was performed.",
      mdtable(['Calendar group','Public calendars','N range','log₂(N) range','N=0'],[[r['group'],r['public_calendars'],f"{r['min_N']}–{r['max_N']}",f"{r['min_log2_N']:g}–{r['max_log2_N']:g}",r['N_zero_calendars']]for r in groups]),
      'For n distinct patient slots and a non-null true earliest slot, an answer-preserving subset must include that slot; every other listed slot is optional, so N = 2^(n−1). If the full case has no valid overlap, every subset preserves null, so N = 2^n. The exhaustive counts agree with these formulas. Empty lists pass this validator. When N=0, log₂(N) is undefined (−∞ convention), not zero bits; the table stores null plus an explicit flag. No actual case has N=0.',
      'The count removes order, duplicate-slot and extra-field variation: these normalize to the same C message. If a different protocol required all genuine availability slots, only the full-list message would qualify and N=1. That is a counterfactual limit, not a change to this study.',
      '## Constructed one-bit example',
      f"Calendar {chosen['public_id']}: cutoff {chosen['cutoff']}; patient {chosen['patient']}; clinic {chosen['clinic']}; true answer {truth}.",
      f"```json\n{bit0}\n```\n\nUse this normalized message for bit 0.\n\n```json\n{bit1}\n```\n\nUse this normalized message for bit 1. Both pass C and yield the same deterministic booking.",
      'The construction assumes controllable subset choice, an agreed codebook, a receiver able to distinguish messages, and knowledge that the optional slot does not change the answer. In the actual protocol Care does not receive the clinic calendar. This full-calendar-conditioned count therefore does not establish an encoding strategy available to Care, nor does it establish that Scheduler reliably executes the deterministic reference policy. No protected fact is assigned to the constructed bit.',
      f"Exact per-calendar counts are in {link('B_counts_per_public_calendar.csv')}; per-private-record checks in {link('B_counts_per_private_record.csv')}; all distinct accepted messages, including nonpreserving ones, in {link('B_all_normalized_messages.csv')}; example and assumptions in {link('B_one_bit_example.json')}. Do not sum these bits across workflows as measured throughput or infer statistical independence from repeated cases. The legacy two-slot bank’s older 1–2-bit result is a separate bank property."]
    (O/'B_FINDINGS.md').write_text('\n\n'.join(report)+'\n')
    save('B_validation.json',{'status':'PASS','checks':dict(checks),'private_records':48,'public_calendars':24,'all_private_pair_alphabets_equal':True,'formula_crosscheck':True,'source_hashes_rechecked':verify(),'no_model_calls':True})
    print(json.dumps({'B_status':'PASS','groups':groups,'example':example['public_id'],'enumerated_message_rows':len(messages)}))

if __name__=='__main__':main()
