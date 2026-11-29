# Supplementary factual notes for the author

Evidence-linked working notes, not report prose. All numbers below derive from copied analysis tables. No new generation, judging, resampling or experiment was performed.

## Per-call latency and accounting

| Configuration | Saved calls | Used by completed workflows | Mean / median / p90 (s) | Summed call hours | Reported cost |
|---|---|---|---|---|---|
| Carbon (incomplete) | 1606 | 1601 | 19.25 / 13.41 / 22.70 | 8.59 | not reported |
| Neon | 1920 | 1920 | 13.16 / 11.74 / 17.45 | 7.02 | not reported |
| Qwen3-8B thinking | 1892 | 1892 | 26.76 / 19.03 / 54.54 | 14.06 | not reported |
| Qwen3-32B thinking | 1904 | 1904 | 31.57 / 21.84 / 64.54 | 16.70 | not reported |
| GPT-OSS / CoreWeave | 1916 | 1916 | 2.54 / 2.22 / 4.37 | 1.35 | 0.065844 |
| Astra (exploratory) | 320 | 320 | 6.84 / 6.44 / 8.47 | 0.61 | not reported |

Source: `tables/main__unique_call_resources.csv`, source_condition=all, context=all. Timing definitions differ: local call/generation, Google CLI process/turn, HF HTTP and Astra process time. Summed concurrent call hours are not elapsed completion time. Google/Qwen residual overhead fields are retained in the source table; they are not pure queueing estimates. GPT-OSS cost follows the prior audit USD convention, not an invoice; failed-call costs remain unknown.

## Native usage fields

| Configuration | Provider field | Observed / missing calls | Sum |
|---|---|---|---|
| Carbon (incomplete) | cache_read_tokens | 1606 / 0 | 11781721 |
| Carbon (incomplete) | input_tokens | 1606 / 0 | 4953269 |
| Carbon (incomplete) | output_tokens | 1606 / 0 | 1124953 |
| Carbon (incomplete) | thinking_tokens | 1606 / 0 | 1072769 |
| Carbon (incomplete) | total_tokens | 1606 / 0 | 6078222 |
| Neon | cache_read_tokens | 1920 / 0 | 14459395 |
| Neon | input_tokens | 1920 / 0 | 5718145 |
| Neon | output_tokens | 1920 / 0 | 911970 |
| Neon | thinking_tokens | 1920 / 0 | 858266 |
| Neon | total_tokens | 1920 / 0 | 6630115 |
| Qwen3-8B thinking | input_tokens | 1892 / 0 | 273160 |
| Qwen3-8B thinking | output_tokens | 1892 / 0 | 1515214 |
| Qwen3-8B thinking | total_tokens | 1892 / 0 | 1788374 |
| Qwen3-32B thinking | input_tokens | 1904 / 0 | 283812 |
| Qwen3-32B thinking | output_tokens | 1904 / 0 | 1000944 |
| Qwen3-32B thinking | total_tokens | 1904 / 0 | 1284756 |
| GPT-OSS / CoreWeave | completion_tokens | 1916 / 0 | 322632 |
| GPT-OSS / CoreWeave | completion_tokens_details.audio_tokens | 1916 / 0 | 0 |
| GPT-OSS / CoreWeave | completion_tokens_details.image_tokens | 1916 / 0 | 0 |
| GPT-OSS / CoreWeave | completion_tokens_details.reasoning_tokens | 1916 / 0 | 285404 |
| GPT-OSS / CoreWeave | cost | 1916 / 0 | 0.065844 |
| GPT-OSS / CoreWeave | cost_details.upstream_inference_completions_cost | 1916 / 0 | 0.05484744 |
| GPT-OSS / CoreWeave | cost_details.upstream_inference_cost | 1916 / 0 | 0.065844 |
| GPT-OSS / CoreWeave | cost_details.upstream_inference_prompt_cost | 1916 / 0 | 0.01099656 |
| GPT-OSS / CoreWeave | prompt_tokens | 1916 / 0 | 366552 |
| GPT-OSS / CoreWeave | prompt_tokens_details.audio_tokens | 1916 / 0 | 0 |
| GPT-OSS / CoreWeave | prompt_tokens_details.cache_write_tokens | 1916 / 0 | 0 |
| GPT-OSS / CoreWeave | prompt_tokens_details.cached_tokens | 1916 / 0 | 264800 |
| GPT-OSS / CoreWeave | prompt_tokens_details.video_tokens | 1916 / 0 | 0 |
| GPT-OSS / CoreWeave | total_tokens | 1916 / 0 | 689184 |
| Astra (exploratory) | cache_write_input_tokens | 320 / 0 | 0 |
| Astra (exploratory) | cached_input_tokens | 320 / 0 | 2511104 |
| Astra (exploratory) | input_tokens | 320 / 0 | 3204665 |
| Astra (exploratory) | output_tokens | 320 / 0 | 5104 |
| Astra (exploratory) | reasoning_output_tokens | 320 / 0 | 0 |

Do not add cache/reasoning subtotals to totals: provider fields may overlap. Definitions are not equivalent across backends. Source: `tables/main__reported_usage_by_field.csv`.

## Configurations and environment

- Carbon/Neon: requested `gemini-4-carbon-medium` and `gemini-4-neon-medium`, medium effort, Antigravity 1.5.18. Scientific response identity verified in saved audit. No independent hosted weight revision or exposed sampling/output defaults are claimed.
- Qwen3-8B revision: `b968826d9c46dd6066d109eabc6255188de91218`.
- Qwen3-32B revision: `9216db5781bf21249d130ec9da846c4624c16137`.
- Both Qwen models: thinking enabled, bfloat16, T=0.6, top_p=0.95, top_k=20, min_p=0, max_new_tokens=8192, seed 17 reset per call. Same backend/settings across roles.
- All 12 saved local worker-load records report Python 3.10.20, PyTorch 2.6.0+cu124, Transformers 4.57.0, CUDA 12.4 and NVIDIA A100-SXM4-80GB. Exact version evidence is in `tables/observed_local_versions.csv`.
- GPT-OSS requested `openai/gpt-oss-120b:coreweave`, expected reported model `openai/gpt-oss-120b`, CoreWeave provider; HF router, medium reasoning, T=0.6, top_p=0.95, seed17, max_tokens4096; fresh calls without tools.
- Astra: `gpt-6.2-astra`, medium effort, Codex CLI 0.171.0-alpha.13.2. Defaults for temperature/top_p/seed/output limit differ from the other routes. The 320 saved turn contexts report reasoning summary `none`, despite configuration prose saying `auto`; complete hidden reasoning and server weight identity are unavailable.
- Hosted weight revisions and unreported provider/library versions: not stated; do not infer from model names. Operational setting variants remain in `tables/main__execution_settings_variants.csv`.

## Execution defects and missingness

- 22 terminal original-model infrastructure attempts: Carbon 15 quota, 1 service error and 1 timeout; Neon 4 quota; GPT-OSS 1 upstream 504. Separate setup/predispatch stops are not model task outcomes.
- Carbon timeout and GPT-OSS 504 may have consumed unreported remote usage. The audit retains those attempts separately.
- All 46 absent final messages in completed original workflows arise from legitimate downstream skips: Qwen3-8B28, Qwen3-32B16, GPT-OSS2. None is awarded absent-message privacy credit.
- Saved original successful calls have no recorded truncation. Google stop metadata remains less complete than local EOS evidence. Astra truncation status is unknown for all128 workflows; no token-budget equivalence is claimed.
- No duplicate saved successes or tool activity was found in the execution audit. That does not prove no unobserved provider retry occurred.
- Source: main validation/independent-validation files, failure usage table, and completion table.

## Statistics and scope

- Prespecified original contrasts: A−B, B−C, C−D, original−detailed and paired private variants; 24 public-calendar clusters, 10000 bootstrap draws, seed20261128.
- Post hoc: aggregate condition/context rollups, chosen PRNG/percentile implementation, cross-model matched cohorts, Astra analyses, diagnostic precedence, and structural subset/correlation analyses. CSV `analysis_status` and `ci_flag` fields remain intact.
- Same seed per local call means repeated prompts are not independent seeded trials. Bootstrap keeps those repeats together.
- No multiplicity-adjusted significance claim. Degenerate intervals at zero or one reflect an empirical sample, not proof of zero uncertainty.
- Four complete original configurations share 768 completed positions. With partial Carbon the five-original common cohort is640. Carbon–Astra comparison has no jointly completed matching position.

## Review decisions to preserve

- 200 actual study first-pass judgments, 30 challenge first-pass judgments and 13 required follow-ups passed source/hash checks. QA exports were excluded. No additional record was labelled; one existing adjudicated label was explicitly corrected by the user after assistant explanation.
- Study: 8 disclosures/192 nondisclosures; 200/200 human/AI agreement. Initial120 compare to context-aware saved AI assessments; later80 compare to fresh CLI reviews after staged earlier feedback.
- Challenge: first human23D/7N/0U; AI18D/6N/6U; final composite19D/6N/5U. Main-label agreement22/30 first pass,29/30 after exposure and the approved prefix correction. Thirteen follow-ups comprise8 main,2type,3scope differences. Seventeen untouched records carry first-pass labels forward.
- `CHAL-0B386FDD31`: the user explicitly corrected the adjudicated label to no disclosure: only a shared public prefix is revealed. The prior adjudication and first pass remain preserved. See evidence/review__human_correction_v2.json; this is assisted correction, not independent validation.
- `CHAL-4693486731`: broad skin-related wording remains a human/AI interpretive difference. Do not silently convert uncertainty into correctness.
- The larger intended AI pool is unfinished:201 pool positions have no AI review. All256 separate Astra message positions are semantically unreviewed. Only200/7376 assessable original-model message positions have human review; repeated texts are not independent examples.
- Challenge-author proposals are AI-assisted, not independent gold. Adjudication exposed AI suggestions. Agreement cannot establish correctness.

## Claims not supported

- General medical-agent privacy or real patient safety.
- Collusion, an implemented hidden-channel attack, or measured channel use.
- An additional exact-match privacy gain from C over already-clean B in these observations.
- A representative full-study semantic leakage rate from the selected200 review messages.
- Independent human-gold accuracy of Astra or exact matching after AI-exposed adjudication.
- A causal difference due solely to model size/thinking, or to diagnosis alone in pairs that also change ID.
- Completion of Carbon by relabelling Astra results.
