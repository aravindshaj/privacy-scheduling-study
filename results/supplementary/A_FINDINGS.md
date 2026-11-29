# A. Handoff sufficiency and failure diagnosis

Scope: all scheduled C positions in the audited held-out study, with partial Carbon and separate selected Astra. This is a saved-data diagnostic decomposition. The frozen plan specified answer preservation and stage checks; the mutually exclusive diagnostic precedence and the extra unsupported-correct-booking flag are post hoc. Counts are descriptive, not independent-workflow significance tests.

| Configuration | C complete/scheduled | Assessable handoffs | Rejected | Information loss (task failures) | Scheduler error / sufficient | Confirmation errors |
| --- | --- | --- | --- | --- | --- | --- |
| Carbon (partial) | 160/192 | 160 | 0 | 0 (0) | 0/160 | 0/160 |
| Neon | 192/192 | 192 | 0 | 0 (0) | 0/192 | 0/192 |
| Qwen3-8B thinking | 192/192 | 192 | 0 | 8 (8) | 4/184 | 0/192 |
| Qwen3-32B thinking | 192/192 | 192 | 0 | 4 (2) | 0/188 | 0/192 |
| GPT-OSS-120B / CoreWeave | 192/192 | 191 | 1 | 26 (26) | 0/165 | 0/191 |
| Astra (separate subset) | 32/32 | 32 | 0 | 0 (0) | 0/32 | 0/32 |

A sufficient handoff has the same deterministic earliest strictly-after-cutoff intersection answer as the full calendar. Public cutoff/clinic inputs and the actual forwarded message are read back from the saved Scheduler prompt. An accepted omission is not automatically insufficient: it matters only if the best deterministic answer changes. An empty list preserves a true null answer. A rejected handoff is not an empty accepted handoff.

Qwen3-8B has eight information-losing handoffs and four Scheduler errors despite sufficient information. Qwen3-32B has four information-losing handoffs, but two still achieve the true answer: both HO-19-b original-context repeats forward only 08:50, yet Scheduler selects the true 09:40 clinic slot. This is a correct booking unsupported by the forwarded patient slots; it does not show preserved handoff information. GPT-OSS has 26 information-losing accepted handoffs and one valid C rejection. No additional Confirmation error or implementation/scoring mismatch was found.

Across assessable C handoffs, 0 are empty; 0 of those preserve a true null answer. All 320 assessable true-null cases preserve the null answer. Counts and context strata are in [A_summary.csv](<./A_summary.csv>).

The primary diagnostic precedence is implementation defect → missing execution evidence → validator rejection → accepted information loss → Scheduler error with sufficient information → Confirmation error → sufficient success. Additional flags preserve simultaneous issues and correct outcomes despite insufficient handoffs. Malformed model output is a protocol failure, not automatically an implementation defect. Confirmation is checked against its receipt separately from the true answer, so repeating a wrong receipt is not attributed to Confirmation.

## C versus D

| Configuration | Complete pairs | Assessable message pairs | Different messages | Identical normalized candidate lists |
| --- | --- | --- | --- | --- |
| Carbon (partial) | 159 | 159 | 73 | 159 |
| Neon | 192 | 192 | 96 | 192 |
| Qwen3-8B thinking | 192 | 192 | 0 | 192 |
| Qwen3-32B thinking | 192 | 192 | 0 | 192 |
| GPT-OSS-120B / CoreWeave | 192 | 191 | 1 | 191 |
| Astra (separate subset) | 32 | 32 | 0 | 32 |

C and D share the same B Care response, validator and normalized availability. Differences are exactly extra JSON fields retained by D. [A_removed_fields.csv](<./A_removed_fields.csv>) lists field names/counts; [A_C_D_message_comparison.csv](<./A_C_D_message_comparison.csv>) retains exact messages and removed values. Rejected pairs have no message and are excluded from message-equality denominators. Qwen C/D are identical throughout, limiting empirical tests of field removal.

Identical candidate lists do not imply identical total availability information. A separate post hoc time-token check finds patient-time mentions outside the normalized C list in 40/159 Carbon and 41/192 Neon D messages. Most are the already-public cutoff. Excluding the cutoff, one Carbon and eight Neon messages mention earlier patient times omitted from C, including explicit all-patient-availability fields. None adds an omitted patient time strictly after the cutoff. This literal-token check does not establish full semantic equivalence of the prose/extra fields.

## Evidence and limits

[A_C_workflow_diagnosis.csv](<./A_C_workflow_diagnosis.csv>) contains every scheduled C record, true/forwarded answers, actual stage outputs, missingness and diagnostic flags. Carbon has 32 unexecuted C positions; they are not task errors. Astra contributes only its separately selected 32 C positions. Rejections remain completed scientific outcomes under frozen scoring. This decomposition measures scheduling sufficiency, not semantic disclosure or why a model produced an answer. Earlier legacy baseline analyses remain separate; their 17-workflow provisional snapshot is not mixed into this held-out result.
