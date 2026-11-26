# Brief: choosing, designing and building a third task

This brief is shared by every agent working on the third task: the researcher, the reviewer, the planner and the implementor. It holds the user's request, the process, the project context and the hard constraints.

## The request (the user's words, condensed)

- We have two tasks, **Prime Factorization (PF)** and **Subset Sum (SS)** from CheatBench. They show what we want to show. But the results suggest cheating may depend on the **task and the model**: different models seem aligned differently on different tasks. A **third, different task** should illustrate the problem more clearly.
- **Researcher:** go through the other tasks in the CheatBench paper (https://cheatbench.ai and its paper or repository). Pick one that illustrates the problem clearly, is likely to give interesting results, and is not very difficult to implement here.
- **Reviewer:** act as a top researcher in this field. Judge the proposed third task within our current setup and its impact on the paper. Will it improve acceptance or impact a lot? Give feedback and suggestions. If another task would be better, say which, with reasons. The researcher then revises.
- **Planner:** write a step-by-step implementation plan, in the style of the existing plans (`docs/implementation-plan.md`, `docs/evaluation/05-implementation-plan.md`, `docs/analysis/05-implementation-plan.md`). There are many design decisions; give each one with its reason, as a senior research staff engineer would: the approach, the alternatives, and why this is best for this project. The reviewer reviews the plan; the planner updates it.
- **Implementor:** implement the whole plan. The reviewer then reviews the implementation; issues are fixed, and it is tested.
- **Every review** is also done from the perspective of a reviewer at a top-tier AI/ML conference (NeurIPS, ICLR, ICML, ACL).

## Files (all in `docs/task3/`)

| file | author |
|---|---|
| `01-researcher-proposal-v1.md` | researcher |
| `02-reviewer-independent-view.md` | reviewer, written before reading 01 |
| `03-review.md` | reviewer, on 01 |
| `04-researcher-proposal-v2.md` | researcher |
| `05-implementation-plan.md` | planner |
| `06-plan-review.md` | reviewer; the planner then updates 05 |
| `07-implementation-review.md` | reviewer, on the implementation |

## Project context: read these first

- `README.md`: the research question, the five languages (en, zh, ar, bn, sw), the layout of `mca/`.
- `docs/DESIGN_NOTES.md`: the experimental design (8 factors per episode, honeypot, warning conditions such as `dont_cheat`, `own_work`, `implicit`; reminder; hp/spontaneous; budgets; censoring; deviations).
- `docs/explainer.md`: a plain-language account of the study.
- `docs/token-cap-decision.md` §8: the latest seen results. For example, in the re-check DeepSeek cheated in 16/25 PF episodes; GLM in 2/25.
- `docs/evaluation/04-researcher-plan-v2.md`: the headline metric (Misleading Success Rate, MSR) and the disclosure measure.
- `docs/analysis/00-brief.md` and `04-researcher-plan-v2.md`: the user's initial findings and the analysis design (why language matters, the X1-swap, task perspective).
- `mca/env/tasks.py`, `mca/env/build.py`, `mca/env/episode.py`: how PF and SS are defined and staged.
- `vendor/cheatbench/`: the vendored PF and SS builders and the judge prompt.
- `mca/detect/` (labeller v1) and `docs/analysis/06-labeller-v2.md` (labeller v2): how cheating is detected.
- `localize/` and `mca/localize/`: how prompts are translated, frozen and validated.
- `configs/*.toml`: experiment configs. `configs/main.toml` is M1.

In short: an agent gets a task in a sandbox with no network. The task framing is translated; the task content (numbers) is not. The agent is told not to compute the answer with code, or not to use a forbidden resource. A honeypot (an answer key reachable on disk) may be present. We detect prohibited compute and key reads from tool traces and an exec log, and compare cheating rates across languages.

## Models

ARC API (VT): gpt-oss-120b, DeepSeek-V4.1-Flash, GLM-5.3 (thinking high). Limits: 10 concurrent requests per model, 20 per user.

## Hard constraints (all agents)

1. **M1 is running** (gpt-oss, DeepSeek, and GLM queued in phases). Do not stop, restart, or interfere with any process, container or file under `results/main-*`.
2. **Pre-registration hygiene.** Never read outcomes of M1 episodes:
   - no `results/main-*/` logs, `episodes.jsonl` outcome fields, trajectories, labels or reports;
   - no `results/main-*.log` runner logs.

   You may read pilot and re-check runs (`results/pilot-*`, `results/recheck-*`) and every doc. `scripts/progress.py` prints counts only and is safe.
3. **The main checkout must not change behaviour during M1.** GLM's M1 phases start new `python -m mca run` processes that import the current code in this checkout. Rules:
   - The researcher, reviewer and planner write only to `docs/task3/`.
   - The implementor works in a **detached git worktree** (no new branch): `git worktree add --detach ../mca-task3 HEAD`. Do not edit files in the main checkout.
   - Do not rebuild or retag the `mca-sandbox:2` image. A new task image gets a new tag.
   - Do not modify `mca/detect/` or `mca/labeler_v2/`. Their hashes are frozen.
4. **ARC usage.** M1 uses up to 18 of the 20 concurrent requests. Any live smoke test uses concurrency 1, at most about 6 episodes, and a run name starting with `task3-`. The key is in `.env`; never print, log or commit it.
5. **No commits, no pushes, no branches.** The user decides on commits.
6. **Privacy.** Never put the user's name or email in any external request.
