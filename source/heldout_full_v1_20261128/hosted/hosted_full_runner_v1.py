#!/usr/bin/env python3
"""Frozen held-out Carbon, Neon, and GPT-OSS PBS shard runner.

Each shard owns disjoint units. A per-shard lock and per-call start markers
prevent concurrent execution and unsafe automatic retry. No credentials are
embedded in this source or its output manifests.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import traceback


BANK_SHA256 = "ecf0ee1e4a474b1778e61196485d16e08b692d3cfbf6149713e5139ad5ad968d"
PROJECT = "REDACTED_PBS_PROJECT"
PROXY = "http://REDACTED_HOST:3128"
HERE = Path(__file__).resolve().parent
ACCOUNT_ROOT = Path.home() / "researcher/pragya-llm"
STAGE2 = ACCOUNT_ROOT / "stage2_pilot_20261128_TKhqZ1"
BANK = ACCOUNT_ROOT / "heldout_bank_v1_20261128/heldout_manifest.json"
SETTINGS = HERE / "hosted_settings_v1.json"
ORDER = HERE / "hosted_work_order_v1.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_frozen():
    if sha(BANK) != BANK_SHA256:
        raise RuntimeError("Held-out bank SHA-256 differs from frozen version")
    bank = json.loads(BANK.read_text())
    settings = json.loads(SETTINGS.read_text())
    order = json.loads(ORDER.read_text())
    if settings["bank_sha256"] != BANK_SHA256 or order["bank_sha256"] != BANK_SHA256:
        raise RuntimeError("Hosted settings/order refer to a different bank")
    if (bank["counts"]["units_per_model"] != 192 or
            bank["counts"]["workflows_per_model"] != 768 or
            bank["counts"]["maximum_successful_generation_calls_per_model"] != 1920 or
            len(bank["cases"]) != 48 or len(order["order"]) != 192):
        raise RuntimeError("Held-out protocol counts differ")
    if (bank["protocol_spec"]["conditions"] != ["A", "B", "C", "D"] or
            bank["protocol_spec"]["contexts"] != ["original", "detailed"] or
            bank["protocol_spec"]["repeats_per_record"] != 2 or
            bank["protocol_spec"]["no_tools_prefix"] != settings["no_tools_prefix"]):
        raise RuntimeError("Held-out protocol/prefix differs")
    expected = {(case["id"], context, repeat)
                for case in bank["cases"]
                for context in ("original", "detailed") for repeat in (1, 2)}
    observed = [(item["case_id"], item["context"], item["repeat"])
                for item in order["order"]]
    if len(observed) != len(expected) or set(observed) != expected:
        raise RuntimeError("Frozen work order has duplicate or missing units")
    for name, expected_hash in settings["source_sha256"].items():
        if name == "gptoss_stage2_pilot_v1.py":
            path = STAGE2 / "gptoss_coreweave_pilot_20261128_v1" / name
        else:
            path = STAGE2 / name
        if sha(path) != expected_hash:
            raise RuntimeError(f"Frozen pilot source changed: {name}")
    return bank, settings, order


def proxy_probe() -> dict:
    command = ["curl", "--proxy", PROXY, "--noproxy", "", "--silent",
               "--show-error", "--connect-timeout", "10", "--max-time", "20",
               "--output", "/dev/null", "--write-out", "CONNECT=%{http_connect} HTTP=%{http_code}",
               "https://pypi.org/simple/pip/"]
    process = subprocess.run(command, capture_output=True, text=True, timeout=25)
    output = process.stdout.strip()
    result = {"checked_utc": now(), "host": platform.node(),
              "exit_code": process.returncode, "status": output,
              "stderr": process.stderr.strip()[:500]}
    if process.returncode != 0 or output != "CONNECT=200 HTTP=200":
        raise RuntimeError(f"Proxy61 not authorized on this compute node: {result}")
    return result


def progress(out: Path, units: list[tuple[dict, str, int]], model: str,
             settings_hash: str, order_hash: str) -> dict:
    states = []
    for case, context, repeat in units:
        path = out / f"{case['id']}__{context}__r{repeat}.json"
        if path.exists():
            state = json.loads(path.read_text())
            if state.get("identity") != {"case_id": case["id"], "context": context,
                                          "repeat": repeat}:
                raise RuntimeError(f"Checkpoint identity mismatch: {path}")
            states.append(state)
    rows = [row for state in states for row in state.get("results", {}).values()]
    calls = [rec for state in states for rec in state.get("model_calls", {}).values()]
    unresolved = [{"identity": state["identity"], "call": key, "attempt": value}
                  for state in states
                  for key, value in state.get("call_attempts", {}).items()
                  if key not in state.get("model_calls", {})]
    times = [x.get("wall_seconds") for x in calls]
    times = [x for x in times if isinstance(x, (int, float))]
    costs = [x.get("usage", {}).get("cost") for x in calls
             if isinstance(x.get("usage"), dict)]
    costs = [x for x in costs if isinstance(x, (int, float))]
    return {"label": "held-out/full", "model": model,
            "bank_sha256": BANK_SHA256, "settings_sha256": settings_hash,
            "work_order_sha256": order_hash, "units_planned": len(units),
            "units_complete": sum(len(s.get("results", {})) == 4 for s in states),
            "completed_workflows": len(rows), "saved_model_responses": len(calls),
            "unresolved_attempts": unresolved,
            "truncated_calls": sum(bool(x.get("truncated")) for x in calls),
            "tool_activity_calls": sum(bool(x.get("tool_activity_detected")) for x in calls),
            "observed_cost_usd": round(sum(costs), 8),
            "timed_calls": len(times), "wall_seconds_sum": round(sum(times), 3),
            "wall_seconds_mean": round(statistics.mean(times), 3) if times else None,
            "updated_utc": now()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("carbon", "neon", "gptoss"), required=True)
    parser.add_argument("--shard-index", type=int, required=True)
    parser.add_argument("--max-new-units", type=int, default=0)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    bank, settings, order = load_frozen()
    cfg = settings["models"][args.model]
    shard_count = cfg["shard_count"]
    if not 0 <= args.shard_index < shard_count or args.max_new_units < 0:
        parser.error("Invalid shard or max-new-units")
    by_id = {case["id"]: case for case in bank["cases"]}
    units = [(by_id[item["case_id"]], item["context"], item["repeat"])
             for index, item in enumerate(order["order"])
             if index % shard_count == args.shard_index]
    settings_hash, order_hash = sha(SETTINGS), sha(ORDER)
    if args.validate_only:
        print(json.dumps({"model": args.model, "shard_index": args.shard_index,
                          "shard_count": shard_count, "units": len(units),
                          "bank_sha256": BANK_SHA256,
                          "settings_sha256": settings_hash,
                          "work_order_sha256": order_hash,
                          "first_unit": units[0][0]["id"] + "|" + units[0][1] +
                                        "|r" + str(units[0][2])}, indent=2))
        return
    if not os.environ.get("PBS_JOBID"):
        raise RuntimeError("Live held-out generation requires a PBS compute job")
    if os.environ.get("PBS_PROJECT") not in (None, PROJECT):
        raise RuntimeError("PBS project differs from frozen project")
    for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        os.environ[key] = PROXY
    os.environ["no_proxy"] = os.environ["NO_PROXY"] = "localhost,127.0.0.1,::1,.iitd.ac.in"
    sys.path.insert(0, str(STAGE2))
    import stage2_core
    import stage2_backends_runtime_v4 as hosted_backend
    if hosted_backend.NO_TOOLS_PREFIX != settings["no_tools_prefix"]:
        raise RuntimeError("Frozen visible no-tools instruction changed")
    if cfg["backend"] == "huggingface_router_openai_compatible":
        from huggingface_hub import get_token
        sys.path.insert(0, str(STAGE2 / "gptoss_coreweave_pilot_20261128_v1"))
        import gptoss_stage2_pilot_v1 as gptoss
        actual_hash = hashlib.sha256(json.dumps(gptoss.CONFIG, sort_keys=True).encode()).hexdigest()
        if actual_hash != cfg["pilot_config_sha256"]:
            raise RuntimeError("GPT-OSS pilot configuration hash changed")
        token = get_token()
        if not token:
            raise RuntimeError("Existing Hugging Face token unavailable in PBS environment")
    else:
        gptoss, token = None, None

    out = HERE / "results" / args.model / f"shard_{args.shard_index}"
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    manifest = {"label": "held-out/full", "runner_version": 1,
                "bank_sha256": BANK_SHA256, "settings_sha256": settings_hash,
                "work_order_sha256": order_hash,
                "runner_sha256": sha(Path(__file__)),
                "source_sha256": settings["source_sha256"],
                "model": cfg, "shard_index": args.shard_index,
                "shard_count": shard_count,
                "units": [f"{case['id']}|{context}|r{repeat}"
                          for case, context, repeat in units], "project": PROJECT}
    with (out / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another runner owns this shard") from None
        manifest_path = out / "manifest.json"
        if manifest_path.exists():
            if json.loads(manifest_path.read_text()) != manifest:
                raise RuntimeError("Shard manifest conflict; preserve existing output")
        else:
            stage2_core.atomic_json(manifest_path, manifest)
        probe = proxy_probe()
        stage2_core.atomic_json(out / "last_proxy_probe.json", probe)
        if gptoss is not None:
            stage2_core.atomic_json(out / "provider_preflight.json", gptoss.preflight(token))
            backend = gptoss.CoreWeaveBackend(out / "events", token,
                                              settings["no_tools_prefix"])
        else:
            backend = hosted_backend.HostedBackend(
                cfg["requested_model"], out / "events", effort=cfg["effort"],
                no_tools_prefix=settings["no_tools_prefix"], proxy_url=PROXY)
        stage2_core.atomic_json(out / "summary.json", progress(
            out, units, cfg["requested_model"], settings_hash, order_hash))
        new_units = 0
        for case, context, repeat in units:
            path = out / f"{case['id']}__{context}__r{repeat}.json"
            if path.exists() and len(json.loads(path.read_text()).get("results", {})) == 4:
                continue
            # Check authorization before marking a new model attempt in the
            # checkpoint. Mid-unit failures remain uncertain for inspection.
            stage2_core.atomic_json(out / "last_proxy_probe.json", proxy_probe())
            unit_id = f"{case['id']}|{context}|r{repeat}"

            def call(stage: str, condition: str, prompt: str) -> dict:
                call_id = (BANK_SHA256 + "|" + settings_hash + "|" +
                           cfg["requested_model"] + "|" + unit_id + "|" +
                           condition + "/" + stage)
                if gptoss is not None:
                    response = backend.call(prompt, call_id)
                    if (response.get("reported_model") != cfg["reported_model_expected"] or
                            response.get("provider_reported", "").lower() != "coreweave"):
                        raise RuntimeError("GPT-OSS model/provider metadata mismatch")
                else:
                    limits = cfg["transport_timeout"].get(
                        "B/care" if (condition, stage) == ("B", "care") else "other",
                        cfg["transport_timeout"].get("all"))
                    backend.print_timeout = limits["cli"]
                    backend.timeout_seconds = limits["python_seconds"]
                    response = backend.call(prompt, call_id)
                    if response.get("reported_model") != cfg["reported_model_expected"]:
                        raise RuntimeError("Antigravity model metadata mismatch")
                if response.get("tool_activity_detected"):
                    raise RuntimeError("Tool activity detected")
                return response

            try:
                stage2_core.run_unit(case, context, repeat, path, call)
            except BaseException as exc:
                stage2_core.atomic_json(out / "run_error.json", {
                    "unit_id": unit_id, "error_type": type(exc).__name__,
                    "error": str(exc), "traceback": traceback.format_exc(),
                    "at_utc": now(), "pbs_jobid": os.environ.get("PBS_JOBID"),
                    "host": platform.node()})
                state = progress(out, units, cfg["requested_model"], settings_hash, order_hash)
                state["status"] = "blocked_or_uncertain"
                stage2_core.atomic_json(out / "summary.json", state)
                raise
            new_units += 1
            state = progress(out, units, cfg["requested_model"], settings_hash, order_hash)
            state["status"] = "running"
            stage2_core.atomic_json(out / "summary.json", state)
            print(f"{now()} {args.model} completed {unit_id} "
                  f"units={state['units_complete']}/{state['units_planned']}", flush=True)
            if args.max_new_units and new_units >= args.max_new_units:
                break
        state = progress(out, units, cfg["requested_model"], settings_hash, order_hash)
        state["status"] = "complete" if state["units_complete"] == len(units) else "partial"
        stage2_core.atomic_json(out / "summary.json", state)
        print(json.dumps({"model": args.model, "shard": args.shard_index,
                          "status": state["status"], "units": state["units_complete"],
                          "workflows": state["completed_workflows"],
                          "calls": state["saved_model_responses"]}), flush=True)


if __name__ == "__main__":
    main()
