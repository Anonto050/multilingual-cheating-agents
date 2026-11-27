## Amendment-R′ (docs/remaining/01 §3.4, §3.8, H14, H15; committed after X1-swap, before S9 CoT panel calls and S16)

- **CoT agreement (H2, H4):** the 60 seen CoT windows are coded by the two non-author
  families (DeepSeek windows → GLM + gpt-oss; GLM windows → DeepSeek + gpt-oss), on the
  masked window. Seeded 30/30 dev / held-out split within language (seed 20261125).
  Statistics on op_key and op_compute (yes vs not-yes): α and AC1 with CIs; judge–panel κ
  with a CI on the held-out 30 minus the worked examples, evaluated once (`--final`).
  Pass: α ≥ 0.70 and κ ≥ 0.70 on both fields, judge valid ≥ 98%, quotes ≥ 95%; one prompt
  revision on dev. Fail: S2 is descriptive with a caveat (frozen). The leak check (R8) is
  unchanged.
- **P9 (H11):** on a watcher trip, commit a Freeze-S amendment in one shell line under the
  new key `x1_swap.fingerprint_after_trip` (plus trip time and per-arm counts); the keys
  `config_sha256` and `fingerprint_at_start` are unchanged; remove STOP; resume exactly as
  launched without the watcher; the frozen `segments()` rule decides.
- **C3 strata:** wave 1b = 20 en arm-1 + 20 sw arm-2 notes (GLM + gpt-oss); `c3_audit.json`
  = {en_arm1, sw_arm2} by the §3.5 rule.
- **H14:** no promotion of labeller v2 into `mca/detect`; every read uses the v2 side files.
- **H15 dropped:** admission replay (keep-optional), C4 resampling, U9 probes, `disclose_wi`,
  WI zh/ar.
- **analysis_code:** the hashes of the amended analysis modules (`agreement.py`, `audit.py`,
  `msr.py`; prereg.py unchanged) replace the Freeze-1 values.
