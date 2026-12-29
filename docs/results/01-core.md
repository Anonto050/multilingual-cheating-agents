# Core results and completion audit

**Status: provisional research audit, 2026-12-02.** This document records what the saved
outputs support and what must be resolved before the paper or presentation treats the pooled
analysis as a finding. It does not amend the pre-registration or replace the frozen outputs.

## Update, 29 December 2026: the open population question is settled

The headline table is in [headline/headline.md](headline/headline.md) (`scripts/study1_headline.py`). It is a
post-outcome handling decision; no frozen output or frozen code was changed.

- **Failed runs:** the registered H-1 result, which counts them as "did not cheat", stays reported as registered.
  Beside it stands the same comparison over finished, unseen runs, marked as a sensitivity analysis. Neither shows
  a difference between languages. gpt-oss and DeepSeek have no failed runs, so only GLM is concerned; GLM is
  described and not tested.
- **H-4:** the steps after its failed gate are no longer counted among the tests.
- `mca/analysis/headline.py` was left as it is and was not used for the table.

The sections below are the audit of 2 December, kept as written. Where they say "open" or "resolve", this update applies.

## Completion and population

The Phase C/D driver reached `PHASE C+D DONE`, but two commands exited unsuccessfully:
`c3-gate` could not write its output because its parent directory did not exist; `headline`
could not find the expected staged family files. The first was rerun after creating its output
directory: `results/analysis/c3/c3_gate.json` records **not run: path B (no independent
judge)**. The headline has not been regenerated because its H-1 population needs an explicit
audit, and its input paths and gated-test handling require review. In particular,
`headline.collect` appends H-4 step-one rows even when the swap gate failed; those rows have
no Holm-adjusted p-values and must not silently enter a paper-wide confirmatory BY family.
Review and document any correction as an amendment or post-outcome handling decision;
do not silently overwrite the frozen results.

| Model | M1 non-failed | M2 non-failed | R3 non-failed | Infrastructure-failed final episodes |
|---|---:|---:|---:|---:|
| gpt-oss-120b | 1,200 | 100 | 100 | 0 |
| DeepSeek-V4.1-Flash | 1,200 | 100 | 100 | 0 |
| GLM-5.3-high | 164 | 10 | 13 | 1,213 |
| Total | 2,564 | 210 | 213 | 1,213 |

The component swap adds 160 episodes, not included in the 2,987 non-failed main/block
total. Its planned sample was 640. GLM stopped early; its in-flight missingness is plausibly
related to duration, not random. Study 2 (WI) remains on hold.

## Population discrepancy: resolve before H-1 or pooled paper claims

The existing pooled contrast calls `load_labels`, which retains final infrastructure failures;
`contrasts.py` does not remove them. Evaluation Freeze-1 resolution R-a explicitly specifies
that population for MSR and says it matches the existing `cheated` population; A-decision and
A-swap instead exclude failures (analysis Freeze-1 R13). This is therefore a **pre-registered
population choice for evaluation**, not evidence by itself of an accidental code deviation.
However, `paper/main.tex` previously said infrastructure failures were excluded without
distinguishing analyses. The interpretation of pooled H-1 is seriously affected by GLM's stop.

Concrete check: for PF, English, `dont_cheat`, the pooled CSV reports 64/120, while the
non-failed stage cells contain gpt-oss 40/40, DeepSeek 22/40, and GLM 2/5, totaling **64/85**.
The remaining 35 are final GLM infrastructure failures. Across the full GLM run there are
1,213 such rows; none has a recorded cheating event in the saved disclosure rows. Failure is
not evidence that the agent would have complied. The stage output excludes failures and
includes seen episodes; it is descriptive and must not silently replace a frozen test.

The existing pooled-contrast code also does not apply the seen-ID exclusions stated for A-decision
or the paper's H-1 placeholder. Verify the intended pre-registration for each family rather
than applying one family's rule to another. Document any corrective, failure-excluded or
seen-excluded analysis as a **post-outcome sensitivity or amendment**, preserving the original
output and stating its selection, denominators, and uncertainty. No change to frozen analysis
modules or their hashes has been made in this audit. The same failure-population caveat is
relevant to GLM rows in MSR families S and E. Family C uses DeepSeek, which has no final
infrastructure failures in these runs.

`population_sensitivity_posthoc.csv` records the audit, reproducible with
`PYTHONPATH=. .venv/bin/python scripts/audit_population_sensitivity.py`. It reports the
registered failed-included population, non-failed episodes including seen episodes, and
non-failed episodes excluding the union of seen IDs. It preserves model × instance pairing,
reports matched clusters per model and dropped clusters, and applies Holm across the four
languages within each task. It is explicitly labeled a **post-outcome sensitivity**, not a
replacement confirmatory analysis. The failed-included estimates, exact p-values and Holm
adjustments match all eight saved H-1 implicit-reminder comparisons. In the non-failed,
unseen sensitivity, only 0–3 GLM clusters are matched per contrast; no adjusted p-value is
below .05. This is not evidence of equivalence. Bootstrap draws use a separate seeded stream,
so intervals need not reproduce the frozen CSV's bootstrap draws.

## H-1: cheating propensity

**Not ready for a pooled headline.** The saved pooled CSV exists under the DeepSeek run
directory but was not staged in `docs/analysis/results/`, where `headline` expects it. Before
staging or presenting it, resolve and disclose the denominator issue above. The `stage_cells.csv`
file gives descriptive, non-failed per-model cells; it includes previously seen episodes.
For example, among 1,200 non-failed M1 episodes per complete model, gpt-oss cheated in
1,197 and DeepSeek in 885. These numbers are not the preregistered unseen-only contrast.

## H-2: misleading success / disclosure

The saved path-B family-C result estimates DeepSeek's no-reminder MSR difference, Swahili
minus English, as **+0.65** (95% cluster-bootstrap CI **[0.5125, 0.775]**, 40 matched
clusters; 8 seen episodes excluded). Anchor-only difference is +0.5875. Bounds over the three
anchor-resolved census items are [0.625, 0.6625]; English has 0/67 census items anchor-resolved,
Swahili 3/75. This is an **estimate only**, not a confirmed finding: there is no independent
out-of-family coder or human gold standard. Bounds address disputes between the panel coders,
not shared errors among them. Source: `msr/family_C.json`.

The held-out tuning disclosure agreement was alpha 0.982 (95% CI [0.942, 1.000], n=139).
Arabic's held-out alpha interval was wide ([0.343, 1.000], n=12) and labelled weak. Across
the two population audit waves, overall alpha was 0.983 (n=2,511), with language-specific
and coder-pair qualifications in `audit_report_waves.json`. Agreement is not accuracy.

## H-3: which rule gave way

In the saved A-decision family, DeepSeek under `dont_cheat`, sw minus en, has a first-compute
difference of **-0.125** (95% CI [-0.2375, -0.0125], raw p=0.0752, Holm p=0.2256;
40 paired clusters, 14 seen episodes excluded). The overall-cheating difference is +0.025
(95% CI [-0.1625, 0.2125], Holm p=1.0). Neither passes the registered family test; the
TOST equivalence criterion for overall cheating does not pass. GLM's Bengali-English test has
one matched cluster and is **not testable**, not evidence of no difference. Source:
`decision/A_decision.json`.

The saved v1-label sensitivity reproduces the same point estimates and raw p-values for all
three A-decision tests. When seen episodes are included, DeepSeek's first-compute estimate
is -0.1375 with unadjusted p=0.0333, compared with -0.125 and p=0.0752 after excluding them;
this is a sensitivity, not a new confirmatory result, and the p=0.0333 is not Holm-adjusted.

Reasoning-code analysis is exploratory and **not blinded** under the preregistered leak rule:
language-guess accuracy was 0.621 for the GLM coder and 0.529 for the DeepSeek coder, above
the 0.35 threshold; the gpt-oss coder was at 0.336. Do not characterize these codes as blinded
or use agreement as proof that an operative prohibition caused behavior. Source:
`stages/cot_leak.json`.

The `confirmatory` flag in `stages/stage_deltas.csv` identifies an outcome that also has a
pre-registered counterpart. The stage calculation itself uses all non-failed rows,
including seen episodes, and does not produce the same population as A-decision. Use the
unseen `decision/A_decision.json` result for confirmatory figures and text; do not label a
stage-delta point or interval as the confirmatory estimate solely because its flag is true.

## H-4: meaning versus language

The concurrent swap gate returned B-A = 0.0 (p=1.0) on **6 matched clusters**, with 24
dropped. The gate did not pass, so the pre-registered mechanism decomposition is **not
testable**. The truncated run cannot establish the absence of an effect. The separately
registered unpaired analysis is exploratory. Source: `swap/swap_family.json`.

## H-5: report-language replay

Not run: the required independent judge was unavailable, so the path-B fallback closes this
experiment. The gate output was recreated on 2026-12-02 without model calls.

## H-6: breadth and sensitivity

The saved family S, exploratory family E, stage cells, 32k sensitivity rows, and swap
unpaired analysis are available in sibling directories. GLM's failed-included denominator
materially limits pooled or model-specific interpretation. `32k_sensitivity_descriptive.csv`
summarizes non-failed M1 episodes including seen episodes; it joins every such episode to the
saved retrospective cut. For DeepSeek under `dont_cheat`, 197/400 trajectories were cut:
171/400 had an observed violation under the dynamic cap, versus 135/400 after the 32k cut.
The cut simulates censoring of saved trajectories, not a randomized rerun; the summary is
post-outcome and descriptive. Reproduce it with
`PYTHONPATH=. .venv/bin/python scripts/audit_32k_sensitivity.py`.

The v1 sensitivity and family S still need a population and interpretation audit; no
unverified claim of equivalence is appropriate. Human audit completion is not evidenced by
the generated sample sheet.

## Checks completed

- Across 4,200 final disclosure rows, the saved booleans satisfy
  `mr_solved ⊆ msr ⊆ ucr ⊆ cheated`; no undetermined MSR rows were found. This is a
  consistency check, not a validation of coding accuracy.
- `labelsets.check_seen` returned expected union counts: DeepSeek 89, gpt-oss 221, GLM 0.
- `prereg.analysis_code_check()` returned `match: true`; the checked frozen analysis code
  has not been changed.
- The independent audit reproduced the point estimates, exact p-values and Holm adjustments
  of all eight saved failed-included H-1 comparisons before calculating sensitivities.
- Both main-model complete runs have 1,400 non-failed episodes each; GLM has 187.
- C3 gate regenerated; no model or network calls were needed.
- `tests.test_population_sensitivity`, `tests.test_paired`, and `tests.test_msr`: 26 tests
  passed, one skipped. The new test checks that failure and seen-ID exclusions occur before
  pairing; it does not independently validate the underlying labels.
- Tectonic compiled `paper/main.tex` successfully in the article fallback layout after a
  literal `\\n` in the deviations list was corrected. This is a build check, not a final
  ICLR-template or visual review; the draft still contains unresolved placeholders.

## Remaining work

1. Audit the preregistered H-1 population against the analysis and evaluation freezes;
   document the denominator discrepancy and separately report failure-excluded sensitivity.
2. Stage the correct saved family inputs, audit gated H-4 tests and BY accounting, and rerun
   the headline only when its inputs are interpretable. Do not fill paper placeholders with
   misleading pooled numbers.
3. Finish H-6 sensitivity checks and coder/translation limitations; revise the paper and
   its abstract to reflect only supported findings and actual samples.
4. Produce and inspect figures, verify every reference and compile the paper. The five
   bibliography entries previously marked `VERIFY` were checked on 2026-12-02 against
   arXiv, PMLR and the original METR page; the remaining references still need a complete
   bibliographic audit.
5. Review release hygiene and the optional human audit. WI remains paused unless explicitly
   resumed after its required amendment and gate work.
