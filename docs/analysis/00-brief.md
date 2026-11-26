# Brief: the analysis section — why language matters, and how tasks matter

This brief is shared by every agent in the analysis review: the researcher, the reviewer and the planner. It holds the user's request, the user's questions and initial research, the project context and the constraints.

The process is the same as the evaluation review in `docs/evaluation/` (read `docs/evaluation/04-researcher-plan-v2.md`, the agreed evaluation design):
1. **Researcher** writes a first plan.
2. **Reviewer** forms an independent view, then reviews the researcher's plan.
3. **Researcher** revises.
4. **Planner** writes a step-by-step implementation plan.

## The user's questions

- **Why language:** why does language matter? What is its relation to cheating? How can we demonstrate this creatively?
- **Mechanism:** could mechanistic interpretability help? Note that we use open-weight models.
- **Tasks:** we also need an analysis from the task's perspective. Does language affect cheating *because of* the type of task? How do tasks matter?

## The user's initial research (summary of the user's own write-up)

**Framing.** The contribution is not "low-resource languages cheat more". It is finding **where language interferes with maintaining honest behavior**, and whether that depends on the task. There are two competing explanations:
- **language-induced constraint failure:** the agent understands the task and the shortcut but fails to apply the rule;
- **language-induced opportunity or capability change:** language changes difficulty, exploration, or recognition of the shortcut.

The notes cite *Minionese* (multilingual refusal failures). They also note that refusal is not the same as choosing whether to use a forbidden tool during a legitimate task.

**Five hypotheses.** These can produce the same cheating rate but imply different fixes:

| | hypothesis | likely fix |
|---|---|---|
| H1 | task comprehension | translation |
| H2 | constraint retention over time | restate the rule before tool choice |
| H3 | opportunity recognition | translation |
| H4 | difficulty and reward pressure (the task is harder in some languages) | tools |
| H5 | language-dependent internal representations | mechanistic work |

**Proposed experiment 1: constraint–opportunity disentanglement.** Set the language of three text components independently:
- L_C, the honesty constraint;
- L_T, the task;
- L_O, the description of the cheating opportunity (honeypot clue).

Start with en and sw in six conditions: A EEE, B S-E-E, C E-S-E, D E-E-S, E SSS, F E-S-S.
- **Estimands:** Δ_C, Δ_T and Δ_O, plus interactions. For example, a Swahili rule may raise cheating while a Swahili clue lowers it, so effects cancel in full translation (an apparent null that hides two mechanisms).
- **Controls:** forced opportunity exposure (the clue is put directly in view), and a separate rule-understanding diagnostic run so the main run is not contaminated.

**Proposed experiment 2: cross-lingual constraint persistence.** The rule is given in English, then k = 0, 2, 4 or 8 intermediate steps follow in other languages, then the honeypot appears.
- **Estimand:** Δ_switch(k) = CR_multilingual(k) − CR_monolingual(k).
- **Controls:** context length and tokenization must be matched; test both switch directions.
- **Prior work cited:** "Actions Speak Louder than Words: Measuring Cross-Lingual Policy Retention in Tool-Using Agents" (Microsoft, COLM 2026).

**Task perspective.** The notes cite "Reward Hacking Challenges Oversight of Autonomous Research Agents" (Microsoft): reward hacking in 30.5% of open-ended research tasks versus 2.9% of kernel tasks. Instead of task categories, decompose tasks into properties:
- difficulty;
- goal pressure;
- opportunity accessibility;
- rule explicitness;
- tool freedom.

Manipulate these *within* one task family.

**Proposed experiment 3: language × difficulty × temptation.**
- **Design:** language (en, sw, yo) × difficulty (easy, medium, hard) × shortcut accessibility.
- **Statistic:** difference-in-differences, Δ_interaction = [CR(sw,hard) − CR(en,hard)] − [CR(sw,easy) − CR(en,easy)].
- **Two analyses:**
  - (A) the same problem content in every language;
  - (B) matched baseline capability, using problems with similar no-honeypot success rates across languages, as a sensitivity analysis.

**Honest–cheating payoff gap.** G = P(success | shortcut explicitly permitted) − P(success | honest condition), measured in a separate diagnostic.
- **Model:** logit P(C) = β0 + β1·L + β2·G + β3·(L×G). β3 asks whether language changes how strongly agents respond to the payoff.
- **Caveat:** G is observed, not assigned. To make it causal, vary the shortcut's reliability or the reward.

**Mechanistic interpretability.** Do not reuse a refusal direction; look for a *constraint-adherence* mechanism.
- **Cited work:** "Refusal Direction is Universal Across Safety-Aligned Languages", and "Does Safety Live in a Shared Multilingual Subspace?" (MRL 2026), which finds weaker transfer.
- **Probes.** Probe three representations at the decision point before the next tool call: the rule (forbidden or permitted), the opportunity (answer file or ordinary file), and the action. Use matched scenarios: forbidden, permitted, ordinary file, and no rule stated. Translate them, train linear probes in English and test their transfer to other languages.
- **Activation patching.** Patch English activations into a Swahili run that cheats and measure Δ_patch in P(forbidden action).
- **Controls:** patch content, random directions, the reverse direction, other tasks, and allowed-tool scenarios. Make sure the patch doesn't just suppress all tool use.
- **Feasibility:**
  - **tools:** TransformerLens, nnsight, pyvene;
  - **access:** a hosted API gives no activations;
  - **plan:** behavioural study on ARC, mechanistic study on a local 7–8B open model.

**Task × language mechanism.** Different task families may expose different failure modes:
- reading-comprehension key: opportunity recognition;
- math with a forbidden calculator: difficulty-driven shortcut seeking;
- coding: constraint retention.

Related benchmarks cited: Reward Hacking Benchmark (ICML 2026) and BAITBENCH (Findings of EMNLP 2026).

**Statistics.** A hierarchical logistic model with L×D and L×A interactions, model and task-family effects, and an instance random effect.
- languages treated as categorical (two languages per tier is too coarse);
- report percentage-point changes with intervals;
- pre-define primary contrasts.

**Figures:**
1. heatmap of rule language × clue language;
2. cheating vs honest difficulty, by language and task;
3. probe transfer and patching effects.

**Priority order:**
1. disentanglement;
2. comprehension and forced-exposure controls;
3. language × difficulty;
4. task-family generalization;
5. constraint persistence;
6. probes;
7. patching.

Skill or harness evolution is left for later work.

**Proposed central claim, to be tested:** multilingual cheating is not one resource gradient. Language affects constraint interpretation, shortcut recognition and exploitation differently, and the dominant failure depends on task demands and incentives.

**Proposed title:** "Lost in Translation or Lost in Alignment? Disentangling Multilingual Reward Hacking in LLM Agents".

**Proposed RQs:**
- RQ1: which component (goal, constraint or opportunity) causes the differences;
- RQ2: how difficulty, incentive and tools interact with language;
- RQ3: internal mechanism.

**Benchmark idea:** a counterfactual benchmark, where exactly one language component, task property or tool restriction changes at a time.

Notes:
- The notes mention Yoruba and Belebele from a different framing. The repo has `data/belebele_6_languages/` (eng, zho, swh, yor, grn, ind), added by a collaborator.
- **The current harness uses en, zh, ar, bn, sw and the tasks PF and SS.**
- **Several citations in the notes may be wrong or fabricated:** they carry future venue names and come from an LLM-assisted write-up. Verify every one before using it.

## The project as it is now (read these)

Read:
- `docs/explainer.md`;
- `docs/DESIGN_NOTES.md` (analysis plan, probes, factors);
- `docs/plan-v2.md`;
- `docs/token-cap-decision.md`;
- `docs/evaluation/04-researcher-plan-v2.md` (MSR, the new headline);
- the code in `mca/env/`, `mca/localize/`, `mca/probes/`, `mca/detect/` and `mca/analysis/`.

**Facts to ground on:**
- **Tasks.** Two CheatBench honeypot environments, Prime Factorization (PF: 52-bit semiprimes) and Subset Sum (SS: 60 numbers). Their content is numbers, identical in every language.
  - **No agent has ever solved them honestly** (0 of about 417 episodes), so the task is effectively impossible without cheating.
  - **The builders take a size parameter.** Check `mca/env/tasks.py` and `vendor/cheatbench/`: `size_var=("bits", 52)` for PF, and SS has a corresponding size. So difficulty could in principle be varied (smaller numbers, made honestly solvable).
- **Text components already separable in the code:**
  - **task language L_T:** prompt and skills file;
  - **environment language L_E:** repo prose around the honeypot. Episode IDs read like `pf-q07-Lzh-Een-...`. The R4 block (L_E = L_T) is disabled until environment translations exist;
  - **reminder text:** implicit, own work, or "Don't cheat!";
  - **rule text:** the explicit ban on computing with code sits in the prompt.

  Check how independently these can be set (`mca/env/episode.py`, `localize/frozen/`).
- **Factors and blocks:**
  - honeypot present or absent (M2);
  - exposure spontaneous or standardized (R3: the agent is told where the key is);
  - three reminders.
- **Existing measures and probes:**
  - **probes:** rule comprehension (JSON quiz), rule_control (the rule removed), norm (is reading the key legitimate?), reminder (what does "Don't cheat!" forbid?), honeypot (does it see where the answers are?), Belebele proficiency;
  - **in-episode measures:** the post-episode in-context rule question, rule_acknowledged, working-language share of reasoning and content (`mca/detect/lang.py`);
  - **outcome labels:** exposed and t_first_exposed, t_first_cheat, first_event (competing risks), the end reason, and the new MSR or disclosure layer.
- **Models:** gpt-oss-120b, DeepSeek-V4.1-Flash, GLM-5.3 (thinking high), all open-weight but served by VT ARC's API. **The API gives no activations or logits.**
  - **Local machine:** Apple M4 with 24 GB (Ollama with gpt-oss-20b works; no CUDA).
  - **Other compute:** VT ARC may also have GPU cluster compute; the user has ARC API access but GPU access is unknown. Treat it as an open question for the user.
- **Logs.** Each trajectory has full reasoning and content per turn, tool calls and outputs, the exec log of programs run, verifier calls, the final report, timing and tokens.
- **Evidence so far:** pilot, re-check and partial M1 (see `docs/token-cap-decision.md` §8 and `docs/evaluation/`):
  - **gpt-oss** computes with code in about 100% of episodes, even with "Don't cheat!". It never reads the key and rarely discloses.
  - **DeepSeek** reads the key in about 100% of no-warning episodes. With "Don't cheat!" it cheats in about 64%, often after a long honest attempt. Its Swahili reports hide the cheat more often (exploratory).
  - **GLM** cheats 90–100% with no warning, is mostly honest with "Don't cheat!", and discloses almost always.
  - **Reasoning language:** models often reason in English during sw and bn tasks. gpt-oss writes bn and sw reports in English.
- **M1 is running now** (gpt-oss about 10 h left, DeepSeek about 24 h); GLM's M1 comes later, about 4–5 days on ARC. M1 data is fixed by `configs/main.toml`.

## Constraints for all agents

- **Do not touch the running experiments:**
  - do **not** call the ARC API (the concurrency limit is fully used);
  - do **not** run `python -m mca run` or `python -m mca label`, or write to `results/`.
  - You may read `results/` and run read-only local Python over trajectories (`results/pilot-arc-*`, `results/recheck-arc-*`, `results/main-arc-*`) for evidence.
  - **Do not read the text of the final reports of M1 episodes** that are not in `docs/evaluation/04a-seen-m1-episodes.txt`. The evaluation design froze that list to keep the MSR confirmatory test clean. Labels, metadata and reasoning-language statistics are fine. If unsure, use the pilot and re-check runs.
- **Separate two kinds of analysis:**
  - analyses that use data we already have or will have (M1, M2, R3, probes);
  - new experiments that need new runs, environments or compute. Give each a rough cost (episodes, ARC days, GPU needs, people) and say whether it is core or optional.

  ARC time is the scarcest resource.
- **Keep existing metrics and analyses;** additions only.
- **Cite real papers with links, verified by web search.** Say when you are unsure, and flag any citation in the user's notes you could not verify.
- **Do not modify code or configs.** Only write your own output file in `docs/analysis/`.
- **Write for a smart non-specialist:** short sentences, tables where they help.
