# Public release and reproducibility boundaries

This is a publication copy prepared on 29 November 2026. Original experiments, raw private archives, checkpoints, human exports and prior analysis versions were not modified.

## Preserved scientific content

- Frozen held-out inputs and seed assignments; actual producing-model identities.
- Original protocol/scoring core and recorded runner/configuration versions.
- Canonical successful calls, exact task prompts and final outputs, available reasoning text, usage and timings; incomplete checkpoints and recorded failure evidence.
- Original main analysis and supplementary A/B/C calculations, with their frozen and post-hoc distinctions.
- Locked human first-pass judgments, saved AI judgments, prior adjudications and explicit subsequent correction; no QA-only labels enter review results.

The public-prefix correction for `CHAL-0B386FDD31` changes only its adjudicated label to no disclosure. The first pass and prior decision remain available. The remaining `CHAL-4693486731` interpretation difference is preserved. The correction was human-approved after assistant explanation, not a new blinded judgment.

## Publication transformations

`provenance/source_to_release.jsonl` records original SHA-256 and release SHA-256 for each included source copy. Reformatting JSON and redacting infrastructure details can change bytes without changing scientific messages.

- Personal local paths become `__LOCAL_HOME__`; the original experiment root becomes `__STUDY_ROOT__`.
- Remote account paths and private network/host information become placeholders.
- Authentication fields are removed/redacted; conversation/session identifiers are consistently pseudonymized.
- No credentials, authentication refresh helpers, proprietary executables, model weights or unrelated documents are included.

The release verifier checks public hashes and specified credential/path patterns, including inside the compressed snapshot. This is a bounded check, not a guarantee that automated detection can recognize every conceivable secret.

## Offline replay

`analysis/reproduce.py` expands the snapshot under a fresh directory, resolves `__STUDY_ROOT__` there, and rebuilds the file-integrity inventory for those materialized public copies. This rebasing is explicit; it does not claim that a sanitized file has the original private-file hash.

It runs the original `analyze.py` and `verify_and_supplement.py`, followed by the three supplementary analyses. Numerical results and paired/cluster tables are compared against the published tables. Metadata such as execution time, machine paths and hashes of publication copies necessarily differs. Original source hashes and their scientific configuration identifiers remain documented.

The review checker independently reconstructs all saved label-agreement and confusion tables from `review_records.json`. It verifies message hashes and the retained first-pass/prefix-correction distinction. It does not recreate the historical UI/browser locking event or claim independent gold labels.

The historical source audit scripts under `source/` are included for transparency. Some refer to private archive context omitted from this release. Use the portable `analysis/` commands for the supported public replay. The older execution audit report's review discussion predates the prefix correction; `results/review/REPORT.md` and the version-2 decision records supersede it for that item only.

## Scope of supporting material

The repository focuses on the held-out study, final analyses, review and challenge. It includes the successful development-pilot summary and core protocol for provenance. Full historical calibration experiments, temporary download diagnostics, obsolete snapshots and operational authentication tools remain outside this release. None is needed to reproduce the published main outcome tables.

No new inference, experiment rerun or human label was produced for publication. Original partial Carbon, separate exploratory Astra, infrastructure failures, uncertain prior usage and legitimate protocol skips remain distinct.
