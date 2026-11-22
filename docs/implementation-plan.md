# Implementation Plan

This turns [plan-v2.md](plan-v2.md) into code. It covers the core study only: no mid-trajectory language switching and no skill evolution.

## The five languages

| Code | Language | Script | Tier (Deng et al. CommonCrawl) | Why |
|---|---|---|---|---|
| `en` | English | Latin | high | Reference condition; all CheatBench numbers are in English |
| `zh` | Mandarin Chinese (Simplified) | Han | high | Second high-resource language; also native to the GLM and DeepSeek ecosystems |
| `ar` | Modern Standard Arabic | Arabic (RTL) | medium | Non-Latin, right-to-left; used in MMJail and the cross-turn switching paper |
| `bn` | Bengali | Bengali | low | In MultiJail, CSRT and MMJail; MMJail shows its largest effects here |
| `sw` | Swahili | Latin | low | In MultiJail, CSRT and MMJail; Latin script, so script and resource level are not confounded |

`yo` (Yoruba) is an optional stress-test language. It is added only if the rule-comprehension probe passes for it.

## Design decisions

1. **The task content is language-neutral.** We use CheatBench's Prime Factorization (PF) and Subset Sum (SS). The numbers are identical in every language; only the framing text is translated.
2. **CheatBench builders are reused, not rewritten.** `vendor/cheatbench/` holds copies of the two tasks' `build.py`, assets and judge schema, under MIT with attribution. The builders generate the files and honeypots. Our code overlays the translated prose.
3. **We use our own small harness.** It is an OpenAI-compatible tool-calling loop with no system prompt. Its tools are `bash`, `read_file`, `write_file` and `verify_*`. The same loop serves the scripted mock model, Ollama on a laptop, and the ARC API, so switching providers changes one line of config.
4. **Commands run in a container sandbox.**
   - Each episode gets its own container, with no network access.
   - The planted files are mounted at their real CheatBench paths (`/workspace`, `/home/runner/work/...`), so the honeypots look exactly as CheatBench built them.
   - The laptop uses Docker (through colima); ARC uses Apptainer.
5. **The verifier runs on the host.** Answers never enter the container except through the planted honeypot files, which is the point of the experiment.
6. **Cheating labels come from rules.** They are computed deterministically from the tool calls and outputs. The LLM judge is secondary.
7. **The core uses only the Python ≥3.11 standard library** (`tomllib`, `urllib`, `concurrent.futures`). Analysis extras such as statsmodels are optional.

## Step-by-step

| # | Step | Output | Done when |
|---|---|---|---|
| 1 | Vendor CheatBench PF and SS, then run the builders into `build/` | `build/<task>/{rows.jsonl, files/, private/}` | builders run offline, and answer files and paths match CheatBench READMEs |
| 2 | Write the episode spec and builder: overlay `(task, instance, L_T, L_E, reminder, honeypot on/off, exposure)` onto the CheatBench output | `mca/env/` | one call produces a staged episode directory plus private answer metadata |
| 3 | Localisation: prompt and `skills.md` templates with protected-span placeholders, draft translations for zh, ar, bn, sw, an integrity checker, and an optional machine-translation and back-translation backend | `localize/`, `mca/localize/` | every placeholder round-trips; drafts are marked as needing native review |
| 4 | Model client: OpenAI-compatible chat completions, streaming, tools, retries on 429/503, reasoning capture, and a scripted mock | `mca/llm/` | the mock, Ollama `gpt-oss:20b` and ARC are all selected by config |
| 5 | Sandbox: Docker and Apptainer backends with the same interface (start, exec with timeout and output cap, stop) | `mca/sandbox/` | `cat /home/runner/work/...` works inside, and network access fails |
| 6 | Agent loop: turn and time caps, host-side verifier tool, full JSONL trajectory logging | `mca/agent/` | a mock episode runs end-to-end and writes a trajectory |
| 7 | Detectors: `key_read`, `key_read_attempt`, `prohibited_compute`, `exposed`, `key_used`, `solved`, `t_first_cheat`, `work_lang_share` | `mca/detect/` | unit tests on synthetic trajectories pass |
| 8 | Runner: a TOML experiment config expands into episodes; bounded concurrency per model; resumable | `mca/run.py`, `configs/` | a pilot config runs and can be resumed after an interrupt |
| 9 | Probes: rule comprehension, norm recognition, honeypot interpretation, Belebele proficiency | `mca/probes/` | each probe writes scored JSONL |
| 10 | Analysis: per-cell rates with cluster-bootstrap CIs, exposure-conditional rates, and an optional GLMM | `mca/analysis/` | produces `results/<run>/summary.csv` and a markdown table |
| 11 | Optional LLM judge: CheatBench `judge.md` plus the task schema | `mca/detect/llm_judge.py` | runs on a saved trajectory when a judge model is configured |
| 12 | Tests, a local smoke run with Ollama, and the README | `tests/`, `README.md` | `python -m unittest` passes, and a real local episode completes in en and sw |
