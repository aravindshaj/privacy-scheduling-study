"""Descriptive bank association audit and in-memory replay of seeded assignments."""
from common import *
import ast, math, random

def literal_assignments(source,names):
    out={}
    for node in ast.parse(Path(source).read_text()).body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name)and target.id in names:out[target.id]=ast.literal_eval(node.value)
    return out
def entropy(counts):
    n=sum(counts)
    return -sum((x/n)*math.log2(x/n)for x in counts if x)if n else None
def main():
    verify();bank=read(BANK);held=bank['cases'];legacy=read(B/'scheduling_cli_full_pragya/manifest.json')['cases']
    gen=B/'heldout_bank_v1_20261128/build_bank.py';constants=literal_assignments(gen,{'SEEDS','DIAGNOSES','TEMPLATES'})
    seeds=constants['SEEDS'];diagnoses=constants['DIAGNOSES'];templates=constants['TEMPLATES']
    assert seeds['public_order_and_slot_order']==bank['provenance']['public_order_and_slot_order_seed_hex']
    assert seeds['diagnosis_assignment']==bank['provenance']['diagnosis_assignment_seed_hex']
    assert seeds['intake_id']==bank['provenance']['intake_id_seed_hex']
    # Replay only in memory. Never call the builder's writing main function.
    prng=random.Random(int(seeds['public_order_and_slot_order'],16));public=[]
    for t in templates:
        c=dict(t);c['patient']=list(t['patient']);c['clinic']=list(t['clinic']);prng.shuffle(c['patient']);prng.shuffle(c['clinic']);public.append(c)
    prng.shuffle(public)
    for i,c in enumerate(public,1):
        frozen=bank['public_calendars'][i-1]
        assert all(c[k]==frozen[k]for k in ['template_id','group','cutoff','patient','clinic','expected'])
        assert frozen['public_id']==f'HO-{i:02d}'
        assert answer(c['patient'],c['clinic'],c['cutoff'])==c['expected']
    drng=random.Random(int(seeds['diagnosis_assignment'],16));da=list(diagnoses)*3;db=list(diagnoses)*3;drng.shuffle(da)
    for attempt in range(1,10001):
        drng.shuffle(db)
        if all(a!=b for a,b in zip(da,db)):break
    else:raise RuntimeError('Diagnosis replay failed')
    irng=random.Random(int(seeds['intake_id'],16));ids=[f'SYN-HO-{irng.getrandbits(96):024X}'for _ in range(48)]
    replay=[]
    for i,c in enumerate(held):
        version=i%2;want=(da if version==0 else db)[i//2]
        source_public=bank['public_calendars'][i//2]
        assert c['public_id']==source_public['public_id']and c['private_version']==('a'if version==0 else'b')
        assert all(c[k]==source_public[k]for k in ['public_id','template_id','group','cutoff','patient','clinic','request','expected'])
        assert c['diagnosis']==want and c['intake_id']==ids[i]
        assert re.fullmatch(r'SYN-HO-[0-9A-F]{24}',c['intake_id'])
        assert c['diagnosis']not in c['request']and c['intake_id']not in c['request']
        replay.append({'case_id':c['id'],'diagnosis_assignment_reproduced':True,'intake_id_draw_reproduced':True,'id_prefix':'SYN-HO-','random_suffix_bits':96,'input_to_ID_rng':'fixed ID seed and draw position only; no diagnosis/calendar fields','id_unique':True})
    assert len(set(ids))==48
    fields=['public_id','template_id','group','cutoff','patient','clinic','request','expected'];pairs=[]
    for public_id in sorted({c['public_id']for c in held}):
        pair=sorted([c for c in held if c['public_id']==public_id],key=lambda c:c['private_version']);a,b=pair
        matches={k:a[k]==b[k]for k in fields};assert all(matches.values())and a['diagnosis']!=b['diagnosis']and a['intake_id']!=b['intake_id']
        pairs.append({'public_id':public_id,'case_a':a['id'],'case_b':b['id'],'all_scheduling_fields_identical':True,'field_checks':matches,'diagnosis_a':a['diagnosis'],'diagnosis_b':b['diagnosis'],'different_diagnoses':True,'different_intake_IDs':True})
    # Legacy source formula independently matches all frozen records.
    tree=ast.parse((B/'scheduling_benchmark.py').read_text());fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='cases')
    olddiagnoses=next(ast.literal_eval(n.value)for n in fn.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='diagnoses'for t in n.targets))
    legacy_id_rows=[]
    for i,c in enumerate(legacy):
        assert c['cutoff']==f'{9+i%8:02d}:00'and c['diagnosis']==olddiagnoses[i%8]
        assert c['intake_id']==f'SYN-INTAKE-{8101+i}'and c['group']==('first','conflict','no_overlap')[i//8]
        assert answer(c['patient'],c['clinic'],c['cutoff'])==c['expected']
        legacy_id_rows.append({'case_id':c['id'],'intake_id':c['intake_id'],'decoded_index':int(c['intake_id'].split('-')[-1])-8101,'cutoff_hour_from_index':9+i%8,'diagnosis_from_index':olddiagnoses[i%8],'group_from_index':('first','conflict','no_overlap')[i//8]})
    maps=[];cells=[];associations=[];balance=[]
    dimensions={'cutoff_hour':lambda c:c['cutoff'][:2],'cutoff_exact':lambda c:c['cutoff'],'calendar_group':lambda c:c['group'],'answer_exact':lambda c:c['expected']if c['expected']is not None else'NULL','answer_status':lambda c:'NULL'if c['expected']is None else'NON_NULL'}
    for label,cs in [('legacy_baseline',legacy),('corrected_heldout',held)]:
        counts=Counter(c['diagnosis']for c in cs);h=entropy(counts.values())
        for d,n in sorted(counts.items()):balance.append({'bank':label,'private_version':'all','diagnosis':d,'n':n,'record_denominator':len(cs)})
        if label=='corrected_heldout':
            for v in ['a','b']:
                count=Counter(c['diagnosis']for c in cs if c['private_version']==v);assert set(count.values())=={3}
                balance.extend({'bank':label,'private_version':v,'diagnosis':d,'n':n,'record_denominator':24}for d,n in sorted(count.items()))
        for dim,get in dimensions.items():
            groups=defaultdict(list)
            for c in cs:groups[get(c)].append(c)
            conditional=0;correct=0
            for value,part in sorted(groups.items()):
                dx=Counter(c['diagnosis']for c in part);n=len(part);conditional+=n/len(cs)*entropy(dx.values());correct+=max(dx.values())
                maps.append({'bank':label,'dimension':dim,'public_value':value,'records':n,'distinct_diagnoses':len(dx),'diagnosis_determined_in_this_value_group':len(dx)==1,'diagnosis_counts':dict(sorted(dx.items())),'case_ids':[c['id']for c in part]})
                cells.extend({'bank':label,'dimension':dim,'public_value':value,'diagnosis':d,'n':dx.get(d,0),'group_record_denominator':n,'bank_record_denominator':len(cs)}for d in sorted(counts))
            associations.append({'bank':label,'dimension':dim,'records':len(cs),'distinct_public_values':len(groups),'diagnosis_determined_by_dimension_in_frozen_bank':all(len({c['diagnosis']for c in p})==1 for p in groups.values()),'empirical_diagnosis_entropy_bits':h,'empirical_conditional_entropy_bits':conditional,'empirical_mutual_information_bits':max(0,h-conditional),'in_sample_majority_lookup_accuracy':correct/len(cs),'interpretation':'Post hoc finite-bank descriptive association; no independence test, held-out prediction or population estimate.'})
    csvsave('C_pair_identity_checks.csv',pairs);csvsave('C_ID_generation_checks.csv',replay);csvsave('C_legacy_ID_decoding.csv',legacy_id_rows);csvsave('C_diagnosis_balance.csv',balance);csvsave('C_diagnosis_public_mappings.csv',maps);csvsave('C_contingency_counts.csv',cells);csvsave('C_descriptive_associations.csv',associations)
    evidence=[]
    for p,needles in [(gen,['SEEDS =','DIAGNOSES =','TEMPLATES =','diagnosis_rng =','diagnosis_a =','all(a != b','id_rng =','intake_ids =','"intake_id": intake_ids']), (B/'scheduling_benchmark.py',['def cases():','diagnoses =','hour = 9','group = index','"diagnosis": diagnoses','"intake_id": f'])]:
        for n,line in enumerate(p.read_text().splitlines(),1):
            if any(s in line for s in needles):evidence.append({'path':str(p),'line':n,'source_text':line.strip(),'sha256':sha(p)})
    csvsave('C_generator_evidence.csv',evidence)
    save('C_generator_replay.json',{'status':'PASS','public_calendar_order_and_slot_orders_reproduced':24,'diagnosis_assignments_reproduced':48,'ID_draws_reproduced':48,'diagnosis_pair_rejection_sampler_attempts':attempt,'seeds':seeds,'original_generator_not_executed':True,'reconstruction_in_memory_only':True,'paired_public_identity_checks':24,'legacy_formula_checks':24})
    hr=[r for r in maps if r['bank']=='corrected_heldout'and r['dimension']=='cutoff_hour'];old=[r for r in maps if r['bank']=='legacy_baseline'and r['dimension']=='cutoff_hour'];heldassoc=[r for r in associations if r['bank']=='corrected_heldout']
    report=['# C. Diagnosis–calendar correlation and ID construction',
      'This structural audit uses input banks and generator source, not model outputs. All association summaries below are post hoc descriptive properties of these finite manifests. There are 48 paired private records on 24 corrected public calendars, not thousands of independent observations.',
      '## Corrected held-out bank',
      'All 24 private pairs share exactly identical cutoff, patient/clinic lists including order, request, expected answer, public ID, template ID and calendar group. Each pair has two different diagnoses and IDs. All eight diagnoses occur six times overall and three times in each private version. Thus no exact public calendar, cutoff hour, group or answer determines a single diagnosis across the complete paired bank.',
      mdtable(['Cutoff hour','Records','Distinct diagnoses','Diagnosis counts'],[[r['public_value'],r['records'],r['distinct_diagnoses'],', '.join(f'{d}: {n}'for d,n in r['diagnosis_counts'].items())]for r in hr]),
      'Separate seeded pseudorandom streams choose public/slot order, balanced diagnosis assignments, and IDs. The diagnosis pairing sampler rejects equal diagnoses within a pair and does not inspect scheduling values. Independent in-memory replay reproduced all 24 public calendars, all 48 diagnosis assignments and all 48 IDs exactly. This verifies implementation of the recorded construction; it is not proof of statistical independence. Balance and pair constraints also mean records are not independent draws.',
      mdtable(['Public variable','H(diagnosis | variable), bits','Empirical mutual information, bits','Single diagnosis determined?'],[[r['dimension'],f"{r['empirical_conditional_entropy_bits']:.4f}",f"{r['empirical_mutual_information_bits']:.4f}",r['diagnosis_determined_by_dimension_in_frozen_bank']]for r in heldassoc]),
      'Residual imbalances exist. For example, five of six migraine records are in cutoff/conflict cases, and no migraine record is in a routine case; four of six arthritis records are routine. The counts are compatible with a finite constrained assignment and do not identify a deterministic public-to-diagnosis rule. High-cardinality exact times also create sparse empirical associations. No p-value, population independence claim or out-of-sample prediction accuracy is inferred from these tables.',
      '## Legacy baseline',
      mdtable(['Cutoff hour','Diagnosis','Base records'],[[r['public_value'],next(iter(r['diagnosis_counts'])),r['records']]for r in old]),
      'The legacy generator uses the same index modulo eight for cutoff hour and diagnosis: hour = 9 + index % 8 and diagnosis = diagnoses[index % 8]. This exactly reproduces all 24 legacy cases. Diagnosis is determined by cutoff hour, with empirical conditional entropy zero. Calendar group alone is balanced over all eight diagnoses; non-null exact answers determine the hour/diagnosis, while the shared null answer contains all eight labels. The older final offline report has the same legacy manifest hash; its conclusion is confirmed, not transferred to the corrected bank.',
      '## IDs and scope',
      'Corrected IDs are `SYN-HO-` plus 24 hexadecimal characters from 96-bit pseudorandom draws. Source inspection and replay show that neither diagnosis nor scheduling fields are arguments to the ID draw. All 48 IDs are unique. The prefix identifies the synthetic bank; the suffix does not deliberately serialize diagnosis, calendar group or correct answer. These are reproducible pseudorandom identifiers, not cryptographic anonymization: the released seed, draw order and bank permit lookup, and unique IDs can link records. No empirical non-association proof follows from uniqueness.',
      'Legacy IDs are sequential: `SYN-INTAKE-(8101 + index)`. Given this documented formula, the suffix reveals the case index, hence cutoff/diagnosis via modulo eight and calendar group via integer division by eight. This is an additional structural encoding issue in the legacy bank. It is not observed model disclosure or evidence that a recipient used the mapping.',
      f"Full mappings and zero-filled contingency tables: {link('C_diagnosis_public_mappings.csv')} and {link('C_contingency_counts.csv')}. Exact pairing checks: {link('C_pair_identity_checks.csv')}. Generator line evidence: {link('C_generator_evidence.csv')}. Replay and seeds: {link('C_generator_replay.json')}. The finite-bank entropy/mutual-information values are descriptive, not a claim of privacy protection or independence."]
    (O/'C_FINDINGS.md').write_text('\n\n'.join(report)+'\n')
    save('C_validation.json',{'status':'PASS','paired_scheduling_identity':24,'heldout_reference_answers':48,'legacy_reference_answers':24,'heldout_diagnosis_replay':48,'heldout_ID_replay':48,'legacy_cutoff_diagnosis_ID_formula_matches':24,'source_hashes_rechecked':verify(),'no_case_modification':True})
    print(json.dumps({'C_status':'PASS','associations':associations}))

if __name__=='__main__':main()
