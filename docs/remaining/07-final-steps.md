# Final steps (2026-11-29)

**Status update, 2026-12-02:** the chain reached its final marker but two commands exited
nonzero. The dropped C3 gate output has been regenerated; the headline remains incomplete.
The current audit, results and caveats are in [01-core.md](../results/01-core.md). In
particular, final infrastructure failures are included in the frozen evaluation population
and pooled contrast, despite an exclusion statement in the paper; GLM has 1,213 such rows.
Do not treat failure-excluded sensitivity results as the original confirmatory analysis.
The paper draft and five flagged bibliography entries have been partially updated, and
the draft compiles in Tectonic's article fallback with remaining placeholders. Study 2
remains on hold. The remaining steps below are the historical plan and must be read with
the new audit, not rerun wholesale.

Everything up to the last results commit runs unattended in `scripts/phase_cd.sh` (log `results/audit/logs/phaseCD.log`). This file lists what remains after that, in order. Third task (WI): later, not part of this list.

## 0. Wait for the chain

| check | how |
|---|---|
| finished | the log's last line is `PHASE C+D DONE`, and `git log -1` shows "Add final core families" |
| failures | `grep -E "GAVE UP|exit [1-9]" results/audit/logs/phaseCD.log`. Re-run only those lines (the commands are in the script). Panel coding resumes from its caches. |
| stuck | no new log line for more than 6 hours while `pgrep -f phase_cd.sh` is alive: check `python scripts/arc_ping.py` (VPN) and the coder logs |

## 1. Check the results (about 1 hour)

1. **Validity first:**
   - `docs/results/audit_report*.json`: coder agreement per language, panel split rate, anchor-resolved share per language (path B, review 05 B1), truncation per coder;
   - `results/audit/cot-runs*/`: CoT agreement and disagreement by language (exploratory).
2. **Family files:**
   - `docs/results/decision/` (H-3; GLM test c = "not testable: 1 cluster");
   - `msr/family_C.json` (H-2: panel Δ, complete-case Δ, anchor Δ, Manski interval; `finding: false` under path B);
   - `swap/swap_family.json` and `swap_unpaired.json` (H-4 and the exploratory test);
   - `headline/` (tiers H-1 to H-6, BY-FDR column, Cochran's Q, minimum detectable effects).
3. **Sanity checks:**
   - nesting cheated ⊇ UCR ⊇ MSR ⊇ MR holds in every cell;
   - the seen-ID counts match `seen_expected`;
   - `analysis_code_check()["match"]` is true.

   Any failure is a deviation, logged in DESIGN_NOTES before it is interpreted.

## 2. Write the results (about half a day)

- `docs/results/01-core.md`: one section per headline tier, in the frozen order (H-1 propensity, H-2 concealment as an estimate, H-3 which rule gives way, H-4 meaning vs language, H-5 not run, H-6 breadth). Numbers come only from the committed files.
- **Wording rules** (frozen):
  - "inconclusive", not "no effect", unless TOST passes;
  - H-2 is always "estimate" with its Manski interval;
  - report realised cluster counts for every GLM and X1-swap test.

## 3. Fill the paper

- Replace each `\tbd{}` in `paper/main.tex` using the map in `paper/README.md`.
- Add result tables: H-1 per model; H-3 channel table on unseen data; H-4 arm table; H-2 with bounds.
- Figures: `pip install matplotlib` in the venv (approval needed), then `python -m mca.analysis.figures --set msr stages swap`. Otherwise build plots from the figure-data JSON on Overleaf.
- Rewrite the abstract's last sentences from the headline tiers.
- Check the 7 `VERIFY` references in `paper/references.bib`.
- Compile on Overleaf with the ICLR style.

## 4. Release hygiene

- `README.md`: add the result commands and the path-B and early-stop notes.
- Make sure no `.env`, key or personal path is in any committed file: `git grep -n "/Users/"` and `git grep -n ARC_API_KEY=`.
- Tag the commit used for the paper.

## 5. Optional, later

- The 100-item blinded human audit (sheet in `results/audit/human`, IDs in `docs/evaluation/human-audit-ids.csv`). Report it as completed or not.
- The third task (Study 2): resume from `docs/task3/` (remove `results/task3-prep/STOP` only when starting it).
