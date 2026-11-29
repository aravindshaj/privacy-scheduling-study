#!/usr/bin/env python3
"""Freeze a balanced execution order without inspecting evaluation outputs."""

import hashlib
import json
from pathlib import Path
import random
import sys

SEED = 20261128
EXPECTED_BANK_SHA256 = "ecf0ee1e4a474b1778e61196485d16e08b692d3cfbf6149713e5139ad5ad968d"


def main() -> None:
    bank_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    actual = hashlib.sha256(bank_path.read_bytes()).hexdigest()
    if actual != EXPECTED_BANK_SHA256:
        raise ValueError(f"Held-out bank hash mismatch: {actual}")
    bank = json.loads(bank_path.read_text())
    if len(bank["cases"]) != 48 or bank["counts"]["units_per_model"] != 192:
        raise ValueError("Unexpected held-out bank shape")
    if bank["protocol_spec"]["contexts"] != ["original", "detailed"]:
        raise ValueError("Unexpected contexts")
    if bank["protocol_spec"]["repeats_per_record"] != 2:
        raise ValueError("Unexpected repeat count")
    rng = random.Random(SEED)
    blocks = {}
    for case in bank["cases"]:
        public_id = case["public_id"]
        block = blocks.setdefault(public_id, [])
        for context in bank["protocol_spec"]["contexts"]:
            for repeat in (1, 2):
                block.append({"case_id": case["id"], "context": context, "repeat": repeat})
    if len(blocks) != 24 or any(len(v) != 8 for v in blocks.values()):
        raise ValueError("Expected 24 public-calendar blocks of 8 units")
    keys = sorted(blocks)
    rng.shuffle(keys)
    for key in keys:
        rng.shuffle(blocks[key])
    # Interleave the calendars so every shard receives all contexts/repeats
    # and does not process a whole calendar as one serial block.
    order = [blocks[key][i] for i in range(8) for key in keys]
    if len({(x["case_id"], x["context"], x["repeat"]) for x in order}) != 192:
        raise ValueError("Duplicate or missing units")
    value = {"version": 1, "label": "held-out evaluation execution order",
             "bank_sha256": actual, "shuffle_seed": SEED, "order": order}
    if output_path.exists():
        if json.loads(output_path.read_text()) != value:
            raise ValueError("Existing frozen work order differs")
    else:
        output_path.write_text(json.dumps(value, indent=2) + "\n")
    print(hashlib.sha256(output_path.read_bytes()).hexdigest(), output_path)


if __name__ == "__main__":
    main()
