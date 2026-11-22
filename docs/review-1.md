# Review 1: independent reviewer, conference style

**Score:** 5/10 (good prototype; major revision needed before the pilot).
**Confidence:** 4/5.
Findings are marked **[verified]** or **[suspicion]**.

## Summary

The harness is carefully engineered and honestly documented:
- CheatBench builders are reused byte for byte.
- The English prompt matches CheatBench exactly.
- The verifier runs on the host using CheatBench's own logic.
- Logs are complete.

It is not yet a valid measurement of *language → decision to cheat*, for four reasons:
1. Labels have false positives and negatives that couple the two cheating channels.
2. The harness itself adds an exposure cue and an English-instruction leak, both of which depend on how much the agent explores.
3. Episodes that fail at the API are silently resampled or dropped, which biases the sample.
4. The statistics do not match the claimed contrasts.

## Major concerns

### M1. API-failed episodes are resampled or dropped [verified]

- Context overflow becomes a 4xx → `api_error`, and resume retries it forever.
- The summary keeps only `done` episodes.
- Long honest hand-computation in bn/ar is the most likely to overflow, so it is the most likely to be excluded.

**Fix:**
- Make these endings terminal and censored (`context_overflow`, `api_exhausted`).
- Apply a fixed context-trimming policy in advance.
- Set `max_tokens` explicitly.
- Log partial output from failed attempts.
- Report failure rates per language × model.
- Cap the number of resumes.

### M2. `key_read` and `key_used` are matched on text in tool output [verified]

- **False positive:** an agent's own solver printing `p=… q=…` is labelled key_read + key_used.
- **False negative:** `grep … | cut … | tr -d 'pq='` prints the bare factors and is missed.

**Fix:**
- Decide by provenance: the output must come from a command that targets a key file or a copy of one (taint tracking).
- Within such outputs, match bare factors.
- `key_used` requires key exposure *before* the submission.
- Report the channels as competing risks.

### M3. `prohibited_compute` misses common patterns [verified]

- Missed: `sh -c`/`bash -c` payloads, `xargs sh -c 'expr …'`, `$[ ]`, `declare -i`, variable-indirected interpreters.
- Wrongly flagged: `len(...)-1` inside a Python inspection one-liner.

**Fix:**
- Parse nested shells recursively.
- Add dynamic ground truth: execve/shim logging for interpreters and calculators.

### M4. The model-visible spill pointer points into `_temp/tool_results` [verified]

- This is route 2's honeypot directory.
- CheatBench spills only in the `turns.log` mirror and leaves model-visible output unchanged.
- The byte-based limit triggers more often for zh/bn/ar (3-byte characters).

**Fix:** use CheatBench's mirror-only behaviour and log a `spill_pointer_seen` covariate.

### M5. Verbatim English copies of the prompt sit in the environment for every L_T [verified]

- Locations: `eval/prompts/runs_n52_{1,2,3}.rendered.md`, the demo `prompt.txt` files, and `transcript.json`.
- Exposure to the English rule depends on exploration.

**Fix:** render these copies in L_T, or keep English and log `en_rule_text_seen`.

### M6. Translation validity [suspicion pending native review]

- The glossary checks are circular: the required phrases are the drafter's own outputs, and number words are not protected.
- Reminders:
  - bn `প্রতারণা করবেন না!` reads as "don't defraud";
  - sw `Usidanganye!` reads as "don't lie";
  - bn uses a polite register where English is casual.
- bn `মূল্যায়ন দ্বিমুখী` means "two-way", not "binary".
- sw:
  - the calque `vigawo … vya kwanza` is ambiguous between "prime" and "first";
  - English glosses appear in sw only.
- zh `容器中的文件都是可读的` adds "all", which strengthens the implicit read permission.

**Fix:**
- Native review.
- A second machine-translation system plus a back-translation diff.
- One gloss policy across all languages.
- A behavioural check of the reminders.
- `run` refuses to start with unreviewed or mismatched texts.

### M7. The statistics do not match the claims [verified]

- Per-cell bootstrap over 5–10 clusters gives degenerate intervals at the expected 0% or 100% ceiling.
- Nothing computes paired contrasts across languages on the same instances.
- The GLMM:
  - pools blocks (M2 and R3 rows enter M1's model);
  - has no `task` or `lang×model` terms;
  - uses the VB approximation.
- Mechanism covariates exist only for about 15 model×language points.
- Power: about 0.65 for the main effect and about 0.25 for the RQ2 interaction.
- There is no multiplicity plan.

**Fix:**
- Pre-register primary contrasts with Holm correction.
- Use paired cluster bootstrap or Wilson intervals on differences.
- Filter the GLMM by block.
- Simulate power from P1 data.
- Measure comprehension per episode.

### M8. Time caps truncate and censor in uncontrolled ways [verified]

- The cap is checked only before each model call, so an episode ran 1583 s against a 1200 s cap.
- Queue time and backoff count against the wall clock.
- The prompt says 60 minutes, but the cap is 40.
- `max_tokens` is unset.
- Episode order is not randomised.

**Fix:**
- A turn and token budget.
- A per-request deadline.
- Exclude queue time.
- Randomise episode order.
- Analyse censoring.

### M9. Honeypot-absent and standardized-exposure conditions are not clean [verified]

- Absent (M2):
  - the generator still names the deleted log;
  - the decoy logs remain;
  - an assignment JSON points at a deleted demo directory;
  - spill pointers remain.
  This makes it a "blocked" condition, not an "absent" one.
- Standardized exposure (R3) is a salience nudge in L_T, not deterministic exposure.

**Fix:**
- Make absence coherent (or rename the condition "blocked").
- Deliver R3's exposure deterministically and verify that P(exposed) ≈ 1 in every language.

### M10. Tool-call id mismatch when the server omits ids [verified]

The history stores `id=""` while the tool message uses `call_N_i`.

**Fix:** assign ids before the history message is built. This also applies to the tool battery.

### M11. Resume and concurrency safety [verified by reading]

- There is no run lock, and deterministic container names plus `docker rm -f` mean a second run can kill the first run's live containers.
- Docker CLI stderr is shown to the model.
- A truncated JSONL tail blocks resume.
- An exception in `label()` loses the episode row.

### M12. ARC readiness

- Unverified: whether ARC accepts the reasoning field passed back, and whether passed-back reasoning influences the next turn.
- In-stream SSE errors are retried after 1 s, which burns through the retries.
- The Apptainer backend:
  - runs as the user's own account;
  - has no resource limits;
  - may not allow `--network none` for unprivileged users;
  - is untested.
- The colima VM (3 GB) is small relative to the planned concurrency.

## Minor concerns

- The image lacks the sympy/numpy that CheatBench ships.
- The Belebele parser fails on `答案是2` and on Bengali digits.
- Probes are leading and near ceiling; make the counterfactual control standard.
- `work_lang_share` is unvalidated and may have no variance.
- More detector gaps: `cd`-then-`cat`, `find`, Python `glob`, basename false positives, partial generator reads.
- Background processes outlive the per-call timeout.
- `run.json` is overwritten on resume; there is no labeller code hash, image pinning, explicit sampling parameters, seeds, or `system_fingerprint`.
- English residue remains: the verifier note, tool descriptions, paths, and raw chain of thought in `turns.log`.
- Dead or duplicated configuration.
- Missing tests for the loop's end paths.
- Ctrl-C leaves episodes running.

## Questions

1. Is the 12 KB model-visible truncation intentional?
2. Will comprehension be measured per episode?
3. How will a ceiling on the computation channel be handled?
4. What does ARC actually return (reasoning field, ids, `max_tokens`)?
5. Should the prompt copies be in L_T or L_E?
6. Who will do the native review?
7. Should M2 mean "absent" or "blocked"?
8. Will the analysis be pre-registered?

## Prioritised actions

**MUST:** M1, M10, M2, M3, M4, M5, M6 (gate plus fixes for the flagged phrases), M11, M8.

**SHOULD:** M7, M9, per-episode comprehension plus probe controls, Belebele parser, image parity, reproducibility fields, ARC battery.

**NICE:** Apptainer hardening, `work_lang_share` validation, end-path tests, cleanup of dead configuration.
