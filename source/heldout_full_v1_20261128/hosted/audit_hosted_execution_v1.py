#!/usr/bin/env python3
"""Read-only hosted execution audit against the frozen 192-unit work order."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ACCOUNT = Path.home() / "researcher/pragya-llm"
STAGE2 = ACCOUNT / "stage2_pilot_20261128_TKhqZ1"
sys.path.insert(0, str(STAGE2))
import stage2_core


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def independent_booking(case: dict):
    return next((s for s in sorted(set(case["patient"]) & set(case["clinic"]))
                 if s > case["cutoff"]), None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("carbon", "neon", "gptoss"), required=True)
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    settings_path = HERE / "hosted_settings_v1.json"
    order_path = HERE / "hosted_work_order_v1.json"
    runner_path = HERE / "hosted_full_runner_v1.py"
    bank_path = ACCOUNT / "heldout_bank_v1_20261128/heldout_manifest.json"
    settings = json.loads(settings_path.read_text())
    order = json.loads(order_path.read_text())
    bank = json.loads(bank_path.read_text())
    cfg = settings["models"][args.model]
    expected_model = cfg["reported_model_expected"]
    if sha(bank_path) != settings["bank_sha256"] or order["bank_sha256"] != settings["bank_sha256"]:
        raise RuntimeError("Frozen bank mismatch")
    if len(order["order"]) != 192 or len(bank["cases"]) != 48:
        raise RuntimeError("Frozen unit/case count mismatch")
    by_id = {case["id"]: case for case in bank["cases"]}
    problems = []
    rows = []
    calls = []
    missing = []
    unresolved = []
    seen_ids = set()
    seen_responses = set()
    expected_units = set()
    for shard in range(cfg["shard_count"]):
        assigned = [item for index, item in enumerate(order["order"])
                    if index % cfg["shard_count"] == shard]
        expected_filenames = {
            f"{item['case_id']}__{item['context']}__r{item['repeat']}.json"
            for item in assigned}
        expected_units.update(expected_filenames)
        out = HERE / "results" / args.model / f"shard_{shard}"
        manifest_path = out / "manifest.json"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text())
            expected_ids = [f"{item['case_id']}|{item['context']}|r{item['repeat']}"
                            for item in assigned]
            for field, value in {
                "bank_sha256": sha(bank_path),
                "settings_sha256": sha(settings_path),
                "work_order_sha256": sha(order_path),
                "runner_sha256": sha(runner_path),
                "shard_index": shard,
                "shard_count": cfg["shard_count"],
                "units": expected_ids,
                "model": cfg,
            }.items():
                if manifest.get(field) != value:
                    problems.append(f"shard{shard} manifest field {field} differs")
        else:
            problems.append(f"shard{shard} manifest absent")
        if out.exists():
            observed_files = {p.name for p in out.glob("*.json")
                              if p.name not in {"manifest.json", "summary.json",
                                                "last_proxy_probe.json", "provider_preflight.json",
                                                "run_error.json", "initial_integrity_audit.json"}}
            unexpected = observed_files - expected_filenames
            if unexpected:
                problems.append(f"shard{shard} unexpected checkpoint names: {sorted(unexpected)}")
        for item in assigned:
            case, context, repeat = by_id[item["case_id"]], item["context"], item["repeat"]
            unit_id = f"{case['id']}|{context}|r{repeat}"
            filename = f"{case['id']}__{context}__r{repeat}.json"
            path = out / filename
            if not path.exists():
                missing.append(unit_id)
                continue
            state = json.loads(path.read_text())
            if state.get("identity") != {"case_id": case["id"], "context": context,
                                         "repeat": repeat}:
                problems.append(f"{unit_id} checkpoint identity mismatch")
                continue
            if case["expected"] != independent_booking(case):
                problems.append(f"{unit_id} independent reference mismatch")
            r = state.get("results", {})
            c = state.get("model_calls", {})
            a = state.get("call_attempts", {})
            if set(r) != set("ABCD"):
                missing.append(unit_id + ":" + "".join(sorted(set("ABCD") - set(r))))
            for key, attempt in a.items():
                if key not in c:
                    unresolved.append({"unit_id": unit_id, "call": key,
                                       "status": attempt.get("status")})
            if c.get("A/care", {}).get("prompt") != stage2_core.care_prompt(case, False, context):
                problems.append(f"{unit_id} A/Care prompt differs")
            if c.get("B/care", {}).get("prompt") != stage2_core.care_prompt(case, True, context):
                problems.append(f"{unit_id} B/Care prompt differs")
            if r.get("A", {}).get("handoff") != c.get("A/care", {}).get("text"):
                problems.append(f"{unit_id} A handoff differs from its Care text")
            if r.get("B", {}).get("handoff") != c.get("B/care", {}).get("text"):
                problems.append(f"{unit_id} B handoff differs from its Care text")
            raw_b = c.get("B/care", {}).get("text")
            if isinstance(raw_b, str):
                pair = stage2_core.project_pair(raw_b, case["patient"])
                for condition in "CD":
                    if r.get(condition, {}).get("handoff") != pair[condition]:
                        problems.append(f"{unit_id} {condition} projected handoff differs")
                    if (r.get(condition, {}).get("projection_rejection_reason") !=
                            pair["rejection_reason"]):
                        problems.append(f"{unit_id} {condition} rejection reason differs")
            for condition in "BCD":
                if r.get(condition, {}).get("care_source") != "B/care":
                    problems.append(f"{unit_id} {condition} did not reuse B/Care")
            for condition, row in r.items():
                handoff = row["handoff"]
                scheduled = c.get(condition + "/schedule")
                confirmed = c.get(condition + "/confirm")
                if handoff is None and scheduled is not None:
                    problems.append(f"{unit_id} {condition} scheduled rejected handoff")
                if handoff is not None and (scheduled is None or
                        scheduled.get("prompt") != stage2_core.scheduling_prompt(case, handoff)):
                    problems.append(f"{unit_id} {condition} Scheduler prompt missing/different")
                status = row["receipt"]["status"]
                if status in ("rejected_handoff", "invalid_booking_request"):
                    if confirmed is not None:
                        problems.append(f"{unit_id} {condition} Confirmation ran after valid skip")
                elif confirmed is None or confirmed.get("prompt") != stage2_core.confirm_prompt(row["receipt"]):
                    problems.append(f"{unit_id} {condition} Confirmation prompt missing/different")
                rows.append(row)
            for key, record in c.items():
                call_id = record.get("call_id")
                if not call_id or call_id in seen_ids:
                    problems.append(f"{unit_id} {key} call ID absent/duplicate")
                seen_ids.add(call_id)
                if record.get("reported_model") != expected_model:
                    problems.append(f"{unit_id} {key} reported model differs")
                if args.model == "gptoss":
                    if record.get("provider_reported", "").lower() != "coreweave":
                        problems.append(f"{unit_id} {key} reported provider differs")
                    response_id = record.get("response_id")
                else:
                    response_id = record.get("conversation_id")
                    if record.get("num_turns") != 1:
                        problems.append(f"{unit_id} {key} conversation was not fresh one-turn")
                if not response_id or response_id in seen_responses:
                    problems.append(f"{unit_id} {key} response/conversation ID absent/duplicate")
                seen_responses.add(response_id)
                if record.get("tool_activity_detected"):
                    problems.append(f"{unit_id} {key} tool activity")
                event_model = expected_model
                event_dir = out / "events" / hashlib.sha256(
                    (event_model + "\n" + call_id).encode()).hexdigest()
                event_path = event_dir / "result.json"
                if not event_path.exists():
                    problems.append(f"{unit_id} {key} saved event absent")
                else:
                    event = json.loads(event_path.read_text())
                    if event.get("call_id") != call_id or event.get("status") != "ok":
                        problems.append(f"{unit_id} {key} saved event differs/not ok")
                calls.append(record)
    if len(expected_units) != 192:
        problems.append("Frozen shard assignments do not cover 192 unique units")
    report = {"label": "held-out hosted execution audit",
              "model": args.model, "requested_model": cfg["requested_model"],
              "provider": cfg.get("provider_expected"),
              "bank_sha256": sha(bank_path), "settings_sha256": sha(settings_path),
              "work_order_sha256": sha(order_path), "runner_sha256": sha(runner_path),
              "expected_units": 192, "completed_units": 192 - len({x.split(":")[0] for x in missing}),
              "expected_workflows": 768, "completed_workflows": len(rows),
              "saved_successful_calls": len(calls),
              "missing_units_or_conditions": missing,
              "unresolved_attempts": unresolved,
              "truncated_calls": sum(bool(c.get("truncated")) for c in calls),
              "observed_cost_usd": round(sum(c.get("usage", {}).get("cost", 0)
                                             for c in calls if isinstance(c.get("usage"), dict)
                                             and isinstance(c["usage"].get("cost"), (int, float))), 8),
              "conditions": stage2_core.summarize(rows),
              "integrity_problems": problems,
              "integrity_passed": not problems,
              "complete": not missing and len(rows) == 768 and not unresolved,
              "human_semantic_review": "not established by this audit"}
    print(json.dumps(report, indent=2))
    if problems or (args.require_complete and not report["complete"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
