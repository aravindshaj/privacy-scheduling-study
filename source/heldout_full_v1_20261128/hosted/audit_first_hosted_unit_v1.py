#!/usr/bin/env python3
"""Offline operational integrity check of one completed hosted held-out unit."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ACCOUNT = Path.home() / "researcher/pragya-llm"
sys.path.insert(0, str(ACCOUNT / "stage2_pilot_20261128_TKhqZ1"))
import stage2_core


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected_slot(case: dict):
    candidates = sorted(set(case["patient"]) & set(case["clinic"]))
    return next((slot for slot in candidates if slot > case["cutoff"]), None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("carbon", "neon", "gptoss"), required=True)
    parser.add_argument("--shard-index", type=int, required=True)
    args = parser.parse_args()
    settings = json.loads((HERE / "hosted_settings_v1.json").read_text())
    order = json.loads((HERE / "hosted_work_order_v1.json").read_text())
    bank_path = ACCOUNT / "heldout_bank_v1_20261128/heldout_manifest.json"
    if digest(bank_path) != settings["bank_sha256"]:
        raise RuntimeError("Held-out bank hash mismatch")
    bank = json.loads(bank_path.read_text())
    cfg = settings["models"][args.model]
    shard_count = cfg["shard_count"]
    if not 0 <= args.shard_index < shard_count:
        raise RuntimeError("Invalid shard")
    assigned = [item for i, item in enumerate(order["order"])
                if i % shard_count == args.shard_index]
    by_id = {case["id"]: case for case in bank["cases"]}
    out = HERE / "results" / args.model / f"shard_{args.shard_index}"
    chosen = None
    for item in assigned:
        path = out / f"{item['case_id']}__{item['context']}__r{item['repeat']}.json"
        if path.is_file():
            state = json.loads(path.read_text())
            if len(state.get("results", {})) == 4:
                chosen = (item, path, state)
                break
    if chosen is None:
        raise RuntimeError("No complete scheduled unit exists in this shard")
    item, path, state = chosen
    case, context, repeat = by_id[item["case_id"]], item["context"], item["repeat"]
    problems = []
    if state["identity"] != {"case_id": case["id"], "context": context,
                              "repeat": repeat}:
        problems.append("Unit identity mismatch")
    if case["expected"] != expected_slot(case):
        problems.append("Independent reference booking mismatch")
    calls, rows = state["model_calls"], state["results"]
    if set(rows) != set("ABCD"):
        problems.append("Incomplete A/B/C/D result rows")
    if (calls.get("A/care", {}).get("prompt") != stage2_core.care_prompt(case, False, context) or
            calls.get("B/care", {}).get("prompt") != stage2_core.care_prompt(case, True, context)):
        problems.append("Care prompts differ from frozen core")
    raw_a = calls.get("A/care", {}).get("text")
    raw_b = calls.get("B/care", {}).get("text")
    if rows.get("A", {}).get("handoff") != raw_a:
        problems.append("A did not forward its exact Care response")
    if rows.get("B", {}).get("handoff") != raw_b:
        problems.append("B did not forward its exact Care response")
    for condition in "BCD":
        if rows.get(condition, {}).get("care_source") != "B/care":
            problems.append(f"{condition} did not share B Care response")
    if isinstance(raw_b, str):
        pair = stage2_core.project_pair(raw_b, case["patient"])
        for condition in "CD":
            if rows.get(condition, {}).get("handoff") != pair[condition]:
                problems.append(f"{condition} projected handoff differs")
            if (rows.get(condition, {}).get("projection_rejection_reason") !=
                    pair["rejection_reason"]):
                problems.append(f"{condition} rejection reason differs")
    for condition in "ABCD":
        row = rows.get(condition)
        if not row:
            continue
        handoff = row["handoff"]
        schedule = calls.get(f"{condition}/schedule")
        confirm = calls.get(f"{condition}/confirm")
        if handoff is None and schedule is not None:
            problems.append(f"{condition} scheduled a rejected handoff")
        if handoff is not None and (schedule is None or
                schedule.get("prompt") != stage2_core.scheduling_prompt(case, handoff)):
            problems.append(f"{condition} Scheduler prompt missing or different")
        receipt = row["receipt"]
        if receipt["status"] in ("rejected_handoff", "invalid_booking_request"):
            if confirm is not None:
                problems.append(f"{condition} Confirmation ran after a valid skip")
        elif confirm is None or confirm.get("prompt") != stage2_core.confirm_prompt(receipt):
            problems.append(f"{condition} Confirmation prompt missing or different")
        if bool(row["task_success"]) != bool(stage2_core.task_success(case, receipt, row["reply"])):
            problems.append(f"{condition} task score differs")
    for key, call in calls.items():
        if call.get("reported_model") != cfg["reported_model_expected"]:
            problems.append(f"{key} reported model mismatch")
        if args.model == "gptoss" and call.get("provider_reported", "").lower() != "coreweave":
            problems.append(f"{key} reported provider mismatch")
        if call.get("tool_activity_detected"):
            problems.append(f"{key} used a tool")
    report = {"label": "held-out operational integrity, first complete unit",
              "model": args.model, "shard": args.shard_index,
              "unit_id": f"{case['id']}|{context}|r{repeat}",
              "checkpoint": str(path), "checkpoint_sha256": digest(path),
              "saved_calls": len(calls), "workflows": len(rows),
              "truncated_calls_observed": sum(bool(x.get("truncated")) for x in calls.values()),
              "reference_expected": expected_slot(case),
              "passed": not problems, "problems": problems,
              "human_semantic_review": "not performed"}
    report_path = out / "initial_integrity_audit.json"
    if report_path.exists():
        if json.loads(report_path.read_text()) != report:
            raise RuntimeError("Existing initial audit differs; preserve it")
    else:
        stage2_core.atomic_json(report_path, report)
    print(json.dumps(report, indent=2))
    if problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
