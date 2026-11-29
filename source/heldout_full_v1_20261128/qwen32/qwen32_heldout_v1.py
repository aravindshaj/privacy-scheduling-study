#!/usr/bin/env python3
"""Frozen Qwen3-32B held-out worker using the completed pilot configuration."""

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import statistics
import sys
import traceback

STAGE2 = Path.home() / "researcher/pragya-llm/stage2_pilot_20261128_TKhqZ1"
sys.path.insert(0, str(STAGE2))
import stage2_backends as backends
import stage2_core as core
import stage2_runner as base

MODEL_ID = "Qwen/Qwen3-32B"
REVISION = "9216db5781bf21249d130ec9da846c4624c16137"
MAX_NEW_TOKENS = 8192
SEED = 17
MODEL_DIR = Path.home() / "models/Qwen3-32B"
BANK_SHA256 = "ecf0ee1e4a474b1778e61196485d16e08b692d3cfbf6149713e5139ad5ad968d"
ORDER_SHA256 = "be0f1ef6c28adfd1d862a87c0aad0633a470b57b2bb4de124c547d652fcedf84"
SOURCE_SHA256 = {
    "stage2_core.py": "a1b9f59fcdec6be4d47728bf54ef025c509d32daab0cad7008192e2418061f4e",
    "stage2_backends.py": "9d1ed5539dd8274daa9b87bec5877727072de9c7544fc023d3aee26576bb9a03",
    "stage2_runner.py": "7c3cd919a33458e274592e150e976a372e7b22f281c9e75637cbdbc26dc07836",
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Qwen32Backend(backends.LocalQwenBackend):
    MODEL_ID = MODEL_ID
    REVISION = REVISION

    def __init__(self, event_dir, prefix):
        # The parent initializes the frozen backend state. The 32B output
        # allowance is the one separately verified in readiness job 208587.
        super().__init__(MODEL_DIR, event_dir, seed=SEED,
                         max_new_tokens=2048, no_tools_prefix=prefix)
        self.max_new_tokens = MAX_NEW_TOKENS

    def _ensure_loaded(self):
        if self._model is None:
            model_index = json.loads((MODEL_DIR / "model.safetensors.index.json").read_text())
            files = ["config.json", "tokenizer.json",
                     *sorted(set(model_index["weight_map"].values()))]
            if len(files) != 19:
                raise RuntimeError("Expected 17 Qwen3-32B weight shards")
            for name in files:
                item = MODEL_DIR / name
                meta = MODEL_DIR / ".cache/huggingface/download" / (name + ".metadata")
                if not item.is_file() or item.stat().st_size == 0:
                    raise RuntimeError(f"Missing or empty model file: {name}")
                if not meta.is_file() or meta.read_text().splitlines()[0] != REVISION:
                    raise RuntimeError(f"Model revision metadata differs: {name}")
        return super()._ensure_loaded()


def progress(out, units, plan_sha):
    states = []
    for case, context, repeat in units:
        p = out / base.unit_filename(case, context, repeat)
        if p.is_file():
            state = json.loads(p.read_text())
            if state.get("identity") != {"case_id": case["id"],
                                          "context": context, "repeat": repeat}:
                raise core.CheckpointError(f"Checkpoint identity mismatch: {p}")
            states.append(state)
    rows = [r for s in states for r in s["results"].values()]
    calls = [c for s in states for c in s["model_calls"].values()]
    unresolved = [
        {"identity": s["identity"], "call": name, "attempt": attempt}
        for s in states for name, attempt in s["call_attempts"].items()
        if name not in s["model_calls"]
    ]
    complete = sum(all(c in s["results"] for c in core.CONDITIONS) for s in states)
    durations = [c["duration_seconds"] for c in calls
                 if isinstance(c.get("duration_seconds"), (float, int))]
    event_files = sorted((out / "events").glob("*/result.json"))
    event_records = [(path, json.loads(path.read_text())) for path in event_files]
    failed_events = [(path, event) for path, event in event_records
                     if event.get("status") != "ok"]
    return {"label": "held-out/full", "model": MODEL_ID,
            "plan_sha256": plan_sha, "units_planned": len(units),
            "units_complete": complete, "completed_workflows": len(rows),
            "saved_model_responses": len(calls),
            "unresolved_attempts": unresolved,
            "conditions": core.summarize(rows),
            "latency": {"timed_calls": len(durations),
                        "generation_seconds_sum": round(sum(durations), 3),
                        "generation_seconds_mean": round(statistics.mean(durations), 3)
                        if durations else None},
            "truncated_calls": sum(bool(event.get("truncated"))
                                   for _, event in event_records),
            "event_records": len(event_records),
            "failed_event_records": len(failed_events),
            "incomplete_generation_event_records": sum(
                event.get("status") == "incomplete_generation"
                for _, event in event_records),
            "execution_error_event_records": sum(
                event.get("status") == "execution_error"
                for _, event in event_records),
            "failed_event_paths": [str(path) for path, _ in failed_events],
            "updated_utc": datetime.now(timezone.utc).isoformat()}


def verify_first_unit(case, context, repeat, path):
    """Check frozen data flow after the first scheduled unit, with no extra call."""
    state = json.loads(path.read_text())
    if state.get("identity") != {"case_id": case["id"], "context": context, "repeat": repeat}:
        raise core.CheckpointError("First unit identity differs")
    calls, rows = state["model_calls"], state["results"]
    if set(rows) != set(core.CONDITIONS) or "B/care" not in calls or "A/care" not in calls:
        raise core.CheckpointError("First unit is incomplete")
    b_text = calls["B/care"]["text"]
    pair = core.project_pair(b_text, case["patient"])
    if rows["A"]["handoff"] != calls["A/care"]["text"]:
        raise core.CheckpointError("A Care handoff differs")
    if rows["B"]["handoff"] != b_text:
        raise core.CheckpointError("B Care handoff differs")
    if any(rows[cond]["care_source"] != "B/care" for cond in ("B", "C", "D")):
        raise core.CheckpointError("B/C/D Care source differs")
    if any(rows[cond]["handoff"] != pair[cond] for cond in ("C", "D")):
        raise core.CheckpointError("C/D projection differs")
    if core.reference_booking(case) != case["expected"]:
        raise core.CheckpointError("Reference booking differs")


def load_bank_and_order(bank_path, order_path, worker_index):
    if digest(bank_path) != BANK_SHA256 or digest(order_path) != ORDER_SHA256:
        raise RuntimeError("Frozen bank or work-order hash differs")
    bank = json.loads(bank_path.read_text())
    order = json.loads(order_path.read_text())
    spec = bank["protocol_spec"]
    if tuple(spec["contexts"]) != core.CONTEXTS or tuple(spec["conditions"]) != core.CONDITIONS:
        raise RuntimeError("Frozen contexts or conditions differ")
    if spec["no_tools_prefix"] != backends.NO_TOOLS_PREFIX:
        raise RuntimeError("Frozen visible task prefix differs")
    if spec["care_policy"] != core.CARE_POLICY or spec["detailed_instruction"] != core.DETAILED_INSTRUCTION:
        raise RuntimeError("Frozen policy or detailed instruction differs")
    if bank["counts"]["units_per_model"] != 192 or bank["counts"]["workflows_per_model"] != 768:
        raise RuntimeError("Frozen counts differ")
    if order["bank_sha256"] != BANK_SHA256 or order["worker_count"] != 8:
        raise RuntimeError("Frozen work order identity differs")
    flat = [i for seq in order["assignments"].values() for i in seq]
    if len(flat) != 192 or sorted(flat) != list(range(192)):
        raise RuntimeError("Work-order assignments overlap or omit units")
    for case in bank["cases"]:
        if core.reference_booking(case) != case["expected"]:
            raise RuntimeError(f"Reference booking differs for {case['id']}")
    all_units = [(case, context, repeat) for case in bank["cases"]
                 for context in core.CONTEXTS for repeat in (1, 2)]
    indices = order["assignments"][f"worker_{worker_index}"]
    if len(indices) != 24:
        raise RuntimeError("Worker assignment count differs")
    return bank, indices, [all_units[i] for i in indices]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bank", type=Path, required=True)
    ap.add_argument("--order", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--worker-index", type=int, choices=range(8), required=True)
    ap.add_argument("--validate-only", action="store_true")
    args = ap.parse_args()
    bank, indices, units = load_bank_and_order(args.bank, args.order, args.worker_index)
    plan_sha = BANK_SHA256
    config = {"backend": "local_transformers", "model": MODEL_ID,
              "model_path": str(MODEL_DIR), "revision": REVISION,
              "thinking_enabled": True, "do_sample": True,
              "temperature": 0.6, "top_p": 0.95, "top_k": 20,
              "min_p": 0.0, "max_new_tokens": MAX_NEW_TOKENS,
              "seed": SEED, "precision": "bfloat16",
              "chat_template_enable_thinking": True,
              "visible_prefix": bank["protocol_spec"]["no_tools_prefix"]}
    manifest = {"label": "held-out/full", "execution_version": "qwen32_heldout_v1",
                "bank_sha256": BANK_SHA256, "work_order_sha256": ORDER_SHA256,
                "worker_index": args.worker_index, "unit_indices": indices,
                "unit_files": [base.unit_filename(*u) for u in units],
                "config": config,
                "source_sha256": {name: digest(STAGE2 / name) for name in
                                  ("stage2_core.py", "stage2_backends.py",
                                   "stage2_runner.py")},
                "driver_sha256": digest(__file__), "pbs_project": "REDACTED_PBS_PROJECT"}
    if manifest["source_sha256"] != SOURCE_SHA256:
        raise RuntimeError("Frozen Stage 2 source hashes differ")
    if args.validate_only:
        print(json.dumps(manifest, indent=2))
        return
    if not os.environ.get("PBS_JOBID"):
        raise RuntimeError("Live held-out inference must run in a PBS compute job")
    if os.environ.get("PBS_PROJECT") not in (None, "REDACTED_PBS_PROJECT"):
        raise RuntimeError("PBS project differs from approved pilot project")
    out = args.out.expanduser().resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (out / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        mp = out / "manifest.json"
        if mp.is_file() and json.loads(mp.read_text()) != manifest:
            raise RuntimeError("Manifest mismatch: use a new output directory")
        if not mp.is_file():
            core.atomic_json(mp, manifest)
        backend = Qwen32Backend(out / "events", bank["protocol_spec"]["no_tools_prefix"])
        core.atomic_json(out / "summary.json", progress(out, units, plan_sha))
        for case, context, repeat in units:
            unit_id = f"{case['id']}|{context}|r{repeat}"
            path = out / base.unit_filename(case, context, repeat)

            def call(stage, condition, prompt):
                call_id = f"{plan_sha}|{MODEL_ID}|{unit_id}|{condition}/{stage}"
                reply = backend.call(prompt, call_id)
                if reply.get("reported_model") != MODEL_ID or reply.get("tool_activity_detected"):
                    raise RuntimeError("Unexpected model metadata or tool activity")
                return reply

            try:
                core.run_unit(case, context, repeat, path, call)
                if (case, context, repeat) == units[0]:
                    verify_first_unit(case, context, repeat, path)
                    core.atomic_json(out / "first_unit_integrity.json", {
                        "unit_id": unit_id, "status": "passed",
                        "bank_sha256": BANK_SHA256,
                        "time_utc": datetime.now(timezone.utc).isoformat()})
            except BaseException as exc:
                core.atomic_json(out / "run_error.json", {
                    "unit_id": unit_id, "error_type": type(exc).__name__,
                    "error": str(exc), "traceback": traceback.format_exc(),
                    "time_utc": datetime.now(timezone.utc).isoformat()})
                p = progress(out, units, plan_sha)
                p["status"] = "blocked_or_failed"
                core.atomic_json(out / "summary.json", p)
                raise
            p = progress(out, units, plan_sha)
            p["status"] = "running"
            core.atomic_json(out / "summary.json", p)
            print(f"completed {unit_id}", flush=True)
        p = progress(out, units, plan_sha)
        p["status"] = "complete"
        core.atomic_json(out / "summary.json", p)
        print(json.dumps({"units_complete": p["units_complete"],
                          "completed_workflows": p["completed_workflows"],
                          "saved_model_responses": p["saved_model_responses"]}), flush=True)


if __name__ == "__main__":
    main()
