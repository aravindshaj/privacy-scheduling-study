#!/usr/bin/env python3
"""Versioned Mac execution adapter; frozen core, bank and prompts unchanged.

Operational changes only: Darwin CLI build 1.5.18, local authenticated route,
local checkpoint paths, strict binary pin, no paid overages, remote ownership
guard instead of PBS allocation. No outcome-triggered retries.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys
import threading
import time
import traceback

HERE = Path(__file__).resolve().parent
FROZEN = HERE / 'frozen'
sys.path.insert(0, str(FROZEN))
import stage2_core as core
import stage2_backends_runtime_v4 as original
import hosted_full_runner_v1 as original_runner

BINARY = HERE / 'tools/bin/agy'
BINARY_SHA = '89d0b97a9ebcefcaebbdfe4ffeb2de877ef92ee4504de188e35a38489136be13'
REMOTE = '__REMOTE_STUDY_ROOT__/heldout_full_v1_20261128/hosted/ops/mac_handover_v1_20261129'
SSH = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', '-o',
       'StrictHostKeyChecking=yes', 'iitd-pragya']
STOP = threading.Event()
MODEL_BLOCKED = {m: threading.Event() for m in ('carbon', 'neon')}
SEEN_LOCK = threading.Lock()
SEEN = set()

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def now():
    return datetime.now(timezone.utc).isoformat()

def child_env():
    env = os.environ.copy()
    for k in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY',
              'all_proxy', 'ALL_PROXY', 'PBS_JOBID', 'PBS_PROJECT'):
        env.pop(k, None)
    env['AGY_CLI_DISABLE_AUTO_UPDATE'] = 'true'
    return env

def load_frozen():
    freeze = HERE / 'execution_freeze_v1.json'
    if freeze.exists():
        for name, expected in json.loads(freeze.read_text())['operational_source_sha256'].items():
            if sha(HERE / name) != expected:
                raise RuntimeError('Frozen migration implementation changed: ' + name)
    hashes = json.loads((FROZEN / 'source_hashes.json').read_text())
    for n, expected in hashes.items():
        if sha(FROZEN / n) != expected:
            raise RuntimeError('Frozen source hash mismatch: ' + n)
    settings = json.loads((FROZEN / 'hosted_settings_v1.json').read_text())
    bank = json.loads((FROZEN / 'heldout_manifest.json').read_text())
    order = json.loads((FROZEN / 'hosted_work_order_v1.json').read_text())
    if hashes['heldout_manifest.json'] != original_runner.BANK_SHA256:
        raise RuntimeError('Bank changed')
    if len(order['order']) != 192 or len(bank['cases']) != 48:
        raise RuntimeError('Unexpected study dimensions')
    if settings['no_tools_prefix'] != original.NO_TOOLS_PREFIX:
        raise RuntimeError('No-tools prefix changed')
    return bank, settings, order, hashes

def verify_cli():
    if platform.system() != 'Darwin':
        raise RuntimeError('This operational adapter is only for the authorized Mac')
    if sha(BINARY) != BINARY_SHA:
        raise RuntimeError('CLI binary changed; refusing to mix versions')
    p = subprocess.run([str(BINARY), '--version'], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, env=child_env(), timeout=20)
    if p.returncode or p.stdout.strip() != '1.5.18':
        raise RuntimeError('CLI version is not 1.5.18')

def assert_guard():
    if STOP.is_set() or (HERE / 'PAUSE_NEW_CALLS').exists():
        raise RuntimeError('Recovery is paused before issuing a new request')
    receipt = json.loads((HERE / 'guard_live.json').read_text())
    frozen = json.loads((HERE / 'handover.json').read_text())
    if (receipt.get('handover_id') != frozen['handover_id'] or
        receipt.get('status') != 'all_six_shards_exclusively_guarded' or
        len(receipt.get('locks', [])) != 6 or
        receipt.get('local_boot') != BOOT or
        time.monotonic() - receipt.get('checked_monotonic', -1e10) > 35):
        raise RuntimeError('No fresh verified Pragya ownership guard; no new request sent')

BOOT = str(time.time_ns())

def refresh_guard():
    cmd = "python3 -c " + shlex.quote(
        "import json,time,os; from pathlib import Path; "
        "p=Path(" + repr(REMOTE) + "); d=json.loads((p/'guard_status.json').read_text()); "
        "os.kill(d['pid'],0); "
        "assert d['status']=='all_six_shards_exclusively_guarded'; "
        "assert time.time()-d['heartbeat_unix']<35; print(json.dumps(d))")
    p = subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=25)
    if p.returncode:
        raise RuntimeError('Pragya guard check failed; new Mac requests paused')
    data = json.loads(p.stdout)
    data.update(checked_monotonic=time.monotonic(), local_boot=BOOT, checked_utc=now())
    core.atomic_json(HERE / 'guard_live.json', data)

def watch_guard():
    while not STOP.wait(10):
        try:
            refresh_guard()
        except Exception as exc:
            core.atomic_json(HERE / 'guard_connection_error.json',
                             {'at_utc': now(), 'error': str(exc)})
            STOP.set()
            return

class MacBackend(original.HostedBackend):
    def __init__(self, model, event_dir, **kwargs):
        super().__init__(model, event_dir, agy_bin=BINARY, **kwargs)

    def call(self, prompt, call_id):
        assert_guard()
        verify_cli()
        call_dir, visible, saved = self._claim(prompt, call_id)
        if saved is not None:
            return saved
        command = [self.agy_bin, '-p', visible, '--model', self.model_id,
                   '--effort', self.effort, '--output-format', 'stream-json',
                   '--disable-slash-commands', '--print-timeout', self.print_timeout,
                   '--settings', '{"useG1Credits":false}']
        settings = {'backend': 'antigravity', 'agy_version': '1.5.18',
                    'effort_requested': self.effort, 'cli_flags': command[3:],
                    'proxy_host': None, 'network_route': 'Mac existing direct connection',
                    'useG1Credits': False, 'binary_sha256': BINARY_SHA,
                    'execution_platform': 'darwin_arm64',
                    'operational_adapter': 'mac_recovery_v1',
                    'python_timeout_seconds': self.timeout_seconds}
        # Do not inherit this Mac's PhD workspace AGENTS.md into study calls.
        # Each CLI sees an empty working directory, with no project sources.
        work_root = Path('/private/tmp/pragya_mac_recovery_v1_20261129')
        work_root.mkdir(mode=0o700, exist_ok=True)
        isolated_cwd = work_root / call_dir.name
        isolated_cwd.mkdir(mode=0o700, exist_ok=True)
        settings['isolated_working_directory'] = str(isolated_cwd)
        for parent in (isolated_cwd, *isolated_cwd.parents):
            if any((parent / name).exists() for name in ('AGENTS.md', 'GEMINI.md')):
                raise original.BackendError('Unexpected instructions in isolated working-directory ancestry')
        start = time.perf_counter()
        try:
            p = subprocess.run(command, cwd=isolated_cwd, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, env=child_env(),
                               timeout=self.timeout_seconds)
            (call_dir / 'cli.stdout.jsonl').write_text(p.stdout)
            (call_dir / 'cli.stderr.txt').write_text(p.stderr)
            if p.returncode:
                raise original.BackendError('CLI exited ' + str(p.returncode) + '; see saved output')
            parsed = self._parse_stream(p.stdout, self.model_id)
            verify_cli()
            with SEEN_LOCK:
                if parsed['conversation_id'] in SEEN:
                    raise original.BackendError('Conversation reused across calls')
                SEEN.add(parsed['conversation_id'])
            record = {'backend': 'antigravity', 'status': 'ok', 'settings': settings,
                      'wall_seconds': round(time.perf_counter() - start, 3),
                      'exit_code': p.returncode,
                      'raw_events_path': str(call_dir / 'cli.stdout.jsonl'),
                      'stderr_path': str(call_dir / 'cli.stderr.txt'),
                      'execution_site': 'Mac', 'saved_at_utc': now(), **parsed}
            try:
                assert_guard()
                record['guard_verified_after_call'] = True
            except Exception:
                record['guard_verified_after_call'] = False
                record['overlap_reconciliation_required'] = True
                STOP.set()
            return self._record(call_dir, record)
        except subprocess.TimeoutExpired as exc:
            (call_dir / 'cli.stdout.jsonl').write_text(original._decode_timeout_part(exc.stdout))
            (call_dir / 'cli.stderr.txt').write_text(original._decode_timeout_part(exc.stderr))
            self._record(call_dir, {'backend': 'antigravity', 'status': 'indeterminate_timeout',
                        'settings': settings, 'wall_seconds': time.perf_counter() - start,
                        'error': 'Response not recovered before frozen timeout; never auto-retry',
                        'raw_events_path': str(call_dir / 'cli.stdout.jsonl')})
            raise original.IndeterminateCallError('Timed-out attempt retained for reconciliation') from exc
        except Exception as exc:
            if not (call_dir / 'result.json').exists():
                self._record(call_dir, {'backend': 'antigravity', 'status': 'execution_error',
                            'settings': settings, 'wall_seconds': time.perf_counter() - start,
                            'error': type(exc).__name__ + ': ' + str(exc),
                            'raw_events_path': str(call_dir / 'cli.stdout.jsonl'),
                            'stderr_path': str(call_dir / 'cli.stderr.txt')})
            raise

def run_shard(model, shard, limit):
    bank, settings, order, hashes = load_frozen()
    cfg = settings['models'][model]
    cases = {c['id']: c for c in bank['cases']}
    units = [(cases[u['case_id']], u['context'], u['repeat'])
             for i, u in enumerate(order['order']) if i % 3 == shard]
    out = HERE / 'results' / model / ('shard_' + str(shard))
    if not out.is_dir():
        raise RuntimeError('Verified snapshot has not been initialized')
    with (out / 'mac_run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backend = MacBackend(cfg['requested_model'], out / 'events', effort=cfg['effort'],
                             no_tools_prefix=settings['no_tools_prefix'])
        new_units = 0
        status = 'running'
        try:
            for case, context, repeat in units:
                path = out / f"{case['id']}__{context}__r{repeat}.json"
                if path.exists() and len(json.loads(path.read_text()).get('results', {})) == 4:
                    continue
                if MODEL_BLOCKED[model].is_set():
                    status = 'paused_affected_model'; break
                assert_guard()
                unit_id = f"{case['id']}|{context}|r{repeat}"
                def call(stage, condition, prompt):
                    if MODEL_BLOCKED[model].is_set():
                        raise RuntimeError('Another worker encountered an access/execution issue; no request sent')
                    limits = cfg['transport_timeout'].get(
                        'B/care' if (condition, stage) == ('B', 'care') else 'other',
                        cfg['transport_timeout'].get('all'))
                    backend.print_timeout, backend.timeout_seconds = limits['cli'], limits['python_seconds']
                    call_id = (original_runner.BANK_SHA256 + '|' + hashes['hosted_settings_v1.json'] +
                               '|' + cfg['requested_model'] + '|' + unit_id + '|' + condition + '/' + stage)
                    reply = backend.call(prompt, call_id)
                    if reply.get('reported_model') != cfg['reported_model_expected']:
                        raise RuntimeError('Requested/reported model mismatch')
                    return reply
                core.run_unit(case, context, repeat, path, call)
                new_units += 1
                summary = original_runner.progress(out, units, cfg['requested_model'],
                    hashes['hosted_settings_v1.json'], hashes['hosted_work_order_v1.json'])
                summary.update(status='running', execution_adapter='mac_recovery_v1')
                core.atomic_json(out / 'mac_summary.json', summary)
                print(now(), model, 'shard', shard, 'units', summary['units_complete'],
                      'workflows', summary['completed_workflows'], 'calls', summary['saved_model_responses'], flush=True)
                if limit and new_units >= limit:
                    status = 'initial_units_completed'; break
        except Exception as exc:
            status = 'blocked_or_uncertain'
            MODEL_BLOCKED[model].set()
            core.atomic_json(out / 'mac_run_error.json', {'at_utc': now(),
                'error_type': type(exc).__name__, 'error': str(exc), 'traceback': traceback.format_exc()})
        summary = original_runner.progress(out, units, cfg['requested_model'],
                    hashes['hosted_settings_v1.json'], hashes['hosted_work_order_v1.json'])
        if summary['units_complete'] == 64: status = 'complete'
        summary.update(status=status, execution_adapter='mac_recovery_v1')
        core.atomic_json(out / 'mac_summary.json', summary)
        return {'model': model, 'shard': shard, 'status': status,
                'units': summary['units_complete'], 'calls': summary['saved_model_responses']}

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--workers', type=int, choices=(2, 6), default=2)
    p.add_argument('--initial-units', type=int, default=1)
    args = p.parse_args()
    with (HERE / 'supervisor.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        load_frozen(); verify_cli(); refresh_guard(); assert_guard()
        for path in (HERE / 'results').glob('*/shard_*/*.json'):
            state = json.loads(path.read_text())
            for rec in state.get('model_calls', {}).values():
                if rec.get('conversation_id'): SEEN.add(rec['conversation_id'])
        watcher = threading.Thread(target=watch_guard, daemon=True); watcher.start()
        core.atomic_json(HERE / 'supervisor_status.json', {'status': 'running',
            'pid': os.getpid(), 'started_utc': now(), 'workers': args.workers,
            'initial_units': args.initial_units})
        jobs = [(m, s) for s in range(3) for m in ('carbon', 'neon')]
        if args.workers == 2 and args.initial_units: jobs = jobs[:2]
        results = []
        try:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futures = [pool.submit(run_shard, m, s, args.initial_units) for m, s in jobs]
                for future in as_completed(futures):
                    result = future.result(); results.append(result)
                    print(json.dumps(result), flush=True)
        finally:
            STOP.set()
            core.atomic_json(HERE / 'supervisor_status.json', {'status': 'stopped',
                'pid': os.getpid(), 'finished_utc': now(), 'results': results,
                'remote_guard_left_held_for_safe_handover': True})

if __name__ == '__main__': main()
