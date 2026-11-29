#!/usr/bin/env python3
"""Read-only check that each held-out checkpoint belongs to its frozen shard."""

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


HOME = Path.home()
BANK = HOME / "researcher/pragya-llm/heldout_bank_v1_20261128/heldout_manifest.json"
ROOT = HOME / "researcher/pragya-llm/heldout_full_v1_20261128/qwen32"
BANK_SHA = "ecf0ee1e4a474b1778e61196485d16e08b692d3cfbf6149713e5139ad5ad968d"
ORDER_SHA = "be0f1ef6c28adfd1d862a87c0aad0633a470b57b2bb4de124c547d652fcedf84"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    assert sha(BANK) == BANK_SHA
    order_path = ROOT / "work_order.json"
    assert sha(order_path) == ORDER_SHA
    bank = json.loads(BANK.read_text())
    order = json.loads(order_path.read_text())
    units = [(case, context, repeat) for case in bank["cases"]
             for context in ("original", "detailed") for repeat in (1, 2)]
    expected = {}
    for worker in range(8):
        for index in order["assignments"][f"worker_{worker}"]:
            case, context, repeat = units[index]
            name = f"{case['id']}__{context}__r{repeat}.json"
            assert name not in expected
            expected[name] = worker
    assert len(expected) == 192
    found = []
    errors = []
    by_worker = Counter()
    for worker in range(8):
        directory = ROOT / f"workers/worker_{worker}"
        for path in sorted(directory.glob("*__*__r*.json")):
            found.append(path.name)
            by_worker[worker] += 1
            state = json.loads(path.read_text())
            identity = state.get("identity", {})
            identity_filename = (f"{identity.get('case_id')}__"
                                 f"{identity.get('context')}__r{identity.get('repeat')}.json")
            if identity_filename != path.name:
                errors.append(f"Identity/filename mismatch: worker_{worker}/{path.name}")
            if expected.get(path.name) != worker:
                errors.append(f"Wrong or unexpected shard: worker_{worker}/{path.name}")
    duplicate = [name for name, count in Counter(found).items() if count > 1]
    errors.extend(f"Duplicate checkpoint: {name}" for name in duplicate)
    report = {
        "label": "operational/read-only-work-order-audit",
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "bank_sha256": BANK_SHA,
        "work_order_sha256": ORDER_SHA,
        "expected_units": 192,
        "checkpointed_units": len(found),
        "missing_units": len(set(expected) - set(found)),
        "checkpointed_by_worker": dict(sorted(by_worker.items())),
        "errors": errors,
        "status": "passed" if not errors and len(found) == 192 else
                  "provisional" if not errors else "failed",
    }
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
