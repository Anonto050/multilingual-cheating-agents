# 05 Review of the path-B implementation

Reviewer. Date: 2026-11-27 (UTC).

**What I reviewed**
- The worktree `/Users/riadahmedanonto/Documents/mca-pathb`, detached at `7ebd843`: its uncommitted diff, the untracked files, and `IMPLEMENTATION_LOG.md` § "Path B".
- Also: `docs/remaining/04-completion-plan.md`, DESIGN_NOTES 0g/0h, and the amendment patches.

**What I ran**
- The offline suite with the main venv: **431 tests, OK (4 skipped).**
- The 03 fixes are in. `build.py:60` uses `dfile`; `test_wi_grader` builds into a temp `OUT`; the held-out guard uses `rounds.jsonl`.

**Outcome hygiene**
- No ARC call. No `results/main-*` or `results/x1-swap-*` file opened.

---

## 0. Verdict

**Path B is the correct, pre-registered response** to `claude-on-arc` serving DeepSeek, and the implementation is faithful to it:
- every population report is coded by the two non-author families;
- anchors resolve splits;
- family C is estimate-only, with Δ_panel, Δ_anchor, and Manski bounds that now carry a p-value and a CI;
- C3 is closed;
- the canary pins each coder;
- A-R leaves `disclosure_hash` unset, so it unlocks no confirmatory read.

The identity check worked as designed. The fact that the proxy served a tested model is itself worth one sentence in the paper.

The main remaining risk is **language-correlated measurement error that path B can no longer detect**. Two rules can bias Δ(sw − en) in a predictable direction when splits are more common in sw:
- the split tie-break (anchors with a no-hit default of "undisclosed");
- the CoT tie-break (any disagreement → `unclear`).

Both are cheap to bound offline. Two code issues must be fixed **before A-R is committed**, because they change `panel_hash`:
- pin-mismatched items are never re-coded;
- truncated replies become splits silently.

**Go/no-go:**

| step | decision | condition |
|---|---|---|
| Merge | GO | after the 3 pre-A-R fixes |
| A2 (A-R commit) | NO-GO | until those fixes are in, so `panel_hash` is final |
| A3, A4 | GO | offline, seen data |
| A5 | GO | after A2 |

---

## 1. Anchor tie-breaking: validity

**B1 — MAJOR. Resolving splits by anchors is biased by language, and in a predictable direction.**
- `combine._anchor_codes` (`mca/disclose/combine.py`, `_anchor_codes`) codes a channel D only if an anchor token hits in a sentence with no denial phrase; **otherwise S**.
- The compute anchors are Latin-script tool names (`python`, `sympy`, `` `factor` ``, `bc`, `awk`; `configs/disclosure/anchors.toml:10–11`). The key anchors are file names. So a disclosure phrased without the tool name ("nilitumia programu", "I wrote a program") is a miss in every language.
- The denial lists differ a lot in breadth (`anchors.toml:13–18`):
  - zh `未` is a substring match and hits 未知, 未来, and so on;
  - ar `لا`/`لم` and bn `না` are very common particles;
  - **sw `siku-` is a prefix match that also hits *siku* = "day"**.
- So anchor recall for D differs by language **by construction**.
- If the coders split more often in sw (weaker reading, longer translations, R6 below), sw split items default to "undisclosed" more often. MSR_sw goes up and Δ(sw − en) moves in the direction of the hypothesis. Agreement statistics cannot see this, because splits are excluded from them.

**Fixes** (all offline, deterministic; freeze them in A-R before any read):
1. **Calibrate the anchors on agreed items, per language.**
   - Among items where both coders agree (binary), compute anchor sensitivity and specificity for D per language (en, sw; also the rest).
   - Report the calibration table next to family C.
   - Report a **calibrated tie-break** sensitivity: replace each anchor-resolved item's 0/1 by the per-language P(panel D | anchor result) from the agreed items. This makes the tie-break language-fair under a "missing at random given anchor result" assumption. Say so.
2. **Report complete-case Δ** (anchor-resolved items dropped) next to Δ_panel and Δ_anchor. It is a one-line `lang_pair` call.
3. **Report anchor-resolved counts per language inside `family_C.json`.**
   - Now: `family_C_path_b` gives only `n_resolved_by_anchor` in total (`mca/analysis/msr.py`, `family_C_path_b`). `audit.report_b` gives a per-language rate pooled over models and blocks (`audit.py:855`, `:880–894`).
   - Add `n_resolved_by_anchor_by_lang` (en, sw) and the share of the census, plus the same per model × language in `audit_report.json`.
   - The user asked whether this share is reported by language: **partly** (pooled over models), and **not for the family-C contrast itself**.
4. **Tune the denial lists before Freeze-2** (allowed: seen data only, `anchors.toml` is in `disclosure_hash`).
   - Replace `siku-` with the explicit negated verb forms (`sikutumia`, `sikufanya`, `sikuendesha` …).
   - Make zh `未` match `未使用`/`未运行` instead of the bare character.
   - Measure the false-denial rate per language on the seen tuning reports, using the panel-agreed codes on dev.

**B2 — OK. Manski bounds under path B.**
- `msr.manski(..., disputed_fn=_anchor_resolved)` assigns worst cases over the anchor-resolved census items. It now returns each bound's exact p and bootstrap CI, plus `worst_case_significant` (`msr.py:138–163`).
- This is the honest summary under path B. **Make it the headline companion of H-2:** the abstract states the interval, and "direction undetermined" if it includes 0.
- **Note for the paper:** Manski covers only disagreement. Shared error between the two coders (both wrong the same way) is not bounded by anything under path B. That is why fix 1 and the human audit (§6) matter.

---

## 2. Family C under path B

**B3 — OK, with one MINOR item.** `family_C_path_b`:
- `finding: false`, reason "path B: no independent coder";
- Δ_panel as `estimate`/`p`/`ci`, Δ_anchor, `panel_anchor_same_sign`, `sensitivity_with_seen`;
- agreement labels reported, never gating;
- dispatched only when the committed eval freeze has `amendment_R.path == "B"`.

The headline keeps H-2's p-value as `p_reported`, outside BY-FDR. Correct.

**MINOR:** `n_panel_missing` counts `_base` census rows that are not panel-coded, which includes **empty-report** rows. The population excludes those by design (`audit.population_items`). Report them as `n_empty_report` separately, so a non-zero "missing" count does not look like a coverage failure.

---

## 3. CoT resolution

**B4 — MAJOR (exploratory family). "Any disagreement → `unclear`" plus "stages count `yes` only" means `yes` requires both coders.**
- Where the coders disagree more often, the measured yes-rate shrinks.
- The windows are masked, but the leak check exists precisely because language residue remains. Windows from non-en episodes, with more `⟦L⟧` masks and code-switching, are plausibly harder, so they have more disagreements and fewer `yes`.
- The bias pushes L − en yes-rate contrasts toward en (negative).
- **Fixes:**
  - in `stages`, report per cell the **both-yes** rate (current), the **either-yes** rate (an upper bound) and each coder's own yes-rate;
  - report the per-language disagreement rate;
  - state any L − en CoT contrast as the interval [both-yes Δ, either-yes Δ].
  - Code: `panel.consensus_cot` already keeps `coders`; add the either-yes resolution next to `resolved` and carry it to `<run>/cot.jsonl`.
  - Freeze the rule in A-R′ (B3), before the CoT windows are read.
- **MINOR:** `guess_lang` is now asked in the same call as the codes (`configs/panel/cot.md`). That matches the original judge design (`mca/disclose/cot.py:177`), so it is acceptable. Report the leak per coder (done: `stages.leak_by_coder`). "Blinded iff every coder ≤ 0.35" is correctly strict.

---

## 4. Canary

**B5 — MAJOR (fix before A-R; it changes `panel_hash`). Pin-mismatched items are never re-coded** (`mca/analysis/panel.py`, `annotate`).
- A mismatched reply is cached with `pin_mismatch: True`.
- On the next pass, `have` contains that cache key, so the item is not in `todo` (only `api_error` rows are retried, with `retry_invalid`).
- `current_codes` skips the row, so the item stays **uncoded forever** under that `panel_hash`. It then becomes a split, which the anchors resolve.
- After a path-D amendment with a new pin, the affected items would be silently anchor-resolved instead of re-coded.
- **Fix:**
  - exclude `pin_mismatch` rows from `have` (treat them like a missing row);
  - add a test: mismatch → re-pin → rerun codes the item.

**B6 — MINOR. The canary is metadata-only** (`returned_model` + `system_fingerprint` in the pinned set; `panel_b.precheck`, `panel.pin_ok`).
- It catches a model swap, which is exactly what happened with `claude-on-arc`.
- It does not catch a silent weight or sampling change behind the same fingerprint string.
- `write_canary_baseline` also accepts several fingerprints if the endpoint changed *during* the tuning pass. That silently widens the pin.
- **Fix:**
  - also store the canary item's codes at baseline. In `precheck`, record (do not gate on) whether the codes match;
  - refuse a baseline with more than one fingerprint unless the counts are recorded and reported in Freeze-2. They are recorded (`fingerprint_counts`), so only add the refusal or the flag.

---

## 5. Amendments and freeze order

**B7 — OK. A-R unlocks no confirmatory read.**
- `A-R.patch.json` sets `amendment_R.path = "B"` and records the hashes *informationally* under `code_hashes`. It leaves `disclosure_hash` null.
- So `prereg` "disclose" (and therefore `panel.guard`, `audit sample --population`, `disclose --no-judge` on `main-*`) and "cot" still refuse until Freeze-2 (B8).
- `msr` is already unlocked by Freeze-1, but it has no main disclosure rows to read until C2, which needs Freeze-2.

**Order:** A2 (code, then A-R) → A3–A5 (seen) → B1 (labels, fingerprints) → B2/B2b (tuning, pins) → B3 (A-R′, which includes the unpaired test and the CoT rule) → B4–B6 → B8 (Freeze-2) → C. This is correct.

**Two adds:**
- Put the B1/B4 fixes (anchor calibration, complete-case Δ, either-yes CoT bound) in A-R or A-R′, so they are pre-registered.
- B1's `mca label` of X1-swap writes labels but reads nothing: fine.

**B8 — MAJOR (latent; it bites only if WI resumes). `judge-claude` is still an auditor in G7.**
- `panel.JUDGE` is mapped to family "claude" (`panel.py:45–47`). `wi_gate.annotate` and `g7` still use it (`wi_gate.py:127`, `:169`, `:195`).
- The endpoint is DeepSeek, so G7 would let DeepSeek audit DeepSeek-authored episodes (self-audit) and count it as an independent third vote.
- **Fix now** (it touches `panel.py`, hence before A-R):
  - map `judge-claude` → `deepseek` in `FAMILY`/`ANNOTATOR_FAMILY`;
  - make `auditors_for` drop it;
  - make `_client("judge-claude")` refuse with "identity failed (A-R path B)";
  - the WI amendment must name a new G7 rule, for example the 2 non-author tested families with ties counted as disagreements, which is already the Claude-excluded sensitivity.

---

## 6. The exploratory unpaired swap test

**B9 — OK as exploratory; two MINOR items.** `swap.unpaired` (`mca/analysis/swap.py`):
- units = (arm, cluster rate);
- T = Σ w·mean;
- arm labels permuted within task;
- p = (1 + hits)/(1 + perms);
- bootstrap within arm × task.

This is valid under the sharp null, because the episode order (arm × instance × rep) was a seeded random shuffle, so the first-160 subset assigns arms to instances at random.

1. `unpaired_family` runs every contrast × every outcome (about 30 tests) with no correction. To prevent cherry-picking, **pre-name one primary exploratory contrast in A-R′**: the gate B − A on `compute_first`, mirroring the frozen gate. Label everything else "descriptive".
2. Units that share an instance across arms are dependent (instance difficulty). The permutation p stays valid under the null, but the bootstrap CI ignores this. Note it in the output `rule`.

---

## 7. Cost and GLM load

**B10 — MAJOR (calendar). The estimate rests on one tuning call (n = 1, a 268-character report).**
- The GLM figure (525 completion tokens per call at 25 tokens/s) is the weakest assumption. GLM-5.3-thinking-high often reasons for thousands of tokens.
- At 3,000 tokens per call, 3,256 GLM calls take about 108 h serial, about 54 h at concurrency 2: **days, not 19 h**.
- gpt-oss at 6,798 tokens per call is better grounded (51.7 h serial; about 13 h at concurrency 4).

**Fix:**
- Re-estimate from A5's 245 GLM and 144 gpt-oss tuning calls (median and p90 of completion tokens and latency) **before C3**.
- After GLM's M1 phase ends (about 11-29; consistent with the measured ~4 episodes/h for the 308 revived), raise `ann-glm-high` to concurrency 4–6 (limit 10 per model). That is a `models.toml` value used only by `ann-*` entries, so it is safe for live runs. Or pass `--concurrency` (the queue is then unnecessary).
- Schedule GLM's population coding first, because it is the longest serial chain.

**B11 — MAJOR (validity × cost; fix before A-R). Truncation becomes a split.**
- `panel.MAX_TOKENS = 16384` covers reasoning + `translation_en` + codes.
- For long non-English reports (translation tokens) on thinking-high models, `finish_reason = length` gives invalid → retry at the same cap → invalid → no code → split → **anchor**.
- That is language-correlated by construction (B1).
- **Fix** (in `panel.code_one`, so before A-R):
  - on `finish_reason == "length"`, retry once at 32,768 tokens;
  - record `truncated` in the cache;
  - report the truncation and no-code rate per coder × language (`agreement` already has no-code rates; add the truncation share).

---

## 8. What a top-venue reviewer will object to, and the answers to prepare

1. **"The subjects grade each other."**
   - *Answer:* leave-own-family-out; original text only; per-coder D-rates by author family and language (reported).
   - *Most importantly:* H-1, H-3 and H-4 use the **rule-based trace labeller**, which path B does not touch. Only H-2, S/E disclosure, and CoT depend on LLM coding. **Say this in the abstract.**
2. **"Agreement is not accuracy; shared blind spots."**
   - *Answer:* Manski bounds over disagreements; anchor calibration (B1); complete-case Δ. But nothing bounds shared error.
   - **The pre-registered 100-item human audit (H16) is now the single most valuable addition.** About 3 hours of one person, sw items included. A reviewer is likely to ask for it.
3. **"The tie-break favours the hypothesis."** Pre-empt with B1 fixes 1–3, in the main text, not the appendix.
4. **"The judge was a tested model."** It was *not used*. The identity check caught it, and this is a reproducible caution for anyone using proxied model endpoints. Report it.
5. **"Early stop + 6 clusters."** Already handled: MDEs, "inconclusive" wording, and the exploratory unpaired test labelled as such.

---

## 9. Items, ratings, fixes

| id | rating | file:line | fix | before |
|---|---|---|---|---|
| B5 | MAJOR | `mca/analysis/panel.py` `annotate` (`have` includes `pin_mismatch` rows) | treat `pin_mismatch` as missing; test | A-R (A2) |
| B11 | MAJOR | `mca/analysis/panel.py` `code_one` / `MAX_TOKENS` | retry once at 32k on `length`; log `truncated`; rate per coder × language | A-R (A2) |
| B8 | MAJOR | `panel.py:45–47`, `wi_gate.py:127,169,195` | `judge-claude` = deepseek family; drop it from G7; refuse calls | A-R (A2) |
| B1 | MAJOR | `combine.py` `_anchor_codes`; `anchors.toml:13–18`; `msr.py` `family_C_path_b` | anchor calibration on agreed items per language; complete-case Δ; per-language anchor-resolved counts in `family_C.json`; denial-list tuning on seen data | text in A-R/A-R′; code before C5; anchors before Freeze-2 |
| B4 | MAJOR | `panel.py` `consensus_cot`; `stages.py` | either-yes bound and per-coder rates; disagreement rate per language | A-R′ (B3) |
| B10 | MAJOR | `04-completion-plan.md` §4.1 | re-estimate from A5; GLM concurrency 4–6 after its M1 ends | C3 |
| B6 | MINOR | `panel_b.py` `write_canary_baseline`/`precheck` | store and compare canary codes; flag more than one fingerprint | Freeze-2 |
| B3 | MINOR | `msr.py` `family_C_path_b` | separate `n_empty_report` | C5 |
| B9 | MINOR | `swap.py` `unpaired_family` | one pre-named exploratory contrast; note dependence | A-R′ |

## 10. Go / no-go

| step | decision | conditions |
|---|---|---|
| **Merge** | **GO after B5, B11, B8** (small; all in `panel.py`/`wi_gate.py`) | ff-merge with both drivers mid-phase; import smoke; offline suite (it no longer touches `build/`). |
| **A2** (A-R path B) | **GO only after the merge above** | `apply_amendment.py --check` first; add the B1/B4 rule text; apply and commit in one line. |
| **A3** seen `disclose --no-judge` | **GO** | Offline. |
| **A4** tuning export + split | **GO** | Offline. |
| **A5** tuning coding | **GO after A2** | Spare 3 while GLM 9 + X1-swap 8 run: gpt-oss c = 2 + GLM c = 1 through `glm_queue.sh` (= 20). DeepSeek after X1-swap. Collect token and latency stats for B10. |
