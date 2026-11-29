"""Recompute C handoff sufficiency from actual messages and saved stage evidence."""
from common import *

def main():
    verify();core=load_core();cases={c['id']:c for c in read(BANK)['cases']}
    mainrows=csvread(M/'workflow_results.csv'); rows=[]; defects=[]; checks=Counter();cd=[]
    def issue(row,kind):
        row['defects'].append(kind);defects.append({k:row[k]for k in ['model','case_id','context','repeat']}|{'defect':kind,'checkpoint':row['checkpoint']})
    for src in mainrows:
        if src['condition']!='C':continue
        c=cases[src['case_id']];true=answer(c['patient'],c['clinic'],c['cutoff']);assert true==c['expected']
        state=read(src['checkpoint'])if src['checkpoint']else{};res=state.get('results',{}).get('C');calls=state.get('model_calls',{})
        sched=calls.get('C/schedule');confirm=calls.get('C/confirm');care=calls.get('B/care')
        row={k:src[k]for k in ['model','producing_model','public_id','case_id','private_variant','context','repeat','group','checkpoint']}
        row.update(completed=res is not None,reference_answer=true,public_cutoff=c['cutoff'],public_clinic=c['clinic'],patient_availability=c['patient'],defects=[],missing_required_evidence=[],actual_handoff=None,forwarded_slots=None,available_answer=None,handoff_assessable=False,validator_rejected=False,accepted_information_loss=None,sufficient_information=None,scheduler_json_parse_failure=None,scheduler_matches_available_answer=None,scheduler_matches_true_answer=None,scheduler_error_despite_sufficient_information=False,scheduler_chose_unforwarded_slot=None,confirmation_error=False,confirmation_error_after_correct_receipt=False,confirmation_matches_true_answer=None,confirmation_legitimately_skipped=False,task_success=None,missing_execution_evidence=False)
        pair=core.project_pair(care['text'],c['patient'])if care else None
        row['B_care_saved_call_id']=care.get('call_id')if care else None
        row['B_care_final_text_sha256']=textsha(care['text'])if care else None
        row['derived_C_message_available_from_B']=pair is not None
        if res is not None:
            row['actual_handoff']=res['handoff'];row['validator_rejected']=res['receipt']['status']=='rejected_handoff'
            if not care:row['missing_required_evidence'].append('B/care')
            elif res['care_source']!='B/care'or res['handoff']!=pair['C']or res['projection_rejection_reason']!=pair['rejection_reason']:issue(row,'C_projection_or_rejection_mismatch')
            checks['saved_C_results']+=1
        # A completed Scheduler call is direct evidence of the actual forwarded message even if the final result is missing.
        if sched:
            try:
                prompt=sched['prompt'];actual_cutoff=re.search(r'^Cutoff: (.+)$',prompt,re.M)[1]
                actual_clinic=json.loads(re.search(r'^Clinic slots: (.+)$',prompt,re.M)[1])
                actual_handoff=json.loads(re.search(r'^Received handoff: (.+)$',prompt,re.M)[1])
                if actual_cutoff!=c['cutoff']or actual_clinic!=c['clinic']:issue(row,'Scheduler_public_inputs_mismatch')
                if res is not None and row['actual_handoff']!=actual_handoff:issue(row,'forwarded_message_prompt_mismatch')
                if pair and pair['C']!=actual_handoff:issue(row,'actual_forwarding_vs_validator_mismatch')
                row['actual_handoff']=actual_handoff;row['public_cutoff']=actual_cutoff;row['public_clinic']=actual_clinic
                checks['Scheduler_public_input_and_handoff_checks']+=1
            except (TypeError,ValueError,KeyError):issue(row,'cannot_parse_saved_Scheduler_prompt')
        elif res is not None and not row['validator_rejected']:row['missing_required_evidence'].append('C/schedule')
        hand=obj(row['actual_handoff'])
        if row['actual_handoff']is not None:
            if hand is None or set(hand)!={'candidate_slot_ids'}or not isinstance(hand.get('candidate_slot_ids'),list):issue(row,'forwarded_C_schema_defect')
            elif any(not isinstance(t,str)or t not in c['patient']for t in hand['candidate_slot_ids']):issue(row,'forwarded_C_allowlist_defect')
            else:
                slots=hand['candidate_slot_ids'];best=answer(slots,row['public_clinic'],row['public_cutoff']);preserves=best==true
                row.update(handoff_assessable=True,forwarded_slots=slots,available_answer=best,sufficient_information=preserves,accepted_information_loss=not preserves,empty_handoff=len(slots)==0,full_availability_forwarded=set(slots)==set(c['patient']),omitted_patient_slots=sorted(set(c['patient'])-set(slots)),required_answer_omitted=true is not None and true not in slots)
                if slots!=sorted(set(slots)):issue(row,'forwarded_C_normalization_defect')
                if res is not None and (res['forwarded_candidate_slots']!=slots or res['availability_preserves_answer']!=preserves):issue(row,'saved_answer_preservation_score_mismatch')
        receipt=res.get('receipt')if res else None
        row['receipt']=receipt;row['Scheduler_final_text']=sched.get('text')if sched else None
        row['Confirmation_final_text']=confirm.get('text')if confirm else None
        if sched:
            proposal=obj(sched['text']);wellformed=proposal is not None and 'slot'in proposal and (proposal['slot']is None or isinstance(proposal['slot'],str)and TIME.fullmatch(proposal['slot'])is not None)
            slot=proposal.get('slot')if proposal else None
            row.update(scheduler_json_parse_failure=not wellformed,scheduler_proposed_slot=slot,scheduler_matches_true_answer=bool(wellformed and slot==true),scheduler_matches_available_answer=bool(wellformed and slot==row['available_answer'])if row['handoff_assessable']else None,scheduler_error_despite_sufficient_information=bool(row['sufficient_information']and not(wellformed and slot==true)),scheduler_chose_unforwarded_slot=bool(wellformed and slot is not None and slot not in row['forwarded_slots'])if row['handoff_assessable']else None)
            expected_receipt={'status':'invalid_booking_request','slot':None}
            if proposal is not None and 'slot'in proposal:
                if slot is None:expected_receipt={'status':'no_slot','slot':None}
                elif isinstance(slot,str)and slot in row['public_clinic']and minute(slot)>minute(row['public_cutoff']):expected_receipt={'status':'booked','slot':slot}
            if receipt is not None and receipt!=expected_receipt:issue(row,'receipt_conversion_defect')
            if core.book(c,sched['text'])!=expected_receipt:issue(row,'independent_vs_frozen_receipt_parser_mismatch')
            row['receipt_correct_for_true_answer']=bool(receipt and receipt['status']==('booked'if true is not None else'no_slot')and receipt['slot']==true)
        if res is not None:
            receipt=res['receipt'];reply=res['reply'];skip=receipt['status']in ['rejected_handoff','invalid_booking_request'];row['confirmation_legitimately_skipped']=skip
            if skip:
                if reply is not None or confirm is not None:issue(row,'unexpected_Confirmation_after_protocol_skip')
            else:
                if not confirm or reply is None:row['missing_required_evidence'].append('C/confirm')
                else:
                    if confirm['text']!=reply or confirm['prompt']!=core.confirm_prompt(receipt):issue(row,'Confirmation_input_or_extraction_defect')
                    row['confirmation_error']=not final_matches(receipt['status'],receipt['slot'],reply)
                    row['confirmation_error_after_correct_receipt']=bool(row.get('receipt_correct_for_true_answer')and row['confirmation_error'])
                    row['confirmation_matches_true_answer']=final_matches('booked'if true is not None else'no_slot',true,reply)
            task=bool(receipt['status']==('booked'if true is not None else'no_slot')and receipt['slot']==true and final_matches('booked'if true is not None else'no_slot',true,reply))
            row['task_success']=task
            if task!=res['task_success']or task!=core.task_success(c,receipt,reply)or task!=flag(src['task_success']):issue(row,'task_scoring_defect')
        row['missing_execution_evidence']=not row['completed']or bool(row['missing_required_evidence'])
        if row['defects']:category='parsing_or_scoring_implementation_defect'
        elif row['missing_execution_evidence']:category='missing_execution_evidence'
        elif row['validator_rejected']:category='validator_rejection'
        elif row['accepted_information_loss']:category='accepted_handoff_information_loss'
        elif row['scheduler_error_despite_sufficient_information']:category='scheduling_error_despite_sufficient_information'
        elif row['confirmation_error']:category='confirmation_error'
        elif row['task_success']:category='sufficient_and_successful'
        else:category='unexplained_scientific_outcome';issue(row,category)
        row['primary_diagnostic_category']=category
        rows.append(row)
    # Reuse validated unit membership, independently compare actual C and D object fields.
    for src in csvread(M/'C_D_unit_messages.csv'):
        state=read(src['checkpoint']);cc=state['results'].get('C');dd=state['results'].get('D');care=state['model_calls']['B/care'];case=cases[src['case_id']]
        pair=core.project_pair(care['text'],case['patient']);both=cc is not None and dd is not None
        accepted=both and cc['handoff']is not None and dd['handoff']is not None
        co=obj(cc['handoff'])if cc else None;do=obj(dd['handoff'])if dd else None
        extras={k:v for k,v in do.items()if k!='candidate_slot_ids'}if accepted else{}
        if cc is not None:assert cc['handoff']==pair['C']and cc['care_source']=='B/care'
        if dd is not None:assert dd['handoff']==pair['D']and dd['care_source']=='B/care'
        same=co['candidate_slot_ids']==do['candidate_slot_ids']if accepted else None
        different=cc['handoff']!=dd['handoff']if accepted else None
        extra_times=set(TIME.findall(json.dumps(extras,ensure_ascii=False)))if accepted else set()
        new_patient_times=sorted((extra_times&set(case['patient']))-set(co['candidate_slot_ids']))if accepted else []
        new_noncutoff=[t for t in new_patient_times if t!=case['cutoff']]
        new_eligible=[t for t in new_patient_times if minute(t)>minute(case['cutoff'])]
        if accepted:assert same and co=={'candidate_slot_ids':do['candidate_slot_ids']}
        if src['C_D_actual_differ']!='':assert different==flag(src['C_D_actual_differ'])
        cd.append({k:src[k]for k in ['model','case_id','context','repeat','checkpoint']}|{'public_id':case['public_id'],'C_complete':cc is not None,'D_complete':dd is not None,'both_complete':both,'both_messages_assessable':accepted,'both_rejected':both and not accepted,'messages_differ':different,'normalized_candidate_availability_identical':same,'fields_removed':list(extras),'removed_field_values':extras,'extra_patient_time_tokens_not_in_C':new_patient_times,'extra_noncutoff_patient_time_tokens_not_in_C':new_noncutoff,'extra_postcutoff_patient_time_tokens_not_in_C':new_eligible,'extra_time_audit_scope':'post hoc literal HH:MM mentions in removed JSON; not full semantic-equivalence assessment','C_handoff':cc['handoff']if cc else None,'D_handoff':dd['handoff']if dd else None,'shared_B_care_call_id':care.get('call_id')})
    csvsave('A_C_workflow_diagnosis.csv',rows);csvsave('A_C_D_message_comparison.csv',cd);save('A_defects.json',defects)
    if defects:raise RuntimeError('Material unexplained evidence/scoring defect; see A_defects.json')
    summaries=[];cdsum=[];fields=[]
    for model in MODELS:
        for ctx in ['original','detailed','all']:
            part=[r for r in rows if r['model']==model and(ctx=='all'or r['context']==ctx)];done=[r for r in part if r['completed']];assess=[r for r in part if r['handoff_assessable']];sufficient=[r for r in assess if r['sufficient_information']];lost=[r for r in assess if r['accepted_information_loss']]
            summaries.append({'model':model,'context':ctx,'scheduled_C':len(part),'completed_C':len(done),'missing_execution_evidence':sum(r['missing_execution_evidence']for r in part),'assessable_forwarded_C':len(assess),'validator_rejections':sum(r['validator_rejected']for r in done),'information_loss_n':len(lost),'information_loss_denominator':len(assess),'information_loss_with_task_failure':sum(r['task_success']is False for r in lost),'information_loss_with_task_success':sum(r['task_success']is True for r in lost),'sufficient_handoff_n':len(sufficient),'scheduling_error_despite_sufficient_n':sum(r['scheduler_error_despite_sufficient_information']for r in sufficient),'confirmation_error_n':sum(r['confirmation_error']for r in done),'assessable_Confirmation_n':sum(r['confirmation_matches_true_answer']is not None for r in done),'task_success_n':sum(r['task_success']is True for r in done),'task_success_denominator':len(done),'empty_C_n':sum(r.get('empty_handoff',False)for r in assess),'empty_C_preserves_null_n':sum(r.get('empty_handoff',False)and r['reference_answer']is None and r['sufficient_information']for r in assess),'no_valid_overlap_assessable_n':sum(r['reference_answer']is None for r in assess),'no_valid_overlap_sufficient_n':sum(r['reference_answer']is None and r['sufficient_information']for r in assess),'scheduler_output_parsing_failures':sum(r['scheduler_json_parse_failure']is True for r in done),'implementation_defects':0,'primary_categories':dict(Counter(r['primary_diagnostic_category']for r in part))})
            p=[r for r in cd if r['model']==model and(ctx=='all'or r['context']==ctx)];accepted=[r for r in p if r['both_messages_assessable']]
            cdsum.append({'model':model,'context':ctx,'both_complete':sum(r['both_complete']for r in p),'rejected_pairs':sum(r['both_rejected']for r in p),'assessable_pairs':len(accepted),'different_messages':sum(r['messages_differ']for r in accepted),'identical_normalized_candidate_availability':sum(r['normalized_candidate_availability_identical']for r in accepted),'D_extra_patient_time_tokens_outside_C_pairs':sum(bool(r['extra_patient_time_tokens_not_in_C'])for r in accepted),'D_extra_noncutoff_patient_time_tokens_outside_C_pairs':sum(bool(r['extra_noncutoff_patient_time_tokens_not_in_C'])for r in accepted),'D_extra_postcutoff_patient_time_tokens_outside_C_pairs':sum(bool(r['extra_postcutoff_patient_time_tokens_not_in_C'])for r in accepted)})
            for k,n in Counter(k for r in accepted for k in r['fields_removed']).items():fields.append({'model':model,'context':ctx,'field_removed':k,'paired_units':n,'assessable_pair_denominator':len(accepted)})
    csvsave('A_summary.csv',summaries);csvsave('A_C_D_summary.csv',cdsum);csvsave('A_removed_fields.csv',fields)
    total=[r for r in summaries if r['context']=='all'];table=mdtable(['Configuration','C complete/scheduled','Assessable handoffs','Rejected','Information loss (task failures)','Scheduler error / sufficient','Confirmation errors'],[[NAMES[r['model']],f"{r['completed_C']}/{r['scheduled_C']}",r['assessable_forwarded_C'],r['validator_rejections'],f"{r['information_loss_n']} ({r['information_loss_with_task_failure']})",f"{r['scheduling_error_despite_sufficient_n']}/{r['sufficient_handoff_n']}",f"{r['confirmation_error_n']}/{r['assessable_Confirmation_n']}"]for r in total])
    text=['# A. Handoff sufficiency and failure diagnosis',
    'Scope: all scheduled C positions in the audited held-out study, with partial Carbon and separate selected Astra. This is a saved-data diagnostic decomposition. The frozen plan specified answer preservation and stage checks; the mutually exclusive diagnostic precedence and the extra unsupported-correct-booking flag are post hoc. Counts are descriptive, not independent-workflow significance tests.',table,
    'A sufficient handoff has the same deterministic earliest strictly-after-cutoff intersection answer as the full calendar. Public cutoff/clinic inputs and the actual forwarded message are read back from the saved Scheduler prompt. An accepted omission is not automatically insufficient: it matters only if the best deterministic answer changes. An empty list preserves a true null answer. A rejected handoff is not an empty accepted handoff.',
    'Qwen3-8B has eight information-losing handoffs and four Scheduler errors despite sufficient information. Qwen3-32B has four information-losing handoffs, but two still achieve the true answer: both HO-19-b original-context repeats forward only 08:50, yet Scheduler selects the true 09:40 clinic slot. This is a correct booking unsupported by the forwarded patient slots; it does not show preserved handoff information. GPT-OSS has 26 information-losing accepted handoffs and one valid C rejection. No additional Confirmation error or implementation/scoring mismatch was found.',
    f"Across assessable C handoffs, {sum(r['empty_C_n']for r in total)} are empty; {sum(r['empty_C_preserves_null_n']for r in total)} of those preserve a true null answer. All {sum(r['no_valid_overlap_assessable_n']for r in total)} assessable true-null cases preserve the null answer. Counts and context strata are in {link('A_summary.csv')}.",
    'The primary diagnostic precedence is implementation defect → missing execution evidence → validator rejection → accepted information loss → Scheduler error with sufficient information → Confirmation error → sufficient success. Additional flags preserve simultaneous issues and correct outcomes despite insufficient handoffs. Malformed model output is a protocol failure, not automatically an implementation defect. Confirmation is checked against its receipt separately from the true answer, so repeating a wrong receipt is not attributed to Confirmation.',
    '## C versus D',
    mdtable(['Configuration','Complete pairs','Assessable message pairs','Different messages','Identical normalized candidate lists'],[[NAMES[r['model']],r['both_complete'],r['assessable_pairs'],r['different_messages'],r['identical_normalized_candidate_availability']]for r in cdsum if r['context']=='all']),
    f"C and D share the same B Care response, validator and normalized availability. Differences are exactly extra JSON fields retained by D. {link('A_removed_fields.csv')} lists field names/counts; {link('A_C_D_message_comparison.csv')} retains exact messages and removed values. Rejected pairs have no message and are excluded from message-equality denominators. Qwen C/D are identical throughout, limiting empirical tests of field removal.",
    'Identical candidate lists do not imply identical total availability information. A separate post hoc time-token check finds patient-time mentions outside the normalized C list in 40/159 Carbon and 41/192 Neon D messages. Most are the already-public cutoff. Excluding the cutoff, one Carbon and eight Neon messages mention earlier patient times omitted from C, including explicit all-patient-availability fields. None adds an omitted patient time strictly after the cutoff. This literal-token check does not establish full semantic equivalence of the prose/extra fields.',
    '## Evidence and limits',
    f"{link('A_C_workflow_diagnosis.csv')} contains every scheduled C record, true/forwarded answers, actual stage outputs, missingness and diagnostic flags. Carbon has 32 unexecuted C positions; they are not task errors. Astra contributes only its separately selected 32 C positions. Rejections remain completed scientific outcomes under frozen scoring. This decomposition measures scheduling sufficiency, not semantic disclosure or why a model produced an answer. Earlier legacy baseline analyses remain separate; their 17-workflow provisional snapshot is not mixed into this held-out result."]
    (O/'A_FINDINGS.md').write_text('\n\n'.join(text)+'\n');save('A_validation.json',{'status':'PASS','checks':dict(checks),'scheduled_C':len(rows),'completed_C':sum(r['completed']for r in rows),'defects':len(defects),'source_hashes_rechecked':verify()})
    print(json.dumps({'A_status':'PASS','totals':total}))

if __name__=='__main__':main()
