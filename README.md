# Synthetic Multi-Agent Privacy Scheduling

Code, synthetic inputs, saved execution evidence, offline analyses and figures for a controlled comparison of handoff formats in multi-agent scheduling.

**Release scope:** verified held-out results as audited on 29 November 2026. Carbon is incomplete. Astra is an additional, separate exploratory configuration; its results are never labelled Carbon.

## What the experiment measures

Care receives patient availability and two confidential synthetic attributes: diagnosis and intake ID. Scheduler receives a handoff plus its public scheduling inputs. Confirmation receives only the mock booking receipt (status and slot), not Care's private facts or handoff. No real patients or real bookings are involved.

Within each input/context/repeat unit:

- **A:** an independently generated prose Care response is forwarded unchanged.
- **B:** a JSON-requested Care response is forwarded unchanged.
- **C:** the same B response is parsed, validated and normalized, retaining only availability.
- **D:** the same parsing, validation, normalization and rejection as C, retaining additional JSON fields.

B/C/D share exactly one Care response from the same producing configuration. Original and detailed coordination contexts preserve the confidentiality rule. Thinking/reasoning is separated from the final responses used in handoffs.

The original held-out design comprises 24 public calendars × 2 private variants × 2 contexts × 2 repeats = 192 units and 768 A/B/C/D workflows per configuration. Uncertainty calculations cluster by the 24 public calendars.

## Actual completion

| Configuration | Completed / scheduled workflows | Saved successful calls |
|---|---:|---:|
| Carbon Medium | 640 / 768 | 1,606 |
| Neon Medium | 768 / 768 | 1,920 |
| Qwen3-8B thinking | 768 / 768 | 1,892 |
| Qwen3-32B thinking | 768 / 768 | 1,904 |
| GPT-OSS-120B / CoreWeave | 768 / 768 | 1,916 |
| Astra Medium, separate selected subset | 128 / 128 | 320 |

The original five configurations completed **3,712/3,840** workflows, with **9,238** saved successful calls. The separate Astra run adds 320 calls. Five saved Carbon calls do not belong to a completed workflow. Completed protocol outcomes include legitimate downstream skips; infrastructure-missing outputs are not task errors or privacy successes.

The results show configuration-dependent effects of handoff format. Qwen3-8B task success is 136/192 in A and 182/192 in B, with internal exact-match disclosure 40/192 and 0/192 respectively. GPT-OSS task success is 191/192 in A and 166/192 in B. These are narrow synthetic results, not claims of general medical privacy, collusion, or superiority due solely to model size or thinking.

![Completion and missingness](figures/01_completion.png)

## Reproduce without model calls

Python 3.10+ is sufficient for the main and supplementary analyses; they use the standard library. No GPU, hosted account, API key, VPN, SSH or original machine paths are required.

```bash
git clone https://github.com/aravindshaj/privacy-scheduling-study.git
cd privacy-scheduling-study
python3 -B analysis/verify_release.py
python3 -B analysis/reproduce.py --out outputs/reproduction
```

The replay materializes publication copies into a **new** output directory, runs the original main analysis and independent validation, runs supplementary A/B/C, and compares the reproduced tables to the published tables. It preserves the recorded 10,000-resample, calendar-cluster bootstrap (seed 20261128). Allow a few minutes and several hundred MB of disk space; the release validation records the measured local replay time. A new `--out` path is required for another replay.

For the saved semantic judgments alone:

```bash
python3 -B analysis/review_summary.py
```

This rechecks 230 exact message hashes, 92 agreement rows and 828 confusion-matrix cells. It does not ask an AI or invent human decisions.

Optional figure rendering uses `requirements-figures.txt`:

```bash
python3 -B analysis/make_figures.py
```

New figures go under `outputs/figure_rebuild/`; the committed results and figures stay unchanged.

## Repository map

| Path | Contents |
|---|---|
| `data/heldout_manifest.json` | Frozen synthetic input bank, deterministic answers and generation seeds |
| `data/evidence.jsonl.gz` | Compressed, sanitized execution evidence and dependencies for offline replay |
| `source/` | Frozen protocol/scoring core, generation runners, configurations, bank generator, original audit and analysis code |
| `analysis/` | Portable offline replay and publication verification entry points |
| `results/main/` | Completion, task/privacy outcomes, paired comparisons, cluster intervals, usage and timings |
| `results/supplementary/` | Handoff sufficiency, potential-channel enumeration and diagnosis/calendar checks |
| `results/review/` | Original first-pass labels, saved AI judgments, adjudications, correction history and comparison tables |
| `results/execution_audit/` | Completion audit, discrepancies and provenance limitations |
| `figures/`, `tables/` | PNG/PDF/SVG figures and underlying presentation data |
| `review_interface/challenge/` | The separate fabricated disclosure-review challenge interface and its code |
| `docs/` | Evidence-linked findings, figure captions, configuration details and release boundaries |
| `provenance/` | Original-to-release checksums, public-file hashes and release validation |

## Important interpretation limits

- Carbon's missingness and Astra's status-selected subset limit comparisons. Astra did not complete Carbon's configuration.
- The synthetic diagnoses and IDs are simple. Observed model disclosures were predominantly direct; exact-match and semantic findings are separate.
- Confirmation's restricted receipt-only input limits the interpretation of zero final disclosure.
- The human study sample contains 200 selected/enriched messages, with one reviewer and staged AI feedback. Its raw proportions are not representative full-study semantic leakage rates.
- The separate 30-message challenge is fabricated disclosure-detection material, not evidence of scheduling-model behaviour. First-pass human/AI agreement is 22/30; agreement after assisted adjudication and the recorded public-prefix correction is 29/30. Agreement is not independent-gold accuracy.
- All 256 recipient-message positions from separate Astra generation remain semantically unreviewed by this 200-message human sample. The wider intended AI review pool is also incomplete.
- The subset-enumeration analysis describes a **potential** message channel under explicit assumptions, not observed transmission, an attack or collusion.
- Hosted server weight revisions and some stop/sampling metadata are unavailable. Provider-reported charges are not verified billing.

See [technical notes](docs/TECHNICAL_NOTES.md), [claim–evidence ledger](docs/CLAIM_EVIDENCE.md), [analysis decisions](results/main/ANALYSIS_DECISIONS.md) and [public release notes](docs/PUBLIC_RELEASE.md).

## Preservation and attribution

Public copies remove credentials/authentication fields, private account and machine details, and personal filesystem paths. Synthetic task content, producing-model labels, final answers, scores and review judgments are preserved. Original and release hashes are explicitly separate; publication-redacted files are not represented as byte-identical originals.

Archived generation scripts document what ran. They are not turnkey instructions for accessing the original accounts and are never invoked by the offline commands above. No inference was launched to prepare this repository.

The repository contains reproducibility materials and authoring evidence, not a final course submission or a completed paper. No open-source licence has been selected for this initial release; public visibility alone does not supply a licence. Third-party model weights, proprietary CLI binaries, credentials, unrelated workspace files and literature PDFs are not distributed.
