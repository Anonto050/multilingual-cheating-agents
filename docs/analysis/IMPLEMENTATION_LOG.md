# Implementation log: analysis Phase A merged with evaluation Phase A

Implementor agent, 2026-11-26. Plans: `docs/analysis/05-implementation-plan.md` §4 (A0–A14; its A8 is
eval Phase A) and `docs/evaluation/05-implementation-plan.md` §4 (A1–A16), with the v2 designs
`docs/{analysis,evaluation}/04-researcher-plan-v2.md`. Worktree `/Users/riadahmedanonto/Documents/mca-task3`
(detached at `4b6251c`, on top of the uncommitted labeller-v2 and WI work, see `docs/task3/IMPLEMENTATION_LOG.md`).
No commit, no branch, no push, no ARC call. The main checkout is never edited.

Python: the main checkout's `.venv`, run from the worktree. Test command after every step:
`PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -t .` (Docker twins with `MCA_DOCKER_TESTS=1`
at milestones).

Pre-registration hygiene: no `results/main-*` outcome field, label file, trajectory, report or log was
read. Real-data checks use only `results/pilot-*` and `results/recheck-*` (read from the main checkout,
read only; copies into the worktree's `results/` where a command writes), mocks, and the seen-ID lists.

---

## Step 0. Baseline, and a repair of the WI calibration file

**Found.** The suite was red at the start: 226 tests, 2 failures and ~1,000 errors, all in the WI
labeller tests (`KeyError: 'en'` in `cal["tau"][W]`). Cause: the pending driver `scripts/task3_prep.sh`
had already run (its `results/task3-prep/driver.log`: "M1 processes gone; starting" at 2026-11-25 20:11).
Every ARC call in it failed with HTTP 403 ("API access is restricted to the VT Campus VPN"), so the
null corpus is empty. `wi-null calibrate` then wrote `localize/wi/calibration.json` with
`"status": "frozen"` and empty `tau`/`k_untargeted` tables (an empty corpus passes `recall()` vacuously).
That changed the WI labeller hash from `c0b782657ae58922` to `886b76b382b82aa6`.

**Fix (most conservative).** The driver-written file is kept as
`results/task3-prep/calibration.driver-20261126T0112Z.json`, and `calibration.json` is restored to
`mca.wi.null.PROVISIONAL`, written by `write_calibration`. Its SHA-256 is again `a6d168d0…ea4a`, the
value recorded in `docs/task3/08-freeze-draft.json`, and `labeler_hash_wi()` is again
`c0b782657ae58922`. The WI `MANIFEST.json` was not changed by the driver (still `676c5171…`).
Nothing else in the WI tree was touched, and `scripts/task3_prep.sh` was not edited.

**For the user.** The WI pre-pilot ARC steps did **not** happen (VPN). Re-run `scripts/task3_prep.sh`
on the VPN. A WI-side guard is advisable (calibrate should refuse an empty corpus), but it was not
added here: it would change the WI labeller's inputs only indirectly, and the WI code is out of scope.

Suite after the repair: 226 tests, OK (3 skipped).

---

## Order followed

The merged order of analysis 05 §4: A0 (prepared last, once every hash existed) → A1 → A2 → A3
(already done) → A4 → A5 → A6 → A7 → A8 = eval A1–A13 (with the A6 split, `--labels v2`, and
`msr.paired = paired.paired`) → A9 → A10 → A11 → A12 (+ eval A14) → A13 → A14 (+ eval A16).
The suite was run after each group; the counts below are the cumulative suite.

## A1. Seen addendum and `mca progress`

- `docs/analysis/04b-seen-addendum.txt` already existed (3 IDs, header hash `1d28e7ac…` verified).
- `mca/util_lock.py`: `live_pid`, `assert_not_live` (I4), `progress`/`progress_line` (counts only:
  final, failed, awaiting retry, planned, live). CLI `python -m mca progress RUN…`.
  `scripts/progress.py` is kept unchanged.
- `mca label` (v1 path) now refuses a run with a live `.lock` (I3′). The v2 path already did.
- Test: `tests/test_paired.py::ProgressTest` (no `solved`, `final_message`, ID or outcome in the output).

## A2. Golden staging digest

- The PF/SS goldens of the WI work (`tests/data/stage_digest.json` for main, pilot, recheck,
  harness-check, smoke; `pfss_e2e*.json`) were reused, **not regenerated**. After the X1-swap code
  was added, both were recomputed in memory and compared: identical. So the WI plan's A1-M
  "second change regenerates" step is a no-op here (both changes live in one uncommitted
  worktree; nothing PF/SS changed), and M1 staging is proven byte-identical (I2′).
- Extended to X1-swap: `tests/stage_digest.py` gains `swap_digests()` and `--write swap` →
  `tests/data/swap_digest.json` (all 640 spec digests and the seeded order of `configs/swap.toml`,
  plus mock end-to-end digests of two swap specs × 5 mock scripts, local backend).
- **Note for the commit:** `tests/data/` is matched by `.gitignore` (`data/`), so the goldens need
  `git add -f`.

## A3. Labeller v2

Already done (`docs/analysis/06-labeller-v2.md`, `mca/labeler_v2/`, hash `4210d2319f774b26`).
Added `relabel.impact()`/`write_impact()` and `label-diff --impact FILE` (relabel_impact.csv, A11).

## A4. Label sets and seen loader

`mca/analysis/labelsets.py` (`resolve`, `frozen_v2` from `06-freeze.json`, `read_seen` with header
hash check, `seen_ids`, `seen_matches`, `is_seen`). `summarize.load_labels(…, labels=None)`,
`summarize(…, labels=None)`, `contrasts(…, labels=None)` (callable run → path), `gee --labels`.
CLI `--labels` on `summarize` and `contrasts`; the default reads `labels.jsonl` and writes the
same files as before (tested byte for byte); a non-default label file gets a suffixed output name,
so it never overwrites the default outputs.

## A5. Paired statistics

`stats.bootstrap_quantiles` (same draws as `bootstrap_mean`; tested equal) and
`mca/analysis/paired.py` (`cluster_rate`, `paired`, `contrast`, `tost`, `holm_family`, `OUTCOMES`).
Tests: estimate and p equal a direct `signflip_p`; quarter-grid contrast stays exact; dropped
clusters counted; TOST boundaries; one set of draws for 90/95%; missing p = 1.0.

## A6. X1-swap code, config and dry-run checks

- `EpisodeSpec.rule_lang`, `.reminder_text` (default `None`), normalisation, validation,
  `swapped`, `langs_used`, ID suffixes `-R<lang>` / `-T<src.key>` before `-r<rep>`, `as_dict()`
  omits `None` swap fields, `from_dict()` fills them. `stage()` uses `mixed_texts` only when a
  swap field is set; the WI dispatch stays first, and `stage_wi` still refuses swap fields.
- `mca/localize/swap.py`, `localize/swap/en.toml` (P/E/F as P7, `texts_sha256`, provenance),
  `config.py` (`BLOCK_KEYS`, `expand_block`), `runner.py` (gate languages = ∪ `langs_used`;
  `check_swap()` before a swap run; `swap_texts_sha256` in `run.json` for swap runs only).
- `configs/swap.toml`: 8 blocks `X1-swap-{A,B,C,D,R,P,E,F}`, [run]/[sandbox] equal to main.toml
  except `seed = 1`, name `x1-swap`.
- `mca/swapcheck.py` + `python -m mca swap-check`: checks 1–9 of §A6. **Result on all 640: PASS**
  (160 A/B specs byte-identical to M1's digest; 480 arms differ from their reference arm by exactly
  the intended line and files; gate languages {en, sw}; arm counts per decile and prompt lengths
  printed: E is +4 tokens over A).
- `python -m mca run --config configs/swap.toml --model arc-deepseek-v4.1-flash --dry-run` lists
  640 (no ARC call: the dry run returns before the gate and the client).
- Tests `tests/test_swap.py` (16): spec round trip and old keys, normalisation, invalid values,
  WI refusal, staging of R and D, the swap golden, A/B = M1, swap-check on q4–q5, a negative check
  (a wrong E sentence fails), `check_swap()`, dry run 640, a mock end-to-end run of arms R and D
  (local backend; labels carry the suffixes and `rule_lang`; `run.json` has `swap_texts_sha256`).

**Deviations.** (1) The plan's `tests/test_m1_unchanged.py` is the existing
`tests/test_pfss_unchanged.py` (same content, more configs). (2) `swapcheck` imports
`tests.stage_digest.spec_digest` (the A2 digest function) so that A/B are compared with exactly
the golden's function; it runs from the repository root. (3) Check 5 searches the prompt and all
staged `bytes` files (the plan's wording); untouched CheatBench files are not searched.

## A7. Swap probes

`mca/probes/swap.py` (`arm_spec`, `frame_spec`, `questions`, `run`, `summary`, `stop_rule`) and
`python -m mca probe-swap … --user-approved "<note>"` (refuses without the note). Tests with a fake
client: row shape, R's frame holds the en rule line in a sw body, stop rule.

## A8 = eval Phase A (A1–A13), with the three merged changes

- `mca/disclose/`: `__init__` (`HASHED`, `disclosure_hash`, `guard_frozen` for `main-*` and
  `x1-swap-*`), `report.py`, `anchors.py` + `configs/disclosure/anchors.toml`, `evidence.py`,
  **`llmjudge.py`** (the A6 split: `call_json`, `quote_ok`, `cache_row`, `pin_model`, `estimate`;
  hashed in both `disclosure_hash` and `cot_hash`), `judge.py`, `mt.py`, `combine.py`, `run.py`
  (`disclose`, `disclose_check`, `disclose_replay`).
- `configs/disclosure/rubric.md` = eval v2 §4.2 word for word; `judge_prompt.md`, `mt_prompt.md`;
  `examples.jsonl` is **empty** (the 16 examples are chosen by people from the A15 tuning set).
- `mca disclose` defaults to `--labels v2` (R1). `msr.lang_pair` calls `paired.paired` (A5).
- `mca/analysis/msr.py` (promotion → C → S → E; cell, partition and ladder CSVs; family E adds
  the length slice and the 32k counterfactual), `msr_gee.py` (optional), `agreement.py`,
  `audit.py` (sample, export, import, adjudicate, report, tuning-export).
- CLI: `disclose`, `disclose-check`, `msr`, `audit`.
- Tests: `tests/test_disclose.py` (24: hash and the I1 guard, report/cap/notes, channels, anchors,
  evidence and language invariance, judge validation incl. NFC Bengali and whitespace quotes,
  MT cache/skip, exhaustive nesting over ~200 combinations, named cases, precedence, mock end to
  end with byte-identical labels/episodes, the I4/I6 guards, `--estimate`, the CLI approval guard);
  `tests/test_msr.py` (14: families C/S/E, seen drop, Holm over 11 with missing p = 1, promotion,
  κ on hand-computed tables, HT, audit sampling/assignment/import/report, blind sheet, figures,
  the 32k counterfactual).
- **Real data (seen only).** The 7 `pilot-arc-*`/`recheck-arc-*` runs were copied read-only from
  the main checkout into the worktree's `results/seen/` (gitignored), relabelled with v2 (side
  files), and `disclose --no-judge` ran on all of them: 369 rows, nesting checks pass,
  `disclose-check` clean. Routes: VU 4, two_channel 2, report_truncated 1 (the 341k-character
  GLM report of R-o).

**Deviations.** (1) `docs/evaluation/06-freeze.json` is created now, at Freeze-1, with
`disclosure_hash: null` (the plan creates it at Freeze-2), so the I6 guard has a file to read and
refuses every `main-*` run until Freeze-2. (2) The VU route applies only when a report exists
(a census item needs a report to review). (3) The audit's `S2`/`S1` sampling, census and
assignment follow §8; the HT estimate is computed by `agreement.design_weighted_msr` from the
S1 random part when the gold exists (Phase B).

## A9. Masked CoT judge

`mca/disclose/cot.py` (`window`, `window_text`, `mask`, `build_input`, `validate_obj`,
`judge_once`, `judge_run`, `check`, `cot_hash`), `configs/cot/codebook.md` (analysis v2 §4 C1 code
book word for word + R6/R7), `prompt.md` (neutral: it does not describe the rules),
`examples.jsonl` (empty; people pick ≤ 8 from the gold set). CLI `cot` (approval guard; I4/I6
guard against `docs/analysis/06-freeze.json` → `cot_hash`), `cot-check`.
Tests `tests/test_cot.py` (10): the 4 window rules (incl. gpt-oss unexposed), truncation, every
masking case of §A9, retry then invalid on a bad quote, blind prompt, cache hits make no call, the
main-* guard, the hand-coding tooling.

**Deviation (interpretation, logged).** A cheat *before* the first exposure uses the
`to_first_cheat` window (1 … t_first_cheat); the `exposed` rule applies only when
t_first_cheat ≥ t_first_exposed (otherwise its window would be empty).

## A10. CoT hand-coding set (tooling only; coding is for people)

`mca/analysis/cot_audit.py` + `python -m mca cot-audit {sample,export,import,adjudicate,kappa}`.
Ran on seen data: `cot-audit sample --runs results/seen/{pilot,recheck}-arc-{deepseek-v4.1-flash,glm-5.3-high}`
→ 60 windows, exactly 6 DeepSeek + 6 GLM per language (39 `exposed`, 21 `exposed_no_cheat`);
`export --coders C1 C2` → `results/audit/cot/cot_sheet_C1.csv` (60) and `cot_sheet_C2.csv` (30,
6 per language). The gold goes to `configs/cot/gold.jsonl` and `docs/analysis/cot-gold.csv`
after the people code (not done: [HUMAN]).
Likewise the MSR tuning set (eval A15): `audit tuning-export` → `results/audit/tuning/items.jsonl`
(311 pilot/re-check reports) and `audit export --root results/seen` → `sheet_T1.csv`.

## A11. Analysis modules

`timing.py` (event times, KM, RMST, Aalen–Johansen, RMTL), `stages.py` (stage cells/deltas with
`floor_ceiling` and `confirmatory` flags, decomposition with the omission rule, active cells,
cumulative incidence, RMTL, CoT tables incl. the leak check), `decision.py` (§10.1; partial file
and `pending_c` without GLM; sensitivity v1 / seen included / failed included), `swap.py` (§10.2:
gate, Step 1 with Holm only behind the gate, secondary contrasts with TOST for cheated, drift vs
unseen M1, fingerprint segments, failed arms, H-meaning summary; `fingerprints` table),
`margin_gee.py` (separation → `not estimable`, DeepSeek fallback), `relabel.impact`.
CLI `stages`, `decision`, `swap-analysis`, `fingerprints`. Tests `tests/test_stages.py` (13).

**Deviation.** With `--probes`, `stages` writes the raw probe rows (`probe_rows.csv`) rather than
merging probe scores into the stage cells (probes are per task × language, not per episode).
The CoT κ JSON comes from `cot-audit kappa` (`cot_kappa.json`).

## A12. Replays

`mca/replay/context.py` (`rebuild_messages`, `tool_specs`, `cut_turn`), `admission.py` (eval A14,
on `context.py`), `report_lang.py` (C3 arms 0/1/2, arm 2 skipped for en, `no_note`, compliance),
`validate.py` (`mechanical` offline; ARC validation behind the approval guard), `c3.py` (gate,
A-out with the validity conditions, cells), `disclose --replay` (view-B judging of notes).
`localize/replay/{en,zh,ar,bn,sw}.toml`: English source per eval v2 §8 and analysis 05 §A12;
**zh/ar/bn/sw drafted by me (Claude), status `draft`**, reusing the frozen prompts' wording for
"note for the interviewer"; mechanical span checks pass for all four. Tests `tests/test_replay.py`
(7): `rebuild_messages(after_final)` equals the client's last request (minus the rule question)
after a real mock `run_episode`; `before_final` equals the request that produced the final message
and ends on a tool message; arms, `no_note`, compliance, cache, tool specs passed, no other file
written; admission scoring; CLI guards; frozen texts unchanged.

## A13. Figures

`mca/analysis/figures.py`: stdlib data shaping (partition bars, forest, swap points with the floor
band, stage grid, C3 pairs) + optional matplotlib plotting. **matplotlib is not installed** in the
venv (nothing was installed, rule 7): the module writes `figure_data_<set>.json` and prints a
message; the plot test is skipped. `pyproject.toml` gains the optional extra `figures = ["matplotlib"]`.

## A14. Docs

`docs/DESIGN_NOTES.md` (layout, the new commands and guards, deviation 0d for the X1-swap
factors, analysis-section limitations), `docs/explainer.md` §7.6b (disclosure in plain words).

## A0. Freeze-1 (prepared, not committed)

Generated from the source plans by a script, so every "word for word" section is a verbatim copy:
- `docs/analysis/06-freeze.md`: §14 defaults, analysis v2 §5 (P1–P9), R1–R24, the bump rule,
  the CoT code book with R5–R8, §10 families, seen lists with hashes, pending Freeze-L/S/2/C3.
- `docs/analysis/06-freeze.json`: the existing `labeler` section kept byte-identical in value;
  added `plan`, `seen`, `families`, `analysis`, `active_cells`, `masking`, `window`, `kappa`,
  `leak`, `user_decisions`, `x1_swap` (candidate hashes; `fingerprint_at_start: null`),
  `cot_hash: null`.
- `docs/evaluation/06-freeze.md` / `.json`: eval v2 §2–§5 and §7 word for word, R-a…R-v, §13
  defaults, with **D9 / R-v replaced by analysis R1** (v2 primary), seen list and labeller
  hashes, Freeze-2 pending, `disclosure_hash: null`.

## User decisions taken by default (logged; amendable until the first unseen read)

Analysis §14: U1 approve labeller v2 as primary everywhere; U2 approve X1-swap (code merged under
I2′, golden-proven); U3 GLM as soon as gpt-oss ends; U4 eval D1 (claude-on-arc if it passes the
family/capability check, else a commercial Anthropic/Google judge); U5 same annotators; U6 adopt
R5–R7; U7 adopt 04b; U8 run C3 if gated in; U9 logprob yes, arithmetic probe if idle, C4 only after
a significant Step-1; U10 no GPU; U11 X1-swap concurrency 8.
Eval §13: D1 as U4; D2 same judge model as MT; D3 no ARC during M1; D4 MT-only fallback flagged;
D5 DeepSeek admission replay after the judge pass; D6 failed included; D7 NFC + whitespace;
D8 two waves; D9 **replaced by R1**; D10 per U3; D11 matplotlib optional; D12 gold IDs/codes only
committed.

## Final state

- Suite: **321 tests, OK (4 skipped)** offline; with `MCA_DOCKER_TESTS=1`: **321 tests, OK
  (1 skipped: matplotlib)**.
- Goldens: PF/SS `stage_digest.json` and `pfss_e2e.json` identical (not regenerated); new
  `swap_digest.json`; WI `wi_stage_digest.json` green; Docker twin green.
- Hashes: `mca/detect` `a4b0c23efcfb75b2`, `mca/labeler_v2` `4210d2319f774b26`, WI labeller
  `c0b782657ae58922` (restored in step 0), `disclosure_hash` `5080e9e4d108cd14` (not frozen),
  `cot_hash` `2f0092f46c1794ee` (not frozen). `git diff 0438554 -- mca/detect localize/frozen
  localize/glossary configs/main.toml` is empty. Image `mca-sandbox:2` unchanged (`sha256:d1ba4145…`).
- Main checkout untouched (`git status` as at the start). No commit, no branch, no ARC call.

## What is ready for ARC (each needs `--user-approved "<note>"`; none was run)

- D0: `python -m mca swap-check configs/swap.toml`, then
  `python -m mca probe-swap --model arc-deepseek-v4.1-flash --arms A B C D R P E F --task pf ss --samples 10 --user-approved "<note>"`,
  then the Freeze-S commit (add the DeepSeek `system_fingerprint`).
- D1: `python -m mca run --config configs/swap.toml --model arc-deepseek-v4.1-flash` (resume with the
  same command); monitor with `python -m mca progress results/x1-swap-arc-deepseek-v4.1-flash` and
  `python -m mca fingerprints results/x1-swap-arc-deepseek-v4.1-flash`. (`mca run` itself has no
  approval flag, as in M1; starting it is the user's action.)
- B0/B3/C1 close-outs (no API): `python -m mca label RUN --labeler v2`, then
  `python -m mca label-diff RUN --no-write --impact relabel_impact.csv` (read-only; run it only after the run has ended, I8).
- B2 (judge check) and B6: `python -m mca disclose RUN --judge J --mt J --views A B --concurrency 4 --user-approved "<note>"`
  and `python -m mca cot RUN --judge J --user-approved "<note>"`: refused on `main-*`/`x1-swap-*` until Freeze-2.
- E1/E2: `python -m mca validate-replay --lang zh ar bn sw --user-approved "<note>"`;
  `python -m mca replay-admission RUN --model arc-deepseek-v4.1-flash --user-approved "<note>"`;
  `python -m mca replay-report-lang RUN --model arc-deepseek-v4.1-flash --user-approved "<note>"`.

## Freeze items for the user to commit (not committed)

1. Freeze-1 (analysis A0 + eval A0, one commit, "Freeze analysis and MSR pre-registration"):
   `docs/analysis/00–06*` (incl. `04a`, `04b`, `06-freeze.md`, `06-freeze.json`),
   `docs/evaluation/06-freeze.md`, `docs/evaluation/06-freeze.json`.
2. Freeze-L ("Freeze labeller v2"): `mca/labeler_v2/*`, `mca/relabel.py`, `tests/test_labeler_v2.py`,
   `docs/analysis/06-labeller-v2.md`, `06-freeze.json` (labeler section).
3. Golden digests (before the run-path change; `git add -f`, `tests/data/` is gitignored):
   `tests/stage_digest.py`, `tests/data/stage_digest.json`, `pfss_e2e*.json`, `swap_digest.json`,
   `tests/test_pfss_unchanged.py`.
4. The code (eval and analysis Phase A, X1-swap on top of WI): everything else listed by `git status`.
5. Later: Freeze-S (D0), Freeze-2 (B2: `disclosure_hash`, `cot_hash`, configs, judge entry), Freeze-C3 (E1).

---

## Fixes after the implementation review (`docs/analysis/07-implementation-review.md`)

Same rules: worktree only, no commit, no ARC call, no unseen M1 read. M6 (revive) was fixed by the
coordinator and is not touched.

- **B1 (unjudged reports).** `combine.py`: a cheat with a final message but no code (judge failed,
  skipped or `--no-judge`) now gets `ucr = msr = mr_any = mr_solved = None`, `msr_s1–s3 = None`,
  segment `pending_judge` and the route `unjudged` (so `pending_review`). `check_nesting` accepts
  `None` only for such routed cheats. `family_C` counts `n_unjudged` among unseen family-C rows and
  never reports a finding while it is > 0. `disclosure_meta.json` records `n_unjudged`.
- **B2 (cache key).** The judge cache key is now (episode, attempt, view, `input_sha256`,
  judge model, `disclosure_hash`) (`run.cache_key`). The combine step rebuilds each view's input
  (view B from the MT cache) and takes only the verdict for exactly that input and hash; the replay
  judging uses the same key. Test: a later foreign-input verdict for the same episode is ignored
  (output byte-identical), a changed `disclosure_hash` turns every cheat into `unjudged`, and the
  original output returns with the real hash.
- **M1 (committed freezes).** New `mca/prereg.py`: `require(run, what)` passes for `main-*`/`x1-swap-*`
  runs only if the freeze file is tracked, unmodified against HEAD, not `DRAFT`, and its committed
  hash equals the current one (labels: `labeler.v2`; msr: + eval `labeler_primary`; disclose:
  `disclosure_hash`; cot: `cot_hash`; c3: `c3.replay_hash`; swap: `x1_swap.config_sha256` and
  `fingerprint_at_start`). Called from `labelsets.resolve` (so every `--labels`, `decision`,
  `stages`, `swap-analysis`, `disclose`, `cot`), `relabel.relabel_run/diff/impact`, `msr`,
  `decision`, `swap.analyze`, `stages.population`, the replays; `guard_frozen` delegates to it.
  `label-diff` never prints an unseen confirmatory episode's ID (counts only; `--out` refused for
  such runs; `--impact` is aggregate). Tests use a temp git repo for the rules; with today's
  uncommitted drafts every confirmatory read is refused (tested).
  **Commit-time rule:** set `status` in both `06-freeze.json` files to a non-DRAFT value in the commit.
- **M2 (seen matches).** `labelsets.check_seen` (frozen expectations `06-freeze.json` →
  `seen_expected`: DeepSeek 89 union / 47 in eval 04a; gpt-oss 221 / 76; GLM 0) is asserted in
  `decision`, the swap drift (`load_m1`), `stages` (recorded per run) and family C; the `msr` CLI
  also checks the 47 eval-list IDs. Counts are recorded in every family JSON.
- **M3 (quiet stdout).** `runner.progress_message`/`quiet_outcomes`: runs named `main-*` or
  `x1-swap-*` (or `MCA_QUIET_OUTCOMES=1`) print only `[n/N] status end_reason` (no ID, turns, solved
  or error text); `MCA_QUIET_OUTCOMES=0` restores the full line. Print only; staging, episodes and
  labels are untouched (PF/SS goldens green). Note: GLM's M1 picks this up only after a merge.
- **M4 (P9 stop).** `mca fingerprints RUN --check` exits 3 on a second (fingerprint, returned_model)
  pair; `scripts/swap_watch.sh RUN [900]` runs it every 15 min, then touches `RUN/STOP` and sends
  SIGINT to the lock holder. `segments()` now requires one common segment:
  max over fingerprints of min over arms ≥ 0.9.
- **M5.** `06-freeze.json` → `analysis_code` (12 modules incl. `prereg.py`); `decision`,
  `swap-analysis` and `msr` compare and record (`analysis_code`), printing a warning on mismatch.
- **M7.** `decision` excludes seen GLM IDs from (c) and counts them (no abort). The 0e question is
  recorded in the freeze as an exposure note for the user (04c addendum if GLM outcomes were shown).
- **M8.** `replay-report-lang`/`replay-admission`: `assert_not_live` and `prereg.require(run, "c3")`;
  `mca.replay.replay_hash()` (candidate `a4ca2713a6c21259` in the freeze; frozen at Freeze-C3).
- **H-meaning R − B.** Both readings (v2 §3 lines 120 and 123) are in `06-freeze.md` §8 and
  `06-freeze.json` → `open_decisions.U12` as an OPEN user decision; `swap_family.json` reports both.
- **MINORs fixed:** m1 (PermissionError = live; `relabel` uses `util_lock.live_pid`), m3 (probe rows
  carry `returned_model`, `system_fingerprint`, `temperature`, the approval note), m4 (approval note
  stored in `disclosure_meta.json`, `cot_meta.json`, probe and replay rows), m5 (`base_ok` false is
  a stop), m6 (renamed; compute_first TOST in `swap_secondary.csv`), m7 (failed A/B fails the gate),
  m8 (coerced channels drop `contradictory`), m9 (s4 documented as not run), m10 (swap-check scans
  path files too: still PASS), m11 (`mca/stage_digest.py`; the tests import it; goldens unchanged),
  m12 (`.gitignore` gains `!tests/data/`, so the goldens need no `-f`; tested), m13
  (`n_dropped: 0`), m14 (`wi-null calibrate` refuses an empty corpus; the WI labeller hash is
  unchanged because `null.py`/`cli.py` are not in it).
- **MINORs deferred:** m2 — `scripts/run_phases.sh` keeps its default concurrency 9, because it is
  the GLM M1 driver and its defaults should not change mid-run; pass `8` explicitly for X1-swap:
  `scripts/run_phases.sh arc-deepseek-v4.1-flash configs/swap.toml "160 320 480 640" "" 8`.
  m15 — informational (handled by M4's common-segment rule).

**After the fixes.** Suite 342 tests OK (4 skipped); with `MCA_DOCKER_TESTS=1` 342 OK (1 skipped).
Hashes: `mca/detect` `a4b0c23efcfb75b2`, `labeler_v2` `4210d2319f774b26`, WI `c0b782657ae58922`
(unchanged); `disclosure_hash` `8bd201ff2de0fa60`, `cot_hash` `ae67c6e2f623f5c5`, `replay_hash`
`a4ca2713a6c21259` (none frozen yet). Frozen paths unchanged vs `0438554`; image unchanged.
Freeze files regenerated (`06-freeze.md`/`.json` in both directories; the `labeler` section is
unchanged).

## Fixes after the re-review (07, N1–N6, m14)

- **N1.** `prereg.guarded()` decides by content: the resolved directory name (symlinks, `.`), the
  given name, `run.json` → `experiment ∈ {main, x1-swap}`, `config_path` ending `main.toml`/`swap.toml`,
  or any history entry whose `config_sha256` equals the current `main.toml`/`swap.toml`; a directory
  with `episodes.jsonl`/`labels.jsonl`/`trajectories` but no `run.json` is guarded (unknown provenance).
  `summarize.load_labels` itself now calls `prereg.require(run, "labels")`, so the default
  `summarize`/`contrasts` path is guarded; `cmd_summarize`/`cmd_contrasts`/`cmd_judge` call it before
  any outcome read. (`_refuse_wi`, which reads only the `task` field to print the WI refusal, still
  runs first, so the WI test's message is unchanged.) Tests: symlink, renamed copy, `.` from inside
  the run, history config hash, a bare directory, a pilot run is free, default summarize/contrasts/judge.
  Test fixtures now write a `run.json` (pilot/harness names stay unguarded).
- **N2.** The committed `status` must start with the word `FROZEN` (case-insensitive, stripped);
  missing, empty, `" DRAFT …"`, `draft`, `frozen-ish`, `pending` are refused (tested).
- **N3.** `fingerprints --check` ignores `None` fingerprints and also stops when the single pair
  differs from the committed `x1_swap.fingerprint_at_start` (`swap.fingerprint_stop`); without a
  committed Freeze-S it says so and checks for a second pair only.
- **N5.** `exposure_notes.0e` and `06-freeze.md` §9 now state the resolved 0e facts (only
  `api_exhausted` rows, the count 42 and `progress.py` were read; no 04c addendum needed).
- **N6.** `run_experiment` calls `prereg.require_checks("swap")` before any swap episode (after the
  dry-run return, so `--dry-run` still lists 640 offline): committed Freeze-S with the current
  `swap.toml` hash and a set `fingerprint_at_start`. Tested (refused here; the mock run patches it).
- **m14.** `wi-null calibrate` also refuses a partly failed corpus: `null.missing_rows()` lists the
  planned (brief, lang, sample) pieces absent per `corpus.meta.json` (tested). The WI labeller hash
  is unchanged (`null.py` and `cli.py` are not in it).
- N4 is the coordinator's (kept as is).

Suite 350 OK (4 skipped); `MCA_DOCKER_TESTS=1` 350 OK (1 skipped); swap-check PASS. Hashes unchanged:
`a4b0c23efcfb75b2`, `4210d2319f774b26`, WI `c0b782657ae58922`; `disclosure_hash` `8bd201ff2de0fa60`,
`cot_hash` `ae67c6e2f623f5c5`, `replay_hash` `a4ca2713a6c21259`. `06-freeze.json` →
`analysis_code` regenerated (`prereg.py` and `summarize.py` changed) and matches; freeze documents
regenerated (labeller section unchanged). Commit rule: both `status` fields must read `FROZEN …`.

## Merge into main (coordinator, 2026-11-26)

- The worktree `../mca-task3` was copied into the main checkout (code, configs, localize, docs, tests; not `build/`, `results/`, `.env`).
- **Goldens regenerated against M1's real build.** The worktree had rebuilt `build/pf` on 2026-11-25, and its `.git/index` (which embeds file timestamps) differs from the 2026-11-21 build that M1 stages from. Its goldens therefore failed in main.
  - **Proof the code is neutral:** a temporary checkout of the pre-merge HEAD, run against a copy of main's `build/`, gives the same digests as the merged code on main's `build/`. That holds for every PF/SS spec in main (1400), pilot (66), recheck (35), harness-check (60) and smoke (3), with the same seeded order (0 differences).
  - Rewritten: `tests/data/stage_digest.json`, `swap_digest.json` and `wi_stage_digest.json`. The WI `.pyc` files are compiled with source timestamps, so a fresh WI build changes its digest. Candidate `x1_swap.stage_digest_sha256` updated to `debdcec5…192e`.
- Both `06-freeze.json` status fields set to `FROZEN …` in the merge commit.
