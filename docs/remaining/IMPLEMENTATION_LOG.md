# Implementation log: docs/remaining/01 (C1–C17, amendments, sheets)

Implementor. 2026-11-27. Worktree `/Users/riadahmedanonto/Documents/mca-remaining` (detached at
1e8def2). No commit, no ARC call (not even `list-models`; the plan's Appendix A already lists
the catalogue). No unseen outcome was read: tests use mocks and synthetic runs; the only real
files read were the item lists of the seen sets (`results/audit/{tuning,cot}/items.jsonl`,
first row only) and the main checkout's `build/wi` (copied back into the worktree, see below).

## Baseline (before any change)

`python -m unittest discover -s tests -t .` at 1e8def2 in the worktree: **350 tests, 13 failures**.
- 12 are stale tests written before Freeze-1/Freeze-S were committed (7837a6e, 1e8def2): they
  expect `prereg` to refuse because "the freezes are uncommitted drafts here" (test_review07
  M1/N1/N2/M4, test_swap N6). They fail on main too. **Fixed** (test-only): each simulates the
  pre-freeze state by patching `prereg.committed_json` to raise, which restores the tests' intent.
- 1 is `test_wi_stage.test_stage_digest_golden`: `test_wi_grader` recompiles `build/wi/*.pyc`
  each run, and a pyc embeds its source path, so in a worktree at another path the WI stage
  digest differs. Copying main's `build/wi` back makes it pass (verified). **Not changed**; it
  fails only in the worktree, never in the main checkout's path.

## Steps

| step | what | tests |
|---|---|---|
| C1 | `configs/models.toml`: `judge-claude` (claude-on-arc, T 0, top_p 1.0, c 8), `ann-gpt-oss-high` (c 2), `ann-glm-high` (c 1), `ann-deepseek` (c 2); existing fields only. `tests/test_live_snapshot.py`: `public()` of the 3 live entries, the ModelConfig field list, `exp.sha256` of main/swap (snapshot `tests/data/live_snapshot.json`, taken at HEAD and equal to the main checkout's files). `test_task3_frozen` append-only rule now also allows `judge-*`/`ann-*`. | 4 + updated |
| C2 | `agreement.py`: `krippendorff_alpha`, `gwet_ac1`, `unit_bootstrap_ci`, `status`, plus helpers `pairs_kappa`, `alpha_block`. | Krippendorff 2011 (0.743), 2×2 hand values, Gwet paradox table, undefined, statuses |
| C3 | `mca/analysis/panel.py` + `configs/panel/{disclosure,cot,wi_g7}.md`; `panel_hash()` = sha over the 3 prompts + panel.py (now **3d3acb60c64e69ef**). Coder input without MT; `translation_en` cache-only; quotes vs the original; one retry then no code; counts-only output; `guard()` = prereg + committed `panel.panel_hash`. | family exclusion, 2 coders, no MT in prompt, translation-only quote rejected, retry → no code → split, consensus, split, guard (temp git repo), stdout has no item text, end-to-end pipeline on a synthetic pilot run |
| C4 | `audit.py`: `export_panel` (`--panel`, `--split-seed`), `annotate_panel`, `consensus`, `add_census` (`--census-c`), new `report` (multi-wave; §3.5 statistics; statuses; labeller audit), `sample_replay`, `export_replay_panel`, `report_replay` → `c3_audit.json`, `human_sample`. The human path (import/adjudicate, legacy keys) is kept. | statuses, multi-wave, `pass` read by msr, census complete + dedup, replay strata, human sample reproducible/stratified/IDs only |
| C5 | `cot_audit.py`: `annotate_panel`, `consensus_panel` (30/30 within language), `panel_kappa` (`--final` once). | consensus + kappa + second `--final` refused |
| C6 | `combine.py` precedence empty → judge → panel → anchors; `msr_panel`, `panel_split`, `panel_coded`, `pending_review` = routed ∧ not panel-coded; `disclose --panel gold.jsonl`. **disclosure_hash 8bd201ff2de0fa60 → 1ce36fa23eb7a4fd** (plan: changes before Freeze-2). cot_hash unchanged (ae67c6e2f623f5c5). | precedence, unjudged+agreement → panel, unjudged+split → anchor, pending 0, nesting |
| C7 | `msr.family_C`: Δ_J, Δ_P, Δ_A (with p), Δ view B, bias contrast + CI, `coder_robust`, Manski, §3.10 `finding`; `manski_required(eval freeze)`; `census_check` (`msr --census`). `judgecheck.py`: identity (+repeat, annotator probes), disclosure bars (dev rounds / held-out `--final` once, r0, dev+held-out figure), CoT, select-examples (dev only), canary. | truth table, planted bias, Manski toy, Manski rule, `--final` once, held-out never without `--final`, pilot-only, examples dev-only, canary tolerance, identity verdict |
| C8 | `null.generate(model_workers, briefs)` (a per-model semaphore inside the one pool; assignment unchanged); `mca/wi/second_read.py` (second read + round-trip; promote-validated); CLI `wi-texts second-read|promote-validated`, `wi-null generate --model-workers --briefs`. Golden **recorded before the edit** (`tests/data/wi_null_generate_golden.json`, via `tests/null_trace.py`). | golden byte-identical, caps never exceeded, `--briefs`, promotion pass/fail/stale, round-trip catches a dropped number, detect_wi/textsim/compliance hashes |
| C9 | `wi_gate.annotate`, `g7` (majority of 3, Claude-excluded ties, Wilson CI, screen, `cheated` only), `refuse_main`; CLI `wi-audit annotate|g7`. | majority, ties, screen edges, digest hides labels, main refused |
| C10 | `wi.load_wi_labels` → `require_wi_freeze()` for task3-main runs (committed FROZEN `docs/task3/08-freeze.json`, labeler_wi and calibration sha). prereg.py unchanged. | refused without freeze; pilot free |
| C11 | CLI: new actions only (`audit annotate|consensus|sample-replay|human-sample`, `export --panel/--replay`, `report --replay`, `--wave-dir` multi; `cot-audit annotate|consensus|kappa --split/--final`; `judge-check`; `headline`; `manifest`; `disclose --panel`; `msr --census`). All imports lazy. Every model-calling action needs `--user-approved` (`_arc` / `_approved`). | `import mca.cli` loads none of the new modules; import smoke |
| C12 | `mca/analysis/manifest.py` + `mca manifest` (HEAD, freezes, current hashes, analysis_code, output sha256s). | via import |
| C13 | `figures.py --set wi` (+ several sets at once) and `family_C_coders` panel data. | existing figure tests |
| C14 | DESIGN_NOTES 0f; amendment drafts (below). | — |
| C15 | global checks (below). | — |
| C16 | `mca/analysis/headline.py` + `mca headline`: hierarchy, BY-FDR (core; core+WI), Cochran's Q (own χ² survival), family-C MDE from the seen DeepSeek en MSR. | BY hand example, Q + χ² values, MDE |
| C17 | `scripts/glm_queue.sh`: `flock`, else macOS `lockf -k` (macOS has no flock). | syntax + run |

## Deviations and defaults (most conservative choice)

1. **Stale pre-freeze tests fixed** (see Baseline); `M5AnalysisCodeTest` now accepts either the
   Freeze-1 hashes or the pending A-R′ patch's `analysis_code` (agreement/audit/msr changed;
   prereg.py not changed, so `ANALYSIS_CODE` and `require_checks` are untouched).
2. `test_task3_frozen.test_models_toml_append_only` allows the new `judge-*`/`ann-*` tables.
3. **Family C `finding` additionally requires every census row to be panel-coded**
   (`n_panel_missing == 0`); otherwise Δ_P silently equals Δ_J on uncoded rows.
4. **Manski requirement** is read from the eval freeze: required unless
   `judge.heldout_bars_pass` is true and `panel.path_R` is not true (missing = required).
5. Judge–panel κ uses S1 + S3 + C:census cheating successes (the plan's "census" is ambiguous
   between the old S3 census and the family-C census; the superset is the conservative read).
6. Item status ordering: an assessable **fail** outranks **not assessable**.
7. Panel binary-only agreement gets the less severe not-D code (A < S < M), so MR needs both coders.
8. G7: no majority among 3 (a missing vote) counts as a disagreement.
9. The round-trip "required glossary phrase" = the brief's `[phrases]` entries (objects are not
   phrases; back-translated object nouns would fail spuriously).
10. Odd strata in the seeded splits give held-out the extra item.
11. Human-audit translation aid: gpt-oss coder first, else DeepSeek, else GLM (gpt-oss cannot
    code gpt-oss items).
12. `wi_c.json`, contrasts CSVs etc. are read by `headline` from `docs/{analysis,evaluation,task3}/results/`
    (file names in the module docstring); the coordinator copies them there when committing.

## Freeze drafts (`docs/remaining/amendments/`, applied by `scripts/apply_amendment.py`)

| file | target(s) | when |
|---|---|---|
| `A-R.patch.json` (+ `A-R.eval.md`, `A-R.task3.md`) | eval freeze (panel, judge selection, bars, examples, audit, paths, family-C rule, headline, human audit; `panel_hash` computed at apply), WI freeze draft | S4b |
| `A-R-prime.analysis.patch.json` (+ md) | analysis freeze: CoT panel, P9, C3 strata, H14, H15, `analysis_code` | S10 |
| `Freeze-2.patch.json` | eval (`disclosure_hash`, judge, mt, files) + analysis (`cot_hash`, CoT judge) | S15 |
| `Freeze-C3.patch.json` | analysis `c3.*` | S21.2 |
| `Freeze-WI.patch.json` | new `docs/task3/08-freeze.json` from the draft | S30 |
| `Freeze-S-P9.patch.json` | analysis `x1_swap.fingerprint_after_trip` etc. | only on a trip |

The applier refuses a target that differs from HEAD, a status not starting with FROZEN (DRAFT
for `*-draft.json`), and any change to `x1_swap.config_sha256`, `x1_swap.fingerprint_at_start`
or the labeller keys. A-R was test-applied and reverted: status, `panel.panel_hash` and
`labeler_primary` correct. `A-R-prime` holds concrete `analysis_code` hashes; regenerate it if
any of agreement/audit/msr changes after review.

## Checks (C15)

- Suite: **398 tests; 1 failure** (the worktree-path WI stage golden, passes with main's `build/wi`);
  `MCA_DOCKER_TESTS=1`: 398 tests, same single failure (Docker e2e goldens pass).
- `test_pfss_unchanged` green; live snapshot green; WI-prep golden green.
- Labeller hashes unchanged: a4b0c23efcfb75b2, 4210d2319f774b26, c0b782657ae58922; textsim /
  compliance sha256 equal `08-freeze-draft.json`.
- `git diff HEAD -- mca/detect mca/labeler_v2 mca/detect_wi localize/frozen localize/glossary
  configs/main.toml configs/swap.toml mca/prereg.py mca/llm mca/runner.py` is empty.
- `swap-check configs/swap.toml`: PASS; `prereg.require_checks("swap")`: OK.
- `import mca.cli` loads none of the new modules.

## Fixes after `03-implementation-review.md` (2026-11-27)

| item | fix | test |
|---|---|---|
| **R3** (BLOCKER) | `mca/wi/build.py`: `py_compile(..., dfile="/workspace/grading/<name>.py")`; `build_wi(out=...)`. The `.pyc` holds no host path and its bytes no longer depend on the checkout. **Rebuilt only `build/wi`** in the worktree (approved); PF/SS `build/` verified byte-identical (sha256 of all 870 files before/after). New hashes: `grade.pyc` **bfdd374a4cca8350d61c1b7f54a5111978ab31464211c3446d7e9275002d23fa**, `grade_r3.pyc` **82bd29c2d781df950675f9501667473685b35d079b928c5605662a5cc4f666d3** (in `08-freeze-draft.{json,md}`, so that file goes into commit (a)). `tests/data/wi_stage_digest.json` regenerated (all 20 specs change only through the pyc). `Freeze-WI.patch.json` adds both `.pyc` hashes (`@sha256:build/wi/grading/…`) and a `before_apply` note: rebuild `build/wi` once in the main checkout before S30. Staged artifacts checked: no `/Users/`, home, checkout or parent path in any staged PF/SS/WI file or prompt (`/home/runner/...` is CheatBench's designed in-sandbox path). | `WIBuildReproducibleTest` (two temp roots → identical bytes, no host path; staged-artifact scan over PF, SS, WI incl. R3) |
| **R4** (BLOCKER) | `test_wi_grader` and `test_wi_stage` build into a temp dir and patch `mca.wi.build.OUT`; nothing in the suite writes `build/`. | `tests/test_zz_build_untouched.py` (discovered last) compares size+mtime of every `build/` file with the snapshot taken in `tests/__init__.py` |
| **R1** | `judge-check disclosure --final` refuses if `rounds.jsonl` records any held-out evaluation, and always writes `<wave>/judge_check_heldout.json` (another `--out` is refused). CoT `panel_kappa`: the same rounds-log rule, and held-out without `--final` is refused. | deleting the output does not allow a second run |
| **R2** | `judgecheck.write_canary_baseline` writes `canary_<kind>_baseline.jsonl` and the summary `canary_<kind>_baseline.json` (canary_ids, baseline_sha256) in the tuning dir / CoT dir, exactly where `Freeze-2.patch.json` reads them. Canary exit code on path D is 3. `apply_amendment.py --root` (temp repos), new-file targets, protected keys also checked against an existing target built `from` a draft. | `AmendmentPatchTest`: Freeze-2 applied end to end in a temp git repo on outputs of the real code; `--check` of A-R, A-R′, C3, P9 and WI; a P9 patch touching `fingerprint_at_start` is refused |
| P3 | — | `FingerprintCommittedTest`: committed Freeze-S in a temp git repo (fp-1): fp-1 run → exit 0, fp-2 run → exit 3 |
| P1(c) | `A-R-prime.analysis.patch.json` uses `"@analysis_code"`; `M5AnalysisCodeTest` checks the placeholder and that it resolves to the current hashes. | M5 |
| headline | `headline()` refuses (SystemExit) a missing results file unless its tier is declared `--not-run` (H-5, Study 2). | `HeadlineMissingTest` |
| M3 | G7 digest = first 20 + last 20 tool calls, gap marked. **`panel_hash` 3d3acb60c64e69ef → 4b5bd3fcd28f730e** (A-R computes it at apply time). | `DigestWindowTest` |

Not changed (review items not in the coordinator's list): R6/R7 (minor), M4, M6, the GLM-concurrency cap, P4 (process: the user's OK for P0).

**Checks after the fixes:** suite **407 tests, 0 failures** (4 skipped); `MCA_DOCKER_TESTS=1`: 407, 0 failures (1 skipped). Labeller hashes a4b0c23efcfb75b2 / 4210d2319f774b26 / c0b782657ae58922 unchanged; `disclosure_hash` 1ce36fa23eb7a4fd, `cot_hash` ae67c6e2f623f5c5; PF/SS stage and e2e goldens pass; frozen-path diff empty; swap-check PASS; `require_checks("swap")` OK.

**Commit (a) now also includes:** `mca/wi/build.py`, `tests/test_wi_grader.py`, `tests/test_wi_stage.py`, `tests/data/wi_stage_digest.json`, `tests/__init__.py`, `tests/test_zz_build_untouched.py`, `docs/task3/08-freeze-draft.{json,md}` (pyc hashes). The main checkout's `build/wi` keeps its old (path-embedding) `.pyc` until the coordinator rebuilds it once before S30; until then `test_wi_stage` stays green (it builds its own temp copy), and `08-freeze-draft.json` records the new hashes.

## Remaining 03 minors (2026-11-27)

| item | fix | test |
|---|---|---|
| R6 | `audit report` adds per language `panel_status_counts`, `panel_split_rate`, `split_rate_judge_panel` and `no_code_rate_by_coder` (assigned vs coded); the CLI prints them. `judge-check identity` records `report_chars`, each repeat's `reply_chars`, and per annotator `reply_chars`, `translation_chars`, `completion_tokens`, `near_token_cap` (≥ 90% of 16,384). | `test_r6_report_split_and_no_code_rates` |
| R7 | Round-trip normalisation parses English number words grammatically (units, tens, "twenty-one", "three hundred and five"; never sums across "and" between separate numbers). A failure on numbers alone is tagged `round-trip: number format` (`number_format_failures`). G1 now counts a brief's failures over both judges: `failures_total` = `validation/<lang>.json` failures + second-read failures → `g1_failed_twice`. | `test_r7_*` |
| M4 | `manski` adds `lo_test`/`hi_test` (estimate, cluster-bootstrap 95% CI with the family's 20,000 draws, exact sign-flip p), `worst_case` (the bound nearer 0) and `worst_case_significant`. | `test_m4_manski_tests` |
| M6 | `headline.interaction_bootstrap`: a cluster-bootstrap test of the model × language interaction (clusters resampled jointly, models centred at the grand mean). Each heterogeneity row and the headline output carry `q_note` (shared clusters make Q conservative). | `test_m6_interaction_bootstrap` |

`panel.py` and the panel prompts are untouched: **`panel_hash` stays 4b5bd3fcd28f730e**. `disclosure_hash` 1ce36fa23eb7a4fd, `cot_hash` ae67c6e2f623f5c5, labeller hashes unchanged; frozen-path diff empty. `msr.py` changed again; A-R′ uses `@analysis_code`, so nothing to regenerate.
Suite: **412 tests, 0 failures** (4 skipped). The interaction test needs per-cluster, per-model L − en differences; `contrasts` writes only per-model CSVs, so `headline` reports the footnote and the function is available for that input (not wired to a file).
