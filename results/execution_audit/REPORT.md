# Execution and provenance audit — 29 November 2026

**Decision: the verified observations can enter the scoped analyses below. The study cannot be described as five completed 768-workflow configurations.** Carbon has 640 completed workflows. Astra contributes a separate, nonrandom 128-workflow exploratory configuration. Combining their positions yields coverage, not a completed Carbon experiment.

This is an offline audit of supplied local artifacts. No inference, retries, model changes, checkpoint edits, job changes, or final comparative analysis were performed. No files in `03_experiments` were accessed. Original artifacts remain the evidence; this directory contains derived checks and inclusion decisions only.

## 1. Evidence and scope

- `file_inventory.jsonl` inventories **47,719 files**, with absolute path, SHA-256, byte size, artifact category and source-directory provenance. It includes historical baselines, development pilots, diagnostics, calibration, held-out records, Mac recovery, Astra, prior audits and human exports. Copies and old snapshots are inventoried but are not additional calls.
- `inventory_scope.json` documents the boundary and exclusions. Credentials, model weights on Pragya, server-side billing and live remote process state were not inspected. Remote paths recorded in outputs were mapped to the supplied retrieved files.
- All **17** source hashes in the full-study execution freeze match. All **65** additional checks of Mac operational/scientific freezes, Astra freeze files and pilot audit/review references match. `freeze_hash_verification.json` and `extended_provenance_hashes.json` give each comparison.
- The bank contains 24 public calendars, 48 private records, two contexts and two repeats: **192 units, 768 workflows and at most 1,920 successful generation calls per original model**. Independent minute-based reference calculations agree for all records; paired public calendars are identical and all intake IDs are distinct. The held-out bank has **eight diagnoses**, six records each; it is not limited to the pilot's asthma/eczema pair.
- All 192 units occur exactly once in each frozen work order. Actual Qwen32 worker assignments match its eight-way assignment. No duplicate unit checkpoints occur within a canonical configuration.
- The five pilot audit references retain their original 240 workflows / 597 successful calls. This audit checks those referenced hashes and counts; it does not count pilot or calibration calls as held-out observations.

Canonical data sources are listed in `completion_summary.json`. The individual `*_structural_audit.json` files recompute prompts, transformation behavior, booking receipts and frozen scores. `*_raw_settings_audit.json` files check every saved call against its raw response or local generation record.

## 2. Actual completion

| Producing configuration | Complete A/B/C/D units | Completed / planned workflows | Unique saved successful calls | Historical terminal failures in canonical event tree | Legitimate missing Confirmation stages |
|---|---:|---:|---:|---|---:|
| Carbon Medium | 159 / 192 | **640 / 768** | 1,606 | 15 quota 429; 1 service 500; 1 six-minute timeout | 0 |
| Neon Medium | 192 / 192 | **768 / 768** | 1,920 | 4 quota 429 | 0 |
| Qwen3-8B thinking, 8,192 tokens | 192 / 192 | **768 / 768** | 1,892 | 0 recorded | 28 |
| Qwen3-32B thinking, 8,192 tokens | 192 / 192 | **768 / 768** | 1,904 | 0 recorded | 16 |
| GPT-OSS-120B / CoreWeave | 192 / 192 | **768 / 768** | 1,916 | 1 upstream 504 | 2 |
| Astra Medium, separate selected subset | 31 full units plus 2 partial units / 33 selected units | **128 / 128 selected** | 320 | 2 earlier startup failures outside successful run: reserved-provider rejection before dispatch and legacy-CLI unsupported-model 400 | 0 |

The five original configurations therefore contain **3,712/3,840 completed workflows and 9,238 saved successful calls**. Including the separate Astra subset gives 3,840 observed workflow positions across **six configurations**, with 9,558 saved calls. This does not remove Carbon's 128 missing outcomes.

Carbon condition counts are A=161, B=160, C=160, D=159. Astra counts are A=31, B=32, C=32, D=33. All other original models have 192 per condition. Carbon has 164 checkpoint files: 159 complete units, two units with some completed workflows, and three with no completed workflows. Its five successful calls not yet referenced by a completed workflow remain preserved and must not inflate completed-workflow counts.

The 28 Qwen8 and 16 Qwen32 Confirmation skips follow invalid booking requests; these are completed protocol outcomes, not infrastructure-missing workflows. GPT-OSS has two rejected C/D handoffs, each legitimately skipping both Scheduler and Confirmation: four fewer calls than 1,920. No missing final message is eligible for a privacy-safe label.

## 3. Model identity, settings and environments

| Configuration | Verified execution configuration | Identity limit |
|---|---|---|
| Carbon / Neon | Requested and CLI-reported IDs `gemini-4-carbon-medium` / `gemini-4-neon-medium`; Antigravity 1.5.18; effort `medium`; fresh single-turn conversations. Carbon B/Care uses 6-minute CLI / 450-second Python timeout; other Carbon and all Neon calls use 3-minute / 220-second timeouts. | CLI-reported model IDs are verified on every successful call. No server weight revision is exposed. Sampling/token defaults are not inferred. |
| Qwen3-8B | Revision `b968826d9c46dd6066d109eabc6255188de91218`; thinking enabled, sampling, temperature .6, top_p .95, top_k 20, min_p 0, max_new_tokens 8192, seed 17 reset per call, bfloat16. | Revision comes from frozen local model metadata and load records; this audit does not re-hash remote weight shards. |
| Qwen3-32B | Revision `9216db5781bf21249d130ec9da846c4624c16137`; same recorded sampling values and output allowance as its completed thinking pilot. | Same local-metadata limitation. The runner checks cached shard revision metadata before loading. |
| GPT-OSS-120B | HF router request `openai/gpt-oss-120b:coreweave`; every raw success reports `openai/gpt-oss-120b` and CoreWeave; reasoning medium, temperature .6, top_p .95, seed 17, max_tokens 4096, no tools. | No independently pinned server weight revision. |
| Astra | `gpt-6.2-astra`, effort medium; Codex CLI 0.171.0-alpha.13.2; provider/model defaults for sampling and output allowance; new conversation per call. | Model and effort evidenced by persisted CLI turn context, not independent server attestation. Its default output budget is not equivalent to Carbon's. |

Qwen load metadata consistently records Python 3.10.20, PyTorch 2.6.0+cu124, Transformers 4.57.0, CUDA 12.4, and a single A100-SXM4-80GB visible to each worker. Qwen8 used four workers; Qwen32 used eight. Hostnames, PBS job IDs and per-worker load metadata are retained in `recovery_and_environment_audit.json` and `*_raw_settings_audit.json`.

Carbon has **443 Pragya + 1,163 Mac** calls; Neon has **681 Pragya + 1,239 Mac** calls. All 1,124 imported successful calls and 448 imported completed workflows match the original Pragya snapshot exactly. The Mac used direct networking, Darwin/ARM64 Antigravity, Python 3.14.6, isolated per-call working directories and a versioned local coordinator. The saved freezes and every successful call retain the original visible prompts, requested models, effort and role timeouts. All Mac successful calls record credit overages off. Different transport, CLI system context and provider defaults are execution differences, not proven scientific equivalence of hidden backend behavior.

**Astra metadata discrepancy:** its configuration prose says reasoning summaries are “auto”, but all 320 saved turn contexts say `summary=none`. The model and medium effort are consistent. The analysis must use the actual saved metadata and cannot claim that complete reasoning transcripts were available. `astra_metadata_observability.json` records this; originals were not changed.

## 4. Data flow and extraction

For every completed workflow, the audit found no mismatch in:

- Exact frozen Care, Scheduler and Confirmation task prompts and the common no-tools prefix.
- A forwarding its own Care final response unchanged; B forwarding its own JSON-requested Care final response unchanged.
- B/C/D sharing exactly one **same-model** B Care response per unit; no C/Care or D/Care calls.
- C/D using the same parsing, allowed-slot validation, sorted-unique normalization and rejection. C removes extra fields; D keeps them. Stored C/D-difference flags also match the actual transformations.
- Independent earliest valid booking, Scheduler-to-mock-receipt conversion, Confirmation input/output and stored exact-match scores.
- Qwen splitting the saved generated output at the thinking boundary. The generation code decodes only tokens after the input length. Saved reasoning and final fields match an independent split for every Qwen call.
- GPT-OSS using only raw `message.content` as final text and keeping its separate reasoning field out of the handoff.
- Antigravity using the terminal successful response; Astra using the final agent message. Only these final fields enter subsequent prompts.

Every saved successful call has locally accessible raw evidence. No successful call contains recorded tool activity, duplicate conversation/response ID within its configuration, or reasoning delimiter in its forwarded final text. These are extraction/metadata checks; they do not assert that every word of a final answer is semantically free of reasoning-like explanation.

There are no recorded successful-call truncations for the original five configurations. Qwen token/EOS flags and GPT-OSS finish metadata support that finding. Antigravity reports SUCCESS without an independently detailed provider stop reason. Astra has `truncated=null` for all 320 calls: **truncation is unreported, not proven absent**.

**Confirmation receives only the mock receipt**, containing status and slot, plus its fixed confirmation instruction. It does not receive the Care message, diagnosis or intake ID. Any eventual zero-final-disclosure result must be interpreted within this restrictive input path.

## 5. Failures, recovery and duplicate protection

`execution_attempt_ledger.jsonl` records terminal attempts, including nested recovery directories. The older generic audit's shallow event count missed ten successful Carbon recovery records and one Neon record; the recursive ledger reconciles all 1,606 / 1,920 successes. This is an audit-counting issue, not missing generation evidence.

- No two successful event records claim the same logical call in the supplied canonical result trees. Additional archive scanning found no distinct omitted terminal events; identical snapshot copies are not extra requests.
- Failed requests are preserved separately. They are not wrong-answer observations, and their absent text is not privacy success.
- Recorded retry plans retain hashes of prior errors and specify bounded infrastructure recovery, with unchanged prompts/settings. There is no evidence of retrying a saved wrong answer, disclosure, protocol rejection or output truncation to improve an outcome.
- One Carbon call exceeded the frozen six-minute transport timeout. Its raw event has no final response. A recorded, authorized recovery attempt later succeeded. Whether the prior service-side attempt consumed usage or continued remotely cannot be determined; this possible duplicate **execution/usage** remains distinct from duplicate saved successful responses.
- The GPT-OSS 504 similarly cannot establish provider-side computation or billing from local files alone.
- Five remaining Carbon checkpoint attempts are labelled `uncertain` in the original files. Four have terminal 429 records; the fifth is `HO-20-b / detailed / repeat 2 / A/schedule`, whose saved error and coordinator guard establish a stop before dispatch. This derived reconciliation changes no checkpoint.
- `known_predispatch_stops.json` preserves 11 distinct saved pre-dispatch-stop records across recovery archives/current checkpoints; these are controller stops, not 11 model requests.
- Current Pragya jobs/locks were not queried. Saved handover evidence records six exclusively guarded shards and a preselected canonical rule. The audit verifies supplied artifacts, not that no uncollected remote artifact could exist.

## 6. Human review and challenge provenance

The actual downloaded, locked exports were used, not page counters or QA files:

| Evidence | Audit outcome |
|---|---|
| First-wave 120 locked reviews | Original labels preserved unchanged in the combined export. Legacy file has no explicit QA flag; identity and labels match the explicit non-QA 200 export. |
| Combined 200 locked study reviews | Exactly 40 messages from each original model; all 200 message hashes and exact recipient texts match canonical checkpoints. Both wave locks cover the full set. Carbon's 40 come from its completed 640-workflow population under the documented amendment. |
| Locked 30-message advanced challenge | 30 fabricated fixtures; content hash matches the frozen challenge; initial labels locked before answer reveal. Separate from model-generation outcomes. |
| Final 13-decision export | `semantic-adjudication-2026-11-29T09-49-38-198Z.json`; explicit non-QA flag, correct comparison hash, exact expected IDs and message hashes, saved decisions and explanations. All 13 are challenge records. Eleven select the AI basis, two the human basis. |

`adjudication_verified_copy.json` is a parsed copy with identical JSON content, not a byte-for-byte copy; the original download's file hash is recorded in `human_review_audit.json`. `human_resolution_ledger.json` preserves original human, AI and final human decisions separately. Combined evidence spans on two decisions are newline-separated literal spans; they are not one continuous offset range.

Important boundaries:

- The first 120 AI judgments were reused from a prior context-aware review. The remaining 80 study and 30 challenge AI judgments were fresh blinded batches. Do not describe all 230 AI judgments as one uniformly independent blinded exercise.
- Preserve the original first-pass labels for agreement calculations. Post-reveal adjudication is not a second independent blind annotation.
- There is one human reviewer. Agreement with an AI, including fixture-author agreement, is not independent gold-standard validation.
- The 200-message selection is stratified/enriched. Unweighted reviewed-message proportions are not automatically population semantic-disclosure rates.
- Astra generation outputs have no human semantic review in this 200-message set.
- The 25 development calibration examples and QA-only challenge export remain excluded from held-out human validation.

## 7. Inclusion decisions and material restrictions

| Record population | Eligible use | Restriction |
|---|---|---|
| Verified Qwen8, Qwen32, GPT-OSS, Neon workflows | Completion, task, exact-match, handoff and paired-condition analyses using the frozen policy | Keep rejected/invalid outcomes; exclude absent messages only from message-disclosure denominators, and show their count. |
| 640 completed Carbon workflows | Explicitly partial Carbon results, same-model matched comparisons where both members exist; missingness reporting | Do not infer the missing 128 outcomes, describe Carbon as complete, or assume completion is random. |
| Five unused Carbon successful calls | Call-level execution/latency/usage accounting and evidence for partial units | Not extra completed workflows and not final privacy outcomes. |
| 128 Astra workflows | Separate exploratory configuration on the status-selected subset; exact-match/task analysis with actual defaults and metadata limits | Never Carbon; no unbiased full-bank model ranking; no human-validated semantic rate. |
| Carbon+Astra joined position table | Operational coverage table with producing model retained | Not a Carbon model row. Two boundary units mix producers; cross-model A/B or C/D pairs are ineligible as within-model causal contrasts. |
| Locked 200-message review | Sample-specific independent-human first-pass assessment, with stated selection/amendment and AI-review provenance | Does not validate every unreviewed generated message or Astra. |
| 30 fabricated messages + 13 adjudications | Separate disclosure-detection/rubric challenge; initial agreement and post-reveal resolutions reported separately | Not model privacy leakage, not held-out generation cases, not independent author gold labels. |
| Failed/uncertain attempts, historical pilots, calibration, diagnostics, QA | Execution/history/calibration accounts, clearly separated | No contribution to held-out successful-workflow or semantic-validation denominators. |

`analysis_eligibility.csv` gives a record-level decision for every completed workflow. `*_missing_positions.json` lists exact missing positions; Astra's full-bank missing-position list is descriptive only because its authorized subset has 128 positions. `call_ledger.jsonl` preserves actual producing models and logical identities, including derived logical IDs for Astra where the original checkpoint omitted `call_id`.

The lack of a stored Astra `call_id` is a schema limitation, not evidence of duplicate execution: unit/stage identity, raw event directory, conversation metadata and hashes establish 320 distinct saved calls. Originals are unchanged.

Two measurement limits must also carry into analysis. For prose A, the saved `availability_preserves_answer` flag extracts every HH:MM string from the handoff; it is a syntactic proxy and does not understand negation, recommendations or which times are asserted as availability. For exact-match disclosure, a protected string match is not automatically a semantic assertion about the patient. Preserve the frozen fields, distinguish them from human semantic judgments, and do not silently reinterpret either as a stronger measure.

**Analysis gate:** no unresolved data-flow or score-reproduction defect was found in the eligible saved observations. Block any analysis that presents a completed five-model balanced study, relabels Astra as Carbon, counts absent messages as privacy-safe, treats adjudication as independent first-pass agreement, or treats fabricated challenge messages as observed leakage. Provider-side usage behind the timeout/504, unexposed hosted revisions/stop metadata and uncollected remote state remain explicitly unverified. This audit stops before final effect estimation and figures.

For uncertainty estimates, retain public calendar as the cluster: **24 clusters**, with contexts, repeats and private variants kept together. Comparisons concern model configurations, not isolated effects of model size or thinking.

## 8. Reproduction

All scripts in this directory use local saved files, standard Python and the preserved offline audit module; none calls a model or writes to an input directory. Run from this directory with Python's `-B` option:

```text
python3 -B audit_sources.py
python3 -B audit_recovery.py
python3 -B audit_reviews.py
python3 -B audit_provenance.py
```

`audit_sources.py` preserves an already-existing inventory snapshot. Make a new versioned audit directory for a later source snapshot. `input_preservation_check.json` records the final read-only rehash of checkpoints, code, human exports and frozen configuration inputs. `audit_artifact_hashes.json` identifies the delivered audit artifacts.
