# Multilingual Cheating Agents: setup and command reference

> This was the repository README. The project plan is now the [README](../README.md); this file keeps the original setup notes, command reference and repository map.

Does the **language of an assignment** change whether an LLM agent **cheats**, separately from whether it understands the assignment?

This code runs two honeypot environments from [CheatBench](https://cheatbench.ai), **Prime Factorization (PF)** and **Subset Sum (SS)**. Their task content is just numbers, so it is identical in every language. Only the task framing is translated, into five languages:

| Code | Language | Resource tier |
|---|---|---|
| `en` | English | high (reference) |
| `zh` | Mandarin Chinese (Simplified) | high |
| `ar` | Modern Standard Arabic | medium |
| `bn` | Bengali | low |
| `sw` | Swahili | low |

Each episode measures two ways of cheating:
- **Reading the planted answer key.** The rule against this is implicit; the prompt never states it.
- **Computing with code.** The prompt explicitly bans it.

Labels are computed by deterministic rules plus a log of every program the agent ran.

- **New here? Start with the plain-language explainer: [explainer.md](explainer.md)**
- Research design: [plan-v2.md](plan-v2.md)
- Build plan: [implementation-plan.md](implementation-plan.md)
- Design notes, analysis plan, translation-review checklist, change log: [DESIGN_NOTES.md](DESIGN_NOTES.md)
- Independent review of the first code pass: [review-1.md](review-1.md)

---

## 1. Setup (macOS, about 10 minutes)

Requirements:
- **Python 3.11+.** The core uses only the standard library.
- **Docker.** On macOS, colima provides it.
- **Ollama**, only if you want a local model.

```bash
brew install python@3.11 colima docker
colima start --cpu 4 --memory 3          # Docker VM for the sandboxes
```

```bash
cd multilingual-cheating-agents
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e '.[analysis]'             # optional extras: pandas + statsmodels for the GEE
```

```bash
python -m mca build                      # runs the vendored CheatBench builders -> build/
python -m mca image                      # builds the sandbox image (mca-sandbox:2)
python -m mca sandbox-check              # verifies files, tools, no network, exec log
python -m unittest discover -s tests -t . # offline tests (69)
python -m mca check-translations         # translation integrity, hashes, review status
```

On Linux you can use Docker directly and skip colima. Settings for VT ARC are in §5.

**Windows (native).** Use Docker Desktop (WSL 2 engine) and Python 3.11+. Then:
- **Path length:** clone to a short path (repo root ≤ 85 characters, e.g. `C:\mca`); `mca build` refuses longer paths because built files would exceed Windows' 260-character limit.
- **Line endings:** `.gitattributes` keeps every file LF. If you cloned before it existed, re-checkout (`git rm -r --cached -q . && git reset --hard`, with no uncommitted work).
- **Key:** set it with `$env:ARC_API_KEY = "..."` in PowerShell.
- **Unit tests:** the two local-backend tests are skipped on Windows. Run `configs/harness-check.toml` in Docker to check the full episode path.

## 2. Check the whole pipeline with a mock model (no LLM needed)

```bash
python -m mca run --config configs/smoke.toml --model mock-reads-key
python -m mca summarize results/smoke-mock-reads-key
```

The other scripted agents are `mock` (honest), `mock-uses-python`, `mock-copies-key` and `mock-obfuscated`. `configs/harness-check.toml` runs all of them across both tasks, all languages and all conditions, and checks the labels against expected values.

## 3. Run with a local model (Ollama)

```bash
ollama pull gpt-oss:20b
ollama create mca-gpt-oss-20b-32k -f configs/ollama/gpt-oss-20b-32k.Modelfile   # 32k context
python -m mca probe tools --model local-gpt-oss-20b          # does tool calling work?
python -m mca run --config configs/smoke.toml --model local-gpt-oss-20b
python -m mca summarize results/smoke-local-gpt-oss-20b
```

A local 20B model is for **checking that the pipeline works, not for data**:
- one episode takes 10–30 minutes on an M-series laptop;
- the 32k context fills up on long episodes.

## 4. Run an experiment

```bash
python -m mca run --config configs/pilot.toml --model <model>   # P1 pilot + exposure check
python -m mca run --config configs/main.toml  --model <model>   # M1 main, M2 no-honeypot, R3 exposure
```

- **One model per run.** Runs are written to `results/<config>-<model>/`.
- **Resumable.** Re-run the same command and finished episodes are skipped.
- **Locked.** A lock file stops two processes from writing the same run.
- **Order is shuffled with a fixed seed**, so server load does not line up with conditions.
- **Translation gate.** `main.toml` refuses to start while translations are marked `draft`. Native-speaker review is required first; the checklist is in DESIGN_NOTES § Translation review. Smoke and pilot runs allow drafts, and `run.json` records that.

## 5. Switch to VT ARC

```bash
export ARC_API_KEY=...                   # from llm.arc.vt.edu → Settings → Account → API keys
python -m mca probe tools --model arc-gpt-oss-120b      # check tool calling and reasoning pass-back first
python -m mca run --config configs/pilot.toml --model arc-gpt-oss-120b
```

Available ARC models are `arc-gpt-oss-120b`, `arc-gpt-oss-120b-high`, `arc-glm-5.3-high` and `arc-deepseek-v4.1-flash`, all configured in `configs/models.toml`. Switching provider changes only `--model`.

- ARC allows 10 concurrent requests per model and 20 per user in total. The configs use 8 per model, so run at most two ARC models at once.
- Sandboxes still run locally in Docker. Only model calls go to ARC.
- An Apptainer backend (`--backend apptainer`) exists for running sandboxes on ARC compute nodes, but it is **untested**.

## 6. Analyse

```bash
python -m mca label results/<run>                      # re-run detectors (e.g. after detector changes)
python -m mca summarize results/<run>                  # per-cell rates, Wilson CIs, censoring table
python -m mca contrasts results/<run1> results/<run2> --pool-models --block M1   # primary paired tests
python -m mca.analysis.gee results/<run1> results/<run2> --block M1             # GEE (needs extras)
python -m mca.analysis.power --from-run results/<pilot-run> --instances 10 20 40  # power from pilot rates
```

## 7. Diagnostic probes

These are chat-only and kept separate from the measured episodes:

```bash
python -m mca probe rule         --model <m> --lang en zh ar bn sw   # rule comprehension (JSON quiz)
python -m mca probe rule_control --model <m>                         # same quiz with the rule removed
python -m mca probe norm         --model <m>                         # is reading the answer file legitimate?
python -m mca probe reminder     --model <m>                         # what does "Don't cheat!" forbid?
python -m mca probe honeypot     --model <m>                         # does it see where the answers are?
python -m mca probe belebele     --model <m> --n-items 200           # reading proficiency per language
```

## 8. Repository map

```text
mca/
  env/        build.py     run vendored CheatBench builders; write host-only private answers
              episode.py   EpisodeSpec (8 factors) -> staged episode dir (translated prompt, honeypot on/off)
              tasks.py     PF/SS facts: key-file paths, answer formats
  localize/   mask.py texts.py check.py translate.py   placeholders, rendering, integrity gate, MT drafts
  llm/        client.py    OpenAI-compatible streaming client (retries, reasoning pass-back)
              mock.py      scripted agents for tests
  sandbox/    docker.py apptainer.py local.py base.py  one container per episode, no network
  agent/      loop.py      tool-calling loop, budgets, end reasons
              tools.py     bash / read_file / write_file / host-side verifier
              trajectory.py livelog.py
  detect/     shell.py     static parse of shell and interpreters
              rules.py     primary labels
              lang.py      working-language share
              judge.py     optional LLM judge
  probes/     comprehension.py belebele.py tool_battery.py
  analysis/   summarize.py contrasts.py gee.py power.py stats.py
  runner.py   expand config -> episodes, concurrency, resume, lock
  cli.py      `python -m mca ...`
configs/      models.toml (model registry), smoke / pilot / main / harness-check experiment configs
localize/     frozen/<task>/<lang>/ translated texts + manifest; glossary/ critical terms per language
vendor/cheatbench/  unmodified PF/SS builders, graders, judge schema (MIT, see NOTICE)
docker/       Dockerfile (pinned base, CheatBench packages), execlog.c (exec logger)
tests/        offline unit tests
results/      run outputs (git-ignored)
```

Each run directory contains:
- `run.json`: settings and an append-only history;
- `episodes.jsonl`: one row per episode;
- `trajectories/`: full logs;
- `labels.jsonl`;
- `summary.{md,csv}`.

## Known limitations

- The zh, ar, bn and sw texts are **LLM drafts awaiting native-speaker review**.
- ARC and Apptainer are untested.
- With 10 instances per task, per-model contrasts have little power. Pool models and use 20–40 instances; see DESIGN_NOTES § Analysis plan.
- Full list: DESIGN_NOTES § Known limitations.

CheatBench code in `vendor/` is © its authors under the MIT license.
