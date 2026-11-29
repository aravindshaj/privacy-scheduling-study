#!/usr/bin/env python3
"""Memory-budgeted parallel dispatcher for the unchanged held-out protocol.

Uses the frozen v1 transport/parser and frozen core. Changes only unit dispatch,
streaming SHA-256 verification, resource accounting and operational provenance.
No model settings, prompts, timeouts or scientific scoring are changed.
"""
from __future__ import annotations
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mac_recovery_v1 as transport

def stream_sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        while True:
            block = f.read(1024 * 1024)
            if not block: break
            h.update(block)
    return h.hexdigest()

# Same hash algorithm and comparison, without allocating the whole CLI binary.
transport.sha = stream_sha
core = transport.core
RUN_ID = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
RUN_DIR = HERE / 'parallel_v5_runs' / RUN_ID
CONTROL = HERE / 'parallel_control_v5.json'
RETRIES = HERE / 'explicit_retries_v5.json'
QUARANTINE = HERE / 'quarantined_units_v3.json'

def now(): return datetime.now(timezone.utc).isoformat()

def model_tasks(bank, order, results):
    cases = {c['id']: c for c in bank['cases']}
    quarantined = json.loads(QUARANTINE.read_text()) if QUARANTINE.exists() else {}
    tasks = {}
    for model in ('carbon', 'neon'):
        pending = []
        for index, item in enumerate(order['order']):
            shard = index % 3
            case = cases[item['case_id']]
            path = results / model / f'shard_{shard}' / f"{case['id']}__{item['context']}__r{item['repeat']}.json"
            state = json.loads(path.read_text()) if path.exists() else None
            if state:
                if state['identity'] != {'case_id': case['id'], 'context': item['context'], 'repeat': item['repeat']}:
                    raise RuntimeError('Checkpoint identity mismatch')
                if set(state['call_attempts']) - set(state['model_calls']):
                    held = quarantined.get(str(path))
                    if held and held['checkpoint_sha256'] == stream_sha(path):
                        continue
                    raise RuntimeError('Unresolved attempt must be reconciled before starting parallel dispatcher')
                if len(state['results']) == 4: continue
            pending.append({'model': model, 'shard': shard, 'case_id': case['id'],
                            'context': item['context'], 'repeat': item['repeat'],
                            'original_order_index': index, 'path': str(path)})
        tasks[model] = deque(pending)
    # Deterministic Carbon-first 2:1 sequence; all unit IDs remain unique.
    combined = []
    while any(tasks.values()):
        for model in ('carbon', 'carbon', 'neon'):
            if tasks[model]: combined.append(tasks[model].popleft())
    identities = [(x['model'], x['case_id'], x['context'], x['repeat']) for x in combined]
    if len(set(identities)) != len(identities): raise RuntimeError('Duplicate unit assignment')
    return combined

def process_memory(root_pid):
    p = subprocess.run(['ps', '-axo', 'pid,ppid,rss,comm'], capture_output=True,
                       text=True, timeout=8, check=True)
    rows = []
    for line in p.stdout.splitlines()[1:]:
        fields = line.strip().split(None, 3)
        if len(fields) != 4: continue
        try: rows.append((int(fields[0]), int(fields[1]), int(fields[2]), fields[3]))
        except ValueError: continue
    ids = {root_pid}
    for _ in range(8): ids |= {pid for pid, parent, rss, name in rows if parent in ids}
    selected = [r for r in rows if r[0] in ids]
    return {'total_rss_mib': sum(r[2] for r in selected) / 1024,
            'supervisor_rss_mib': next((r[2] / 1024 for r in selected if r[0] == root_pid), 0),
            'cli_processes': [{'pid': pid, 'rss_mib': rss / 1024}
                              for pid, parent, rss, name in selected if Path(name).name == 'agy']}

def safe_capacity(target, budget, base, cli_peak):
    # 160 MiB spare plus 20% growth allowance above the measured CLI peak.
    reserve = max(250.0, cli_peak * 1.2)
    cap = max(0, math.floor((budget - max(80.0, base) - 160) / reserve))
    return min(target, cap), reserve

def retry_entry(entries, call_id):
    entry = entries.get(call_id)
    if entry:
        for path, expected in entry['prior_file_hashes'].items():
            if stream_sha(path) != expected:
                raise RuntimeError('Prior failed attempt changed; explicit retry prohibited')
    return entry

def confirmed_timeout(path):
    """Classify a saved CLI timeout only; never infer success from partial output."""
    state = json.loads(path.read_text())
    for key, attempt in state['call_attempts'].items():
        if key in state['model_calls'] or attempt.get('status') != 'uncertain':
            continue
        if 'CLI exited 3' not in attempt.get('error', ''):
            continue
        event_root = path.parent / 'events'
        for f in event_root.glob('**/result.json'):
            record = json.loads(f.read_text())
            started = json.loads((f.parent / 'started.json').read_text())
            attempt_time = datetime.fromisoformat(attempt['started_at_utc']).timestamp()
            if started['started_unix'] < attempt_time - 1:
                continue
            identity = state['identity']
            suffix = f"|{identity['case_id']}|{identity['context']}|r{identity['repeat']}|{key}"
            if record.get('status') != 'execution_error' or not record.get('call_id', '').endswith(suffix):
                continue
            raw = Path(record['raw_events_path'])
            for line in raw.read_text().splitlines():
                try: event = json.loads(line)
                except json.JSONDecodeError: continue
                result = event.get('result', {})
                if event.get('event') == 'result' and result.get('status') == 'ERROR' and result.get('finished_reason') == 'print_timeout':
                    return {'stage': key, 'reason': 'frozen_cli_timeout',
                            'result_path': str(f), 'result_sha256': stream_sha(f),
                            'partial_response_characters': len(result.get('response') or ''),
                            'possible_extra_usage': True, 'automatic_retry': False}
    return None

class Engine:
    def __init__(self):
        self.bank, self.settings, self.order, self.hashes = transport.load_frozen()
        freeze = json.loads((HERE / 'execution_freeze_v5.json').read_text())
        if datetime.now(timezone.utc) < datetime.fromisoformat(freeze['not_before_utc']):
            raise RuntimeError('Quota-reset restart is not due yet; no request sent')
        if stream_sha(Path(__file__)) != freeze['dispatcher_sha256']:
            raise RuntimeError('Parallel dispatcher changed after freeze')
        if stream_sha(RETRIES) != freeze['explicit_retries_sha256']:
            raise RuntimeError('Explicit retry manifest changed after freeze')
        self.explicit_retries = {x['call_id']: x for x in json.loads(RETRIES.read_text())['entries']}
        self.tasks = deque(model_tasks(self.bank, self.order, HERE / 'results'))
        if any(t['model'] != 'carbon' for t in self.tasks):
            raise RuntimeError('This recovery authorizes Carbon only; Neon must already be complete')
        self.cases = {c['id']: c for c in self.bank['cases']}
        self.cv = threading.Condition()
        self.summary_lock = threading.Lock()
        self.log_lock = threading.Lock()
        self.active = {}
        self.claimed = set()
        self.blocked = set()
        self.finished = 0
        self.failed = 0
        self.calls = 0
        self.last_memory = 0.0
        self.memory = {'total_rss_mib': 0, 'supervisor_rss_mib': 0, 'cli_processes': []}
        self.cli_peak = float(freeze['initial_observed_cli_peak_mib'])
        self.peak_total = 0.0
        self.base_peak = 0.0
        self.initial_calls = self.count_calls()
        self.start_time = time.monotonic()
        self.monitor_stop = threading.Event()
        RUN_DIR.mkdir(parents=True, exist_ok=False)
        core.atomic_json(RUN_DIR / 'assignment_plan.json', {
            'dispatcher': 'mac_parallel_v5', 'run_id': RUN_ID,
            'frozen_settings_sha256': self.hashes['hosted_settings_v1.json'],
            'ordering': 'fixed Carbon, Carbon, Neon sequence over original within-model work order',
            'units': list(self.tasks)})

    def count_calls(self):
        return sum(len(json.loads(p.read_text()).get('model_calls', {}))
                   for p in (HERE / 'results').glob('*/shard_*/*__r*.json'))

    def event(self, event, **fields):
        record = {'at_utc': now(), 'event': event, **fields}
        with self.log_lock:
            with (RUN_DIR / 'operations.jsonl').open('a') as f:
                f.write(json.dumps(record) + '\n'); f.flush()

    def control(self):
        c = json.loads(CONTROL.read_text())
        target = c['target_concurrent_requests']
        budget = c['memory_budget_mib']
        if type(target) is not int or not 1 <= target <= 16 or budget > 1900 or budget < 512:
            raise RuntimeError('Invalid resource control; user allowance is at most 2 GB')
        return c

    def capacity(self):
        c = self.control()
        cap, reserve = safe_capacity(c['target_concurrent_requests'], c['memory_budget_mib'],
                                     self.base_peak, self.cli_peak)
        return c, cap, reserve

    def monitor(self):
        while not self.monitor_stop.is_set():
            try:
                memory = process_memory(os.getpid())
                with self.cv:
                    self.memory = memory
                    self.last_memory = time.monotonic()
                    self.base_peak = max(self.base_peak, memory['supervisor_rss_mib'])
                    self.cli_peak = max([self.cli_peak] + [x['rss_mib'] for x in memory['cli_processes']])
                    self.peak_total = max(self.peak_total, memory['total_rss_mib'])
                    c, cap, reserve = self.capacity()
                    data = {'run_id': RUN_ID, 'checked_utc': now(), 'pid': os.getpid(),
                            'status': 'running', 'target_concurrent_requests': c['target_concurrent_requests'],
                            'memory_limited_capacity': cap, 'active_units': list(self.active.values()),
                            'pending_units': len(self.tasks), 'completed_new_units': self.finished,
                            'failed_units': self.failed, 'new_responses_recorded': self.calls,
                            'blocked_models': sorted(self.blocked), 'memory_budget_mib': c['memory_budget_mib'],
                            'quarantined_units': len(json.loads(QUARANTINE.read_text())) if QUARANTINE.exists() else 0,
                            'memory': memory, 'peak_total_rss_mib': self.peak_total,
                            'peak_cli_rss_mib': self.cli_peak, 'reservation_per_request_mib': reserve}
                    core.atomic_json(HERE / 'parallel_status_v5.json', data)
                    with (RUN_DIR / 'memory_samples.jsonl').open('a') as f:
                        f.write(json.dumps({k: data[k] for k in ('checked_utc','target_concurrent_requests',
                            'memory_limited_capacity','memory','peak_total_rss_mib','completed_new_units','new_responses_recorded')})+'\n')
                    self.cv.notify_all()
            except Exception as exc:
                self.event('memory_monitor_error', error_type=type(exc).__name__)
                # Stale memory readings prohibit new work; existing requests finish.
            self.monitor_stop.wait(1)

    def next_task(self, worker):
        with self.cv:
            while True:
                if transport.STOP.is_set() or (HERE / 'PAUSE_NEW_CALLS').exists(): return None
                while self.tasks and self.tasks[0]['model'] in self.blocked: self.tasks.popleft()
                if not self.tasks: return None
                c, cap, reserve = self.capacity()
                safe = (time.monotonic() - self.last_memory < 5 and
                        self.memory['total_rss_mib'] < c['memory_budget_mib'] - 160 and
                        len(self.active) < cap)
                if not safe:
                    self.cv.wait(timeout=1); continue
                task = self.tasks.popleft()
                key = (task['model'], task['case_id'], task['context'], task['repeat'])
                if key in self.claimed: raise RuntimeError('Duplicate unit claim')
                self.claimed.add(key)
                self.active[worker] = {'worker': worker, **{k: task[k] for k in ('model','shard','case_id','context','repeat')}}
                self.event('unit_claimed', **self.active[worker])
                return task

    def wait_memory(self):
        with self.cv:
            while True:
                c = self.control()
                if (time.monotonic() - self.last_memory < 5 and
                    self.memory['total_rss_mib'] < c['memory_budget_mib'] - 160): return
                if transport.STOP.is_set(): raise RuntimeError('Paused before request dispatch')
                self.cv.wait(timeout=1)

    def update_summary(self, model, shard):
        out = HERE / 'results' / model / f'shard_{shard}'
        units = [(self.cases[u['case_id']], u['context'], u['repeat'])
                 for i, u in enumerate(self.order['order']) if i % 3 == shard]
        with self.summary_lock:
            summary = transport.original_runner.progress(out, units,
                self.settings['models'][model]['requested_model'],
                self.hashes['hosted_settings_v1.json'], self.hashes['hosted_work_order_v1.json'])
            summary.update(status='complete' if summary['units_complete'] == 64 else 'running',
                           execution_adapter='mac_parallel_v5', run_id=RUN_ID)
            core.atomic_json(out / 'mac_summary_v5.json', summary)
            return summary

    def worker(self, worker):
        while True:
            task = self.next_task(worker)
            if task is None: return
            model, shard = task['model'], task['shard']
            cfg = self.settings['models'][model]
            case = self.cases[task['case_id']]
            path = Path(task['path'])
            unit_id = f"{case['id']}|{task['context']}|r{task['repeat']}"
            engine = self
            class Backend(transport.MacBackend):
                def _record(self, call_dir, record):
                    record.update(execution_coordinator='mac_parallel_v5', coordinator_run_id=RUN_ID)
                    started = json.loads((call_dir / 'started.json').read_text())
                    recovery = engine.explicit_retries.get(started['call_id'])
                    if recovery:
                        record.update(explicit_infrastructure_retry=True,
                                      prior_failed_result=recovery['prior_result'],
                                      recovery_attempt_number=recovery['attempt_number'],
                                      prior_attempt_possible_usage=True)
                    saved = super()._record(call_dir, record)
                    if saved.get('status') == 'ok':
                        with engine.cv: engine.calls += 1
                        engine.event('response_saved', model=model, shard=shard,
                                     call_id=saved['call_id'], wall_seconds=saved.get('wall_seconds'))
                    return saved
            backend = Backend(cfg['requested_model'], path.parent / 'events',
                              effort=cfg['effort'], no_tools_prefix=self.settings['no_tools_prefix'])
            def call(stage, condition, prompt):
                if model in self.blocked: raise RuntimeError('Affected model paused before request dispatch')
                self.wait_memory()
                limits = cfg['transport_timeout'].get(
                    'B/care' if (condition, stage) == ('B','care') else 'other',
                    cfg['transport_timeout'].get('all'))
                backend.print_timeout, backend.timeout_seconds = limits['cli'], limits['python_seconds']
                call_id = (transport.original_runner.BANK_SHA256 + '|' + self.hashes['hosted_settings_v1.json'] +
                           '|' + cfg['requested_model'] + '|' + unit_id + '|' + condition + '/' + stage)
                recovery = retry_entry(self.explicit_retries, call_id)
                backend.event_dir = Path(recovery['recovery_event_dir']) if recovery else path.parent / 'events'
                backend.event_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
                reply = backend.call(prompt, call_id)
                if reply.get('reported_model') != cfg['reported_model_expected']:
                    raise RuntimeError('Requested/reported model mismatch')
                return reply
            success = False
            try:
                transport.assert_guard()
                core.run_unit(case, task['context'], task['repeat'], path, call)
                success = True
                summary = self.update_summary(model, shard)
                print(now(), model, 'shard', shard, 'units', summary['units_complete'],
                      'workflows', summary['completed_workflows'], 'calls', summary['saved_model_responses'], flush=True)
                self.event('unit_complete', model=model, shard=shard, unit_id=unit_id)
            except Exception as exc:
                timeout = confirmed_timeout(path) if path.exists() else None
                self.event('unit_quarantined' if timeout else 'unit_blocked', model=model, shard=shard, unit_id=unit_id,
                           error_type=type(exc).__name__, error=str(exc))
                error_key = hashlib.sha256((model + '|' + unit_id).encode()).hexdigest()[:16]
                core.atomic_json(RUN_DIR / f'worker_{worker}_{error_key}_blocked.json', {
                    'at_utc': now(), 'model': model, 'shard': shard, 'unit_id': unit_id,
                    'error_type': type(exc).__name__, 'error': str(exc), 'traceback': traceback.format_exc()})
                with self.cv:
                    if timeout:
                        held = json.loads(QUARANTINE.read_text()) if QUARANTINE.exists() else {}
                        held[str(path)] = {**timeout, 'model': model, 'unit_id': unit_id,
                                           'checkpoint_sha256': stream_sha(path), 'recorded_utc': now()}
                        core.atomic_json(QUARANTINE, held)
                    else:
                        self.blocked.add(model)
            finally:
                with self.cv:
                    self.active.pop(worker, None)
                    self.finished += int(success)
                    self.failed += int(not success)
                    self.cv.notify_all()

    def run(self):
        for p in (HERE / 'results').glob('*/shard_*/*__r*.json'):
            for rec in json.loads(p.read_text())['model_calls'].values():
                if rec.get('conversation_id'): transport.SEEN.add(rec['conversation_id'])
        transport.verify_cli(); transport.refresh_guard(); transport.assert_guard()
        self.event('run_started', scientific_settings_unchanged=True, memory_budget_mib=1900)
        threading.Thread(target=transport.watch_guard,daemon=True).start()
        monitor=threading.Thread(target=self.monitor,daemon=True); monitor.start()
        core.atomic_json(HERE / 'supervisor_status.json', {
            'status':'running','pid':os.getpid(),'started_utc':now(),
            'coordinator':'mac_parallel_v5','run_id':RUN_ID,'control_path':str(CONTROL)})
        try:
            with ThreadPoolExecutor(max_workers=16) as pool:
                futures=[pool.submit(self.worker,worker) for worker in range(16)]
                for future in as_completed(futures): future.result()
        finally:
            self.monitor_stop.set(); transport.STOP.set(); monitor.join(timeout=3)
            core.atomic_json(HERE / 'supervisor_status.json', {
                'status':'stopped','pid':os.getpid(),'finished_utc':now(),
                'coordinator':'mac_parallel_v5','run_id':RUN_ID,
                'completed_new_units':self.finished,'failed_units':self.failed,
                'blocked_models':sorted(self.blocked),'remote_guard_left_held_for_safe_handover':True})

def main():
    handles=[]
    try:
        paths = [HERE/'supervisor.lock'] + [HERE/'results'/m/f'shard_{s}'/'mac_run.lock'
                    for m in ('carbon','neon') for s in range(3)]
        inherited = json.loads(os.environ.pop('MAC_STUDY_LOCK_FDS', '[]'))
        if inherited:
            if len(inherited) != len(paths) or len(set(inherited)) != len(paths):
                raise RuntimeError('Invalid inherited study locks')
            for fd, path in zip(inherited, paths):
                stat, expected = os.fstat(fd), path.stat()
                if (stat.st_dev,stat.st_ino) != (expected.st_dev,expected.st_ino):
                    raise RuntimeError('Inherited lock does not match study path')
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                handles.append(os.fdopen(fd,'a'))
        else:
            for path in paths:
                f=path.open('a'); fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB); handles.append(f)
        Engine().run()
    finally:
        for f in reversed(handles): f.close()

if __name__=='__main__': main()
