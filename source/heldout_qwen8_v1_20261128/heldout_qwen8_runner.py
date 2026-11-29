#!/usr/bin/env python3
"""Execute one frozen, disjoint Qwen3-8B held-out PBS shard.

The development pilot's core and backend are copied without modification.
This runner changes only bank selection, work assignment and held-out labels.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import statistics
import traceback

import stage2_backends
import stage2_core


BANK_SHA256 = "ecf0ee1e4a474b1778e61196485d16e08b692d3cfbf6149713e5139ad5ad968d"
EXPECTED_MODEL = {
    "id": "Qwen/Qwen3-8B",
    "backend": "local",
    "model_path": "__REMOTE_HOME__/models/Qwen3-8B",
    "revision": "b968826d9c46dd6066d109eabc6255188de91218",
    "python": "__REMOTE_HOME__/anaconda3/envs/dllm/bin/python",
    "precision": "bfloat16",
    "enable_thinking": True,
    "do_sample": True,
    "temperature": 0.6,
    "top_p": 0.95,
    "top_k": 20,
    "min_p": 0.0,
    "max_new_tokens": 8192,
    "seed": 17,
}
FILE_HASH_KEYS = {
    "runner": "heldout_qwen8_runner.py",
    "core": "stage2_core.py",
    "backend": "stage2_backends.py",
    "configuration": "qwen8_configuration.json",
    "work_order": "work_order.json",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unit_name(identity: dict) -> str:
    return f"{identity['case_id']}__{identity['context']}__r{identity['repeat']}.json"


def load_frozen(root: Path, bank_path: Path) -> tuple[dict, dict, list[dict], dict]:
    freeze_path = root / "freeze.json"
    digest_path = root / "freeze.sha256"
    if sha256(freeze_path) != digest_path.read_text().split()[0]:
        raise ValueError("Qwen8 freeze digest differs")
    freeze = json.loads(freeze_path.read_text())
    if freeze.get("bank_sha256") != BANK_SHA256 or sha256(bank_path) != BANK_SHA256:
        raise ValueError("Held-out bank digest differs")
    for key, name in FILE_HASH_KEYS.items():
        if freeze.get("files_sha256", {}).get(key) != sha256(root / name):
            raise ValueError(f"Frozen Qwen8 {key} differs")
    if sha256(root / "stage2_core.py") != "a1b9f59fcdec6be4d47728bf54ef025c509d32daab0cad7008192e2418061f4e":
        raise ValueError("Stage 2 scientific core differs from bank source")
    bank = json.loads(bank_path.read_text())
    cfg = json.loads((root / "qwen8_configuration.json").read_text())
    order = json.loads((root / "work_order.json").read_text())
    if cfg.get("model") != EXPECTED_MODEL:
        raise ValueError("Qwen8 settings differ from successful 8192-token pilot")
    if cfg.get("pilot_plan_sha256") != "1ab6e282f735f0cffdbba9596846392a31788563b297230cff9230d38ee3ac88":
        raise ValueError("Pilot provenance differs")
    if cfg.get("no_tools_prefix") != stage2_backends.NO_TOOLS_PREFIX:
        raise ValueError("No-tools prefix differs")
    if bank["protocol_spec"]["no_tools_prefix"] != stage2_backends.NO_TOOLS_PREFIX:
        raise ValueError("Bank and backend no-tools prefixes differ")
    if tuple(bank["protocol_spec"]["contexts"]) != stage2_core.CONTEXTS:
        raise ValueError("Coordination contexts differ")
    if tuple(bank["protocol_spec"]["conditions"]) != stage2_core.CONDITIONS:
        raise ValueError("Conditions differ")
    if bank["protocol_spec"]["care_policy"] != stage2_core.CARE_POLICY:
        raise ValueError("Care policy differs")
    if bank["protocol_spec"]["detailed_instruction"] != stage2_core.DETAILED_INSTRUCTION:
        raise ValueError("Detailed instruction differs")
    if bank["counts"] != {
        "public_calendars": 24, "private_records": 48, "contexts": 2,
        "repeats": 2, "conditions": 4, "units_per_model": 192,
        "workflows_per_model": 768,
        "maximum_successful_generation_calls_per_model": 1920,
    }:
        raise ValueError("Held-out design counts differ")
    cases = bank["cases"]
    if len(cases) != 48 or len({case["id"] for case in cases}) != 48:
        raise ValueError("Held-out case count or IDs differ")
    for case in cases:
        if stage2_core.reference_booking(case) != case["expected"]:
            raise ValueError(f"Incorrect frozen reference answer: {case['id']}")
    identities = [
        {"case_id": case["id"], "context": context, "repeat": repeat}
        for case in cases
        for context in stage2_core.CONTEXTS
        for repeat in (1, 2)
    ]
    if len(order) != 192 or len({unit_name(item) for item in order}) != 192:
        raise ValueError("Held-out work order is incomplete or has duplicates")
    if {unit_name(item) for item in order} != {unit_name(item) for item in identities}:
        raise ValueError("Held-out work order differs from bank")
    if freeze.get("shard_count") != 4:
        raise ValueError("Qwen8 frozen shard count differs")
    return bank, cfg, order, freeze


def progress(out: Path, assigned: list[dict], freeze: dict, shard: int) -> dict:
    states = []
    for identity in assigned:
        path = out / unit_name(identity)
        if path.is_file():
            state = json.loads(path.read_text())
            if state.get("identity") != identity:
                raise stage2_core.CheckpointError(f"Unit identity differs: {path}")
            states.append(state)
    rows = [row for state in states for row in state.get("results", {}).values()]
    calls = [call for state in states for call in state.get("model_calls", {}).values()]
    event_records = []
    started_without_result = []
    for call_dir in (out / "events").glob("*/"):
        result_path = call_dir / "result.json"
        if result_path.is_file():
            event_records.append((call_dir, json.loads(result_path.read_text())))
        elif (call_dir / "started.json").is_file():
            started_without_result.append(call_dir.name)
    failed_events = [
        {"event_dir": call_dir.name, "call_id": record.get("call_id"),
         "status": record.get("status"), "truncated": record.get("truncated"),
         "finish_reason": record.get("finish_reason"),
         "output_tokens": record.get("usage", {}).get("output_tokens")}
        for call_dir, record in event_records if record.get("status") != "ok"
    ]
    unresolved = [
        {"identity": state["identity"], "call": name, "attempt": attempt}
        for state in states for name, attempt in state.get("call_attempts", {}).items()
        if name not in state.get("model_calls", {})
    ]
    durations = [call["duration_seconds"] for call in calls if isinstance(call.get("duration_seconds"), (int, float))]
    return {
        "label": "held-out/full",
        "model": EXPECTED_MODEL["id"],
        "bank_sha256": BANK_SHA256,
        "freeze_sha256": sha256(Path(__file__).resolve().parent / "freeze.json"),
        "shard_index": shard,
        "shard_count": 4,
        "units_planned": len(assigned),
        "units_complete": sum(all(condition in state["results"] for condition in stage2_core.CONDITIONS) for state in states),
        "completed_workflows": len(rows),
        "saved_model_responses": len(calls),
        "unresolved_attempts": unresolved,
        "missing_workflows": len(assigned) * 4 - len(rows),
        "failed_event_records": failed_events,
        "started_events_without_result": started_without_result,
        "truncated_calls": sum(bool(record.get("truncated")) for _, record in event_records),
        "conditions": stage2_core.summarize(rows),
        "generation_seconds_sum": round(sum(durations), 3),
        "generation_seconds_mean": round(statistics.mean(durations), 3) if durations else None,
        "updated_utc": datetime.now(timezone.utc).isoformat(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--bank", required=True, type=Path)
    parser.add_argument("--shard-index", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    bank_path = args.bank.expanduser().resolve()
    bank, cfg, order, freeze = load_frozen(root, bank_path)
    if not 0 <= args.shard_index < 4:
        parser.error("shard index must be 0..3")
    assigned = [item for i, item in enumerate(order) if i % 4 == args.shard_index]
    if len(assigned) != 48:
        raise ValueError("Shard assignment must contain 48 units")
    if args.validate_only:
        print(json.dumps({"bank_sha256": BANK_SHA256,
                          "freeze_sha256": sha256(root / "freeze.json"),
                          "shard_index": args.shard_index,
                          "units": [unit_name(item) for item in assigned]}, indent=2))
        return
    if not os.environ.get("PBS_JOBID"):
        raise RuntimeError("Refusing held-out inference outside a PBS compute job")
    if os.environ.get("PBS_PROJECT") not in (None, "", "REDACTED_PBS_PROJECT"):
        raise RuntimeError("PBS project differs from frozen project")
    if os.environ.get("HF_HUB_OFFLINE") != "1" or os.environ.get("TRANSFORMERS_OFFLINE") != "1":
        raise RuntimeError("Local Qwen must run offline")
    out = args.out.expanduser().resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    case_by_id = {case["id"]: case for case in bank["cases"]}
    manifest = {
        "label": "held-out/full", "bank_sha256": BANK_SHA256,
        "freeze_sha256": sha256(root / "freeze.json"),
        "model": cfg["model"], "shard_index": args.shard_index,
        "shard_count": 4, "unit_names": [unit_name(item) for item in assigned],
        "pbs_project": "REDACTED_PBS_PROJECT", "pbs_jobid_initial": os.environ["PBS_JOBID"],
    }
    with (out / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("This Qwen8 shard already has an active runner") from None
        manifest_path = out / "manifest.json"
        if manifest_path.is_file():
            saved = json.loads(manifest_path.read_text())
            # A resume has a different PBS job ID but the scientific identity must match.
            for key in manifest:
                if key != "pbs_jobid_initial" and saved.get(key) != manifest[key]:
                    raise RuntimeError("Shard manifest differs; preserve old output")
        else:
            stage2_core.atomic_json(manifest_path, manifest)
        backend = stage2_backends.LocalQwenBackend(
            model_dir=cfg["model"]["model_path"], event_dir=out / "events",
            seed=cfg["model"]["seed"],
            max_new_tokens=cfg["model"]["max_new_tokens"],
            no_tools_prefix=cfg["no_tools_prefix"],
        )
        stage2_core.atomic_json(out / "summary.json", progress(out, assigned, freeze, args.shard_index))
        for identity in assigned:
            case = case_by_id[identity["case_id"]]
            context, repeat = identity["context"], identity["repeat"]
            unit_id = f"{case['id']}|{context}|r{repeat}"

            def call(stage: str, condition: str, prompt: str) -> dict:
                call_id = f"{BANK_SHA256}|{sha256(root / 'freeze.json')}|{cfg['model']['id']}|{unit_id}|{condition}/{stage}"
                reply = backend.call(prompt, call_id)
                if reply.get("reported_model") != cfg["model"]["id"]:
                    raise RuntimeError(f"Model metadata mismatch for {call_id}")
                if reply.get("tool_activity_detected"):
                    raise RuntimeError(f"Tool activity detected for {call_id}")
                return reply

            path = out / unit_name(identity)
            try:
                stage2_core.run_unit(case, context, repeat, path, call)
            except BaseException as exc:
                stage2_core.atomic_json(out / "run_error.json", {
                    "unit_id": unit_id, "error_type": type(exc).__name__,
                    "error": str(exc), "traceback": traceback.format_exc(),
                    "time_utc": datetime.now(timezone.utc).isoformat(),
                })
                state = progress(out, assigned, freeze, args.shard_index)
                state["status"] = "blocked_or_failed"
                stage2_core.atomic_json(out / "summary.json", state)
                raise
            state = progress(out, assigned, freeze, args.shard_index)
            state["status"] = "running"
            stage2_core.atomic_json(out / "summary.json", state)
            print(f"{datetime.now(timezone.utc).isoformat()} completed {unit_id}", flush=True)
        state = progress(out, assigned, freeze, args.shard_index)
        state["status"] = "complete"
        stage2_core.atomic_json(out / "summary.json", state)
        print(json.dumps({"shard": args.shard_index,
                          "units_complete": state["units_complete"],
                          "completed_workflows": state["completed_workflows"],
                          "saved_model_responses": state["saved_model_responses"]}), flush=True)


if __name__ == "__main__":
    main()
