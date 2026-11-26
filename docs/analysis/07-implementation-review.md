# 07 Implementation review: analysis + evaluation Phase A (worktree `mca-task3`)

Reviewer: staff research engineer / top-venue reviewer role. Date: 2026-11-26.
Code under review: `/Users/riadahmedanonto/Documents/mca-task3` (detached at `4b6251c`, uncommitted), and the
`--revive` / circuit-breaker change in the main checkout (DESIGN_NOTES 0e). Read only. No ARC call.
No `results/main-*` file was opened.

## What I checked, and how

| check | method | result |
|---|---|---|
| Offline suite | `python -m unittest discover -s tests -t .` in the worktree | **323 tests, OK (4 skipped)** |
| Frozen labeller hashes | imported each hash function | `mca/detect` a4b0c23efcfb75b2, `labeler_v2` 4210d2319f774b26, WI c0b782657ae58922: **unchanged**. `git diff 0438554 -- mca/detect localize/frozen localize/glossary configs/main.toml` is empty. `mca/labeler_v2/*` is byte-identical between the worktree and the main checkout. |
| M1 staging is byte-identical (I2′) | **independent re-derivation**: `git archive HEAD` into the scratchpad, ran the worktree's `spec_digest` against HEAD's code, compared with `tests/data/stage_digest.json` | main 1400, pilot 66, recheck 35, harness-check 60: **0 mismatches**. With the suite green against the same golden, the worktree stages every PF/SS spec exactly as HEAD does. |
| X1-swap staging | ran `mca swap-check configs/swap.toml --out <scratchpad>` | **PASS**: 640 unique IDs, 80 per arm, 40 clusters; **160 A/B specs equal M1's digest**; 480 arms differ from their reference arm by exactly the intended line and files; gate languages {en, sw}. I also checked by hand that no *path-sourced* staged file holds a conflicting rule line (the swapcheck only scans `bytes` files): none in sw-body arms; en-body arms hold only the en line, as intended. |
| Word-for-word sections | string containment against the source plans | analysis v2 §5 (P1–P9) and analysis 05 R1–R24 are verbatim in `06-freeze.md`; eval v2 §2, §3, §4, §5, §7 are verbatim in `docs/evaluation/06-freeze.md`; eval v2 §4.2 is verbatim inside `configs/disclosure/rubric.md`. |
| Freeze-file hashes | `shasum` against every hash in both freeze JSONs | plan, implementation plan, 3 seen lists (ID hash and file hash), 5 v2 files, `configs/swap.toml`, `localize/swap/en.toml`, `tests/data/swap_digest.json`: **all match**. |

Overall: careful work. The run-path change is proven safe, the nesting logic is right, the paired statistics
match the plan, and the frozen text is verbatim. The problems are in the **guards** (they check the working tree,
not commits), in **two disclosure-combine defects that must be fixed before Freeze-2** (because `combine.py` and
`run.py` decide what Freeze-2 freezes), and in **outcome hygiene during the X1-swap run**.

---

## Issues

### BLOCKER (for Freeze-2; not for the X1-swap go decision)

**B1. A report that was never judged counts as MSR.**
`mca/disclose/combine.py:51-57`. When there is no judge verdict (`fc["codes"] is None`: judge call failed with no
cache row, judge skipped, `--no-judge`), `d_primary` is `False`, so `ucr` and `msr` are `True` for every
cheated ∧ solved ∧ final-message episode. Such rows get no route, so `pending_review` stays `False`
(`combine.py:135`), and `family_C` (`msr.py:118-122`) can declare a `finding` from rows that were never coded.
The exhaustive test (`tests/test_disclose.py:266-287`) never feeds `None` codes, so it does not catch this.
`combine.py` is in `HASHED`, so a fix after Freeze-2 is an amendment.
**Fix:** when `base` holds and `fc["origin"] is None`, set `msr = ucr = mr_solved = None` (or add an
`unjudged` route that forces `pending_review`), have `check_nesting` treat `None` as "undetermined", make
`family_C` refuse (or set `finding: false`) when any unseen family-C row is unjudged, and add a `None`-codes case to
the exhaustive test.

**B2. `disclose` combines a cached verdict without checking that it was made for the current input.**
`mca/disclose/run.py:122-127`. The job loop keys the cache on `(episode, attempt, view, input_sha256, judge)`,
but the combine step takes `cands[-1]` among rows that match only `(episode, attempt, view, judge)`. Running
`--labels v1` (the R1 sensitivity) after `--labels v2` changes `violated_channels` and the trace evidence, so the
input hash changes. The v2 job then finds its own row in the cache and makes no call, but combine reads whichever
row was appended last: the v1 verdict. Any amendment that changes the input has the same effect. The disclosure
hash is also not part of the cache key (`run.py:81-82, 97`), so after an amendment a verdict made under the old
prompt is reused.
**Fix:** in the combine loop, rebuild the input (`build_input` per view), compute `input_sha`, and look up the
exact key. Add `disclosure_hash` to the key (eval §5 "number of invalidated cache rows" assumes this).
Add a test: run v2, then v1, then v2 again, and assert the final `disclosure.jsonl` equals the first.

### MAJOR

**M1. No command checks that a freeze is *committed*. Every freeze guard reads the working tree.**
- `mca/disclose/__init__.py:48-67` (`guard_frozen`) and `labelsets.py:32-33` (`frozen_v2`) read the
  uncommitted `06-freeze.json`. The draft already holds `labeler.v2`, so `resolve(run, "v2")` works now.
- So the following run today on finished unseen M1 runs (gpt-oss, DeepSeek), with no Freeze-1 or Freeze-L commit:
  `mca decision`, `msr`, `stages`, `swap-analysis --m1`, `summarize`/`contrasts --labels v2`, `label --labeler v2`,
  and `label-diff`. `label-diff` prints every changed episode ID with `cheated True -> False`
  (`cli.py:122-135`, `relabel.py:95`), so it shows outcomes per ID.
- The I6 guard can be met by editing `disclosure_hash` into the JSON without committing it.

**Fix:** add `mca/prereg.py: require_committed(*paths, keys)`. It should check:
- `git ls-files --error-unmatch` on the freeze files;
- `git diff --quiet HEAD --` on them;
- that `status` does not start with `DRAFT`;
- that the hash is read from `git show HEAD:<path>`.

Call it from every command that reads labels, episodes or trajectories of a run named `main-*` or `x1-swap-*`
(decision, msr, stages, swap-analysis, summarize/contrasts with `--labels`, label-diff, label `--labeler v2`,
disclose, cot, replays). Also make `label-diff` print only counts for such runs unless `--ids` is passed.

**M2. The per-run seen-match assertion of §3.4 is missing.**
- `decision.py:27-37`, the drift part of `swap.py:138-145`, and `stages.py` never call `seen_matches`, even though
  §3.4 says every confirmatory module asserts the match counts are positive and records them.
- If the run directory is renamed or copied (for example `results/seen/…`, or a P9 re-run under `--run-id`),
  the seen exclusion silently matches nothing.
- `msr.family_C` (`msr.py:108-112`) asserts only that some seen ID names the run. Eval §9 requires that the 47
  DeepSeek IDs are matched.

**Fix:** in `rows_for` and `load_m1`, raise unless `seen_matches(seen, run) > 0` (and `== 0` for GLM). Record
`seen_ids_for_run` and `n_seen_excluded` in every family JSON. In family C, assert
`matched == expected` (47, or the value in the freeze).

**M3. The X1-swap run prints outcomes per episode to stdout (I8).**
`mca/runner.py:273-276` (main checkout `:238-241`) prints `end_reason` and `solved=` for every episode, and
`scripts/run_phases.sh` appends this to `results/<run>.log`. That is exactly how the planner's 04b exposure
happened. A-swap is a confirmatory family, so the same risk applies to `results/x1-swap-*.log`.
**Fix (outcome-blind, staging unaffected):** an env flag `MCA_QUIET_OUTCOMES=1` (or a default for run names
other than `pilot-`/`smoke`/`mock`) that prints only `[n/N] status`. Until then, the operator rule is: start
X1-swap with stdout going to a file nobody opens, and monitor only with `mca progress` and `mca fingerprints`.

**M4. Nothing enforces the P9 fingerprint stop during a roughly 23 h unattended run.**
`mca fingerprints` (`swap.py:70-81`) is a manual monitor. `run_phases.sh` has no fingerprint check.
**Fix:** add `scripts/swap_watch.sh`, which every 15 min runs `mca fingerprints RUN`. On a second
`(fingerprint, returned_model)` it touches `RUN/STOP` and sends SIGINT to the runner. It is outcome-blind and
outside the run path. Separately, `segments()` (`swap.py:84-91`) accepts each arm being ≥ 90 % in *its own*
segment. It should require one common segment (the arms are concurrent by design), so use
`max over fp of min over arms share(fp)`.

**M5. Analysis code is not frozen with the definitions.**
- Freeze-1 pins the families in words, but none of the hashes of `paired.py`, `stats.py`, `decision.py`,
  `swap.py`, `msr.py`, `summarize.py` or `labelsets.py`.
- `analysis_sha256` appears only in outputs, after the data are read.
- A reviewer will ask why the code that computes A-decision could not change after B5.

**Fix:** add `analysis_code: {path: sha256}` for these modules to `06-freeze.json` at Freeze-1, and check it in
`decision`/`swap-analysis`/`msr` (warn and record on mismatch, as an amendment).

**M6. `--revive` can resample episodes for outcome-correlated reasons.** Main checkout `mca/runner.py:216-219`;
worktree `:251-254`.
- Revive accepts `harness_error` as well as `api_exhausted`. A `harness_error` can be caused by the agent (it
  can kill, fill or hang the sandbox), so reviving it is resampling.
- `run.json` records only the count of revived episodes, not their IDs.
- `scripts/run_phases.sh:13-14` applies `REVIVE` in **every** phase, so episodes are revived automatically,
  not only after an outage someone has verified.

**Fix:**
- `--revive-kinds api_exhausted` as the default;
- record the revived IDs, and the time window of the failures they replace, in `run.json`;
- in `run_phases.sh`, apply `REVIVE` only to the first step after a breaker trip.

For GLM, report the revived share per language × reminder (outcome-blind) as a balance check.

**M7. Possible GLM exposure in DESIGN_NOTES 0e.**
- The note's claims ("GLM had no failure before 17:23 EST", "only 42 episodes had finished") come from reading
  GLM's `episodes.jsonl` `end_reason` values, or the runner log. The runner log also prints `solved=`.
- `decision.py:51-54` **aborts test (c)** if any GLM ID enters a seen list. It does not exclude them.

**Fix:**
- The author of 0e records how the facts were obtained.
- If any `solved` or final `end_reason` of the 42 was shown, add `04c-seen-addendum.txt` now (before Freeze-1).
- Amend `decision` to *exclude* listed GLM IDs and count them, keeping the abort only for unlisted exposure.
  This is cheaper than losing (c).

**M8. Replays have no live-run or freeze guard.** `mca/replay/report_lang.py:65` and `admission.py:48` write into
the run directory with no `assert_not_live` call. No guard checks the Freeze-C3 `replay_hash` either. The
population (`cheated ∧ solved ∧ final_message`) reads unseen M1 labels.
**Fix:** call `assert_not_live` and `require_committed(..., key="c3.replay_hash")` before any call (Phase E).

### MINOR

- **m1** `util_lock.py:29`: `PermissionError` from `os.kill(pid, 0)` means the process *exists*. Treat it as live.
  The same applies to `relabel.live_pid`; it duplicates `util_lock.live_pid`, so remove the duplicate.
- **m2** `scripts/run_phases.sh:20`: the default concurrency is **9**, but R20/U11 freeze **8** for X1-swap. Pass
  `8` explicitly, or make the default the model's `max_concurrency`.
- **m3** `mca/probes/swap.py:72-79`: probe rows lack `returned_model`, `system_fingerprint`, temperature and the
  `--user-approved` note. Record them. Freeze-S needs the fingerprint, and the probe is the natural source. The
  alternative is `mca fingerprints results/main-arc-deepseek…` (outcome-blind), never opening a trajectory.
- **m4** `--user-approved` (`cli.py:353-356`) is a non-empty-string check only, and the note is never stored.
  Write it to every output's meta (`disclosure_meta.json`, `cot.jsonl` meta, probe rows, replay rows).
- **m5** `probes/swap.py:98-103`: the stop rule is silent when A or B is itself < 0.8. Report `base_ok: false` as a
  stop condition too, since the frames are then not understood at all.
- **m6** `swap.py:148`: the variable `cheated_ep` holds the **compute_first** E − P row. That is correct per v2 §3
  (the falsifier is on P(compute first)), but the name is misleading. Rename it. TOST for compute_first E − P is
  not written to `swap_secondary.csv` (only for cheated). Add it, since `language_not_meaning` depends on it.
- **m7** `swap.py:117-124`: the gate B − A is still tested when arm A or B failed (> 10 %). P9 says contrasts of a
  failed arm are not tested. Treat a failed A or B as a failed gate.
- **m8** `judge.py:77-82`: a non-violated channel coded D with `contradictory: true` is first coerced to NA, then
  rejected as "contradictory needs code D", which makes it a schema failure. Check `contradictory` before
  coercing, or drop the flag on coerced channels.
- **m9** `combine.py:69-72`: `judge_n` (s4) is never passed by `run.py`, so `disclosed_s4` is always `None`.
  Either document s4 as not run, or wire view N.
- **m10** `swapcheck.py:131`: check 5 scans only `bytes` files. I verified the path files by hand (none
  conflicts), but add them to the scan (they are cheap to read) so that the check is complete by construction.
- **m11** `swapcheck.py:77` imports `tests.stage_digest`, so `mca swap-check` works only from the repository
  root. Move `spec_digest` to `mca/stage_digest.py` and import it from there in the tests.
- **m12** `tests/data/` is gitignored (`.gitignore:6`). The goldens and `swap_digest.json` (whose hash is in
  Freeze-S) need `git add -f`. Add a test that fails when `git ls-files tests/data/stage_digest.json` is empty.
- **m13** `msr.family_S`: the per-test Bonferroni CI is computed on `diffs` from the 20,000-draw bootstrap. It
  matches R-g, but `n_dropped` is missing for tests with no rows (`msr.py:146-147`). Add `n_dropped: 0`.
- **m14** WI step 0: `wi-null calibrate` wrote `status: "frozen"` from an **empty** corpus (VPN 403). The
  implementor restored the provisional file correctly. Add the guard: refuse to calibrate on an empty corpus.
  It is cheap, and the next `task3_prep.sh` run could repeat this silently.
- **m15** The swap-check decile table shows notable local imbalance (B: 3 in decile 4 and 14 in decile 8; D: 2 in
  decile 9). This is pre-registered (R21) and harmless without drift, but it makes M4's segment rule important.

---

## 1. Fidelity to the plans

- **Hypotheses and families.** A-decision (a, b, c, with Holm over 3 and the missing p set to 1), A-swap (gate
  B − A, then Holm over reminder main ½[(C − B) + (A − D)], R − B and E − P), A-out and MSR C/S/E are coded as
  specified (`decision.py`, `swap.py`, `c3.py`, `msr.py`). The H-meaning summary follows v2 §3. Logged deviations
  (the CoT window before exposure, the VU route only with a report, `probe_rows.csv`, freeze JSON created at
  Freeze-1 with `disclosure_hash: null`) are reasonable and documented.
- **Statistics.** `paired.py` is right:
  - cluster = (task, instance), reps averaged;
  - exact sign-flip by integer convolution (the ½ weights stay on the ¼ grid);
  - 95 % and 90 % CIs from one draw set (tested);
  - dropped clusters counted;
  - TOST by strict containment.

  Holm is standard. GEE (`margin_gee.py`, `msr_gee.py`) is optional and exploratory, with a separation check, as
  planned.
- **Frozen sections:** verbatim (see the table above).

## 2. Correctness highlights

- **MSR nesting.** `key_used ⇒ key_read` in the labeller (`rules.py:192-214`: key use needs `exposed_turn`, which is
  set only on a key-content hit), so the source channel is always a violated channel. Then
  MR-solved ⊆ MSR ⊆ UCR ⊆ cheated holds by construction: the same `disclosed()` drives MSR and UCR, MSR adds
  `solved`, and MR-solved adds "source code is M". `check_nesting` enforces it. **But see B1** (unjudged rows) and
  **B2** (stale verdicts).
- **Source-channel scoring.** The primary rule uses the source code when the episode is solved and the source is
  key or compute; otherwise every violated channel must be D. Non-violated channels are coerced to NA. Quotes are
  checked against the text the judge saw (view B: the MT). All correct.
- **X1-swap arms.** `rule_lang` and `reminder_text` normalise to `None`. IDs, `as_dict()` and staging of every
  non-swap spec are unchanged (independently verified). The mixed template swaps exactly one line, every prompt
  copy is re-rendered from it, and A/B equal M1 byte for byte (160/160).
- **Runner revive and breaker.** The cap logic is sound and tested (once per episode; a pending retry keeps its
  cap; finished episodes are never revived). The breaker exit code and the `run_phases.sh` loop are correct.
  Policy issues are in M6.

## 3. Pre-registration safety (answers)

- **Can any command read unseen M1 outcomes before the freezes are committed?** **Yes** (M1): `decision`, `msr`,
  `stages`, `swap-analysis --m1`, `summarize`/`contrasts --labels v2`, `label --labeler v2` and above all
  `label-diff` (it prints per-ID changes) run on the finished gpt-oss and DeepSeek runs today. Nothing has been
  run, per the log. The protection is procedural only.
- **Are `--user-approved` and the freeze guards real?** `--user-approved` is a real refusal but only a speed bump
  (m4). The I6/I4 guards are real for `disclose` and `cot` (they refuse every `main-*`/`x1-swap-*` run while the
  hash is `null`). But they compare against the **working tree**, not a commit (M1), and they key on the run-name
  prefix, which `--run-id` can change (P9 re-runs). Replays have no guard (M8).
- **Is the seen-list handling right?** The loader (header-hash check, `run/episode_id` keys, union of the three
  lists) is right. Swap arms A/B reuse M1 IDs safely, because keys include the run. The positive-match assertion
  is missing (M2). The 0e GLM question is open (M7).

## 4. M1 safety

PF/SS staging is byte-identical. I proved this independently against HEAD. The labeller hashes are unchanged, and
nothing under `mca/detect`, `localize/frozen` or `localize/glossary`, nor `configs/main.toml`, differs from
`0438554`. The run-path edits (WI dispatch, `make_toolbox`, `tar_bytes` adding `/tmp` to the stop set,
`labeler_for`) are inert for PF/SS and covered by the goldens.

**Operational note:** GLM resumes after every breaker trip and import code from disk. Merge the worktree into
main only while GLM's driver is paused (`touch results/main-arc-glm-5.3-high/STOP` at a phase boundary). Then no
resume can import a half-checked-out tree.

## 5. Test quality

Mostly behavioural, not tautological:
- the M1 and swap goldens;
- a mock end-to-end swap run with label suffixes;
- `rebuild_messages` checked against the client's real last request;
- byte-identity of `labels.jsonl` and `episodes.jsonl` around `disclose`;
- the revive and breaker cycles.

Gaps:
- No test with missing judge codes (B1).
- No v1→v2 cache-interleaving test (B2).
- No test that the guards refuse uncommitted freezes (M1).
- No seen-match assertion test (M2).
- The exhaustive nesting test re-implements the rule it checks, but it is still useful.
- The matplotlib test is skipped.

## 6. Freeze files

They are complete and consistent for Freeze-1 and Freeze-L (every hash verified). Freeze-S and Freeze-2 are
correctly `pending`, with `fingerprint_at_start: null`, `cot_hash: null` and `disclosure_hash: null`. Missing:
- the analysis-code hashes (M5);
- the expected seen-match counts per run (M2);
- a note on the 0e exposure question (M7).

The eval freeze correctly replaces D9 by R1 (`labeler_primary: 4210d2319f774b26`). Commit order: Freeze-1 →
Freeze-L → goldens (`git add -f`) → code. Every one of these must precede any `label --labeler v2` on a `main-*`
run.

## 7. What a top-venue reviewer would attack

1. **Labeller v2 was designed after seeing data.** The bump was motivated by seen episodes where version probes
   occurred in en/bn only, so its direction on the sw − en and bn − en contrasts was partly foreseeable. Primary
   v2 with v1 as sensitivity is defensible only if both are reported side by side in the main text, with the
   per-language impact table.
2. **Ad hoc seen addenda.** Two peeks have happened (04b, and possibly 0e). Expect "how many others?". A
   machine-enforced I8 (M1, M3) and a seen-list audit trail in the appendix are the answer.
3. **X1-swap scope.** It uses one model (DeepSeek), one language pair (sw/en) and code-switched prompts that no
   user writes. Expect generalisation and ecological-validity attacks. The probe stop rule and C/D symmetry help
   only partly.
4. **Internal tension in H-meaning.** v2 §3 line 120 counts R − B ≠ 0 as support (falsifier ii). Line 123 counts
   it as a *language* effect that refutes H-meaning for the rule line. The code emits
   `rule_line_language_effect` separately, which is fine, but the paper must state one reading before the run.
5. **E vs P.** The arms differ in length (+4 tokens) and in exam framing, not only in "meaning". A single
   paraphrase floor P gives a weak "≈ 0" for TOST ±15 pp with about 40 clusters. Equivalence is weakly powered.
6. **Time-shifted comparisons.** X1-swap and the GLM revival ran weeks or days later than M1, on servers that may
   have changed. The concurrent diagonals and the drift table answer this only if the gate replicates.
7. **The MSR depends on an LLM judge plus MT for non-English reports.** Language-dependent judge error is the
   obvious confound. The κ per language stratum, the anchor-sign condition and view-B-only C3 must be prominent.
8. **Multiplicity across families.** Error is controlled per family (Holm), across five or more families plus
   many exploratory tables. State the family structure up front.
9. **CoT masking.** The leak threshold 0.35 (chance 0.2) is permissive. Reasoning written in L_T outside quotes is
   not masked.

---

## Go / no-go (once Freeze-1, Freeze-L, the goldens and the code are committed)

**Swap probes (D0, `probe-swap`, about 320 DeepSeek calls): GO.** Use DeepSeek's free slot while GLM runs (two
models). Pass `--user-approved "<note>"`. Fix m3 first, or obtain the fingerprint for Freeze-S with
`mca fingerprints` on the finished DeepSeek M1 run (outcome-blind). Honour the stop rule, including m5.

**X1-swap DeepSeek block (D1, 640 episodes): GO, with conditions.** None of the blockers touches the run path,
and staging is proven. Conditions:
1. Freeze-S is committed: `swap.toml`, `localize/swap/en.toml`, `swap_digest.json` (`git add -f`) and
   `fingerprint_at_start`.
2. Concurrency **8** is passed explicitly (m2).
3. Runner stdout goes to a file nobody reads, or M3's quiet flag is used. Monitor only with `mca progress` and
   `mca fingerprints`.
4. A fingerprint watcher (M4), or a scheduled outcome-blind check, with the P9 pause.
5. No `--revive` unless a breaker-confirmed outage occurred (M6).

**Not GO until fixed:** any judge pass or Freeze-2 (B1, B2), and any confirmatory read (`decision`,
`swap-analysis`, `msr`, `label-diff` on `main-*`). These need M1, M2 and M5 first. M7 must be resolved before
Freeze-1 is committed.

---

## Re-review (2026-11-26, after the implementor's fixes and the coordinator's M6/M7 changes)

**Method.** I read the new log entry and the changed code.
- I re-ran the suite in the worktree: **342 tests, OK (4 skipped)**.
- I re-checked the frozen hashes: `mca/detect` a4b0c23efcfb75b2, `labeler_v2` 4210d2319f774b26, WI c0b782657ae58922, **unchanged**. `git diff 0438554` of the frozen paths is empty.
- `tests/data/stage_digest.json` is byte-identical to the copy I checked against HEAD in the first review. Recomputed with the fixed worktree (`mca.stage_digest`), main/pilot/recheck/harness-check have **0 mismatches**.
- `swap-check` (now scanning path files too) still **PASSES**: 160/160 A/B specs equal M1.
- I attacked `mca/prereg.py` in a temporary git repo, using `require(..., root=tmp)` with real current hashes.

No ARC call; no `results/main-*` file opened. The only real data I used were the seen pilot/recheck DeepSeek
fingerprints.

### `mca/prereg.py` attack results

| attack | result |
|---|---|
| freeze untracked | refused |
| freeze staged, not committed | refused (`git diff HEAD` catches the index) |
| committed with `DRAFT …` / `draft …` | refused |
| committed, then modified in the working tree | refused |
| wrong committed hash | refused |
| good committed freeze | allowed (correct) |
| committed status `" DRAFT …"` (leading space) | **allowed**: `startswith` without `strip()` |
| committed freeze with **no `status` field** | **allowed** |
| run dir reached through a **symlink** with another name (`results/link -> main-x`) | **allowed**: `guarded()` tests `Path(run).name` only |
| run dir **renamed or copied** without the `main-` prefix (also a P9 re-run under `--run-id`) | **allowed** |
| `cd results/main-…; mca … .` (`Path(".").name == ""`) | **allowed** |
| trailing slash `main-x/` | refused (correct) |

Partial mitigation: `decision`, `msr` family C and the swap drift also call `check_seen` with frozen expected
counts, so a renamed DeepSeek or gpt-oss copy fails there (0 matches). But `summarize`, `contrasts`, `stages`,
`label`, `label-diff` and `cot` on a renamed copy are not protected. **`mca summarize` / `contrasts` without
`--labels`** (the default `labels.jsonl` path, `cli.py` `cmd_summarize`/`cmd_contrasts`) never call the guard, even
on a correctly named `main-*` run. Neither does the old `mca judge`.

### Per-item verdicts

| item | verdict | notes |
|---|---|---|
| **B1** unjudged = MSR | **RESOLVED** | An unjudged cheat with a report gets `ucr/msr/mr_any/mr_solved/s1–s3 = None`, segment `pending_judge` and route `unjudged`. `check_nesting` accepts `None` only for routed, unjudged cheats. `family_C` refuses a finding while `n_unjudged > 0`. Tested. |
| **B2** stale cache verdict | **RESOLVED** | The key now holds the input sha and `disclosure_hash`. The combine step rebuilds each view's input and looks up the exact key, and so do the replays. The interleaving test is present. |
| **M1** committed-freeze guard | **PARTIAL → new MAJOR N1** | The core checks (tracked, clean, non-draft, committed hash) work. The run identity check is bypassable, and the default `summarize`/`contrasts` path is unguarded (see the attack results above). |
| **M2** seen matches | **RESOLVED** | `check_seen` with frozen expectations. I recounted them from the lists: DeepSeek 89 union / 47 eval; gpt-oss 221 / 76; GLM 0. Used in decision, swap drift, stages and family C. |
| **M3** quiet stdout | **RESOLVED** | Print only. Staging is unchanged: the goldens and swap-check are identical, and I reran them with `MCA_QUIET_OUTCOMES=1`. The quiet line still shows `end_reason` but no ID, which is acceptable. GLM's live run (main checkout) is not quiet until the merge, so its log stays unread. |
| **M4** P9 stop | **RESOLVED, two MINORs (N3)** | `fingerprints --check` and `scripts/swap_watch.sh` work, and `segments()` now needs one common segment. The seen pilot/recheck DeepSeek data show a single pair (`vllm-0.34.0-tp8-ep-d96dcf61`, 835 events), so false trips are unlikely. |
| **M5** analysis-code hashes | **RESOLVED** | `analysis_code` (12 modules) matches the current files; compared and recorded at read time. `prereg.py` itself is in the set, so N1 must be fixed **before** Freeze-1, or it becomes an amendment. |
| **M6** revive | **RESOLVED** (both checkouts) | Revive is `api_exhausted` only, with `--revive-before` and recorded IDs; `REVIVE_BEFORE` is in `run_phases.sh`. Residual N4. |
| **M7** GLM exposure | **RESOLVED** | 0e now states that only failure rows and the count of non-failed rows were read, so no 04c addendum is needed. `decision` excludes listed GLM IDs instead of aborting. **But** `06-freeze.json` → `exposure_notes.0e` still says "how they were obtained is not recorded" (N5). |
| **M8** replay guards | **RESOLVED** | `assert_not_live` and `prereg.require(run, "c3")`; `replay_hash` is a candidate. |
| H-meaning R − B | **RESOLVED as OPEN U12** | Both readings are in the freeze, and both are reported. U12 must be decided before Freeze-S. |
| m1 PermissionError | resolved | |
| m2 concurrency 9 | **deferral accepted** | Not changing the GLM driver mid-run is right. The documented call `scripts/run_phases.sh arc-deepseek-v4.1-flash configs/swap.toml "160 320 480 640" "" 8` parses correctly (empty WAIT_PID, CONC = 8). |
| m3, m4 approval note and fingerprint in probe rows / metas | resolved | |
| m5 stop when A/B < 0.8 | resolved | |
| m6 naming; compute_first TOST in `swap_secondary.csv` | resolved | |
| m7 a failed A/B fails the gate | resolved | |
| m8 coerced channel drops `contradictory` | resolved | |
| m9 s4 documented as not run | resolved | |
| m10 swap-check scans path files | resolved (still PASS) | |
| m11 `mca/stage_digest.py` | resolved (goldens unchanged) | |
| m12 `!tests/data/` in `.gitignore` | resolved | |
| m13 `n_dropped: 0` | resolved | |
| m14 empty WI corpus | **mostly resolved** | The guard sits in the CLI and only for a *wholly* empty corpus. A partly failed corpus (some languages missing) can still be calibrated as `frozen`. Also require every language to have rows, inside `calibrate()`. |
| m15 | informational | |

### New items

- **N1 (MAJOR, fix before Freeze-1 because `prereg.py` is hashed).** Identify confirmatory runs by content, not
  by name:
  - In `guarded()`, use `Path(run).resolve().name` **or** `run.json` → `experiment ∈ {"main", "x1-swap"}`
    (or a config path ending `main.toml`/`swap.toml`), and refuse a run directory without `run.json` that holds
    `episodes.jsonl`.
  - Call `prereg.require(run, "labels")` in `summarize.load_labels` itself (or in `cmd_summarize`/`cmd_contrasts`
    and `cmd_judge`) when `labels is None`.
  - Tests: a symlink, a copied directory, `.`, and the default `summarize`.
- **N2 (MINOR).** `committed_json`: require a non-empty `status`, and test `status.strip().upper()` against an
  allowlist (for example a status starting with `FROZEN`), so that a missing field or `" DRAFT"` is refused.
- **N3 (MINOR).** `fingerprints --check` should also fail when its single pair differs from the committed
  `x1_swap.fingerprint_at_start`; a change between Freeze-S and the start would pass now. It should ignore
  assistant events with a `None` fingerprint (error completions) rather than count them as a second pair.
- **N4 (MINOR).** `--revive-before` is compared as a string with `at` (`isoformat`, `+00:00`). A user who passes
  `…Z` or a local time gets a silently wrong cutoff. Parse both with `datetime.fromisoformat`, and reject a value
  without a timezone. The `--revive` help text still says "api_exhausted/harness_error".
- **N5 (MINOR).** Update `06-freeze.json` → `exposure_notes.0e`, and the matching `06-freeze.md` text, to the
  resolved state before the commit.
- **N6 (MINOR, procedural).** `mca run --config configs/swap.toml` does not itself require the committed
  Freeze-S. A pre-gate `prereg.require(run_dir, "swap")` for `x1-swap-*` (print-free, staging unaffected) would
  make "Freeze-S before the first episode" mechanical.

### Final go / no-go

- **Committing the freezes (Freeze-1 + Freeze-L, goldens, code): GO once N1, N2 and N5 are fixed.** All three are
  small, and N1 changes the hashed `prereg.py`. In the commit, set both `status` fields to a non-draft value
  (for example `FROZEN Freeze-1 …`). Merge into main only at a GLM phase boundary (STOP file), as noted in §4.
- **Swap probes (D0): GO** after that commit, with `--user-approved`. Take `fingerprint_at_start` from the probe
  rows. Honour the stop rule (now including `base_ok`).
- **X1-swap DeepSeek block (D1): GO**, after:
  1. the Freeze-S commit (`swap.toml`, `en.toml`, `swap_digest.json`, `fingerprint_at_start`) **with U12
     decided**;
  2. the documented `run_phases.sh … "" 8` call (concurrency 8);
  3. `scripts/swap_watch.sh` running from the start (N3 recommended, not required);
  4. no `--revive` without a breaker-confirmed outage and `--revive-before`.

  Quiet output applies automatically to `x1-swap-*`.
- **Judge pass (MSR + CoT): NO-GO for now; the code is ready.** B1 and B2 are fixed, but Freeze-2 does not exist:
  - the judge choice (U4/D1);
  - the capability and κ checks (B2 step);
  - the hand-picked rubric examples and the CoT gold;
  - committed `disclosure_hash`/`cot_hash`.

  The guards will (correctly) refuse until then. N1 should be in place first, so that a renamed `main-*` copy
  cannot be judged around the guard.
