#!/usr/bin/env python3
"""Read-only operational snapshot of the eight Qwen3-32B held-out PBS shards."""

from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess


ROOT = Path.home() / "researcher/pragya-llm/heldout_full_v1_20261128/qwen32"
JOBS = [208964, 208995, 208996, 208997, 209044, 209045, 209046, 209047]


def pbs_fields(job_id):
    result = subprocess.run(
        ["qstat", "-f", f"{job_id}.pragya"], capture_output=True, text=True
    )
    if result.returncode:
        result = subprocess.run(
            ["qstat", "-xf", f"{job_id}.pragya"], capture_output=True, text=True
        )
    if result.returncode:
        return {"job_id": f"{job_id}.pragya", "qstat_error": result.stderr.strip()}
    wanted = (
        "job_state", "exec_host", "exec_vnode", "resources_used.walltime",
        "resources_used.ncpus", "resources_used.ngpus", "resources_used.cpupercent",
        "Resource_List.walltime", "Resource_List.ncpus", "Resource_List.ngpus",
        "Exit_status",
    )
    out = {"job_id": f"{job_id}.pragya"}
    for line in result.stdout.splitlines():
        match = re.match(r"\s*([A-Za-z_.]+)\s*=\s*(.*)", line)
        if match and match[1] in wanted:
            out[match[1]] = match[2]
    return out


def main():
    workers = []
    role_totals = defaultdict(lambda: {"calls": 0, "generation_seconds": 0.0,
                                       "input_tokens": 0, "output_tokens": 0})
    for i, job_id in enumerate(JOBS):
        path = ROOT / f"workers/worker_{i}"
        row = {"worker": i, "pbs": pbs_fields(job_id)}
        metadata = path / "events/load_metadata.json"
        if metadata.is_file():
            load = json.loads(metadata.read_text())
            row["load"] = {key: load.get(key) for key in (
                "status", "host", "gpu_name", "cuda_visible_devices",
                "load_seconds", "python_version", "torch_version",
                "transformers_version", "cuda_version")}
        summary = path / "summary.json"
        if summary.is_file():
            state = json.loads(summary.read_text())
            row["summary"] = {key: state.get(key) for key in (
                "status", "units_complete", "completed_workflows",
                "saved_model_responses", "event_records", "failed_event_records",
                "truncated_calls", "unresolved_attempts")}
        row["first_unit_integrity_passed"] = (path / "first_unit_integrity.json").is_file()
        row["peak_gpu_allocated_bytes"] = 0
        row["peak_gpu_reserved_bytes"] = 0
        for checkpoint in path.glob("*__*__r*.json"):
            state = json.loads(checkpoint.read_text())
            for name, call in state.get("model_calls", {}).items():
                role = name.split("/", 1)[1]
                usage = call.get("usage") or {}
                aggregate = role_totals[role]
                aggregate["calls"] += 1
                aggregate["generation_seconds"] += call.get("duration_seconds") or 0
                aggregate["input_tokens"] += usage.get("input_tokens") or 0
                aggregate["output_tokens"] += usage.get("output_tokens") or 0
                row["peak_gpu_allocated_bytes"] = max(
                    row["peak_gpu_allocated_bytes"], call.get("peak_gpu_allocated_bytes") or 0)
                row["peak_gpu_reserved_bytes"] = max(
                    row["peak_gpu_reserved_bytes"], call.get("peak_gpu_reserved_bytes") or 0)
        workers.append(row)
    out = {
        "label": "operational/read-only-snapshot",
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "expected_units": 192,
        "workers": workers,
        "role_totals": dict(role_totals),
        "note": "GPU utilization was not sampled by the frozen backend; reported peaks are PyTorch allocated/reserved memory from saved calls.",
    }
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
