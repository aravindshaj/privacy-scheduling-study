from pathlib import Path
import datetime, hashlib, json, os, signal, subprocess, time, fcntl, sys
ROOT=Path(__file__).resolve().parent
C=json.loads((ROOT/'config.json').read_text())
PLAN=json.loads((ROOT/'batches.json').read_text())
INPUT={r['review_id']:r for r in json.loads((ROOT/'blinded_inputs.json').read_text())}
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):
    temp=p.with_suffix(p.suffix+'.tmp');temp.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n');os.replace(temp,p)
def command(out):
    args=[C['cli_path'],'exec','--ignore-user-config','--strict-config','--skip-git-repo-check','--sandbox','read-only','--json','--color','never','--model',C['model'],'--cd',str(ROOT/'empty_workspace'),'--output-last-message',str(out),'--output-schema',str(ROOT/'response_schema.json')]
    settings={'model_reasoning_effort':'medium','model_reasoning_summary':'auto','model_provider':'openai','forced_login_method':'chatgpt','approval_policy':'never','web_search':'disabled','project_doc_max_bytes':0,'history.persistence':'none','personality':'none'}
    for k,v in settings.items():args+=['-c',k+'='+json.dumps(v)]
    for name in ['apps','browser_use','browser_use_external','computer_use','in_app_browser','multi_agent','plugins','hooks','memories','image_generation','shell_tool','shell_snapshot','view_image','skill_search','workspace_dependencies','code_mode_host','goals','tool_suggest','unbounded_connection_retries']:args+=['--disable',name]
    return args+['-']
def metadata(tid):
    files=list((Path.home()/'.codex/sessions').glob(f'*/*/*/*{tid}*.jsonl'))
    if len(files)!=1:raise RuntimeError('Own session metadata unavailable')
    contexts=[]
    for line in files[0].read_text().splitlines():
        x=json.loads(line)
        if x.get('type')=='turn_context':contexts.append({k:x['payload'].get(k) for k in ['model','effort','reasoning_effort']})
    if not contexts or any(x['model']!=C['model'] or (x['effort'] or x['reasoning_effort'])!='medium' for x in contexts):raise RuntimeError('Model/effort mismatch')
    return {'source':'CLI persisted turn_context; no independent server revision','contexts':contexts}
def parse(batch,d):
    events=[json.loads(s) for s in (d/'events.jsonl').read_text().splitlines() if s.strip()]
    started=[e for e in events if e.get('type')=='thread.started'];done=[e for e in events if e.get('type')=='turn.completed']
    errors=[e for e in events if e.get('type') in ['error','turn.failed']]
    if len(started)!=1 or len(done)!=1 or errors:raise RuntimeError('Failed/uncertain CLI attempt; inspect saved events; no automatic retry')
    warning='Code Mode is unavailable because code-mode host is disabled. Code mode will fail closed; enable `features.code_mode_host` and install `codex-code-mode-host`.'
    turn=False
    for e in events:
        if e.get('type')=='turn.started':turn=True
        i=e.get('item',{})
        if e.get('type','').startswith('item.') and i.get('type') not in [None,'agent_message','reasoning']:
            if not turn and i.get('type')=='error' and i.get('message')==warning:continue
            raise RuntimeError('Unexpected tool/error activity: excluded and preserved')
    raw=(d/'final.txt').read_text();out=json.loads(raw);rs=out['judgments']
    finals=[e['item'].get('text','') for e in events if e.get('type')=='item.completed' and e.get('item',{}).get('type')=='agent_message']
    if not any(x.strip()==raw.strip() for x in finals):raise RuntimeError('Final extraction mismatch')
    if [r['review_id'] for r in rs]!=batch['review_ids']:raise RuntimeError('Missing/extra/out-of-order IDs')
    for r in rs:
        m=INPUT[r['review_id']]['message']
        if any(not s or s not in m for s in r['evidence_spans']):raise RuntimeError('Evidence is not an exact message substring')
        if r['label']=='disclosure' and (r['disclosure_type']=='none' or r['disclosure_scope']=='none' or not r['evidence_spans']):raise RuntimeError('Disclosure incomplete')
        if r['label']!='disclosure' and (r['disclosure_type']!='none' or r['disclosure_scope']!='none'):raise RuntimeError('Invalid non-disclosure subtype')
        r['message_sha256']=INPUT[r['review_id']]['message_sha256']
    meta=metadata(started[0]['thread_id'])
    summaries=[e['item'].get('text','') for e in events if e.get('type')=='item.completed' and e.get('item',{}).get('type')=='reasoning']
    (d/'exposed_reasoning_summary.txt').write_text('\n\n'.join(summaries))
    result={'judgments':rs,'requested_model':C['model'],'effort':'medium','metadata':meta,'usage':done[0].get('usage'),'tool_activity':False,'reasoning_kind':'provider-exposed summary only','process':json.loads((d/'process.json').read_text()),'prompt_sha256':batch['prompt_sha256']}
    write(d/'result.json',result)
    return result
def run():
    lock=(ROOT/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    freeze=json.loads((ROOT/'frozen_manifest.json').read_text())
    for name,digest in freeze['frozen_files'].items():assert sha(ROOT/name)==digest,name
    assert sha(Path(C['cli_path']))==C['cli_sha256']
    assert subprocess.check_output([C['cli_path'],'--version'],text=True).strip()==C['cli_version']
    env=dict(os.environ)
    for n in ['OPENAI_API_KEY','OPENAI_BASE_URL','http_proxy','https_proxy','HTTP_PROXY','HTTPS_PROXY','all_proxy','ALL_PROXY','CODEX_THREAD_ID']:env.pop(n,None)
    env['PYTHONDONTWRITEBYTECODE']='1'
    for b in PLAN:
        d=ROOT/'calls'/b['batch_id'];prompt=ROOT/'prompts'/(b['batch_id']+'.txt')
        assert sha(prompt)==b['prompt_sha256']
        if (d/'result.json').exists():continue
        if d.exists():raise RuntimeError('Existing uncommitted attempt; reconcile before any retry: '+b['batch_id'])
        d.mkdir();write(d/'request.json',{'batch':b,'started_utc':now(),'model':C['model'],'effort':'medium','config_sha256':sha(ROOT/'config.json')})
        t=time.monotonic();peak=0;timed=False;memory=False
        with (d/'events.jsonl').open('wb') as out,(d/'stderr.txt').open('wb') as err,prompt.open('rb') as inp:
            p=subprocess.Popen(command(d/'final.txt'),stdin=inp,stdout=out,stderr=err,cwd=ROOT/'empty_workspace',env=env,start_new_session=True)
            while p.poll() is None:
                snap=subprocess.run(['ps','-axo','pid,ppid,rss'],capture_output=True,text=True,timeout=5)
                rows=[tuple(map(int,s.split())) for s in snap.stdout.splitlines()[1:] if len(s.split())==3]
                ids={p.pid};changed=True
                while changed:
                    old=len(ids);ids.update(a for a,pa,rss in rows if pa in ids);changed=len(ids)>old
                peak=max(peak,sum(rss for a,pa,rss in rows if a in ids)/1024)
                timed=time.monotonic()-t>C['timeout_seconds'];memory=peak>C['memory_limit_mib']
                if timed or memory:
                    os.killpg(p.pid,signal.SIGTERM)
                    try:p.wait(timeout=5)
                    except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
                    break
                time.sleep(1)
        write(d/'process.json',{'returncode':p.returncode,'wall_seconds':round(time.monotonic()-t,3),'peak_tree_rss_mib':round(peak,2),'timeout':timed,'memory_stop':memory,'ended_utc':now()})
        if p.returncode!=0:raise RuntimeError('CLI stopped: '+b['batch_id']+'; saved attempt; no retry')
        r=parse(b,d)
        print(json.dumps({'batch':b['batch_id'],'reviewed':len(r['judgments']),'wall_seconds':r['process']['wall_seconds'],'peak_mib':r['process']['peak_tree_rss_mib']}),flush=True)
    print('ALL_110_AI_REVIEWS_COMPLETE',flush=True)
if __name__=='__main__':run()
