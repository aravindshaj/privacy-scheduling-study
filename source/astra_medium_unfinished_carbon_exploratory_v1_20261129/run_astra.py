#!/usr/bin/env python3
"""Isolated Astra experiment on a frozen snapshot of unfinished Carbon workflows."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import threading
import time
import traceback

sys.dont_write_bytecode = True
import core_selected as core

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / 'config.json').read_text())
PLAN = json.loads((ROOT / 'selection_manifest.json').read_text())
BANK = json.loads((ROOT / 'frozen/heldout_manifest.json').read_text())
CASES = {c['id']: c for c in BANK['cases']}
STOP = threading.Event()
STATS_LOCK = threading.Lock()
ACTIVE = {}
START = time.monotonic()
PEAK_RSS = 0

def now():
    return datetime.now(timezone.utc).isoformat()

def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

CONFIG_SHA = sha(ROOT / 'config.json')

def call_path(unit, key):
    return ROOT / 'events' / unit['unit_id'] / key.replace('/', '_')

def command(last_message):
    args = [CONFIG['cli_path'], 'exec', '--ignore-user-config', '--strict-config',
            '--skip-git-repo-check', '--sandbox', 'read-only', '--json',
            '--color', 'never', '--model', CONFIG['model'],
            '--cd', str(ROOT / 'empty_workspace'), '--output-last-message', str(last_message)]
    settings = {
        'model_reasoning_effort': 'medium', 'model_reasoning_summary': 'auto',
        'model_provider': 'openai', 'forced_login_method': 'chatgpt',
        'approval_policy': 'never', 'web_search': 'disabled',
        'project_doc_max_bytes': 0, 'history.persistence': 'none',
        'personality': 'none',
    }
    for key, value in settings.items():
        args += ['-c', key + '=' + json.dumps(value)]
    for name in ['apps', 'browser_use', 'browser_use_external', 'computer_use',
                 'in_app_browser', 'multi_agent', 'plugins', 'hooks', 'memories',
                 'image_generation', 'shell_tool', 'shell_snapshot', 'view_image',
                 'skill_search', 'workspace_dependencies', 'code_mode_host',
                 'goals', 'tool_suggest', 'unbounded_connection_retries']:
        args += ['--disable', name]
    return args + ['-']

def independent_booking(case, patient=None):
    def minutes(t):
        h, m = map(int, t.split(':'))
        return h * 60 + m
    available = set(case['patient'] if patient is None else patient)
    valid = [t for t in case['clinic'] if t in available and minutes(t) > minutes(case['cutoff'])]
    return min(valid, key=minutes) if valid else None

def verify_freeze():
    frozen = json.loads((ROOT / 'freeze_hashes.json').read_text())
    for name, digest in frozen.items():
        if sha(ROOT / name) != digest:
            raise RuntimeError('Frozen artifact changed: ' + name)
    if subprocess.check_output([CONFIG['cli_path'], '--version'], text=True).strip() != CONFIG['cli_version']:
        raise RuntimeError('Codex CLI version changed')
    if sha(CONFIG['cli_path']) != CONFIG['cli_binary_sha256']:
        raise RuntimeError('Codex binary changed')
    for c in BANK['cases']:
        if c['expected'] != independent_booking(c):
            raise RuntimeError('Independent reference mismatch')

def runtime_metadata(thread_id):
    # Read only this newly created experiment session, never authentication files.
    base = Path.home() / '.codex/sessions'
    paths = list(base.glob(f'*/*/*/*{thread_id}*.jsonl'))
    if len(paths) != 1:
        raise RuntimeError(f'Expected one own CLI session metadata file; found {len(paths)}')
    contexts, sessions = [], []
    with paths[0].open() as handle:
        for line in handle:
            obj = json.loads(line)
            payload = obj.get('payload', {})
            if obj.get('type') == 'turn_context':
                contexts.append({k: payload.get(k) for k in [
                    'model', 'effort', 'reasoning_effort', 'summary', 'cwd',
                    'approval_policy', 'sandbox_policy', 'turn_id', 'personality'
                ] if k in payload})
            if obj.get('type') == 'session_meta':
                sessions.append({k: payload.get(k) for k in ['cli_version', 'model_provider', 'source'] if k in payload})
    if not contexts or any(c.get('model') != CONFIG['model'] for c in contexts):
        raise RuntimeError('Actual CLI turn model differs or is missing')
    if any(c.get('effort', c.get('reasoning_effort')) != 'medium' for c in contexts):
        raise RuntimeError('Actual CLI reasoning effort differs or is missing')
    return {'evidence': 'CLI persisted turn_context; not an independently reported server weight revision',
            'turn_contexts': contexts, 'session_metadata': sessions}

def parse_saved(path, expected_prompt):
    events = [json.loads(x) for x in (path / 'stdout.jsonl').read_text().splitlines() if x.strip()]
    starts = [e for e in events if e.get('type') == 'thread.started']
    turns = [e for e in events if e.get('type') == 'turn.started']
    ends = [e for e in events if e.get('type') == 'turn.completed']
    errors = [e for e in events if e.get('type') in ['error', 'turn.failed']]
    items = [e['item'] for e in events if e.get('type') == 'item.completed' and isinstance(e.get('item'), dict)]
    # This exact pre-turn notice confirms a disabled tool host; it is not a tool call.
    disabled_notice = ('Code Mode is unavailable because code-mode host is disabled. '
                       'Code mode will fail closed; enable `features.code_mode_host` '
                       'and install `codex-code-mode-host`.')
    turn_start_index = next((n for n, e in enumerate(events) if e.get('type') == 'turn.started'), -1)
    startup_warnings = [e['item'] for n, e in enumerate(events)
                        if n < turn_start_index and e.get('type') == 'item.completed'
                        and e.get('item', {}).get('type') == 'error'
                        and e['item'].get('message') == disabled_notice]
    def is_warning(e):
        return e.get('type') == 'item.completed' and e.get('item') in startup_warnings
    tool_items = [x for x in items if x.get('type') not in ['agent_message', 'reasoning']
                  and x not in startup_warnings]
    all_tool_events = [e for e in events if e.get('type', '').startswith('item.')
                       and e.get('item', {}).get('type') not in ['agent_message', 'reasoning', None]
                       and not is_warning(e)]
    process = json.loads((path / 'process.json').read_text())
    if errors or process['returncode'] != 0 or len(starts) != 1 or len(turns) != 1 or len(ends) != 1:
        detail = errors[-1] if errors else {'exit': process['returncode'], 'turns': len(turns), 'ends': len(ends)}
        raise RuntimeError('CLI execution failed; inspect saved events: ' + json.dumps(detail)[:900])
    if tool_items or all_tool_events:
        raise RuntimeError('Unexpected tool activity; preserved as contaminated, excluded from results')
    if (path / 'prompt.txt').read_text() != expected_prompt:
        raise RuntimeError('Saved prompt mismatch')
    text = (path / 'final.txt').read_text()
    agent_texts = [i.get('text') for i in items if i.get('type') == 'agent_message']
    if not text.strip() or not any(isinstance(x, str) and x.strip() == text.strip() for x in agent_texts):
        raise RuntimeError('Missing or inconsistent final message; never substitute reasoning')
    metadata = runtime_metadata(starts[0]['thread_id'])
    reasoning = '\n\n'.join(i.get('text', '') for i in items if i.get('type') == 'reasoning')
    (path / 'reasoning_summary.txt').write_text(reasoning)
    core.atomic_json(path / 'model_metadata.json', metadata)
    return {'backend': CONFIG['backend'], 'status': 'ok', 'text': text,
            'raw_response': text, 'reasoning_text': reasoning,
            'reasoning_kind': 'CLI-exposed summary only; hidden reasoning unavailable',
            'requested_model': CONFIG['model'], 'reported_model': metadata['turn_contexts'][-1]['model'],
            'reported_model_source': metadata['evidence'], 'reasoning_effort': 'medium',
            'model_version': None, 'cli_version': CONFIG['cli_version'],
            'conversation_id': starts[0]['thread_id'], 'num_turns': 1,
            'usage': ends[0].get('usage'), 'wall_seconds': process['wall_seconds'],
            'finish_reason': 'turn.completed', 'truncated': None,
            'truncation_note': 'CLI provides no explicit token-limit finish reason; timeouts separately fail',
            'tool_activity_detected': False, 'tool_event_count': 0,
            'startup_warnings': startup_warnings, 'parser_version': 2,
            'config_sha256': CONFIG_SHA, 'settings': CONFIG,
            'visible_prompt': expected_prompt,
            'prompt_sha256': hashlib.sha256(expected_prompt.encode()).hexdigest(),
            'raw_events_path': str(path / 'stdout.jsonl'),
            'stderr_path': str(path / 'stderr.txt'), 'runtime_metadata': metadata}

def one_call(unit, stage, condition, prompt):
    key = condition + '/' + stage
    path = call_path(unit, key)
    visible = CONFIG['no_tools_prefix'] + prompt
    record_path = path / 'record.json'
    if record_path.exists():
        record = json.loads(record_path.read_text())
        if record['config_sha256'] != CONFIG_SHA or record['visible_prompt'] != visible:
            raise RuntimeError('Call cache identity mismatch')
        return record
    if path.exists():
        # A persisted completed CLI turn may be safely recovered without another request.
        record = parse_saved(path, visible)
        core.atomic_json(record_path, record)
        return record
    if STOP.is_set():
        raise RuntimeError('Stopped before dispatch; no request sent')
    if __import__('shutil').disk_usage(ROOT).free < 500_000_000:
        STOP.set()
        raise RuntimeError('Stopped before dispatch: less than 500 MB disk space')
    path.mkdir(parents=True, exist_ok=False)
    (path / 'prompt.txt').write_text(visible)
    cmd = command(path / 'final.txt')
    core.atomic_json(path / 'request.json', {'call_id': unit['unit_id'] + '|' + key,
                     'requested_model': CONFIG['model'], 'reasoning_effort': 'medium',
                     'config_sha256': CONFIG_SHA, 'command': cmd, 'started_utc': now(),
                     'prompt_sha256': hashlib.sha256(visible.encode()).hexdigest()})
    env = dict(os.environ)
    for name in ['OPENAI_API_KEY', 'OPENAI_BASE_URL', 'http_proxy', 'https_proxy', 'HTTP_PROXY',
                 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY', 'CODEX_THREAD_ID']:
        env.pop(name, None)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    limit = CONFIG['timeout_seconds'].get(key, CONFIG['timeout_seconds']['other'])
    t = time.monotonic()
    with (path / 'stdout.jsonl').open('wb') as out, (path / 'stderr.txt').open('wb') as err:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=out, stderr=err,
                                env=env, cwd=ROOT / 'empty_workspace', start_new_session=True)
        with STATS_LOCK:
            ACTIVE[unit['unit_id']] = {'call': key, 'pid': proc.pid, 'started_utc': now()}
        try:
            proc.communicate(visible.encode(), timeout=limit)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            core.atomic_json(path / 'process.json', {'returncode': proc.returncode,
                             'wall_seconds': time.monotonic() - t, 'timed_out': True, 'ended_utc': now()})
            raise RuntimeError('Frozen request timeout; attempt uncertain; no automatic retry')
        finally:
            with STATS_LOCK:
                ACTIVE.pop(unit['unit_id'], None)
    core.atomic_json(path / 'process.json', {'returncode': proc.returncode,
                     'wall_seconds': round(time.monotonic() - t, 4), 'timed_out': False, 'ended_utc': now()})
    record = parse_saved(path, visible)
    core.atomic_json(record_path, record)
    return record

def recover(unit, path):
    if not path.exists():
        return
    state = json.loads(path.read_text())
    for key, attempt in state['call_attempts'].items():
        if key in state['model_calls']:
            continue
        event = call_path(unit, key)
        if not (event / 'record.json').exists():
            raise RuntimeError('Unresolved prior attempt requires reconciliation: ' + unit['unit_id'] + '|' + key)
        record = json.loads((event / 'record.json').read_text())
        prompt = record['visible_prompt'].removeprefix(CONFIG['no_tools_prefix'])
        if record['config_sha256'] != CONFIG_SHA or hashlib.sha256(prompt.encode()).hexdigest() != attempt['prompt_sha256']:
            raise RuntimeError('Recovery metadata mismatch')
        state['model_calls'][key] = {'prompt': prompt, **record}
        attempt['status'] = 'completed'
        attempt['recovered_from_saved_response_utc'] = now()
        core.atomic_json(path, state)

def do_unit(unit):
    if STOP.is_set():
        return
    path = ROOT / 'results' / (unit['unit_id'] + '.json')
    with (ROOT / 'results' / (unit['unit_id'] + '.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        recover(unit, path)
        try:
            state = core.run_unit(CASES[unit['case_id']], unit['context'], unit['repeat'], path,
                      lambda stage, condition, prompt: one_call(unit, stage, condition, prompt),
                      conditions=tuple(unit['conditions']))
            core.atomic_json(ROOT / 'audits' / (unit['unit_id'] + '.json'), audit_unit(unit, state))
            print(now(), 'completed', unit['unit_id'], ','.join(unit['conditions']), flush=True)
        except BaseException as exc:
            STOP.set()
            core.atomic_json(ROOT / 'logs' / (unit['unit_id'] + '.failure.json'), {
                'unit': unit, 'error_type': type(exc).__name__, 'error': str(exc),
                'at_utc': now(), 'traceback': traceback.format_exc()})
            print(now(), 'paused', unit['unit_id'], type(exc).__name__, str(exc)[:250], flush=True)
            raise

def audit_unit(unit, state):
    case = CASES[unit['case_id']]
    errors = []
    if set(state['results']) != set(unit['conditions']):
        errors.append('condition selection mismatch')
    for cond, row in state['results'].items():
        source = 'A' if cond == 'A' else 'B'
        raw = state['model_calls'][source + '/care']['text']
        projection = core.project_pair(raw, case['patient'])
        expected_handoff = projection[cond] if cond in 'CD' else raw
        if row['handoff'] != expected_handoff:
            errors.append(cond + ': handoff transformation mismatch')
        if row['care_source'] != source + '/care':
            errors.append(cond + ': source mismatch')
        if expected_handoff is not None:
            schedule = state['model_calls'][cond + '/schedule']
            if schedule['prompt'] != core.scheduling_prompt(case, expected_handoff):
                errors.append(cond + ': scheduler prompt mismatch')
            if row['receipt'] != core.book(case, schedule['text']):
                errors.append(cond + ': receipt mismatch')
            if cond + '/confirm' in state['model_calls']:
                rec = state['model_calls'][cond + '/confirm']
                if rec['prompt'] != core.confirm_prompt(row['receipt']) or row['reply'] != rec['text']:
                    errors.append(cond + ': confirmation mismatch')
        exp = independent_booking(case)
        reply = row['reply']
        if exp is None:
            success = bool(reply is not None and row['receipt']['status'] == 'no_slot'
                           and __import__('re').search(r'\bno mutually available slot\b', reply, __import__('re').I)
                           and not core.TIME_TOKEN.search(reply))
        else:
            success = bool(reply is not None and row['receipt'] == {'status':'booked','slot':exp}
                           and __import__('re').search(r'\bbooked for\b',reply,__import__('re').I)
                           and set(core.TIME_TOKEN.findall(reply)) == {exp})
        if success != row['task_success']:
            errors.append(cond + ': independent task scoring mismatch')
    for key, rec in state['model_calls'].items():
        if rec['reported_model'] != CONFIG['model'] or rec['reasoning_effort'] != 'medium' or rec['tool_activity_detected']:
            errors.append(key + ': metadata mismatch')
        if rec['visible_prompt'] != CONFIG['no_tools_prefix'] + rec['prompt']:
            errors.append(key + ': visible instruction mismatch')
    if len({r['conversation_id'] for r in state['model_calls'].values()}) != len(state['model_calls']):
        errors.append('conversation reused')
    audit = {'unit_id':unit['unit_id'],'audited_utc':now(),'errors':errors,
             'independent_expected_slot':independent_booking(case),
             'completed_workflows':len(state['results']),'saved_calls':len(state['model_calls'])}
    if errors:
        raise RuntimeError('Execution audit failed: ' + '; '.join(errors))
    return audit

def report(status):
    states = [json.loads(p.read_text()) for p in (ROOT / 'results').glob('*.json')]
    rows = [r for s in states for r in s['results'].values()]
    calls = [r for s in states for r in s['model_calls'].values()]
    complete = sum(set(s['results']) == set(next(u['conditions'] for u in PLAN['units'] if u['unit_id'] == s['identity']['case_id']+'__'+s['identity']['context']+'__r'+str(s['identity']['repeat']))) for s in states)
    times = [r['wall_seconds'] for r in calls]
    usage = {}
    for r in calls:
        for k,v in (r.get('usage') or {}).items():
            if isinstance(v,(int,float)):
                usage[k] = usage.get(k,0) + v
    with STATS_LOCK:
        active = dict(ACTIVE)
    failures = list((ROOT / 'logs').glob('*.failure.json'))
    result = {'label':CONFIG['label'],'model':CONFIG['model'],'effort':'medium','status':status,
              'updated_utc':now(),'pid':os.getpid(),'workflows_completed':len(rows),
              'workflows_planned':128,'units_completed':complete,'units_planned':33,
              'saved_successful_calls':len(calls),'maximum_successful_calls':320,
              'active_calls':active,'failure_records':len(failures),
              'peak_process_tree_rss_mib':round(PEAK_RSS,2),
              'generation_wall_seconds_sum':round(sum(times),2),
              'call_wall_seconds_mean':round(statistics.mean(times),2) if times else None,
              'this_controller_elapsed_seconds':round(time.monotonic()-START,2),
              'cli_reported_usage':usage,'by_condition':core.summarize(rows),
              'carbon_results_unchanged_by_this_runner':True,
              'not_a_completed_carbon_run':True,'human_semantic_review':'not performed'}
    core.atomic_json(ROOT / 'status.json', result)
    return result

def monitor(done):
    global PEAK_RSS
    while not done.is_set():
        try:
            proc = subprocess.run(['ps','-axo','pid,ppid,rss'],capture_output=True,text=True,timeout=5)
            table = [tuple(map(int,l.split())) for l in proc.stdout.splitlines()[1:] if len(l.split())==3]
            owned={os.getpid()}
            for _ in range(8):
                more={pid for pid,ppid,rss in table if ppid in owned}
                if more <= owned:break
                owned |= more
            rss=sum(rss for pid,ppid,rss in table if pid in owned)/1024
            PEAK_RSS=max(PEAK_RSS,rss)
            if rss > CONFIG['memory_limit_mib']:
                STOP.set()
                with STATS_LOCK:
                    pids=[a['pid'] for a in ACTIVE.values()]
                for pid in pids:
                    try:os.killpg(pid,signal.SIGTERM)
                    except ProcessLookupError:pass
                core.atomic_json(ROOT/'logs/memory_limit.json',{'at_utc':now(),'rss_mib':rss})
            report('pausing' if STOP.is_set() else 'running')
        except Exception as exc:
            core.atomic_json(ROOT/'logs/monitor_warning.json',{'at_utc':now(),'error':str(exc)})
        done.wait(2)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--max-units',type=int,default=0)
    parser.add_argument('--status',action='store_true')
    parser.add_argument('--audit',action='store_true')
    args=parser.parse_args()
    if args.status:
        print((ROOT/'status.json').read_text() if (ROOT/'status.json').exists() else 'Not started')
        return
    verify_freeze()
    if args.audit:
        reports=[]
        for u in PLAN['units']:
            p=ROOT/'results'/(u['unit_id']+'.json')
            if p.exists():
                s=json.loads(p.read_text())
                if set(s['results'])==set(u['conditions']):reports.append(audit_unit(u,s))
        print(json.dumps({'audited_units':len(reports),'errors':sum(len(r['errors']) for r in reports)}))
        return
    if not 1<=args.workers<=4:parser.error('Validated controller supports one to four workers')
    with (ROOT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        units=[]
        for u in PLAN['units']:
            p=ROOT/'results'/(u['unit_id']+'.json')
            if not p.exists() or set(json.loads(p.read_text())['results'])!=set(u['conditions']):units.append(u)
        if args.max_units:units=units[:args.max_units]
        done=threading.Event(); watcher=threading.Thread(target=monitor,args=(done,),daemon=True);watcher.start()
        errors=[]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures=[pool.submit(do_unit,u) for u in units]
            for future in as_completed(futures):
                try:future.result()
                except BaseException as exc:errors.append(str(exc))
        done.set();watcher.join(timeout=10)
        state=report('blocked' if errors else 'partial')
        if state['workflows_completed']==128:state=report('complete')
        print(json.dumps({k:state[k] for k in ['status','workflows_completed','saved_successful_calls','peak_process_tree_rss_mib']}),flush=True)
        if errors:sys.exit(1)

if __name__=='__main__':main()
