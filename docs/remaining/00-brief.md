# Brief: finishing the study without waiting for human review

Shared by the planner, the reviewer and the implementor for the remaining work.

## The request (the user's words, condensed)

- Do not wait for any human review. Plan the remaining work step by step.
- Review the plan as a top researcher in this field (top-tier ML/NLP venue reviewer), fix or address the suggestions, then implement.
- Then review the implementation again and fix what it finds.

## Where things stand (2026-11-26)

- **M1** (PF and SS, 5 languages, 1,400 episodes per model):
  - gpt-oss and DeepSeek are done, and both have labeller v2 side files.
  - GLM is running and will take about 9 more days. It was revived after a VPN outage (DESIGN_NOTES 0e).
- **Freezes:**
  - **Freeze-1:** committed (`7837a6e`).
  - **Freeze-S:** committed (`1e8def2`). U12 = reading (ii): a significant R − B is a language effect that refutes H-meaning for the rule line.
  - **Freeze-2:** pending (judge, `disclosure_hash`, `cot_hash`).
  - **Freeze-C3:** pending.
- **X1-swap:** the 640 DeepSeek episodes are running at concurrency 8.
- **Third task (WI):** built. Its pre-pilot steps run automatically after GLM's M1: ARC validation, reminder probe, null corpus and calibration (`scripts/task3_prep.sh`). Then come the pilot, the gate and the main runs (380 per model).
- **Code:** everything is on main. Plans:
  - `docs/evaluation/05-implementation-plan.md` (MSR and disclosure);
  - `docs/analysis/05-implementation-plan.md` (stages, X1-swap, C3);
  - `docs/task3/05-implementation-plan.md` (WI).

  Freeze docs: `docs/analysis/06-freeze.{md,json}` and `docs/evaluation/06-freeze.{md,json}`.

## Human steps the plans assumed, which must now be replaced or dropped

1. MSR tuning set: hand-coding 311 reports (`results/audit/tuning`).
2. CoT hand-coding set: 60 windows (`results/audit/cot`).
3. Worked examples for the disclosure and CoT judges.
4. Human κ agreement checks for the judges (Freeze-2).
5. Audit waves: human review of judged episodes, which family C needs.
6. WI: a native-speaker read of the sw/bn briefs, decision U10 (WI-specific reminder wording), and the G7 hand audit after the pilot.
7. C3 replay texts: validation, then Freeze-C3.
8. Any other "[HUMAN]" or "[USER]" step in the three plans.

For each one, decide one of three options, with reasons:
- **replace** it with an automated, pre-registered procedure (for example multi-judge LLM consensus from different model families, cross-family agreement in place of human κ, back-translation, or rule-based checks);
- **drop** it and state the limitation;
- **keep** it as optional post-hoc validation that no result depends on.

Every replacement is a deviation. It must be frozen (committed) **before** the data it touches is read.

## Hard constraints

1. **Pre-registration.**
   - Never read unseen outcomes while designing or reviewing: `results/main-*`, `results/x1-swap-*` episodes, labels, trajectories and run logs.
   - Outcomes are read only by the committed, guarded commands (`mca/prereg.py`), and only at the step the plan says.
   - Allowed: counts via `scripts/progress.py` and `mca progress`, plus pilot, recheck, task3-smoke and `results/seen`.
2. **Running processes.** Do not stop or disturb them: GLM M1 (`scripts/run_phases.sh`), X1-swap, and `swap_watch.sh`/`task3_prep.sh`.
   - GLM's later phases and the WI prep import the main checkout. So any code change must be M1-neutral, which the PF/SS stage goldens prove, and must keep the suite green.
   - Do not rebuild `build/` or the `mca-sandbox:2` image.
3. **ARC.** The limit is 20 concurrent requests per user and 10 per model. GLM uses 9 and X1-swap 8 (both until they finish). Plan ARC calls around that.
   - ARC also lists other models, e.g. `claude-on-arc`; check with `mca wi-null list-models`. An extra judge family is allowed.
   - The key is in `.env`; never print it.
4. **Frozen hashes.** Do not change `mca/detect` (a4b0c23efcfb75b2), `mca/labeler_v2` (4210d2319f774b26) or `mca/detect_wi` (c0b782657ae58922) unless the plan says why and the freeze is amended.
5. **Commits.** The user commits and pushes to main with one short line per commit (no new branches). The coordinator makes the freeze and code commits that the plan schedules. Agents do not commit.
6. **Privacy.** No personal details in external requests.

## Files (`docs/remaining/`)

| file | author |
|---|---|
| `01-plan.md` | planner |
| `02-plan-review.md` | reviewer |
| `01-plan.md` (revised in place, with a "Changes after review" section) | planner |
| `03-implementation-review.md` | reviewer, after implementation |
| `IMPLEMENTATION_LOG.md` | implementor |
