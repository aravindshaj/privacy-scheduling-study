"""Offline replay of the released evidence, with no model or network calls.

Publication redacts machine/account identifiers. This wrapper materializes copies
under a fresh output directory and constructs hash inventories for those public
copies. Original source hashes remain in provenance/source_to_release.jsonl.
The frozen scientific core and original analysis calculations are not changed.
"""
from pathlib import Path
import argparse, csv, gzip, hashlib, json, shutil, subprocess, sys, time
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
TOKEN='__STUDY_ROOT__'
MAIN='main_study_analysis_v1_20261129'
ABC='supplementary_ABC_v1_20261129'
AUDIT='final_execution_audit_v1_20261129'

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def write(p,x):Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
def records(p):return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
def materialize(out):
    out.mkdir(parents=True,exist_ok=False)
    with gzip.open(ROOT/'data/evidence.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line);relative=Path(r['path'])
            assert not relative.is_absolute() and '..' not in relative.parts
            assert hashlib.sha256(r['content'].encode()).hexdigest()==r['sha256']
            p=out/relative;p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(r['content'].replace(TOKEN,str(out)),encoding='utf-8')
    # Inventory hashes cover the materialized release, not the private originals.
    entries=[{'path':str(p),'sha256':digest(p)} for p in sorted(out.rglob('*')) if p.is_file()]
    inventory=out/AUDIT/'file_inventory.jsonl'
    inventory.write_text(''.join(json.dumps(x)+'\n' for x in entries))
    return len(entries)

def run(out,folder,script):
    print('Running',folder,script,flush=True)
    subprocess.run([sys.executable,'-B',str(out/folder/script)],cwd=out,check=True)

def canonical_csv(p,out):
    text=p.read_text().replace(str(out),TOKEN)
    return list(csv.DictReader(text.splitlines()))

def compare(out,folder,released,filenames):
    checks=[]
    for name in filenames:
        p=out/folder/name;q=ROOT/'results'/released/name
        actual=canonical_csv(p,out);expected=list(csv.DictReader(q.open()))
        assert actual==expected, f'Reproduction mismatch: {released}/{name}'
        checks.append({'table':released+'/'+name,'rows':len(actual),'exact_rows_match':True})
    return checks

def main():
    start=time.monotonic()
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=ROOT/'outputs/reproduction')
    ap.add_argument('--main-only',action='store_true')
    args=ap.parse_args();out=args.out.resolve()
    assert out!=ROOT and out not in ROOT.parents, 'Use a separate output directory'
    subprocess.run([sys.executable,'-B',str(ROOT/'analysis/verify_release.py')],check=True)
    n=materialize(out)
    run(out,MAIN,'analyze.py')
    run(out,MAIN,'verify_and_supplement.py')
    main_tables=['completion_and_outcomes.csv','rates_and_intervals.csv','condition_contrasts.csv',
      'context_contrasts.csv','private_variant_contrasts.csv','cross_model_contrasts.csv',
      'common_cohort_rates.csv','unique_call_resources.csv','reported_usage_by_field.csv',
      'reference_calendars.csv','C_D_message_summary.csv']
    checks=compare(out,MAIN,'main',main_tables)
    if not args.main_only:
        # Explicitly rebuild only publication-copy hashes after paths were relocated.
        snap=read(out/ABC/'INPUT_SNAPSHOT.json')
        for p,v in snap['files'].items():
            if Path(p).name=='output_hashes.json':
                write(Path(p),{'algorithm':'sha256','files':{str(f):digest(f) for f in (out/MAIN).iterdir() if f.is_file() and f.name!='output_hashes.json'}})
            assert Path(p).is_file(),p
            v['sha256']=digest(p);v['bytes']=Path(p).stat().st_size
        snap['publication_note']='Hashes reference materialized sanitized release copies; original source hashes are retained separately.'
        write(out/ABC/'INPUT_SNAPSHOT.json',snap)
        for script in ['A_handoff_sufficiency.py','B_potential_channel.py','C_diagnosis_calendar.py']:
            run(out,ABC,script)
        checks+=compare(out,ABC,'supplementary',['A_summary.csv','A_C_D_summary.csv',
          'B_counts_per_public_calendar.csv','B_counts_per_private_record.csv','B_group_summary.csv',
          'C_diagnosis_balance.csv','C_contingency_counts.csv','C_pair_identity_checks.csv'])
    subprocess.run([sys.executable,'-B',str(ROOT/'analysis/review_summary.py'),'--out',str(out/'review_recomputed.json')],check=True)
    report={'status':'PASS','elapsed_seconds':round(time.monotonic()-start,3),'materialized_evidence_files':n,'tables':checks,
      'model_calls':0,'public_hash_rebasing':'Explicit; source and release checksums remain separate.',
      'scope':'Original main calculations and supplementary A/B/C replayed; review comparisons independently checked from saved labels.'}
    write(out/'REPRODUCTION_VALIDATION.json',report)
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
