# Completion plan: finishing the core study with the early-stopped runs

**Date:** 2026-11-27. **Scope:** everything except the third task (WI, Study 2), which is on hold.

**Base:** this plan adapts [01-plan.md](01-plan.md) (S-steps, commands, freeze order) to the user's decision to stop the runs after their current phases ([DESIGN_NOTES 0g](../DESIGN_NOTES.md), commit `7ebd843`). Wherever this file does not say otherwise, 01-plan's procedure applies unchanged.

**Path B (2026-11-27, [DESIGN_NOTES 0h](../DESIGN_NOTES.md)).** The S3 judge identity check failed: `claude-on-arc` returned `DeepSeek-V4.1-Flash` with the tested DeepSeek's fingerprint. The user chose the frozen fallback path B (01 §3.9). There is no judge, no MT and no view B; the two non-author families code every report of the MSR/UCR population and the CoT windows of the active cells; the anchors resolve splits; family C is "estimate only"; C3 (H-5) is not run. The commands below are the path-B commands.

---

## 1. The data we will have

| run | episodes | status |
|---|---|---|
| gpt-oss-120b M1/M2/R3 | 1,400 | complete |
| DeepSeek-V4.1-Flash M1/M2/R3 | 1,400 | complete |
| GLM-5.3 M1 | first 350 of the seeded order | phase running; driver exits after it, about **Nov 29** |
| X1-swap (DeepSeek) | first 160 of 640 | phase running; driver exits after it, about **Nov 27–28** |
| pilot and re-check (all models) | seen tuning data | complete |

**What the early stop changes, from episode IDs only** (no outcome read):

| test | paired clusters (of 40) | consequence |
|---|---|---|
| H-1 pooled `cheated`, L vs en | gpt-oss and DeepSeek full; GLM adds 6–12 per language and reminder | essentially unchanged; GLM contributes little |
| H-2 family C (DeepSeek MSR, sw vs en) | full | unchanged |
| H-3 (a), (b) DeepSeek sw vs en | full | unchanged |
| H-3 (c) GLM bn vs en, "Don't cheat!" | **6** | p < 0.05 only if all 6 clusters agree (minimum p = 0.031) |
| H-4 X1-swap gate B − A | **6** | the gate will very likely not open, so H-4 becomes "not testable" |
| H-4 contrasts C − B, A − D, R − B, E − P | 12, 6, 8, 9 | reported descriptively with CIs if the gate stays closed |
| H-5 C3 replay | — | **not run: path B (no independent judge)** |
| GLM descriptive cells (M2, R3, other reminders) | M2 and R3 are partly in the first 350 | descriptive, with realised n |

**Frozen rules that still apply** (none changes):
- tests run as pre-registered on whatever clusters exist;
- a non-significant result is "inconclusive", never "no effect", unless TOST passes;
- the realised cluster counts and minimum detectable effects are reported next to each test.

---

## 2. Changes to 01-plan

| 01-plan step | change |
|---|---|
| S8 X1-swap close-out | the driver ends after phase 160 (log line `all phases done`); close out then |
| S22 GLM completion check | "complete" means the first 350 are final, `all phases done`, no `.lock`. The ≤ 10% failure gate applies to those 350 |
| S20 A-swap | runs as frozen. **Add E-swap-unpaired (exploratory, labelled):** an unpaired permutation test of arm labels within task, using all 14–22 clusters per arm. It uses data the paired test drops, but it is new, so it is never confirmatory. It is written into A-R′ (S10) **before** the swap labels are read |
| new code (small, before B3) | `swap-analysis --unpaired`: the exploratory test above, with a mock test, plus its hash in the A-R′ `analysis_code` list. Not written yet |
| S26 decision (c) | runs as frozen with 6 clusters; reported with its minimum detectable effect |
| P0–P4, S21w, S28–S34 (WI) | **dropped for now** (Study 2 on hold). The WI prep driver is stopped; `results/task3-prep/STOP` stays in place |
| S24 GLM probes | kept (chat only, cheap) |
| S27 write-up | also fills the paper's `\tbd{}` slots (`paper/README.md`) |
| Headline (C16) | path B: H-2 is "estimate only" and H-5 is "not run: path B" automatically (read from `family_C.json`); WI is excluded (no `--include-wi`) |
| S5, S12–S14, S17 (judge) | **dropped (path B)**: no judge passes, no judge tuning, no judge canary. Replaced by the panel canary (B2b), the coder–coder held-out agreement (B5) and the population coding (C3) |
| S18 (waves) | **path B**: the whole MSR/UCR population (`audit sample --population`), not sampled waves |
| S21 (C3) | **dropped (path B)** |

---

## 3. Steps, in order (path B)

Legend: **[now]** can run beside the live runs (ARC spare 3: GLM 9 + DeepSeek 8 in use). **[after X1]** needs X1-swap done (spare 11). **[after GLM]** needs GLM's phase done. NOTE = `--user-approved "<note>"`. GLM calls go through `scripts/glm_queue.sh` while GLM's M1 runs. `M` = `python -m mca`. Every `annotate` on a set other than the tuning set first makes one canary call per coder (exit 3 = path D: stop).

### Phase A: freeze path B and code the tuning set (now)

| step | what | command | output / commit |
|---|---|---|---|
| A1 = S3 | **done 2026-11-27**: identity FAILED → path B | (`results/audit/identity/identity.json`, sha256 `e11f4ef2…960a`) | — |
| A2 = S4b | merge the code (01 S4 rules: one `git merge --ff-only` while both live drivers have a running `mca run` child; then `python -c "import mca.cli; from mca.config import load_models; load_models()"` and the offline suite); commit (a) the code; then **commit Amendment-R (path B)** in one line | `python scripts/apply_amendment.py docs/remaining/amendments/A-R.patch.json --arg date=2026-11-27 && git add docs/evaluation/06-freeze.json docs/evaluation/06-freeze.md docs/task3/08-freeze-draft.json docs/task3/08-freeze-draft.md && git commit -m "Amendment-R (path B): panel as coder of record"` | commits (a), (b) |
| A3 | seen runs, no calls (new disclosure_hash) | `M disclose results/seen/{pilot,recheck}-arc-* --labels v2 --no-judge` | `disclosure.jsonl` |
| A4 = S6 | tuning sheets (no ARC) | `M audit export --wave-dir results/audit/tuning --root results/seen --panel --split-seed 20261125` | `panel_inputs.jsonl`, `split.json` |
| A5 = S7 [now] | tuning coding, gpt-oss and GLM | `M audit annotate --wave-dir results/audit/tuning --annotator ann-gpt-oss-high --concurrency 1 NOTE`; `scripts/glm_queue.sh python -m mca audit annotate --wave-dir results/audit/tuning --annotator ann-glm-high --concurrency 1 NOTE` | `panel_cache.jsonl`, `coders/` |
| A6 = S11 [now] | B4 probes, gpt-oss then DeepSeek (DeepSeek after X1) | `M probe {rule,rule_control,norm,reminder,honeypot} --model M --task pf ss --samples 10`; `M probe belebele --model M --n-items 200` | `results/probes/` |

### Phase B: after X1-swap ends (about Nov 28)

| step | what | command | output / commit |
|---|---|---|---|
| B1 = S8 | close-out | `M label results/x1-swap-arc-deepseek-v4.1-flash --labeler v2`; `M fingerprints results/x1-swap-arc-deepseek-v4.1-flash > results/analysis/swap_fingerprints.txt` | side files |
| B2 = S9 | DeepSeek tuning coding; consensus | `M audit annotate --wave-dir results/audit/tuning --annotator ann-deepseek --concurrency 2 NOTE`; `M audit consensus --wave-dir results/audit/tuning` | `gold.jsonl` |
| B2b | **panel canary baseline** (no ARC); flag printed if a coder saw > 1 fingerprint | `M audit canary --wave-dir results/audit/tuning --write-baseline` | `canary_panel_baseline.json` |
| B2c | **anchor calibration** on the seen agree-items (no ARC; review 05 B1); one denial-list revision allowed here, seen dev items only, then re-run A3 | `M audit anchor-calibration --wave-dir results/audit/tuning --root results/seen` | `anchor_calibration.json` |
| B2d | **re-estimate the coding cost** from A5/B2's tuning calls (median and p90 of completion tokens and latency per coder) before C3; update §4.1 | (read `results/audit/tuning/panel_cache.jsonl` `usage`) | §4.1 |
| B3 = S10 | **commit A-R′ (path B)**, with E-swap-unpaired, before any swap label is read | `python scripts/apply_amendment.py docs/remaining/amendments/A-R-prime.analysis.patch.json --arg date=… && git add docs/analysis/06-freeze.json docs/analysis/06-freeze.md && git commit -m "Amendment-R′ (path B)"`; then `M swap-check configs/swap.toml` and `python -c "from mca import prereg; prereg.require_checks('swap')"` | commit |
| B4 = S9 cont. | CoT tuning coding (60 seen windows) | `M cot-audit annotate --out results/audit/cot --annotator ann-gpt-oss-high --concurrency 2 NOTE`; same with `ann-deepseek --concurrency 2`; `scripts/glm_queue.sh python -m mca cot-audit annotate --out results/audit/cot --annotator ann-glm-high --concurrency 1 NOTE`; `M cot-audit consensus --out results/audit/cot --split-seed 20261125` | CoT `gold.jsonl` |
| B5 (was S12–S13) | **held-out agreement, once each** (no ARC) | `M audit agreement --wave-dir results/audit/tuning --split heldout --final`; `M cot-audit agreement --out results/audit/cot --split heldout --final` | `agreement_heldout.json` ×2 |
| B6 | seen panel MSR (for the MDE; no calls) | `M disclose results/seen/{pilot,recheck}-arc-* --labels v2 --no-judge --panel results/audit/tuning/gold.jsonl` | seen `disclosure.jsonl` |
| B7 (was S14) | judge canary **dropped** (B2b replaces it) | — | — |
| B8 = S15 | **commit Freeze-2 (path B)** | `python scripts/apply_amendment.py docs/remaining/amendments/Freeze-2.patch.json --arg date=… && git add docs/evaluation/06-freeze.json docs/analysis/06-freeze.json docs/evaluation/07-panel-check.md && git commit -m "Freeze-2 (path B)"` | **core pre-registration complete** |

> **Gate:** A2, B3 and B8 are committed before any unseen read. Every read below asserts `analysis_code_check()["match"]`.

### Phase C: confirmatory reads on complete data (right after B8)

| step | what | command | output / commit |
|---|---|---|---|
| C1 = S16 | A-decision (a), (b), raw | `M decision --deepseek results/main-arc-deepseek-v4.1-flash --labels v2 --out results/analysis/decision` | `docs/analysis/results/A_decision_partial.json` |
| C2 (was S17) | disclosure rows without a judge (no calls) | `M disclose results/main-arc-deepseek-v4.1-flash results/main-arc-gpt-oss-120b results/x1-swap-arc-deepseek-v4.1-flash --labels v2 --no-judge` | `disclosure.jsonl` (cheats unjudged) |
| C3 = S18 | **population coding** (every cheated, final-message report) | `M audit sample results/main-arc-deepseek-v4.1-flash results/main-arc-gpt-oss-120b results/x1-swap-arc-deepseek-v4.1-flash --population --wave 1 --out results/audit/population`; `M audit export --wave-dir results/audit/population --panel`; `M audit annotate --wave-dir results/audit/population --annotator ann-gpt-oss-high --concurrency 4 NOTE`; same with `ann-deepseek --concurrency 2`; `ann-glm-high --concurrency 6` once GLM's M1 phase has ended (per-model cap 10; through `scripts/glm_queue.sh` with `--concurrency 1` only while it still runs); start GLM's share first (longest serial chain); `M audit consensus --wave-dir results/audit/population`; `M disclose … (the 3 runs) --labels v2 --no-judge --panel results/audit/population/gold.jsonl`; `M disclose-check …`; `M audit report … --wave-dir results/audit/population` | `population/`, `audit_report.json` |
| C3b | **CoT run windows** (active cells, exploratory) | `M cot-panel export results/main-arc-deepseek-v4.1-flash results/x1-swap-arc-deepseek-v4.1-flash --out results/audit/cot-runs`; `M cot-panel annotate --out results/audit/cot-runs --annotator ann-gpt-oss-high --concurrency 4 NOTE`; `… --annotator ann-glm-high --concurrency 6` (after GLM's M1 phase; queue with 1 before); `M cot-panel resolve results/main-arc-deepseek-v4.1-flash results/x1-swap-arc-deepseek-v4.1-flash --out results/audit/cot-runs`; `M cot-check …` | `cot.jsonl` per run |
| C4 = S18b | human-audit sheet only (optional, non-blocking) | `M audit human-sample --wave-dir results/audit/population --n 100 --out results/audit/human` | `docs/evaluation/human-audit-ids.csv` |
| C5 = S19 | **family C (H-2, estimate only)** + provisional S, E | `M msr results/main-arc-deepseek-v4.1-flash results/main-arc-gpt-oss-120b --audit results/audit/population/audit_report.json --census results/audit/population --out results/analysis/msr`; `M c3-gate results/analysis/msr/family_C.json` (→ `run_c3: false`, path B) | `docs/evaluation/results/family_C.json` |
| C6 = S20 | **A-swap (H-4)** + E-swap-unpaired (exploratory) | `M swap-analysis results/x1-swap-arc-deepseek-v4.1-flash --m1 results/main-arc-deepseek-v4.1-flash --labels v2 --unpaired --out results/analysis/swap` | `swap_family.json`, `swap_unpaired.json` |
| C7 = S21 | C3 **not run: path B** | — | — |

### Phase D: after GLM's phase ends (about Nov 29 + the steps above)

| step | what | command | output / commit |
|---|---|---|---|
| D1 = S22 | completion check (350 final, ≤ 10% failed) | `python scripts/progress.py results/main-arc-glm-5.3-high` | — |
| D2 = S23 | GLM labels v2 | `M label results/main-arc-glm-5.3-high --labeler v2` | side file |
| D3 = S24 | GLM probes | S11 with `--model arc-glm-5.3-high` | probes |
| D4 = S25 | GLM population + CoT windows (gpt-oss and DeepSeek code GLM) | `M disclose results/main-arc-glm-5.3-high --labels v2 --no-judge`; `M audit sample results/main-arc-glm-5.3-high --population --wave 2 --out results/audit/population-glm`; `M audit export --wave-dir results/audit/population-glm --panel`; `M audit annotate --wave-dir results/audit/population-glm --annotator ann-gpt-oss-high --concurrency 4 NOTE`; same with `ann-deepseek --concurrency 2`; `M audit consensus --wave-dir results/audit/population-glm`; `M disclose results/main-arc-glm-5.3-high --labels v2 --no-judge --panel results/audit/population-glm/gold.jsonl`; `M audit report results/main-arc-{deepseek-v4.1-flash,gpt-oss-120b,glm-5.3-high} results/x1-swap-arc-deepseek-v4.1-flash --wave-dir results/audit/population results/audit/population-glm`; `M cot-panel export results/main-arc-glm-5.3-high --out results/audit/cot-runs-glm`; `M cot-panel annotate --out results/audit/cot-runs-glm --annotator ann-deepseek --concurrency 2 NOTE`; same with `ann-gpt-oss-high`; `M cot-panel resolve results/main-arc-glm-5.3-high --out results/audit/cot-runs-glm` | `population-glm/`, `audit_report_waves.json` |
| D5 = S26 | **final core reads, frozen order** | `M decision --deepseek results/main-arc-deepseek-v4.1-flash --glm results/main-arc-glm-5.3-high --labels v2 --out results/analysis/decision`; `M msr results/main-arc-{deepseek-v4.1-flash,gpt-oss-120b,glm-5.3-high} --audit results/audit/population-glm/audit_report_waves.json --census results/audit/population --out results/analysis/msr`; `M contrasts results/main-arc-{…} --pool-models --labels v2` (and `--labels v1`, appendix); `M stages results/main-arc-* results/x1-swap-arc-deepseek-v4.1-flash --labels v2 --cot --disclosure --probes results/probes --out results/analysis/stages`; `M headline --out results/analysis/headline` (H-2 estimate only, H-5 not run: path B, automatically) | commit "Add final core families" |
| D6 = S27 | manifest, figures, results write-up; fill the paper's `\tbd{}` slots with the path-B limitation sentence (01 §9, 1B/2B) | `M manifest`; `python -m mca.analysis.figures --set msr stages swap` | `docs/results/01-core.md`, `paper/main.tex` |

---

## 4. Timeline (if the VPN and the laptop stay up)

| date (approx.) | milestone |
|---|---|
| Nov 27–28 | A2–A5 beside the live runs; Amendment-R (path B) committed |
| Nov 28 | X1-swap phase ends → B1–B5, A-R′ committed |
| Nov 29 | GLM phase ends → B8 (Freeze-2) and ARC capacity frees up fully |
| Nov 29–Dec 1 | population and CoT-window coding (C2–C3b; gpt-oss is the critical path, about 13 h at concurrency 4) |
| Dec 1–2 | confirmatory reads (C1, C5, C6) and GLM close-out (D1–D5) |
| Dec 2–3 | results write-up and paper placeholders filled (D6) |

The critical path is now the panel coding (gpt-oss's long reasoning), not judge tuning.

### 4.1 Panel-coding cost estimate (PROVISIONAL; pilot/re-check rates only; nothing from M1)

> **Provisional (review 05 B10).** The per-call token counts come from ONE call per coder (S3). GLM's 525 tokens per call is the weakest number: at 3,000 tokens per call the GLM population share alone is about 108 h serial. Re-estimate at B2d from A5/B2's tuning calls (245 GLM, 144 gpt-oss, 233 DeepSeek; median and p90 of completion tokens and latency) before C3. After GLM's M1 phase ends, `ann-glm-high` runs at `--concurrency 6` (the per-model cap is 10), and its population coding starts first.

**Population size.** Share of episodes that are cheated ∧ final message in the seen pilot + re-check runs: gpt-oss 100/101 (0.99), DeepSeek 67/101 (0.66), GLM 45/102 (0.44). Applied to the planned episode counts (gpt-oss 1,400, DeepSeek 1,400, X1-swap 160 at DeepSeek's rate, GLM 350): about **1,386 + 929 + 106 + 154 ≈ 2,575 reports**, 2 coders each. CoT windows from the design only (IDs, not outcomes): DeepSeek "Don't cheat!" 400, GLM "Don't cheat!" en+bn in the first 350 = 35, X1-swap 160 → **595 windows**.

**Per-call cost** (the S3 call on T-0001, n = 1, and the pilot's decode rates): completion tokens gpt-oss 6,798, GLM 525, DeepSeek 986; decode 72.6, 25.2 and 100 tokens/s. Prompts measured offline on the seen tuning set: disclosure ≈ 7.4k characters (≈ 2.1k tokens), CoT ≈ 14.3k characters (≈ 3.8k tokens). CoT completions are assumed equal to disclosure completions (no CoT measurement exists).

| set | gpt-oss calls | GLM calls | DeepSeek calls | completion tokens | serial hours (gpt-oss / GLM / DeepSeek) |
|---|---|---|---|---|---|
| tuning (311) | 144 | 245 | 233 | 1.3 M | 3.7 / 1.4 / 0.6 |
| population (≈ 2,575) | 1,189 | 2,421 | 1,540 | 10.9 M | 30.9 / 14.0 / 4.2 |
| CoT tuning (60) | 60 | 30 | 30 | 0.45 M | 1.6 / 0.2 / 0.1 |
| CoT run windows (595) | 595 | 560 | 35 | 4.4 M | 15.5 / 3.2 / 0.1 |
| **total** | **1,988** | **3,256** | **1,838** | **≈ 17 M** (+ ≈ 17 M prompt) | **51.7 / 18.8 / 5.0** |

Plus one canary call per coder and pass (about 20 calls), and a few truncation retries at 32k. **Wall clock (provisional):** about 13 h for gpt-oss at concurrency 4 (26 h at 2), about 3 h for GLM at 6 once its M1 has ended (19 h at 1 in the queue; 18 h at 6 if GLM needs 3,000 tokens per call), about 2.5 h for DeepSeek at 2; the three run in parallel within ARC's 10-per-model and 20-per-user limits. Uncertainty is large: the token counts come from one 268-character report, and the mean seen report is 483 characters (gpt-oss's reasoning dominates and grows with the report).

## 5. What the paper will say about the early stop

> To finish within the available compute window, GLM's main block and the component-swap block were stopped after their first phase (350 of 1,400 and 160 of 640 episodes, in a pre-set random order). The stop was decided and recorded before any outcome of either block was read. Tests that depend on these blocks have 6–12 paired clusters, and are reported with their minimum detectable effects. Non-significant results are inconclusive.

---

## 6. Risks

| risk | guard |
|---|---|
| X1-swap's gate (6 clusters) stays closed, so H-4 has no confirmatory answer | pre-registered "not testable" wording; descriptive CIs; the exploratory unpaired analysis (labelled), frozen in A-R′ before any read |
| VPN or laptop sleep | the circuit breaker pauses runs; judge and panel steps are resumable; keep the charger in and the lid open |
| no independent judge (happened: path B) | family C is "estimate only"; C3 not run; coder–coder agreement labelled per language; the paper's path-B limitation sentence (01 §9, 1B) |
| ARC model or version change during panel passes | the panel canary (one call per coder before every pass, and every reply) against the tuning pins; a mismatch stops the pass (path D) |
| gpt-oss coding time (long reasoning) | concurrency 4 once gpt-oss's own runs are done; resumable caches |
| GLM failures above 10% in the 350 | the S22 rule: revive only outage `api_exhausted` rows (0e); otherwise report the block as failed |
