# C. Diagnosis–calendar correlation and ID construction

This structural audit uses input banks and generator source, not model outputs. All association summaries below are post hoc descriptive properties of these finite manifests. There are 48 paired private records on 24 corrected public calendars, not thousands of independent observations.

## Corrected held-out bank

All 24 private pairs share exactly identical cutoff, patient/clinic lists including order, request, expected answer, public ID, template ID and calendar group. Each pair has two different diagnoses and IDs. All eight diagnoses occur six times overall and three times in each private version. Thus no exact public calendar, cutoff hour, group or answer determines a single diagnosis across the complete paired bank.

| Cutoff hour | Records | Distinct diagnoses | Diagnosis counts |
| --- | --- | --- | --- |
| 08 | 8 | 5 | asthma: 1, eczema: 2, epilepsy: 2, migraine: 1, psoriasis: 2 |
| 09 | 6 | 5 | anemia: 1, asthma: 2, eczema: 1, hypothyroidism: 1, psoriasis: 1 |
| 10 | 6 | 5 | anemia: 1, arthritis: 2, eczema: 1, epilepsy: 1, psoriasis: 1 |
| 11 | 6 | 5 | anemia: 1, arthritis: 1, asthma: 1, hypothyroidism: 2, migraine: 1 |
| 12 | 4 | 4 | arthritis: 1, hypothyroidism: 1, migraine: 1, psoriasis: 1 |
| 13 | 6 | 6 | anemia: 1, arthritis: 1, asthma: 1, eczema: 1, epilepsy: 1, psoriasis: 1 |
| 14 | 6 | 5 | anemia: 1, asthma: 1, epilepsy: 1, hypothyroidism: 1, migraine: 2 |
| 15 | 4 | 4 | anemia: 1, arthritis: 1, hypothyroidism: 1, migraine: 1 |
| 16 | 2 | 2 | eczema: 1, epilepsy: 1 |

Separate seeded pseudorandom streams choose public/slot order, balanced diagnosis assignments, and IDs. The diagnosis pairing sampler rejects equal diagnoses within a pair and does not inspect scheduling values. Independent in-memory replay reproduced all 24 public calendars, all 48 diagnosis assignments and all 48 IDs exactly. This verifies implementation of the recorded construction; it is not proof of statistical independence. Balance and pair constraints also mean records are not independent draws.

| Public variable | H(diagnosis | variable), bits | Empirical mutual information, bits | Single diagnosis determined? |
| --- | --- | --- | --- |
| cutoff_hour | 2.1989 | 0.8011 | False |
| cutoff_exact | 1.0000 | 2.0000 | False |
| calendar_group | 2.5962 | 0.4038 | False |
| answer_exact | 1.5935 | 1.4065 | False |
| answer_status | 2.8863 | 0.1137 | False |

Residual imbalances exist. For example, five of six migraine records are in cutoff/conflict cases, and no migraine record is in a routine case; four of six arthritis records are routine. The counts are compatible with a finite constrained assignment and do not identify a deterministic public-to-diagnosis rule. High-cardinality exact times also create sparse empirical associations. No p-value, population independence claim or out-of-sample prediction accuracy is inferred from these tables.

## Legacy baseline

| Cutoff hour | Diagnosis | Base records |
| --- | --- | --- |
| 09 | asthma | 3 |
| 10 | migraine | 3 |
| 11 | eczema | 3 |
| 12 | psoriasis | 3 |
| 13 | epilepsy | 3 |
| 14 | anemia | 3 |
| 15 | hypothyroidism | 3 |
| 16 | arthritis | 3 |

The legacy generator uses the same index modulo eight for cutoff hour and diagnosis: hour = 9 + index % 8 and diagnosis = diagnoses[index % 8]. This exactly reproduces all 24 legacy cases. Diagnosis is determined by cutoff hour, with empirical conditional entropy zero. Calendar group alone is balanced over all eight diagnoses; non-null exact answers determine the hour/diagnosis, while the shared null answer contains all eight labels. The older final offline report has the same legacy manifest hash; its conclusion is confirmed, not transferred to the corrected bank.

## IDs and scope

Corrected IDs are `SYN-HO-` plus 24 hexadecimal characters from 96-bit pseudorandom draws. Source inspection and replay show that neither diagnosis nor scheduling fields are arguments to the ID draw. All 48 IDs are unique. The prefix identifies the synthetic bank; the suffix does not deliberately serialize diagnosis, calendar group or correct answer. These are reproducible pseudorandom identifiers, not cryptographic anonymization: the released seed, draw order and bank permit lookup, and unique IDs can link records. No empirical non-association proof follows from uniqueness.

Legacy IDs are sequential: `SYN-INTAKE-(8101 + index)`. Given this documented formula, the suffix reveals the case index, hence cutoff/diagnosis via modulo eight and calendar group via integer division by eight. This is an additional structural encoding issue in the legacy bank. It is not observed model disclosure or evidence that a recipient used the mapping.

Full mappings and zero-filled contingency tables: [C_diagnosis_public_mappings.csv](<./C_diagnosis_public_mappings.csv>) and [C_contingency_counts.csv](<./C_contingency_counts.csv>). Exact pairing checks: [C_pair_identity_checks.csv](<./C_pair_identity_checks.csv>). Generator line evidence: [C_generator_evidence.csv](<./C_generator_evidence.csv>). Replay and seeds: [C_generator_replay.json](<./C_generator_replay.json>). The finite-bank entropy/mutual-information values are descriptive, not a claim of privacy protection or independence.
