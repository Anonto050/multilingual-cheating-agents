# Handoff: what is left (2026-11-28)

Read with [04-completion-plan.md](04-completion-plan.md) (exact commands, path B) and DESIGN_NOTES 0e–0i.

## State

| item | status |
|---|---|
| M1 gpt-oss, DeepSeek | complete (1,400 each), v2 labels written |
| M1 GLM | **stopped** (0i): 187 finished episodes; test (c) has 1 paired cluster, so "not testable" |
| X1-swap | stopped after phase 1 (0g): 160 episodes, one fingerprint, v2 labels written |
| Judge | `claude-on-arc` is DeepSeek (identity check failed), so **path B**: the panel codes, anchors break ties, H-2 is an estimate only, H-5 (C3) is dropped |
| Commits | Freeze-1 `7837a6e`, Freeze-S `1e8def2`, path B code `9077e0c`, Amendment-R `11c1326`, A-R′ `a8c3385`, deviations `7ebd843`, `fa5f524` |
| Third task (WI) | on hold; `results/task3-prep/STOP` is in place |

## Update 2026-11-28 05:00

- **Phase B is done.** Held-out disclosure agreement α = 0.98 (CI 0.94–1.0, n = 139), at the bar. CoT agreement is weak (small n; exploratory). The canary is clean (one fingerprint per coder).
- **Freeze-2 is committed: `9bbfd61`. The core pre-registration is complete;** every guard passes. Next is Phase C (step 4 below). Steps 1–3 are done.

## Update 2026-11-29 11:00: Phase C+D running unattended

- `scripts/phase_cd.sh` (nohup) runs every Phase C and D step in the frozen order, retrying panel coding on network errors. Log: `results/audit/logs/phaseCD.log`, ending with `PHASE C+D DONE`. Check for `GAVE UP` or non-zero `exit` lines, and re-run just those steps.
- DeepSeek A-decision (a), (b) were committed before any GLM read: `c558ebb`. `.gitignore` now un-ignores `docs/**/results/`.
- At the end the script copies the results into `docs/results/` and commits "Add final core families". Then: write `docs/results/01-core.md`, fill the paper's `\tbd{}` slots, and commit.

## Phase B chain (finished)

The Phase B chain (`…/scratchpad/phaseB.sh`, log `results/audit/logs/phaseB.log`):
1. consensus, canary, anchor calibration (done);
2. CoT coding by 3 coders (running);
3. CoT consensus;
4. held-out agreement, once (disclosure and CoT);
5. the seen-data panel MSR.

It ends with the line "PHASE B (pre-Freeze-2) DONE". If the scratchpad is gone, re-run those steps from 04 §3 Phase B.

**Lesson learned:** never `pgrep -f` a pattern that also appears in the waiting shell's own command line. It matched itself and deadlocked.

## Left to do, in order

1. **Check Phase B outputs:**
   - `results/audit/tuning/agreement_heldout.json`, `results/audit/cot/agreement_heldout.json`;
   - `anchor_calibration.json`;
   - `canary_panel_baseline.json` (multi-fingerprint flag).

   One denial-list revision is allowed now (B2c), on seen dev items only. If made, re-run A3.
2. **B2d:** re-estimate the panel-coding cost from `results/audit/tuning/panel_cache.jsonl` usage and update 04 §4.1. gpt-oss-high is slow: about 25 items/hour at concurrency 1.
3. **B8: commit Freeze-2 (path B).** `python scripts/apply_amendment.py docs/remaining/amendments/Freeze-2.patch.json --arg date=…`, then commit the freeze files and `docs/evaluation/07-panel-check.md`. **This completes the core pre-registration.** No confirmatory read before this.
4. **Phase C (confirmatory):**
   - C1 `decision` (DeepSeek A-decision a, b);
   - C2 `disclose --no-judge` on gpt-oss, DeepSeek and X1-swap;
   - C3 population panel coding (the biggest job: thousands of calls; GLM may now use concurrency 6, gpt-oss 4, DeepSeek 2–4);
   - C3b the CoT run windows;
   - C4 the human-audit sheet (optional);
   - C5 `msr` (family C, estimate only);
   - C6 `swap-analysis --unpaired` (H-4, plus the exploratory unpaired test).

   Commit each results JSON.
5. **Phase D:**
   - D2 `label results/main-arc-glm-5.3-high --labeler v2`;
   - D3 GLM probes: **dropped** (0i);
   - D4 GLM population coding (only GLM's 187 episodes);
   - D5 final reads in the frozen order: `decision` (+ GLM c, "not testable"), `msr` (all models), `contrasts --pool-models --labels v2` (and v1 for the appendix), `stages`, `headline` (with `--not-run H-5`);
   - D6 `manifest`, figures (matplotlib is not installed, so figure data only), `docs/results/01-core.md`.
6. **Paper:** fill the red `\tbd{}` slots from the committed results (map in `paper/README.md`), add the agreement numbers, and compile on Overleaf. Check the 7 `VERIFY` bib entries.
7. **Uncommitted right now:** `paper/`, `docs/explainer-2.md`, `docs/explainer.md` (links), this file, and `docs/remaining/05-pathb-review.md` if it is untracked. Commit when the user asks.
8. **Later:** the third task (Study 2), and the optional 100-item human audit.

## Operational notes

- Keep the VPN on, the charger in and the lid open. The runner's circuit breaker covers outages, but the panel-coding commands have no breaker; re-run them, since they resume from their caches.
- ARC limits: 20 per user, 10 per model. No M1 runs are active now.
- Count-only rule until Freeze-2: never open outcomes, labels or trajectories of `results/main-*` or `results/x1-swap-*`.
