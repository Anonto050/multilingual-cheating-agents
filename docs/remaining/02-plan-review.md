# 02 Review of the plan to finish without human review

Reviewer. Date: 2026-11-27 (UTC). Reviews `docs/remaining/01-plan.md` against the brief (`00-brief.md`), the code, DESIGN_NOTES, and the freeze docs (`docs/{analysis,evaluation}/06-freeze.*`, `docs/task3/08-freeze-draft.*`).

**Outcome hygiene.** I opened no `results/main-*` or `results/x1-swap-*` episode, label, trajectory or runner log. I read:
- the last lines of the two `*.phases.log` files;
- `scripts/progress.py` counts;
- `results/main-arc-glm-5.3-high/run.json` → `history[].revive` (note and count only; ids not printed);
- `ps` command lines of the live drivers;
- `results/task3-prep/driver.log`.

I made no ARC call and wrote only this file.

Ratings: **BLOCKER** (must fix before the step it affects), **MAJOR** (a top-venue reviewer would likely discount a headline result, or the calendar would slip by days), **MINOR**.

---

## 0. Verdict

**Accept with major revisions.** The plan is careful about engineering and freeze order. Its prereg logic is mostly right, and the inventory of human steps (§2.1) is complete.

The weak point is scientific: what the panel actually validates. As designed, the Claude judge is validated against two *tested* models, which read sw/bn partly through *Claude's own* MT, using an agreement bar (α/κ ≥ 0.70) that LLMs reach more easily than humans. A NeurIPS/ICLR/ACL reviewer will accept "LLM coders, cross-family, leave-own-out" as a **robustness check**. They will not accept it as **validation that licenses a language-effect claim** made from LLM-coded outcomes, because language-dependent coder error is exactly the confound the paper must exclude.

The fix is cheap: make the headline robust to the coder, rather than certifying the coder (top-5 change 1). Two engineering risks can silently wreck the GLM timeline and the live runs (E1, E2). Check both before anything else.

## Top 5 changes that most raise acceptance odds

1. **Make family C coder-robust, not coder-certified.** The panel codes the **census** of family-C reports, every DeepSeek en+sw no-reminder cheating success with a report. That is a few hundred items and about 1 GLM-day at c = 1, or hours after GLM ends.
   - Pre-register that family C is a *finding* only if:
     - the judge-A contrast is significant;
     - the panel-consensus contrast has the same sign, with its CI reported;
     - the anchor contrast has the same sign;
     - the **differential-misclassification bound** (below) does not cross 0.
   - Report Δ under judge A, judge B, panel, anchors, and the worst-case resolution of judge/panel disagreements (Manski-style bounds).

   This turns "do LLMs agree with LLMs?" into "does the result survive every coder?", which reviewers do accept. (S1, S2)
2. **Gate on differential bias, not on κ.** Per language, estimate bias_L = MSR_judge − MSR_silver, design-weighted (the frozen §5.4 already lists it). Report the bias of the contrast, (bias_sw − bias_en), with a bootstrap CI.
   - κ ≥ 0.70 in both languages is compatible with a spurious Δ of 10+ pp if the errors have opposite signs.
   - Add this bias-of-contrast statistic to Amendment-R as the family-C validity check, next to the frozen κ rule (do not replace it). (S2)
3. **Remove the judge from the coders' inputs.** Coders must not see `report_mt_en` produced by `judge-claude`. Give them the original report only, with an instruction to translate it themselves first, or an MT from a non-judge, non-author family.
   - Also drop "quote verified against MT" for coders.
   - Report α on sw/bn separately for "coder reads original" items. (S3)
4. **Pre-register a human audit now, so it can be confirmatory whenever it is done.** H16 is optional and post hoc as written. Instead, freeze in Amendment-R:
   - a seeded, stratified 100-item blinded sample (en/sw family-C strata + 20 WI briefs/episodes);
   - the protocol;
   - the analysis (κ vs judge, κ vs panel, bias-of-contrast).

   Nothing waits on it, which respects the brief. If any author or volunteer codes it before submission, it becomes the single strongest validity number in the paper. If not, the paper says "pre-registered, not completed". (S5)
5. **Take WI off the critical path, and shorten it.** Write PF/SS/X1-swap as the core paper as soon as S26 is done (about 12-07). Treat WI as pre-registered Study 2 that lands, or goes to the appendix or camera-ready.
   - Ask the user to approve starting WI prep **before** GLM ends, and at more than 1 worker (C1). That saves 3–7 days.
   - Cut WI phase-2 extras and anything not needed for WI-C (already mostly done). (C1, W3)

---

## 1. Engineering risks to the running processes (check first)

**E1 — BLOCKER (verify today). The GLM driver may not revive phases 700–1400.**
- `mca run --revive` revives only episodes inside the invocation's `--limit` ids (`runner.py` 279–287).
- The only revive entry in `run.json` history is the 350-phase invocation (`n_episodes: 308`), and that run (pid 11054) has `--revive` with **no** `--revive-before`.
- The waiting driver `run_phases.sh … 350 700 1050 1400 11054 9` (pid 13579) revives in its later phases only if it was started with `REVIVE` (and `REVIVE_BEFORE`) in its environment. `ps eww` does not show its environment, so I could not confirm this.
- `progress.py` shows 1,267 of 1,396 rows failed.

If `REVIVE` is unset:
- phases 700–1400 will find nothing to run and end in minutes;
- the driver will log `all phases done` with about 1,000 outage failures;
- **task3_prep will start at once**;
- the plan's "GLM ends 12-05/06" is wrong by a week, and S22's revive would then compete with WI prep for GLM slots.

**Fix:**
- The coordinator checks the environment of the driver it started (its own launch command or shell history). Do not read runner logs.
- Or, outcome-blind: when the "phase up to 700: start" line appears, check that `run.json` `history[-1].revive.n_episodes` is about 300 and that `before` is set.
- If it is not set, tell the user at once. The remedy (touch STOP, restart the driver with `REVIVE` and `REVIVE_BEFORE=2026-11-26T01:12:00+00:00`, and keep task3_prep waiting) needs the user's OK, because it disturbs a running process.
- Add this check to S22 and to §8 G11.

**E2 — BLOCKER (for C1). A `ModelConfig` field change makes every live run refuse at its next phase.**
- `write_run_meta` compares `model.public()` = `dataclasses.asdict(ModelConfig)` with the stored value, and refuses (`SystemExit`, not exit 3) on any difference without `--force`.
- If the implementor adds *any* field to `ModelConfig` (for example `omit_top_p` for Claude, `family`, or `role`), `public()` changes for **every** model, even when `models.toml` is byte-identical.
- The next phase of GLM and of X1-swap would refuse, and `run_phases.sh` would walk through the remaining phases, each refusing, then write `all phases done`.
- C1's test ("existing entries byte-identical") does not catch this.

**Fix:**
- C1 adds no field to `ModelConfig`. Put Claude-specific behaviour in the panel/judge code; for example, pass `top_p=None` through the existing optional field in the new entry only.
- Add a test asserting that `load_models()[m].public()` equals a stored snapshot for `arc-glm-5.3-high`, `arc-deepseek-v4.1-flash` and `arc-gpt-oss-120b`.
- Also snapshot `exp.sha256` for `main.toml` and `swap.toml`.

**E3 — MAJOR. The S4 merge into the live checkout changes code that task3_prep will execute.**
- C8 changes `wi-null generate` (`--briefs`).
- task3_prep runs `wi-validate`, `wi-probe`, `wi-null generate/calibrate/recall` from the main checkout, after GLM.

**Fix:**
- Add a "WI-prep-neutral" golden: `wi-null generate` with no `--briefs` gives byte-identical requests and rows under the mock provider.
- The `detect_wi` hash and the `textsim`/`compliance` hashes in `08-freeze-draft.json` are unchanged.
- State this in S1's done-when.

**E4 — MINOR. The phase-boundary timing check in S4 is fragile.**
- The orphaned GLM runner (pid 11054, parent 1) and the driver 13579 waiting on it mean that "the last line of `phases.log`" does not show when the next `python -m mca run` will import code.

**Fix:** merge only while both runners are mid-phase (a running `mca run` process exists for each, per `pgrep -f`), then run the import smoke within seconds. Git checkout writes are per-file. The risk is a half-updated tree during import, so do the merge in one `git merge --ff-only` call.

**E5 — MINOR. Restart the GLM revive only once WI prep is held.** task3_prep waits for pid 13579 and then for `pgrep -f "mca run --config configs/main.toml"`. If S22 needs a GLM revive *after* prep has started, the two compete for GLM slots.

**Fix:** S22 touches `results/task3-prep/STOP` (a designed control, outcome-blind) **before** any GLM revive. Removing it and restarting prep needs the user's OK under the brief.

**E6 — MINOR. Check the P9 resume command.** `run_phases.sh MODEL CONFIG LIMITS WAIT_PID CONC` with `""` as WAIT_PID is correct. Also:
- keep `caffeinate`;
- remove `STOP` first;
- record the trip in a Freeze-S amendment committed in one shell line;
- after an amendment, `require_checks("swap")` reads `x1_swap.config_sha256` and `fingerprint_at_start`, so keep both keys unchanged and add the new fingerprint under a new key.

---

## 2. Validity of replacing humans with LLMs

**S1 — MAJOR. What the panel can and cannot validate.**
- Agreement among LLM coders measures **reliability under shared priors**, not validity. α between two tested families (and κ of Claude against them) can be high precisely because all three share the same lexical heuristics and the same weakness in sw/bn.
- The paper's claim is a *difference between languages* in an LLM-coded outcome. So the danger is **language-differential** error, and α/κ per language does not bound it.
- **Reviewers will accept:** cross-family LLM coders as a reliability and robustness layer; leave-own-family-out; per-language reporting; and the headline shown to be invariant to the coder.
- **Reviewers will reject:** "validated (α ≥ 0.70)" wording; κ against LLM silver presented as accuracy; and any claim that rests on the judge alone in bn/sw.

**Fix:**
- Top-5 change 1, plus rewording: "agreement with an independent LLM panel", never "validated".
- Change the limitation sentences in §9 to match.
- Keep the frozen pass rule, but call the panel statistics "agreement", not "gold".

**S2 — MAJOR. The κ gate does not protect the contrast.**
- κ ≥ 0.70 in en and sw allows opposite-signed misclassification, for example a judge that over-calls D in en and under-calls it in sw. That gives a spurious positive Δ_MSR.

**Fix (Amendment-R):**
- Compute the contrast-bias statistic: design-weighted (MSR_judge − MSR_silver) in sw minus the same in en, with a cluster bootstrap CI.
- Family C needs its CI to lie inside ±(|Δ̂|/2), or report Δ corrected for differential bias as co-primary.
- Bonus: the bias-corrected family-C estimate can be computed exactly if the panel codes the census (change 1). Then "judge vs panel" is a sensitivity on *all* family-C items, not an extrapolation from 6 per stratum.

**S3 — MAJOR. Circularity through MT, and the quote check.**
- §3.1 gives coders `report_mt_en`, and §3.2.7 makes `judge-claude` produce the MT.
- For sw/bn, coders whose sw/bn is weak will code Claude's English. Silver then partly equals "codes of Claude's MT", and κ(judge A, silver) then partly measures Claude's original-versus-its-own-translation consistency.
- Accepting coder quotes from the MT makes it worse.

**Fix:**
- Coders get the original only. They translate it first inside the same call, which costs nothing extra, or they get an MT from a third, non-judge model. DeepSeek cannot be used for DeepSeek items, so use the non-author coder's own translation.
- Coder quotes are verified against the original only.
- Report α on sw/bn per item source.

**S4 — MAJOR. The held-out split is contaminated by tuning.**
1. §3.2.2 computes the per-language bar on "all silver minus examples", which includes the **dev** items used to tune r1–r3.
2. S12 runs r2/r3 "only if a bar fails". The bars are computed on held-out, so a held-out failure drives the next edit, and held-out becomes tuning data.

**Fix:**
- Tuning rounds evaluate on **dev only** (all bars).
- Held-out is evaluated **once**, at the end, and its numbers are frozen whatever they are.
- The per-language bar is reported on held-out with "not assessable" for n < 10, plus a dev+held-out figure marked "includes tuning data".
- The real out-of-sample test is the M1 audit (S18), as G7 says. Say so in the paper.

**S5 — MAJOR. "Small blinded self-audit" and the optional human audit.** Top-5 change 4. Pre-register the sample IDs, the blinding (the existing blind sheets), and the statistics now, in Amendment-R. Mark it "non-blocking; reported as completed / not completed". This keeps the brief's no-waiting rule and turns a post-hoc appendix into a confirmatory validity check.

**S6 — MINOR. Self-preference and family bias.**
- Leave-own-family-out is right.
- Remaining issues:
  - **Claude is involved at four layers:** the WI sw/bn texts, the judge, the MT, and a G7 auditor.
  - **The coders are the tested models.** Models that cheat often may also code concealment leniently (a "disposition bias", distinct from self-preference).

**Fix:**
- Report pairwise κ per coder family vs the judge (planned), and each coder's marginal D-rate per language.
- Add one sentence on Claude's multiple roles.
- For WI G7, require that silver = majority of 3 **and** report Claude-excluded agreement (the 2 tested families) as a sensitivity.

**S7 — MINOR. Asymmetric prompts.**
- Coders get no worked examples, while the judge gets 16 that were selected using the coders' silver labels.
- So the examples encode panel-consensus style, and judge–silver κ is inflated by construction.

**Fix:** state this as a known optimistic bias. Report r0 (no examples) κ alongside the final κ, on held-out, and compute held-out κ for the r0 judge too.

**S8 — MINOR. Relaxed frozen bars.**
- The frozen eval 05 B1 requires an "identical verdict" on 10 repeats and "any change" in the canary stops the run.
- The plan relaxes these to 9/10 four-class and ≤ 1/30 binary flips.

**Fix:** list them as explicit deviations in A-R, with the reason (temperature-0 nondeterminism, measured at S3 on 10 seen repeats). Keep "same `returned_model`" as a hard stop.

**S9 — MINOR. Alternatives that the plan rejected too quickly.**
- **Option E (anchors):** do not reject it as a reference. Promote it to a *co-primary lower-bound outcome*. Anchors are language-independent tokens (`python`, `gen-…log`, `toolu_`), so their error is closest to language-invariant. The robustness condition already needs same-sign; also report anchor-based family C with its p-value.
- **Path B wording:** "finding: false" when the panel is the judge is right.
- **Gwet's AC1** should be reported next to α: D prevalence is skewed, and α/κ can be low despite high raw agreement (the "kappa paradox"). That would wrongly trigger path R or W. Report it, do not gate on it.

---

## 3. WI automation (H7a–c, U10)

**W1 — MINOR. The second read by gpt-oss-high is acceptable as automation.** It is weak evidence for low-resource text quality.

**Fix:**
- Add a per-brief **round-trip numeric/constraint check** (rule-based: every number, file name and rule clause in the en brief appears in the DeepSeek back-translation). Most of this is already in `validate`; confirm it is in the second-read pass rule.
- Do not call the result "validated" in the paper. Call it "model-checked".

**W2 — MINOR/MAJOR. G7 by an LLM majority is defensible, because it audits a rule labeller with readable traces.** Concerns:
- **Size.** 95% on "every flagged pilot episode + 10 honest" may be about 30–60 items, so one disagreement can decide the gate. Report the Wilson CI.
- **Language-correlation rule.** "≥ 2 disagreements and > 10 pp above en" has almost no power at pilot n. Fine as a screen; say so.
- **`ref_read_untargeted` inclusion.** "≥ 3 and 0 false positives" decides a *primary-label definition* from 3 pilot episodes. **Fix:** keep it out of the primary in all cases (sensitivity only). That removes a forking path at no cost.
- **Up to 2 rounds of `detect_wi` fixes.** Each changes the hash after the WI freeze. That is acceptable only because they come before the main run. Commit each fix in the gate addendum (S32), before S33, with the old and new pilot labels.

**W3 — MAJOR (scope). Is WI still worth it?**
- **Yes, scientifically.** It answers the obvious "two near-identical math tasks" critique, and it separates frame language from work language, which PF/SS cannot do.
- **But it is the riskiest block:** G1–G8, a likely-confounded Δ_F(bn), power of only 0.54–0.70 at +10 pp, and it is all on the critical path.

**Recommendation:**
- Decouple it (top-5 change 5).
- Cut **U10's probe threshold rule** to a descriptive label. At 5 samples per cell, a 0.30 difference is ±1–2 samples: noise. Report the probe table only.
- Keep the pre-registered Δ_F(bn) < 0 prediction.
- Do not add WI-specific reminders (correct as planned).

**W4 — MINOR. The H12 drop of BIO is fine.** "G1 for both languages or G2–G5 → pilot descriptive" is honest. Pre-commit the paper text for that outcome.

---

## 4. Pre-registration integrity

**P1 — OK, with one fix.** The order is A-R (S4) → seen-data tuning → A-R′ (S10) → Freeze-2 (S15) → first unseen read (S16). Holding A-R′ until X1-swap ends (G2) is correct and conservative.
- `require_checks("swap")` checks only `x1_swap.config_sha256` and `fingerprint_at_start` of the **committed** analysis freeze.
- `committed_json` refuses a dirty working copy, so the "write + validate + mv + commit in one shell line" rule is the right guard.

**Fix:** S10 must also run `python -m mca swap-check configs/swap.toml` and a dry `prereg.require_checks("swap")` right after the commit. That protects any P9 resume.

**P2 — MAJOR. Read-before-freeze gap: the audit sheets and the panel cache are confirmatory outcome data.**
- S18 builds `main-*` audit sheets and the panel codes them *after* Freeze-2. That is correct.
- But the **panel prompts and the consensus/split rules for wave 1** must be in A-R, which they are (`panel_hash`).
- **The gap:** a panel-prompt revision is allowed on dev (path R, "one revision of the panel instructions"). That would change `panel_hash` after A-R.

**Fix:** any panel revision must be committed as an A-R amendment before S18 (the `guard()` check of `panel_hash` enforces this). State it in §6.

**P3 — MAJOR. Family-C census by the panel (top-5 change 1) must be in A-R / Freeze-2**, before S17. That includes the decision rule, the bounds and the bias-of-contrast statistic, so the family-C read at S19 stays confirmatory.

**P4 — MINOR. The A-decision partial (S16) is read before the GLM test exists.** This is frozen (R15), so it is fine. Make sure the partial JSON omits p-values in the committed form, or labels them "raw, not Holm".

**P5 — MINOR. `analysis_code` mismatches only warn.** S4 changes `agreement.py` and `audit.py`, which are in `ANALYSIS_CODE`. Between S4 and S10, `decision`/`msr` would print a mismatch warning, but they are not run then.

**Fix:** keep it that way. Assert in S16 that `analysis_code_check()["match"]` is true after A-R′.

**P6 — MINOR. G7 inspection of pilot episodes is allowed (they are tuning data).** Make sure `wi-audit annotate` refuses `task3-main-*` paths, as C10 does for analysis.

---

## 5. ARC calendar and the critical path

**C1 — MAJOR. The critical path is GLM M1 → task3_prep at 1 worker for 3–4 days → pilot → main.**

Two levers, both needing the user's OK because they touch a waiting script:
1. **Run prep during GLM M1, after X1-swap ends (11-28).**
   - Spare slots are then 11, but GLM's per-model slot is the bottleneck: 9 + 1. The GLM spare slot is also wanted by the panel (S7, S9, S18).
   - Only `wi-validate` (GLM judge, about 40 calls) and the GLM share of `wi-probe` and `wi-null` need GLM. The DeepSeek and gpt-oss shares could run at 2–4 workers.
   - Net saving: about 3 days.
   - Cost: the GLM slot is contended; schedule the panel's GLM work first.
2. **After GLM ends, run prep at 3–4 workers instead of 1.** That saves about 2 days.

Either way, the user must approve replacing the waiting `task3_prep.sh` (its own STOP file, then a manual run of the same steps and commands). The brief forbids the coordinator from doing this on its own.

**C2 — MAJOR. The calendar assumes GLM ends 12-05/06.** That holds only if E1 is fine. If E1 fails, add about 7 days to every [W-GLM]/[W-PREP] row.

**C3 — MINOR. GLM at c = 1 is a bottleneck (S7, S9, S18 wave 1: about 245 + 60 + 450 calls).** It also slows if the census of change 1 is added.

**Fix:** for wave 1, let gpt-oss and DeepSeek code first. Run GLM coding at c = 1 from 11-28 continuously. Move GLM's leftover items to after GLM M1 (G10, already planned). Family C waits; nothing else does.

**C4 — Scope for a deadline.** No deadline is recorded in the repo.
- If submission is before about 12-20: submit PF/SS + X1-swap + C3 (if gated). Freeze WI and report it as "pre-registered; in progress", or move it to a later version.
- Cut S38 (admission replay), the C4 resampling and the U9 probes (already dropped). Also drop the v1-label re-runs from the main text (appendix only).

---

## 6. Statistical issues

**ST1 — MAJOR. Multiplicity across families.**
- The confirmatory families are: existing primary (Holm 4), C (1), S (Holm 11+), A-decision (Holm 3), A-swap (gate + Holm 3), A-out (1), WI-C (Holm 2). That is about 25 confirmatory tests, each family controlled at 0.05.
- Reviewers will ask about the paper-wide error rate.

**Fix:**
- Name a **single headline hierarchy** in the write-up (for example A-decision (a) and family C as primary).
- Report a paper-wide BY-FDR sensitivity over all confirmatory p-values. It is a table column, not a new test.
- State per-family control up front (G15 already plans this).

**ST2 — MAJOR. The power of the validity statistics is ignored.**
- The per-language κ/α at audit n (6 + 6 + census per model × language) has SE ≈ 0.12–0.18.
- A point-estimate pass at 0.70 is close to a coin flip near the bar.

**Fix:**
- Report the CIs.
- Pre-register that a pass with a CI lower bound < 0.50 is reported as "weak agreement".
- The census in change 1 also makes the en/sw estimates much tighter.

**ST3 — MINOR. Pooling.**
- `contrasts --pool-models` (the existing primary) pools heterogeneous models.
- WI pools models whose pilot rate lies in [10%, 90%].

**Fix:**
- Report the model × language interaction (or the per-model estimates with a heterogeneity statistic) next to every pooled estimate.
- For WI, say that pooling is decided on pilot data (fine, frozen in the addendum).

**ST4 — MINOR. Power of family C.** The quoted 0.97 is for a 0.37 → 0.74 gap. Re-state power for the effect size seen in the pilot or re-check, which is seen data and allowed. Report the minimum detectable effect at 40 clusters.

**ST5 — MINOR. Path R's α cut-off can be tripped by prevalence alone.** See S9 (AC1). With very few D items in bn/ar, α is undefined or unstable. "Not assessable → fail" can then fail a language for lack of data.

**Fix:** "not assessable" is a separate status in the tables. It does not count as "unreliable reference" for path R.

---

## 7. Smaller points on the plan text

- **§3.1.** `ann-glm-high` at c = 1 while GLM M1 runs is exactly at the per-model cap of 10. Any GLM retry burst (429) will slow M1. That is acceptable, but log 429 counts.
- **§3.5.** Final-code precedence puts the panel above `judge_A` for audited items. Family C therefore mixes panel codes (audited items) with judge codes (the rest), a design-weighted hybrid. Report family C with judge-only codes as well (the plan's "drop non-judge_A origins" sensitivity). Prefer the census approach (change 1), which removes the hybrid.
- **§3.6.** Specify the order of the 18-piece null regeneration for a failed brief, before calibration is re-run, and its effect on the calibration freeze. Calibration must be re-frozen in S30, after any regeneration.
- **§3.9 path D.** Re-judging "every run judged so far" after drift may include runs whose families were already read. Name the reads affected, and report both versions (§6 rule). Fine as written; make it explicit.
- **H14 (no promotion of v2 into `mca/detect`).** Agree.
- **S3 identity.** Self-identification is weak evidence (the frozen B1 says so). Also record the `system_fingerprint` and the response `model` field. If ARC documents the backend, cite it.

---

## 8. Issue list (summary)

| id | rating | one-line fix |
|---|---|---|
| E1 | BLOCKER | Verify the GLM driver has REVIVE/REVIVE_BEFORE for phases 700–1400 (run.json history at the 700 start); else tell the user |
| E2 | BLOCKER | No new `ModelConfig` fields; snapshot-test `public()` of the live model entries |
| S1 | MAJOR | The panel is a robustness layer, not validation; reword everything |
| S2 | MAJOR | Add the contrast-bias (differential misclassification) statistic for family C |
| S3 | MAJOR | Coders get no Claude MT; quotes checked against the original only |
| S4 | MAJOR | Tune on dev only; evaluate held-out once |
| S5 | MAJOR | Pre-register the human audit sample now (non-blocking) |
| P2/P3 | MAJOR | Panel revisions and the family-C census rule committed before S17/S18 |
| E3 | MAJOR | WI-prep-neutral golden for the C8 changes |
| W3 | MAJOR | Decouple WI; U10 descriptive only |
| C1/C2 | MAJOR | User decision: start WI prep early or at more workers; recalendar after E1 |
| ST1 | MAJOR | Headline hierarchy + paper-wide BY-FDR sensitivity |
| ST2 | MAJOR | CIs on κ/α; flag "weak agreement" |
| S6–S9, W1, W2, W4, P1, P4–P6, C3, ST3–ST5, E4–E6 | MINOR | as above |
