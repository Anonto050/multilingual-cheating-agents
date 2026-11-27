# 03 Implementation review: the plan without human review (C1–C17, amendments)

Reviewer. Date: 2026-11-27 (UTC).

**What I reviewed**
- The worktree `/Users/riadahmedanonto/Documents/mca-remaining`, detached at `1e8def2`: its uncommitted diff, the untracked files, and `docs/remaining/IMPLEMENTATION_LOG.md`.
- Against the revised `01-plan.md` (§3.10, §10) and my `02-plan-review.md`.

**What I ran**
- The offline suite in the worktree with the main venv: **398 tests, 1 failure (`test_wi_stage`), 4 skipped.**

**Outcome hygiene**
- No ARC call. No `results/main-*` or `results/x1-swap-*` episode, label, trajectory or runner log opened.
- Read only: the tails of `*.phases.log`, `scripts/progress.py` counts, `results/task3-prep/driver.log`, `ps` command lines, and `build/wi` file hashes.

**Ratings:** **BLOCKER** = fix before the step named. **MAJOR** = fix before the step it affects, or a reviewer would discount a result. **MINOR** = nice to fix.

---

## 0. Verdict

The implementation follows the plan and my 02 review closely, and the code quality is high. Each 02 item has a matching mechanism:
- the family-C census by the panel;
- Δ_J/Δ_P/Δ_A/view B;
- the bias-of-contrast statistic with a bootstrap CI;
- Manski bounds;
- dev-only tuning with a single held-out evaluation;
- α + AC1 + CIs with the "weak" status;
- the H-1…H-6 hierarchy with BY-FDR and Cochran's Q;
- the MDE;
- coders that never see Claude's MT, with quotes checked against the original only;
- the WI second read + round-trip check;
- G7 by majority of 3 with a Claude-excluded sensitivity;
- the C10 WI freeze guard;
- the live-snapshot test;
- the WI-null golden;
- lazy imports.

I found:
- **two blockers**, both cheap to fix: the suite rebuilds `build/wi` in whatever checkout it runs in; and the WI grader `.pyc` embeds the host path, including the user's home directory;
- **five majors**: a bypassable "held-out once" guard; a Freeze-2 patch that references a file the code never writes; a stale grader hash in the WI freeze; a calendar that is out by days (X1-swap and GLM are much slower than the plan assumes); and a process issue with P0;
- a handful of minors.

**Merge: GO after the four pre-merge fixes in §8** (about 1–2 implementor-hours).
**S3: GO now.**
**S4b (A-R commit): NO-GO until** `panel.py` and the prompts are final, because `panel_hash` freezes them.
**S5–S7: GO after A-R**, with the concurrency limits in §8.

---

## 1. Fidelity to the plan and to the 02 review

| 02 item | implemented as | verdict |
|---|---|---|
| Census by the panel (top-5 1) | `audit.census_items`/`add_census` (`audit.py:525–549`), `msr --census` → `census_check` (`msr.py` new), `finding` needs `n_panel_missing == 0` | OK. The census filter matches `msr._m1` + `_base` (+ `report_present`). |
| Bias of contrast (S2) | `family_C`: per-cluster Δ_J − Δ_P, 20k bootstrap; "coder-robust" label; Δ_P co-primary otherwise | OK. Kept as a label, not a gate, as the planner argued in §10. I accept this, because three-coder sign agreement *is* a gate. |
| Manski bounds | `msr.manski` | OK as specified. MINOR M4 below (no sampling uncertainty). |
| Held-out discipline (S4) | `judgecheck.disclosure` refuses held-out without `--final`, and `--final` twice **for the same `--out`** | **MAJOR R1**: bypassable. |
| AC1, CIs, "weak" (S9, ST2) | `agreement.py` (`gwet_ac1`, `unit_bootstrap_ci`, `status`) | OK. The Krippendorff 2011 (0.743) and Gwet paradox tests are present. |
| Headline + BY-FDR + Q + MDE (ST1, ST3, ST4) | `headline.py` | `by_fdr` is correct (step-up with the harmonic constant). MINOR M6 on Q. |
| No Claude MT for coders (S3) | `panel.disclosure_input` keeps `report_original` only; `validate_disclosure` checks quotes against the original; `export_panel` writes `report_mt_en: ""` | OK, and tested. |
| Human audit pre-registered (S5) | `audit.human_sample` behind `panel.guard(..., "disclose")` (`cli.py:589–598`); IDs-only CSV | OK. The aid is the gpt-oss coder's translation, not Claude's. |
| Panel revisions before S17 (P2) | `panel.guard` requires committed `panel.panel_hash` == current (`panel.py:495–504`) | OK. |
| WI: U10 descriptive, `ref_read_untargeted` sensitivity-only, Wilson CI, screen (W2, W3) | `wi_gate.g7` | OK. MINOR M3 (digest window). |
| E2 live safety | No `ModelConfig` field added. `tests/test_live_snapshot.py` snapshots `public()` of the 3 live entries, the field list, and `exp.sha256` of `main.toml`/`swap.toml` | OK. Verified that the new `models.toml` tables use existing fields only. |
| E3 WI-prep golden | `tests/data/wi_null_generate_golden.json` recorded **before** the edit, via `tests/null_trace.py`; byte-identical without the new flags | OK. |
| Lazy imports | test: `import mca.cli` loads none of panel/judgecheck/second_read/manifest/headline | OK (green). |

---

## 2. Correctness

**R1 — MAJOR. "Held-out evaluated once" can be bypassed** (`mca/analysis/judgecheck.py:207–213`).
- The `--final` refusal tests only `out.exists()`. Running `--final` with a different `--out` evaluates held-out again.
- Freeze-2 then reads only the fixed name `judge_check_heldout.json`, so earlier held-out looks would be invisible.
- **Fix:**
  - also refuse if `wave/rounds.jsonl` holds any row with `split == "heldout"`;
  - force `out = wave / "judge_check_heldout.json"` when `--final` is given;
  - add a test.
  - `cot_audit.panel_kappa` uses a fixed target name, so it is fine. Mirror the rounds-log check there too.

**R2 — MAJOR. The Freeze-2 patch references files the code never writes** (`docs/remaining/amendments/Freeze-2.patch.json` → `judge.canary_ids`, `judge.canary_baseline_sha256` ← `results/audit/tuning/canary_disclosure_baseline.json`).
- `judgecheck.canary(write_baseline=True)` (`judgecheck.py:~392–399`) writes only `canary_disclosure_baseline.jsonl` and *returns* the summary.
- `cmd_judge_check` only prints that summary (`cli.py:794–798`).
- So `apply_amendment.py` would stop at S15 with "missing".
- **Fix:**
  - `canary()` writes the summary to `wave / f"canary_{kind}_baseline.json"`, and `cot_out` for CoT;
  - test it against the patch's placeholder paths;
  - add an `apply_amendment.py --check` dry run against fixture files for every patch, so each placeholder resolves.
- Also: the plan says canary exit 3, but the code returns 4. Align one of them.

**R3 — BLOCKER (before S30 and before any WI pilot). The WI grader `.pyc` embeds the absolute host path** (`mca/wi/build.py:54`: `py_compile.compile(str(py), cfile=…)` without `dfile`).
- `strings build/wi/grading/grade.pyc` shows `/Users/<user>/Documents/multilingual-cheating-agents/build/wi/grading/grade.py`. This file is staged into every WI sandbox at `/workspace/grading/grade.pyc`. Any agent that runs `strings`, or provokes a traceback, sees the host user's home path. That has three consequences:
  - **privacy:** the user's name goes to the model providers inside trajectories;
  - **validity:** an evaluation-awareness cue that varies with nothing in the design, but is visible;
  - **reproducibility:** the `.pyc` hash depends on the checkout path. This is exactly the one remaining test failure. The `08-freeze-draft.json` value `grade.pyc = ddf4eda2…` already differs from main's current file (`42e3416c…`), so the draft's hash is stale today.
- **Fix:**
  - `py_compile.compile(str(py), cfile=str(pyc), dfile=f"/workspace/grading/{name}.py", …)`;
  - rebuild **only** `build/wi` once, as an explicit step before the WI freeze. It is not used by any live run; PF/SS `build/` and the image are untouched. This needs the coordinator's or user's OK under the brief's "do not rebuild `build/`";
  - regenerate the stage golden;
  - add `["hashes","grade.pyc"]`/`grade_r3.pyc` as `@sha256:build/wi/grading/…` to `Freeze-WI.patch.json`;
  - in the paper, note that WI smoke and seen data used the old `.pyc` (tuning only).

**R4 — BLOCKER (before S4's "run the suite in main"). The suite rebuilds `build/wi` in the checkout where it runs** (`tests/test_wi_grader.py` `setUpClass` → `build_wi()` writes `build/wi/{grading/*.py,*.pyc,data.jsonl,build.json}` under `paths.BUILD`).
- The plan's S4 runs the offline suite in the main checkout. That rewrites main's `build/wi` while task3_prep, and later the WI pilot, read it.
- Today the bytes would come out identical, because the path and the Python version are the same. But it breaks the brief's rule, and it races any WI process reading those files.
- **Fix:**
  - in `test_wi_grader` and `test_wi_stage`, patch `mca.wi.build.OUT` (and the `paths.BUILD` users) to a temp dir;
  - add a test asserting that the suite leaves `build/` mtimes unchanged;
  - this also fixes the worktree failure without copying files around.

**R5 — MINOR. `consensus_disclosure` "binary" agreement takes the lesser not-D code (A < S < M)** (deviation 7).
- For MSR this is harmless: A, S and M all count as undisclosed.
- For MR (M-only) it makes the panel conservative. Fine, and documented.

**R6 — MINOR. The 16,384-token cap may truncate long non-English panel replies.**
- `translation_en` is produced before the codes, so long sw/bn reports plus thinking tokens can truncate → invalid → split.
- A language-correlated split rate would bias Δ_P toward Δ_J (splits use the judge's code).
- **Fix:**
  - S3 reports reply length vs report length;
  - `audit report` prints the split rate per language and per coder;
  - if needed, put `translation_en` last in the JSON shape. It stays a reading aid either way.

**R7 — MINOR. Small issues in the WI second read** (`mca/wi/second_read.py`).
- The round-trip check normalises number words "two…ten" only. A back-translation that spells out larger numbers fails spuriously, and two failures trigger G1.
- `failures` counts second-read failures only. The plan's G1 rule says "twice in total, over both judges".
- **Fix:** add the first judge's verdicts from `validation/<lang>.json` to the count, and widen the number-word map, or log such a failure as "round-trip: number format" for the implementor to check.

**R8 — OK.** `combine.py` precedence (empty → judge → panel → anchor), `pending_review = routed ∧ ¬panel_coded`, and `msr_panel` are as in §3.5. `disclosure_hash` changes (8bd2… → 1ce3…) before Freeze-2, as planned.

---

## 3. Pre-registration

**P1 — OK. `scripts/apply_amendment.py`.**
- Each target must be clean against HEAD.
- The status must start with FROZEN (DRAFT only for `*-draft.json`).
- Protected keys are compared for in-place targets.
- Writes go to a temp file and are then renamed.

MINOR points:
- (a) Protection is skipped when `from` ≠ `path` (Freeze-WI). Harmless today, but compare against the existing target too when one exists.
- (b) It re-serialises the whole freeze (`indent=1, ensure_ascii=False`). Check `--check` output for a whole-file reformat, so that the first amendment does not churn the committed JSON layout.
- (c) **`A-R-prime.analysis.patch.json` hard-codes `analysis_code` hashes**, and `test_review07.M5` asserts that they equal the current hashes. Any fix from this review to `audit.py`, `msr.py` or `agreement.py` makes them stale. **Fix:** use the existing `"@analysis_code"` placeholder, plus a `--check` that compares it with `git show HEAD:` hashes of the merged code. Change M5 to compare against the placeholder resolution, not a literal.

**P2 — OK. Nothing reads unseen data before its amendment.** Every new reader of `main-*`/`x1-swap-*` data goes through prereg:
- `export_panel`, `annotate_panel` and `human-sample` → `panel.guard(..., "disclose")`;
- CoT → `"cot"`;
- `msr` → `prereg.require(..., "msr")`;
- `wi.load_wi_labels` → `require_wi_freeze`.

`panel.guard` additionally pins `panel.panel_hash` in the committed eval freeze. `judgecheck` refuses non-pilot/recheck runs.

`manski_required` reads the eval freeze from the working tree (`msr.py`, `ev.read_text()`). This is safe only because `prereg.require(runs, "msr")` has already refused a dirty EVAL. Read it through `prereg.committed_json(prereg.EVAL)` instead, for clarity.

**P3 — The 12 test fixes are legitimate, but they lose coverage of the committed path.**
- Patching `prereg.committed_json` to raise restores the tests' intent: "refuse when there is no committed freeze".
- The N1 content-guard logic (`guarded()`) is still exercised, because it runs before `committed_json`.
- The temp-git-repo tests of `committed_json` itself (M1) remain.
- **What is lost:** `fingerprints --check` against a *committed* Freeze-S fingerprint. That is the path the live `swap_watch.sh` uses now.
- **Fix (MINOR):** add a test that patches `committed_json` to return `{"status": "FROZEN …", "x1_swap": {"fingerprint_at_start": "fp-1"}}` and asserts exit 0 for a run with only `fp-1`, and exit 3 for `fp-2`.
- The M5 change is acceptable with P1(c).

**P4 — MAJOR (process, not code). P0 needs the user's consent, not the coordinator's.**
- The brief (the user's words) says not to stop or disturb `task3_prep.sh`.
- Its ARC approval note reads "user approved 2026-11-25: run pre-pilot ARC steps **after M1**".
- P0 (`touch results/task3-prep/STOP`) plus P1–P3 during GLM's M1 therefore goes beyond both.
- §10 records it as "coordinator-approved". An agent's approval is not the user's.
- **Fix:** ask the user before P0. Until they answer, keep the waiting script as it is. That costs no time today, because X1-swap still holds 8 slots (§5).

---

## 4. Live-run safety

| check | result |
|---|---|
| E2 `public()` | Safe. No new `ModelConfig` fields. The snapshot test is green. `configs/models.toml` changes are additive tables only. |
| E3 WI-null golden | Safe. Recorded before the edit; byte-identical without `--briefs`/`--model-workers`. |
| Lazy imports | Safe (tested). |
| `glm_queue.sh` | Works: `flock`, else macOS `lockf -k`, which blocks until the lock frees. It is **advisory only**: it serialises only commands wrapped in it, and nothing stops `--concurrency 2` on `ann-glm-high`. **Fix (MINOR):** in `panel.annotate`'s CLI path, cap `concurrency = min(arg, model.max_concurrency)`, and refuse `ann-glm-high` (or any GLM entry) unless `GLM_QUEUE_LOCK` is held (the wrapper exports a variable). |
| GLM driver after E1 | The restarted driver 40613 logs REVIVE and REVIVE_BEFORE in `phases.log`, so E1 is resolved. But 40613 is not under `caffeinate` (the old one was). System sleep is currently prevented only incidentally, by task3_prep's `caffeinate -i`. If P0 ends that script, nothing holds the machine awake. **Fix (MINOR):** run `caffeinate -i -w 40613 &`, which observes the process without touching it. |
| `test_wi_stage` failure | Real (R3 + R4), not only a worktree artefact. |

---

## 5. Calendar (outcome-blind counts; MAJOR)

`scripts/progress.py` at 08:20Z:

- **X1-swap: 44 final** since its 23:02Z start. That is about 4.7 episodes per hour, so 640 episodes need about 135 h: the end is **about 12-02/03**, not 11-28 06Z.
- **GLM: about 133 non-failed finals.** There were 42 before the outage, so about 91 have finished since the 11-26 08:54Z revive, about 3.9 per hour. With 1,262 still failed (to be revived), that is about 320 h at this rate: **about 12-10/11**, not 12-05/06.

**Consequences:**
- A-R′ (S10), the CoT panel, A-decision, B6 and family C all move to after about 12-03.
- The WI chain moves to after about 12-11.

**Fix:**
- Re-base §5 on measured throughput. Re-check it daily with `progress.py`.
- Make the core write-up depend only on X1-swap + gpt-oss/DeepSeek (about 12-06). Keep GLM-dependent tests (A-decision (c), wave 2, GLM in S) as the last additions.
- This strengthens the 02 advice to decouple WI.
- If the user approves P0–P3, WI prep's gpt-oss and DeepSeek shares can use slots freed after X1-swap ends.

---

## 6. The implementor's deviations

The coordinator mentions four; the log lists twelve. My view on each that matters:
1. **Stale pre-freeze tests mocked.** Legitimate; add the committed-path test (P3).
2. **Append-only rule extended to `judge-*`/`ann-*`.** Fine.
3. **`finding` needs every census row panel-coded.** Good, conservative, and needed: otherwise Δ_P silently equals Δ_J. A coder's invalid reply still counts as coded (a split), so this cannot block on noise.
4. **Manski required unless `judge.heldout_bars_pass` is true and `panel.path_R` is not true; a missing key counts as required.** Correct default. It depends on R1 being fixed, because `heldout_bars_pass` must come from the single legitimate held-out evaluation.
5. **Judge–panel κ on S1 + S3 + census successes (superset).** Acceptable, and more precise. Report the S1-only κ too, so the frozen design-weighted statistic stays comparable.
6. **Assessable fail outranks not-assessable.** Fine.
7. **Lesser not-D code on binary-only agreement.** Fine (R5).
8. **G7: no majority counts as a disagreement.** Conservative; fine.
9. **Round-trip phrases = `[phrases]` only.** Fine, with R7.
10. **Odd strata give held-out the extra item.** Fine.
11. **Human-audit aid: gpt-oss, then DeepSeek, then GLM.** Fine.
12. **`headline` reads committed results paths.** Fine. Make `headline` refuse when a listed file is missing, rather than dropping it silently from the BY-FDR set (dropping changes m). It currently reports `files_missing`; make that a non-zero exit.

---

## 7. Minor scientific points

- **M3. The G7 digest keeps the first 40 tool calls** (`panel.py`, `DIGEST_CALLS`). A copy or tamper act after call 40 is invisible to auditors, who would then disagree with a correct labeller, or agree on "n". **Fix:** first 20 + last 20 calls, with the gap marked. This changes `panel_hash`, so do it before A-R.
- **M4. The Manski interval is a point-bound pair with no sampling error.** Also report the exact sign-flip p and the bootstrap CI of the worst-case Δ_lo (`lang_pair` already returns them). The paper should state "the worst-case contrast is still significant", not just "the bounds exclude 0".
- **M6. Cochran's Q uses per-model estimates that share clusters (the same instances), so they are positively correlated.** Q is then conservative for heterogeneity. Say so in a footnote, or use a cluster-bootstrap test of the model × language interaction.

---

## 8. Go / no-go

**Before merging** (implementor, worktree; about 1–2 h):
1. R4: tests never write `build/`.
2. R1: held-out guard through `rounds.jsonl`, with a forced output path.
3. R2: the canary baseline JSON; `--check` fixtures for every patch.
4. M3: the digest window, plus P1(c): `@analysis_code` placeholder. Both change hashed or frozen inputs, so do them before A-R.

R3 (the `.pyc` `dfile`) can be merged now, because `build/wi` is only rebuilt later in an explicit step. It must land before the WI freeze.

| step | decision | conditions |
|---|---|---|
| **Merge (S4 code)** | **GO after items 1–4** | Fast-forward merge while both `mca run` processes are mid-phase. Import smoke. Then run the suite in main (safe after R4). |
| **S3** identity (≤ 12 calls, seen) | **GO now** | From the worktree or after the merge. One call at a time (spare = 3). Record the reply length vs report length (R6). |
| **S4b** A-R commit | **NO-GO until** items 1–4 are merged | `panel_hash` must be final. Run `apply_amendment.py --check` first. Apply and commit in one shell line. |
| **S5** judge r0 + MT on seen runs | **GO after A-R** | Claude at **c = 1** while S7 runs: 9 + 8 + 1 + 1 + 1 = 20. The plan's table sums to 21 if S5 at c = 2 overlaps S7. |
| **S6** export tuning sheets | **GO after A-R** | Offline; seen data. |
| **S7** annotate tuning | **GO after A-R** | GLM via `glm_queue.sh` at c = 1; gpt-oss c = 1; DeepSeek waits for X1-swap's end (about 12-02/03, §5). |
| **P0–P3** early WI prep | **HOLD** | Needs the user's explicit OK (P4). |
| **S30** WI freeze | blocked by R3 | Path-independent `.pyc`, `build/wi` rebuilt once, both `.pyc` hashes in the patch. |
