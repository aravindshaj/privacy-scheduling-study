#!/usr/bin/env python3
"""Produce a read-only SHA-256 manifest for a completed artifact tree."""

import hashlib
import json
from pathlib import Path
import sys


root = Path(sys.argv[1]).resolve()
files = {}
for path in root.rglob("*"):
    if path.is_file():
        h = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                h.update(block)
        files[str(path.relative_to(root))] = h.hexdigest()
print(json.dumps(files, sort_keys=True))
