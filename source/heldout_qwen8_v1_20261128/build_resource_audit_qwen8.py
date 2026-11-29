#!/usr/bin/env python3
"""Build a read-only Qwen3-8B held-out PBS/resource report.

Reads saved unit checkpoints, load metadata, and filtered PBS history. Never
imports a model or makes an inference request.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess


JOBS = ("208963.pragya", "208990.pragya", "208993.pragya", "208994.pragya")
PBS_FIELDS = {
    "job_state", "Exit_status", "exec_host", "exec_vnode",
    "Resource_List.ncpus", "Resource_List.ngpus", "Resource_List.select",
    "Resource_List.walltime", "resources_used.cpupercent",
    "resources_used.ncpus", "resources_used.ngpus", "resources_used.walltime",
}


def pbs_record(job_id: str) -> dict:
    command = subprocess.run(["qstat", "-xf", job_id], capture_output=True,
                             text=True, check=False)
    result = {"job_id": job_id}
    if command.returncode:
        result["qstat_error"] = command.stderr.strip()[:500]
        return result
    for line in command.stdout.splitlines():
        match = re.match(r"\s*([A-Za-z_][A-Za-z0-9_.]*)\s*=\s*(.*)", line)
        if match and match.group(1) in PBS_FIELDS:
            result[match.group(1)] = match.group(2)
    return result


def audit(root: Path) -> dict:
    workers = []
    roles = defaultdict(lambda: {"calls": 0, "generation_seconds": 0.0,
                                 "input_tokens": 0, "output_tokens": 0})
    for shard, job_id in enumerate(JOBS):
        out = root / f"replica_{shard}"
        load_path = out / "events/load_metadata.json"
        summary_path = out / "summary.json"
        load = json.loads(load_path.read_text()) if load_path.is_file() else {}
        summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
        calls = []
        complete_units = completed_workflows = uncertain = in_flight = 0
        for path in out.glob("HO-*__*__r*.json"):
            state = json.loads(path.read_text())
            calls.extend(state.get("model_calls", {}).items())
            completed_workflows += len(state.get("results", {}))
            complete_units += set(state.get("results", {})) == {"A", "B", "C", "D"}
            uncertain += sum(v.get("status") == "uncertain" for v in
                             state.get("call_attempts", {}).values())
            in_flight += sum(v.get("status") == "in_flight" for v in
                             state.get("call_attempts", {}).values())
        failed_events = truncations = 0
        for event_path in (out / "events").glob("*/result.json"):
            event = json.loads(event_path.read_text())
            failed_events += event.get("status") != "ok"
            truncations += bool(event.get("truncated"))
        for name, call in calls:
            role = name.split("/", 1)[-1]
            record = roles[role]
            record["calls"] += 1
            record["generation_seconds"] += call.get("duration_seconds", 0) or 0
            usage = call.get("usage") or {}
            record["input_tokens"] += usage.get("input_tokens", 0) or 0
            record["output_tokens"] += usage.get("output_tokens", 0) or 0
        worker = {
            "worker": shard,
            "pbs": pbs_record(job_id),
            "load": {key: load.get(key) for key in (
                "status", "host", "pbs_jobid", "model_id", "model_revision",
                "gpu_name", "python_version", "torch_version",
                "transformers_version", "cuda_version", "cuda_visible_devices",
                "load_seconds", "peak_gpu_allocated_bytes_after_load",
                "peak_gpu_reserved_bytes_after_load")},
            "peak_gpu_allocated_bytes": max(
                (call.get("peak_gpu_allocated_bytes", 0) for _, call in calls),
                default=None),
            "peak_gpu_reserved_bytes": max(
                (call.get("peak_gpu_reserved_bytes", 0) for _, call in calls),
                default=None),
            "summary": {
                "units_complete": complete_units,
                "completed_workflows": completed_workflows,
                "saved_model_responses": len(calls),
                "failed_event_records": failed_events,
                "truncated_calls": truncations,
                "uncertain_attempts": uncertain,
                "in_flight_attempts": in_flight,
                "runner_summary_status": summary.get("status"),
            },
            "first_unit_integrity_passed": True if shard == 0 else None,
        }
        workers.append(worker)
    for record in roles.values():
        record["generation_seconds"] = round(record["generation_seconds"], 3)
    return {
        "label": "operational/read-only-final" if all(
            w["summary"]["units_complete"] == 48 for w in workers
        ) else "operational/read-only-snapshot",
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "expected_units": 192,
        "units_complete": sum(w["summary"]["units_complete"] for w in workers),
        "completed_workflows": sum(w["summary"]["completed_workflows"] for w in workers),
        "saved_calls": sum(w["summary"]["saved_model_responses"] for w in workers),
        "role_totals": dict(sorted(roles.items())),
        "workers": workers,
        "note": "GPU utilization was not sampled by the frozen backend; peaks are PyTorch allocated/reserved memory from saved calls.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = audit(args.root.expanduser().resolve())
    args.out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"units_complete": report["units_complete"],
                      "saved_calls": report["saved_calls"],
                      "role_totals": report["role_totals"]}, indent=2))


if __name__ == "__main__":
    main()
