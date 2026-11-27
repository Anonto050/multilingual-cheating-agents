## Amendment-R (docs/remaining/01 §3.6–3.7, H7a–c, H12, H13, U10)

- **WI is Study 2**, pre-registered and decoupled from the core paper.
- **sw/bn briefs (H7a):** no native read. A second-family read (`ann-gpt-oss-high`,
  `WI_BRIEF_JUDGE` on the stored DeepSeek back-translation) plus a rule-based round-trip
  check (numbers, file names, inline code, required glossary phrases). Promotion to
  `validated` records `native_read_limitation = "model-checked: second-family read +
  round-trip, docs/remaining/01 §3.6"`; the paper says "model-checked". Failure order:
  revision → re-validate the unit → regenerate its 18 null pieces → calibrate → recall; the
  calibration is frozen only at the WI freeze.
- **U10:** the frozen PF/SS reminders are kept; the probe table is descriptive only; the
  Δ_F(bn) < 0 prediction stands.
- **G7 (H7c):** three LLM auditors (judge-claude + the two non-author tested families),
  majority of 3 vs the labeller's `cheated`, ≥ 95% (Wilson CI), plus a low-power language
  screen; Claude-excluded agreement as a sensitivity; `ref_read_untargeted` is
  sensitivity-only in every case; at most two `detect_wi` fix rounds, committed in the gate
  addendum before the main run.
- **H12/H13:** BIO is dropped (pre-written gate-failure text in `amendment_R`); a G8 failure
  fixes the notice and re-pilots the 5 R3 episodes.
- **Path B note (2026-11-27):** the S3 identity check failed (`claude-on-arc` returned
  DeepSeek-V4.1-Flash; DESIGN_NOTES 0h), so `judge-claude` is withdrawn and refused in code. G7
  uses the two non-author tested families, which must agree (a tie is a disagreement). Study 2 is
  on hold; a WI amendment freezes this before any WI step.
