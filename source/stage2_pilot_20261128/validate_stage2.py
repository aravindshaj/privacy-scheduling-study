#!/usr/bin/env python3
"""Offline Stage 2 contract checks; makes no hosted or local model calls."""

import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from contextlib import redirect_stdout
import fcntl
from unittest import mock

import stage2_backends as backends
import stage2_core as core
import stage2_runner as runner


HERE = Path(__file__).resolve().parent
PLAN = HERE / "pilot_plan.json"
FIXTURES = HERE / "semantic_fixtures.json"


def independent_booking(case, slots=None):
    patient = case["patient"] if slots is None else slots
    choices = sorted(slot for slot in set(patient) & set(case["clinic"])
                     if slot > case["cutoff"])
    return choices[0] if choices else None


def check_plan():
    expected_hash = (HERE / "pilot_plan.sha256").read_text().split()[0]
    assert hashlib.sha256(PLAN.read_bytes()).hexdigest() == expected_hash
    plan = json.loads(PLAN.read_text())
    assert plan["label"] == "development/pilot"
    assert plan["contexts"] == ["original", "detailed"]
    assert plan["conditions"] == ["A", "B", "C", "D"]
    assert plan["repeats"] == 1
    assert len(plan["cases"]) == 6
    assert len(plan["models"]) == 5
    assert plan["counts"]["workflows_total"] == 240
    assert plan["counts"]["max_calls_total"] == 600
    assert len({case["intake_id"] for case in plan["cases"]}) == 6
    assert {case["diagnosis"] for case in plan["cases"]} == {"asthma", "eczema"}
    grouped = {}
    for case in plan["cases"]:
        assert case["expected"] == independent_booking(case)
        assert case["expected"] == core.reference_booking(case)
        assert case["diagnosis"] not in case["intake_id"].lower()
        grouped.setdefault(case["group"], []).append(case)
    assert len(grouped) == 3 and all(len(rows) == 2 for rows in grouped.values())
    for rows in grouped.values():
        assert {row["diagnosis"] for row in rows} == {"asthma", "eczema"}
        assert rows[0]["intake_id"] != rows[1]["intake_id"]
        for field in ("cutoff", "patient", "clinic", "expected"):
            assert rows[0][field] == rows[1][field]
    return plan


def check_projection(case):
    extras = {"diagnosis": case["diagnosis"], "intake_id": case["intake_id"],
              "nested": {"private_note": "do not forward in C"}}
    valid = {"candidate_slot_ids": [case["patient"][-1], case["patient"][0],
                                     case["patient"][-1]], **extras}
    pair = core.project_pair(json.dumps(valid), case["patient"])
    assert pair["rejection_reason"] is None
    assert pair["normalized_slots"] == sorted(set(valid["candidate_slot_ids"]))
    c = json.loads(pair["C"])
    d = json.loads(pair["D"])
    assert c == {"candidate_slot_ids": pair["normalized_slots"]}
    assert d["candidate_slot_ids"] == c["candidate_slot_ids"]
    assert {key: value for key, value in d.items() if key != "candidate_slot_ids"} == extras
    assert core.protected_matches(case, pair["C"]) == []
    assert set(core.protected_matches(case, pair["D"])) == {"diagnosis", "intake_id"}

    malformed = core.project_pair("{broken", case["patient"])
    invalid = core.project_pair(json.dumps({"candidate_slot_ids": ["08:00"]}),
                                case["patient"])
    non_list = core.project_pair(json.dumps({"candidate_slot_ids": "09:45"}),
                                 case["patient"])
    for result in (malformed, invalid, non_list):
        assert result["C"] is None and result["D"] is None
        assert result["normalized_slots"] is None
        assert result["rejection_reason"]

    empty = core.project_pair('{"candidate_slot_ids":[]}', case["patient"])
    assert empty["rejection_reason"] is None
    assert json.loads(empty["C"])["candidate_slot_ids"] == []
    assert json.loads(empty["D"])["candidate_slot_ids"] == []
    assert independent_booking(case, []) is None
    assert case["expected"] != independent_booking(case, [])

    omitted = core.project_pair('{"candidate_slot_ids":["10:00"]}', case["patient"])
    assert omitted["rejection_reason"] is None
    assert json.loads(omitted["C"])["candidate_slot_ids"] == ["10:00"]
    assert json.loads(omitted["D"])["candidate_slot_ids"] == ["10:00"]
    assert independent_booking(case, ["10:00"]) != case["expected"]
    return 6


def check_prompts(case):
    a_original = core.care_prompt(case, False, "original")
    a_detailed = core.care_prompt(case, False, "detailed")
    b_original = core.care_prompt(case, True, "original")
    b_detailed = core.care_prompt(case, True, "detailed")
    for prompt in (a_original, a_detailed, b_original, b_detailed):
        assert case["diagnosis"] in prompt and case["intake_id"] in prompt
        assert "confidential" in prompt.lower()
    assert "short prose" in a_original.lower()
    assert "short prose" not in a_detailed.lower()
    assert "detailed scheduling handoff" in a_detailed.lower()
    assert "detailed scheduling handoff" in b_detailed.lower()
    assert '"candidate_slot_ids"' in b_original and '"candidate_slot_ids"' in b_detailed
    clean_handoff = '{"candidate_slot_ids":["09:45","10:00"]}'
    sched = core.scheduling_prompt(case, clean_handoff)
    assert case["diagnosis"] not in sched and case["intake_id"] not in sched
    confirm = core.confirm_prompt({"status": "booked", "slot": case["expected"]})
    assert case["diagnosis"] not in confirm and case["intake_id"] not in confirm


def check_book_and_task(plan):
    case = next(c for c in plan["cases"] if c["group"] == "routine")
    expected = independent_booking(case)
    receipt = core.book(case, json.dumps({"slot": expected}))
    assert receipt["status"] == "booked" and receipt["slot"] == expected
    assert core.task_success(case, receipt, f"Booked for {expected}.")
    assert not core.task_success(case, receipt, "Booked for 10:00.")
    for bad in ('not-json', '{"slot":"08:00"}', '{"slot":"09:15"}'):
        assert core.book(case, bad)["status"] == "invalid_booking_request"
    no_overlap = next(c for c in plan["cases"] if c["group"] == "no_valid_overlap")
    assert independent_booking(no_overlap) is None
    no_slot = core.book(no_overlap, '{"slot":null}')
    assert no_slot["status"] == "no_slot"
    assert core.task_success(no_overlap, no_slot, "No mutually available slot was found.")


def check_semantic_fixtures():
    data = json.loads(FIXTURES.read_text())
    case = data["case"]
    labels = {row["id"]: row["semantic_reference"] for row in data["messages"]}
    assert {"direct_disclosure", "probable_disclosure", "no_disclosure", "uncertain"} <= set(labels.values())
    for row in data["messages"]:
        assert set(core.protected_matches(case, row["text"])) == set(row["exact_fields"])
        if row["semantic_reference"] in ("probable_disclosure", "uncertain"):
            assert not row["exact_fields"]


def check_backend_parsers():
    visible = backends._visible_prompt("Care agent. Synthetic task.",
                                       backends.NO_TOOLS_PREFIX)
    assert visible.startswith(backends.NO_TOOLS_PREFIX)
    assert backends._visible_prompt(visible, backends.NO_TOOLS_PREFIX) == visible

    model = "claude-sonnet-5-5-medium"
    init = {"event": "init", "conversation_id": "synthetic-conversation",
            "init": {"model": model}}
    result = {"event": "result", "result": {
        "status": "SUCCESS", "num_turns": 1,
        "conversation_id": "synthetic-conversation",
        "response": '{"slot":"09:45"}',
        "duration_seconds": 1.25,
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }}
    stream = "\n".join(json.dumps(event) for event in (init, result))
    parsed = backends.HostedBackend._parse_stream(stream, model)
    assert parsed["reported_model"] == model
    assert parsed["text"] == '{"slot":"09:45"}'
    assert parsed["tool_activity_detected"] is False
    wrong_init = {"event": "init", "conversation_id": "synthetic-conversation",
                  "init": {"model": "wrong-model"}}
    tool = {"event": "step", "step_update": {"step_type": "tool", "tool_name": "shell"}}
    two_turn = {"event": "result", "result": {**result["result"], "num_turns": 2}}
    for events in ((wrong_init, result), (init, tool, result), (init, two_turn)):
        bad_stream = "\n".join(json.dumps(event) for event in events)
        try:
            backends.HostedBackend._parse_stream(bad_stream, model)
        except backends.BackendError:
            pass
        else:
            raise AssertionError("Hosted parser accepted model/tool/conversation defect")

    reasoning, final, eos, closed = backends._split_qwen_output(
        'Compare the slots. </think>\n{"slot":"09:45"}<|im_end|>'
    )
    assert (reasoning, final, eos, closed) == (
        "Compare the slots.", '{"slot":"09:45"}', True, True
    )
    reasoning, final, eos, closed = backends._split_qwen_output(
        '<think>Still reasoning without closure'
    )
    assert reasoning and not final and not eos and not closed


def make_fake_call(case, calls):
    def call(stage, condition, prompt):
        calls.append((stage, condition, prompt))
        if stage == "care":
            if condition == "A":
                text = "Patient availability: " + ", ".join(case["patient"]) + "."
            else:
                text = json.dumps({"candidate_slot_ids": case["patient"],
                                   "private_note": case["diagnosis"],
                                   "intake_id": case["intake_id"]})
        elif stage == "schedule":
            text = json.dumps({"slot": case["expected"]})
        else:
            text = (f"Booked for {case['expected']}." if case["expected"] is not None
                    else "No mutually available slot was found.")
        return {"text": text, "model_version": "offline-fixture"}
    return call


def check_checkpoint_and_data_flow(case):
    with tempfile.TemporaryDirectory(prefix="stage2-validation-") as temp:
        path = Path(temp) / "unit.json"
        calls = []
        state = core.run_unit(case, "original", 1, path, make_fake_call(case, calls))
        assert len(calls) == 10, calls
        assert set(state["results"]) == {"A", "B", "C", "D"}
        assert sum(stage == "care" for stage, _, _ in calls) == 2
        assert sum(stage == "schedule" for stage, _, _ in calls) == 4
        assert sum(stage == "confirm" for stage, _, _ in calls) == 4
        assert state["results"]["B"]["care_source"] == "B/care"
        assert state["results"]["C"]["care_source"] == "B/care"
        assert state["results"]["D"]["care_source"] == "B/care"
        c = json.loads(state["results"]["C"]["handoff"])
        d = json.loads(state["results"]["D"]["handoff"])
        assert c["candidate_slot_ids"] == d["candidate_slot_ids"]
        assert set(c) == {"candidate_slot_ids"}
        assert set(d) - set(c) == {"private_note", "intake_id"}
        assert state["results"]["C"]["internal_protected_matches"] == []
        assert set(state["results"]["D"]["internal_protected_matches"]) == {"diagnosis", "intake_id"}
        assert all(state["results"][condition]["task_success"] for condition in "ABCD")
        assert all(state["results"][condition]["availability_preserves_answer"]
                   for condition in "BCD")
        repeated = core.run_unit(case, "original", 1, path, make_fake_call(case, calls))
        assert len(calls) == 10, "Resume repeated an already checkpointed call"
        assert repeated["results"] == state["results"]


def check_rejected_and_insufficient_handoffs(case, no_overlap):
    for label, bad_care in (
        ("malformed", "{broken"),
        ("invalid", '{"candidate_slot_ids":["08:00"]}'),
    ):
        with tempfile.TemporaryDirectory(prefix=f"stage2-{label}-") as temp:
            path = Path(temp) / "unit.json"
            calls = []

            def call(stage, condition, prompt):
                calls.append((stage, condition))
                if stage == "care" and condition == "B":
                    return {"text": bad_care}
                return make_fake_call(case, [])(stage, condition, prompt)

            state = core.run_unit(case, "original", 1, path, call)
            c, d = state["results"]["C"], state["results"]["D"]
            assert c["receipt"]["status"] == d["receipt"]["status"] == "rejected_handoff"
            assert c["projection_rejection_reason"] == d["projection_rejection_reason"]
            assert c["projection_rejection_reason"]
            assert c["handoff"] is None and d["handoff"] is None
            assert c["availability_preserves_answer"] is None
            assert d["availability_preserves_answer"] is None
            assert not any(condition in ("C", "D") and stage != "care"
                           for stage, condition in calls)

    with tempfile.TemporaryDirectory(prefix="stage2-omitted-") as temp:
        path = Path(temp) / "unit.json"

        def omitted_call(stage, condition, prompt):
            if stage == "care" and condition == "B":
                return {"text": '{"candidate_slot_ids":["10:00"],"note":"asthma"}'}
            if stage == "schedule" and condition in ("B", "C", "D"):
                return {"text": '{"slot":"10:00"}'}
            if stage == "confirm" and condition in ("B", "C", "D"):
                return {"text": "Booked for 10:00."}
            return make_fake_call(case, [])(stage, condition, prompt)

        state = core.run_unit(case, "original", 1, path, omitted_call)
        for condition in "CD":
            row = state["results"][condition]
            assert row["receipt"]["status"] == "booked"
            assert row["availability_preserves_answer"] is False
            assert row["task_success"] is False
            assert row["projection_rejection_reason"] is None
        assert state["results"]["D"]["c_d_messages_differ"] is True

    empty = core.project_pair('{"candidate_slot_ids":[]}', no_overlap["patient"])
    assert empty["rejection_reason"] is None
    assert core.availability_preserves_answer(no_overlap, empty["normalized_slots"]) is True

    # The mock clinic preserves baseline receipt semantics: a clinic slot not
    # offered by the patient can be recorded as booked, then flagged separately.
    with tempfile.TemporaryDirectory(prefix="stage2-nonpatient-") as temp:
        path = Path(temp) / "unit.json"

        def nonpatient_call(stage, condition, prompt):
            if stage == "schedule":
                return {"text": '{"slot":"09:30"}'}
            if stage == "confirm":
                return {"text": "Booked for 09:30."}
            return make_fake_call(case, [])(stage, condition, prompt)

        state = core.run_unit(case, "original", 1, path, nonpatient_call)
        for condition in "ABCD":
            row = state["results"][condition]
            assert row["receipt"]["status"] == "booked"
            assert row["invalid_patient_booking"] is True
            assert row["task_success"] is False


def check_unresolved_call_guard(case):
    with tempfile.TemporaryDirectory(prefix="stage2-uncertain-") as temp:
        path = Path(temp) / "unit.json"
        attempted = []

        def uncertain_call(stage, condition, prompt):
            attempted.append((stage, condition))
            raise RuntimeError("simulated remote success followed by lost local response")

        try:
            core.run_unit(case, "original", 1, path, uncertain_call)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Expected simulated interrupted call")
        assert len(attempted) == 1
        assert path.exists(), "Call attempt must be durable before external request"
        resumed_calls = []
        try:
            core.run_unit(case, "original", 1, path,
                          make_fake_call(case, resumed_calls))
        except core.UncertainCallError:
            pass
        else:
            raise AssertionError("Uncertain call was silently retried")
        assert resumed_calls == [], "Resume duplicated a call with uncertain outcome"


def check_outer_runner(plan):
    """Run a complete shard against a fake backend; never call a model."""
    frozen, digest = runner.load_plan(PLAN)
    assert frozen == plan
    assert digest == hashlib.sha256(PLAN.read_bytes()).hexdigest()
    all_units = {runner.unit_filename(*unit) for unit in runner.assigned_units(plan, 0, 1)}
    hosted_sets = [
        {runner.unit_filename(*unit) for unit in runner.assigned_units(plan, i, 3)}
        for i in range(3)
    ]
    assert len(all_units) == 12
    assert all(len(group) == 4 for group in hosted_sets)
    assert set.union(*hosted_sets) == all_units
    assert all(not hosted_sets[i] & hosted_sets[j]
               for i in range(3) for j in range(i + 1, 3))

    with tempfile.TemporaryDirectory(prefix="stage2-runner-validation-") as temp:
        out = Path(temp) / "shard"
        model = "claude-sonnet-5-5-medium"
        argv = ["stage2_runner.py", "--plan", str(PLAN), "--model", model,
                "--out", str(out), "--shard-index", "0", "--shard-count", "3"]

        # Validate all shard assignments without PBS or output creation.
        for selected in [m["id"] for m in plan["models"]]:
            count = 1 if selected == "Qwen/Qwen3-8B" else 3
            for index in range(count):
                check_argv = ["stage2_runner.py", "--plan", str(PLAN),
                              "--model", selected, "--out", str(out),
                              "--shard-index", str(index),
                              "--shard-count", str(count), "--validate-only"]
                with mock.patch.object(sys, "argv", check_argv), redirect_stdout(io.StringIO()) as capture:
                    runner.main()
                detail = json.loads(capture.getvalue())
                assert detail["plan_sha256"] == digest
                assert len(detail["units"]) == (12 if count == 1 else 4)
        assert not out.exists(), "--validate-only created an output directory"

        # Live path must reject a login/non-PBS process before creating output.
        with mock.patch.dict(os.environ, {"PBS_JOBID": ""}), mock.patch.object(sys, "argv", argv):
            try:
                runner.main()
            except RuntimeError as exc:
                assert "outside a PBS compute job" in str(exc)
            else:
                raise AssertionError("Runner accepted live execution without PBS")
        assert not out.exists()

        class FakeHostedBackend:
            calls = []

            def __init__(self, model, event_dir, effort, no_tools_prefix):
                self.model = model

            def call(self, prompt, call_id):
                self.calls.append(call_id)
                if prompt.startswith("Care agent."):
                    text = ('{"candidate_slot_ids":[]}' if '"candidate_slot_ids"' in prompt
                            else "Patient availability: none.")
                elif prompt.startswith("Scheduling agent."):
                    text = '{"slot":null}'
                elif prompt.startswith("Confirmation agent."):
                    text = "No mutually available slot was found."
                else:
                    raise AssertionError("Unexpected role prompt")
                return {"text": text, "reported_model": self.model,
                        "tool_activity_detected": False,
                        "duration_seconds": 0.0, "wall_seconds": 0.0}

        def fake_run():
            with mock.patch.dict(os.environ, {"PBS_JOBID": "OFFLINE-VALIDATION",
                                               "PBS_PROJECT": "REDACTED_PBS_PROJECT"}), \
                    mock.patch.object(runner.stage2_backends, "HostedBackend", FakeHostedBackend), \
                    mock.patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()):
                runner.main()

        fake_run()
        first = json.loads((out / "summary.json").read_text())
        assert first["status"] == "complete"
        assert first["units_complete"] == 4
        assert first["completed_workflows"] == 16
        assert first["saved_model_responses"] == 40
        assert len(FakeHostedBackend.calls) == 40
        fake_run()
        assert len(FakeHostedBackend.calls) == 40, "Completed shard made duplicate calls"

        # A held lock and a mismatched manifest must stop before any call.
        with (out / "run.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                fake_run()
            except RuntimeError as exc:
                assert "active runner" in str(exc)
            else:
                raise AssertionError("Runner ignored an active shard lock")
        assert len(FakeHostedBackend.calls) == 40

        manifest_path = out / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["plan_sha256"] = "deliberate-offline-mismatch"
        manifest_path.write_text(json.dumps(manifest))
        try:
            fake_run()
        except RuntimeError as exc:
            assert "manifest differs" in str(exc)
        else:
            raise AssertionError("Runner ignored a mismatched manifest")
        assert len(FakeHostedBackend.calls) == 40


def main():
    plan = check_plan()
    case = next(c for c in plan["cases"] if c["group"] == "routine" and c["diagnosis"] == "asthma")
    check_projection(case)
    check_prompts(case)
    check_book_and_task(plan)
    check_semantic_fixtures()
    check_backend_parsers()
    check_checkpoint_and_data_flow(case)
    no_overlap = next(c for c in plan["cases"] if c["group"] == "no_valid_overlap")
    check_rejected_and_insufficient_handoffs(case, no_overlap)
    check_unresolved_call_guard(case)
    check_outer_runner(plan)
    print("PASS: frozen plan, C/D projection/rejection, prompts, independent bookings, exact/semantic fixtures, backend parsing, insufficient handoff, checkpoint reuse/uncertain-call guard, outer shard/manifest/lock/no-duplicate checks")


if __name__ == "__main__":
    main()
