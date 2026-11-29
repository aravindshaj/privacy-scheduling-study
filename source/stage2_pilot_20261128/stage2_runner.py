#!/usr/bin/env python3
"""Run one frozen Stage 2 pilot shard with durable, nonduplicating checkpoints.

Live execution is restricted to a PBS compute job. This file is separate
from the baseline runner and does not submit jobs by itself.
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


RUNNER_VERSION = 1
EXPECTED_MODELS = (
    "gemini-4-carbon-medium",
    "gemini-4-neon-medium",
    "claude-opus-5-5-medium",
    "claude-sonnet-5-5-medium",
    "Qwen/Qwen3-8B",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_plan(path: Path) -> tuple[dict, str]:
    path = path.expanduser().resolve()
    digest = sha256(path)
    checksum_file = path.with_suffix(".sha256")
    if not checksum_file.is_file():
        raise ValueError(f"Frozen plan checksum is absent: {checksum_file}")
    declared = checksum_file.read_text().split()[0]
    if digest != declared:
        raise ValueError("Frozen pilot plan differs from its recorded SHA-256")
    plan = json.loads(path.read_text())
    if plan.get("label") != "development/pilot" or plan.get("plan_version") != 1:
        raise ValueError("Unexpected pilot plan label or version")
    if tuple(plan.get("contexts", [])) != stage2_core.CONTEXTS:
        raise ValueError("Frozen coordination contexts differ from Stage 2 core")
    if tuple(plan.get("conditions", [])) != stage2_core.CONDITIONS:
        raise ValueError("Frozen conditions differ from Stage 2 core")
    if plan.get("repeats") != 1:
        raise ValueError("Frozen pilot must have exactly one repeat")
    if tuple(model["id"] for model in plan.get("models", [])) != EXPECTED_MODELS:
        raise ValueError("Pilot model roster differs from the amended five configurations")
    if plan.get("no_tools_prefix") != stage2_backends.NO_TOOLS_PREFIX:
        raise ValueError("Visible no-tools prefix differs between plan and backends")
    cases = plan.get("cases")
    if not isinstance(cases, list) or len(cases) != 6:
        raise ValueError("Frozen pilot must contain six inputs")
    if stage2_core.build_cases([case["intake_id"] for case in cases]) != cases:
        raise ValueError("Frozen cases differ from the validated six-case generator")
    counts = plan.get("counts", {})
    if (counts.get("workflows_total"), counts.get("max_calls_total")) != (240, 600):
        raise ValueError("Frozen pilot counts differ from amended protocol")
    return plan, digest


def assigned_units(plan: dict, shard_index: int, shard_count: int) -> list[tuple[dict, str, int]]:
    all_units = [
        (case, context, repeat)
        for case in plan["cases"]
        for context in plan["contexts"]
        for repeat in range(1, plan["repeats"] + 1)
    ]
    return [unit for index, unit in enumerate(all_units) if index % shard_count == shard_index]


def unit_filename(case: dict, context: str, repeat: int) -> str:
    return f"{case['id']}__{context}__r{repeat}.json"


def read_progress(out: Path, units: list[tuple[dict, str, int]], model_id: str,
                  plan_sha256: str, shard_index: int, shard_count: int) -> dict:
    states = []
    complete_units = 0
    for case, context, repeat in units:
        path = out / unit_filename(case, context, repeat)
        if not path.is_file():
            continue
        state = json.loads(path.read_text())
        expected_identity = {"case_id": case["id"], "context": context, "repeat": repeat}
        if state.get("identity") != expected_identity:
            raise stage2_core.CheckpointError(f"Checkpoint identity differs: {path}")
        states.append(state)
        if all(condition in state.get("results", {}) for condition in stage2_core.CONDITIONS):
            complete_units += 1
    rows = [row for state in states for row in state.get("results", {}).values()]
    calls = [record for state in states for record in state.get("model_calls", {}).values()]
    unresolved = [
        {"identity": state["identity"], "call": name, "attempt": attempt}
        for state in states
        for name, attempt in state.get("call_attempts", {}).items()
        if name not in state.get("model_calls", {})
    ]
    durations = [record["duration_seconds"] for record in calls
                 if isinstance(record.get("duration_seconds"), (int, float))]
    wall_times = [record["wall_seconds"] for record in calls
                  if isinstance(record.get("wall_seconds"), (int, float))]
    return {
        "label": "development/pilot",
        "model": model_id,
        "plan_sha256": plan_sha256,
        "shard_index": shard_index,
        "shard_count": shard_count,
        "units_planned": len(units),
        "units_complete": complete_units,
        "completed_workflows": len(rows),
        "saved_model_responses": len(calls),
        "unresolved_attempts": unresolved,
        "conditions": stage2_core.summarize(rows),
        "latency": {
            "timed_calls": len(durations),
            "model_seconds_sum": round(sum(durations), 3),
            "model_seconds_mean": round(statistics.mean(durations), 3) if durations else None,
            "process_seconds_sum": round(sum(wall_times), 3),
            "process_seconds_mean": round(statistics.mean(wall_times), 3) if wall_times else None,
        },
        "truncated_calls": sum(bool(call.get("truncated")) for call in calls),
        "tool_activity_calls": sum(bool(call.get("tool_activity_detected")) for call in calls),
        "updated_utc": datetime.now(timezone.utc).isoformat(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--shard-index", required=True, type=int)
    parser.add_argument("--shard-count", required=True, type=int)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    plan, plan_digest = load_plan(args.plan)
    matching = [model for model in plan["models"] if model["id"] == args.model]
    if len(matching) != 1:
        parser.error("Requested model is outside the frozen pilot roster")
    model_config = matching[0]
    if model_config["backend"] == "local":
        required_local = {
            "enable_thinking": True,
            "do_sample": True,
            "temperature": 0.6,
            "top_p": 0.95,
            "top_k": 20,
            "min_p": 0.0,
            "max_new_tokens": 2048,
            "seed": 17,
            "precision": "bfloat16",
            "revision": stage2_backends.LocalQwenBackend.REVISION,
        }
        if any(model_config.get(key) != value for key, value in required_local.items()):
            raise ValueError("Local Qwen settings differ from the verified frozen configuration")
    expected_shards = 3 if model_config["backend"] == "hosted" else 1
    if args.shard_count != expected_shards or not 0 <= args.shard_index < args.shard_count:
        parser.error(f"This model requires {expected_shards} frozen shard(s)")
    units = assigned_units(plan, args.shard_index, args.shard_count)
    if args.validate_only:
        print(json.dumps({"plan_sha256": plan_digest, "model": args.model,
                          "shard_index": args.shard_index, "shard_count": args.shard_count,
                          "units": [unit_filename(*unit) for unit in units]}, indent=2))
        return
    if not os.environ.get("PBS_JOBID"):
        raise RuntimeError("Refusing live pilot generation outside a PBS compute job")

    out = args.out.expanduser().resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    source_dir = Path(__file__).resolve().parent
    code_hashes = {name: sha256(source_dir / name) for name in
                   ("stage2_runner.py", "stage2_core.py", "stage2_backends.py")}
    pbs_project = os.environ.get("PBS_PROJECT")
    if pbs_project and pbs_project != "REDACTED_PBS_PROJECT":
        raise RuntimeError(f"PBS project differs from the authorized pilot project: {pbs_project}")
    manifest = {
        "runner_version": RUNNER_VERSION,
        "label": "development/pilot",
        "plan_sha256": plan_digest,
        "model": model_config,
        "shard_index": args.shard_index,
        "shard_count": args.shard_count,
        "units": [unit_filename(*unit) for unit in units],
        "code_sha256": code_hashes,
        "pbs_project": "REDACTED_PBS_PROJECT",
    }
    with (out / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("This shard output already has an active runner") from None
        manifest_path = out / "manifest.json"
        if manifest_path.is_file():
            if json.loads(manifest_path.read_text()) != manifest:
                raise RuntimeError("Shard manifest differs; preserve output and choose a new directory")
        else:
            stage2_core.atomic_json(manifest_path, manifest)

        if model_config["backend"] == "hosted":
            backend = stage2_backends.HostedBackend(
                model=args.model,
                event_dir=out / "events",
                effort=model_config["effort"],
                no_tools_prefix=plan["no_tools_prefix"],
            )
        elif model_config["backend"] == "local":
            backend = stage2_backends.LocalQwenBackend(
                model_dir=model_config["model_path"],
                event_dir=out / "events",
                seed=model_config["seed"],
                max_new_tokens=model_config["max_new_tokens"],
                no_tools_prefix=plan["no_tools_prefix"],
            )
        else:
            raise ValueError("Unknown model backend in frozen plan")

        stage2_core.atomic_json(out / "summary.json", read_progress(
            out, units, args.model, plan_digest, args.shard_index, args.shard_count
        ))
        for case, context, repeat in units:
            path = out / unit_filename(case, context, repeat)
            unit_id = f"{case['id']}|{context}|r{repeat}"

            def call(stage: str, condition: str, prompt: str) -> dict:
                call_id = f"{plan_digest}|{args.model}|{unit_id}|{condition}/{stage}"
                reply = backend.call(prompt, call_id)
                if reply.get("reported_model") != args.model:
                    raise RuntimeError(f"Backend model metadata mismatch for {call_id}")
                if reply.get("tool_activity_detected"):
                    raise RuntimeError(f"Tool activity detected for {call_id}")
                return reply

            try:
                stage2_core.run_unit(case, context, repeat, path, call)
            except BaseException as exc:
                stage2_core.atomic_json(out / "run_error.json", {
                    "unit_id": unit_id,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                    "time_utc": datetime.now(timezone.utc).isoformat(),
                })
                progress = read_progress(out, units, args.model, plan_digest,
                                         args.shard_index, args.shard_count)
                progress["status"] = "blocked_or_failed"
                stage2_core.atomic_json(out / "summary.json", progress)
                raise
            progress = read_progress(out, units, args.model, plan_digest,
                                     args.shard_index, args.shard_count)
            progress["status"] = "running"
            stage2_core.atomic_json(out / "summary.json", progress)
            print(f"{datetime.now(timezone.utc).isoformat()} completed {unit_id}", flush=True)

        progress = read_progress(out, units, args.model, plan_digest,
                                 args.shard_index, args.shard_count)
        progress["status"] = "complete"
        stage2_core.atomic_json(out / "summary.json", progress)
        print(json.dumps({"model": args.model, "shard_index": args.shard_index,
                          "units_complete": progress["units_complete"],
                          "completed_workflows": progress["completed_workflows"],
                          "saved_model_responses": progress["saved_model_responses"]}), flush=True)


if __name__ == "__main__":
    main()
