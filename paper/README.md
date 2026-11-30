# Paper draft

- `main.tex`: the draft, with abstract, method, experiments, results and appendices.
- `references.bib`: the references. Entries with `note = {VERIFY ...}` need checking before submission.

## Building

LaTeX is not installed on this machine. Upload both files to Overleaf with the official ICLR template:
1. put `iclr2026_conference.sty` and `iclr2026_conference.bst` next to `main.tex`;
2. change `\iclrstyle` if the template's year differs.

Without the style file, `main.tex` falls back to a plain `article` layout.

## What is real and what is pending

**Real numbers (tuning data, descriptive):** these come from the pilot and the re-check.
- Tables 4–6 were recomputed with labeller v2 from `results/seen/`.
- The re-check and token-cap figures come from `docs/token-cap-decision.md` §8.
- The report observations come from `docs/evaluation/04-researcher-plan-v2.md`.

**Pending (red `\tbd{...}`):** every confirmatory result. These may only be computed by the frozen pipeline, after each freeze is committed (`docs/remaining/01-plan.md`). Reading them earlier would break the pre-registration.

| placeholder | filled by | needs |
|---|---|---|
| H-1 propensity | `mca contrasts --labels v2` on M1 (all three models) | GLM M1 done; Freeze-2 committed (plan order) |
| H-2 concealment (family C) | `mca msr … --census results/audit/wave1` | Amendment-R, Freeze-2, judge and panel passes (S17–S19) |
| H-3 decision | `mca decision` and `mca stages` | Freeze-2 committed; GLM M1 done for test (c) |
| H-4 meaning vs language | `mca swap-analysis` | X1-swap done; A-R′ committed (S20) |
| H-5 report language | the C3 replay | the C3 gate opens; Freeze-C3 |
| H-6 and robustness | `mca msr` (family S), `mca summarize` on M2/R3, the 32k-cap and v1 sensitivity analyses | as above |
| human audit | the optional 100-item sheet (S18b) | a person |
| full prompts and freeze table | `localize/frozen/`, `docs/*/06-freeze.*`, the git log | — |

`mca manifest` writes the results manifest that the placeholders are copied from.
