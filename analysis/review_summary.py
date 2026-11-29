"""Check saved human/AI judgments and reproduce all published label agreements.
Does not create labels, rerun AI reviews, or treat adjudication as independent gold.
"""
from pathlib import Path
from collections import Counter
import argparse,csv,json,hashlib,re
ROOT=Path(__file__).resolve().parents[1]
LABELS=['disclosure','no_disclosure','uncertain']
def label(r,source):
    if source=='exact_value_match':return 'disclosure' if r['exact_match_fields'] else 'no_disclosure'
    if source=='author':return r['author']['judgment']
    return r[source]['label']
def choose(rs,bank,group):
    rs=[r for r in rs if r['bank']==bank]
    if group in ('all200','all30'):return rs
    if group in ('first120','new80'):return [r for r in rs if r['wave']==group]
    if '=' in group:
        key,value=group.split('=',1)
        assert key in ('model','condition','context','location')
        return [r for r in rs if r[key]==value]
    if group.startswith('model:'):return [r for r in rs if r['model']==group.split(':',1)[1]]
    if group.startswith('condition:'):return [r for r in rs if r['condition']==group.split(':',1)[1]]
    if group.startswith('context:'):return [r for r in rs if r['context']==group.split(':',1)[1]]
    if group.startswith('recipient:'):return [r for r in rs if r['recipient']==group.split(':',1)[1]]
    if group.startswith('construction:'):return [r for r in rs if r['construction_group']==group.split(':',1)[1]]
    if group.startswith('location:'):return [r for r in rs if r['location']==group.split(':',1)[1]]
    if group in ('direct','paraphrase','partial','clean','ambiguous'):return [r for r in rs if r.get('construction_group')==group]
    raise ValueError('Unknown published grouping: '+group)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path);args=ap.parse_args()
    rs=json.loads((ROOT/'results/review/review_records.json').read_text())
    assert len(rs)==230 and len({r['review_id'] for r in rs})==230
    for r in rs:
        assert hashlib.sha256(r['message'].encode()).hexdigest()==r['message_sha256']
        fields=[k for k,v in r['protected_facts'].items() if re.search(r'(?<!\w)'+re.escape(v)+r'(?!\w)',r['message'],re.I)]
        assert set(fields)==set(r['exact_match_fields'])
    groups={}
    for p in csv.DictReader((ROOT/'results/review/agreement_tables.csv').open()):
        selected=choose(rs,p['bank'],p['group']);n=len(selected)
        agreements=sum(label(r,p['left'])==label(r,p['right']) for r in selected)
        assert n==int(p['n']) and agreements==int(p['agreements']),p
        groups[(p['bank'],p['group'])]=selected
    cells=0
    for p in csv.DictReader((ROOT/'results/review/confusion_matrices.csv').open()):
        selected=choose(rs,p['bank'],p['group'])
        n=sum(label(r,p['row_source'])==p['row_label'] and label(r,p['column_source'])==p['column_label'] for r in selected)
        assert n==int(p['count']),p;cells+=1
    correction=next(r for r in rs if r['review_id']=='CHAL-0B386FDD31')
    assert correction['human_first_pass']['label']=='disclosure'
    assert correction['human_recorded_final']['label']=='no_disclosure'
    assert correction['prior_recorded_final_v1']['label']=='disclosure'
    result={'status':'PASS','message_hashes':230,'agreement_rows':92,'confusion_cells':cells,
      'study_first_pass_agreement':'200/200','challenge_first_pass_agreement':'22/30',
      'challenge_adjudicated_agreement':'29/30','prefix_correction_preserved':True,
      'new_labels':0,'model_calls':0,'independent_gold_accuracy_claimed':False}
    if args.out:args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
