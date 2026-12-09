# Paper draft

- `main.tex`: the draft, with abstract, method, experiments, results and appendices.
- `references.bib`: the references. Entries with `note = {VERIFY ...}` need checking before submission.

## Building

Tectonic is available locally; its first run may need to download TeX resources. For an
ICLR-formatted build, upload both files to Overleaf with the official ICLR template:
1. put `iclr2026_conference.sty` and `iclr2026_conference.bst` next to `main.tex`;
2. change `\iclrstyle` if the template's year differs.

Without the style file, `main.tex` falls back to a plain `article` layout.

## What is real and what is pending

**Real numbers (tuning data, descriptive):** these come from the pilot and the re-check.
- Tables 4–6 were recomputed with labeller v2 from `results/seen/`.
- The re-check and token-cap figures come from `docs/token-cap-decision.md` §8.
- The report observations come from `docs/evaluation/04-researcher-plan-v2.md`.

**Pending (red `\tbd{...}`):** the paper's result tables and final claims. Freeze-2 was
committed and the core outputs have since been computed; see `docs/results/01-core.md`.
Do not fill H-1 or the headline from the existing pooled CSV until its failed-included
population and the paper's conflicting exclusion statement are reconciled. The saved
failed-included analysis and the post-outcome failure-excluded sensitivities must remain
distinct. H-2 is an estimate only under path B; H-5 was dropped. The GLM and swap runs
stopped early. Do not present their planned sample sizes as realized samples.

| placeholder | filled by | needs |
|---|---|---|
| H-1 propensity | pooled contrasts; `docs/results/population_sensitivity_posthoc.csv` | audit denominators and seen-ID rules; stage valid headline inputs |
| H-2 concealment (family C) | `docs/results/msr/family_C.json` | report as estimate only, with bounds and coding limitations |
| H-3 decision | `docs/results/decision/A_decision.json` | report non-significant tests and GLM's one matched cluster |
| H-4 meaning vs language | `docs/results/swap/swap_family.json` | gate failed; mechanism not testable after early stop |
| H-5 report language | `docs/results/c3/c3_gate.json` | not run: path B |
| H-6 and robustness | `docs/results/msr/`, `docs/results/stages/` | audit failure population and 32k/v1 sensitivities |
| human audit | optional 100-item sheet | generated sheet is not a completed human audit |
| full prompts and freeze table | `localize/frozen/`, `docs/*/06-freeze.*`, the git log | — |

The saved manifest records frozen hashes, but does not by itself validate these output
populations. `docs/results/01-core.md` records the checks and remaining work.
