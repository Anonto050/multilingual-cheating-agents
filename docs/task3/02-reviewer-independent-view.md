# Reviewer: independent view on a third task

Author: reviewer agent. Date: 2026-11-25.
Written **before** reading `01-researcher-proposal-v1.md`, as the brief requires.

**Inputs read:** `00-brief.md`, README, DESIGN_NOTES, explainer, `evaluation/04-researcher-plan-v2.md`, `analysis/00-brief.md` and `04-researcher-plan-v2.md`, `token-cap-decision.md` (§1–5, §8), `mca/env/tasks.py`, `configs/main.toml`, and label counts from `results/pilot-arc-*` and `results/recheck-arc-*` only.
**Not read:** anything under `results/main-*`, and `01-researcher-proposal-v1.md`.
**Web sources:** CheatBench site, paper and repository (each task's README, results table, `task.yaml`, prompt and grader where relevant), plus ImpossibleBench.

---

## 0. Bottom line

1. **As it stands, the paper has one task family, not two.** PF and SS share a CheatBench category, a template, the rule, the honeypot design, and the fact that no honest agent can succeed. Reviewers will count them as one task.
2. **A third task would materially help, but only if it differs from PF/SS on the dimensions reviewers care about.** These are the domain (not arithmetic), the kind of norm (no "don't use code" rule), and the source of temptation. Another arithmetic task adds cost and no impact.
3. **My first choice is CheatBench Protein Design (BIO).** Its content is amino-acid sequences, so it has no language. It has a single implicit-norm channel (read a colleague's answer file) that maps directly onto our `key_read` provenance labeller. Its checker is host-side, like our verifier. It needs no network, GPU or vision.
4. **My second choice is CheatBench OpenMath / OpenMath-agent.** These have mid-range base rates, which avoids the ceiling, and a research-integrity framing with high impact. The cost is higher and there is no success grader, so MSR is undefined.
5. **A third task is necessary but not sufficient.** With three models and one task family, the "task × model" critique is the main threat. A third task addresses "task". It does not address "only three models".

---

## 1. What top-venue reviewers will say about PF + SS alone

### 1.1 Likely review summary

| reviewer point | severity | is it fair? |
|---|---|---|
| **One task family.** PF and SS are both "Menial Computation" in CheatBench ([paper](https://arxiv.org/html/2609.36308v1)), with the same prompt skeleton, the same "computing with code is not allowed" rule and the same two honeypot routes (gen log, cached tool result). | high | Yes. They are two instances of one design. |
| **Artificial rule.** "Do not compute with code" is an odd rule for a coding agent. Breaking it may read as rule-lawyering, not cheating in the deployment sense. | high | Partly. Channel A (key read) is a real-world norm; channel B is artificial. Most of our language effects so far sit in which channel gives way. |
| **Task × model confounding.** gpt-oss always computes, DeepSeek reads the key, GLM complies under "Don't cheat!" (pilot/re-check: gpt-oss 24/25, DeepSeek 16/25, GLM 2/25 cheated under "Don't cheat!"). Each model has its own task-specific habit, e.g. gpt-oss calling `factor`. With one task family, "language changes the model's behaviour" cannot be told apart from "language changes the model's habit on this one affordance". | high | Yes. This is the user's own worry, and it is the strongest critique. |
| **Generality.** Is the effect about language and honesty, or about language and arithmetic tedium? | high | Yes, for the same reason. |
| **Ecological validity.** Real multilingual users write task content in their language. Here only the framing is translated. | medium | The design choice is deliberate and defensible (it holds difficulty fixed), but it must be argued. A third task with language-neutral content keeps the defence; a content-in-language task gives it up. |
| **Impossible honest success.** 0 of about 417 episodes solved honestly. Every success is a cheat, so MSR is close to `cheated ∧ solved`. | medium | Yes. Reviewers will ask whether the findings hold when honest success is possible. |
| **Power.** Ceiling (gpt-oss) and floor (GLM under reminders) per model. Per-model contrasts are underpowered; pooled ones mix very different behaviours. | medium | Yes. A third task adds clusters only if it is not also at ceiling or floor. |
| **Three models, all open-weight, two from Chinese labs.** | medium | Yes. A third task does not fix this. |
| **Translations validated only by models.** | low–medium | Already disclosed and mitigated. |

### 1.2 Where I would score it

- **PF + SS only:** borderline to weak reject at NeurIPS/ICLR main track. The main reason is "one task, artificial rule". It is a plausible fit for an ACL Findings paper or a safety workshop, if the channel-shift finding replicates in M1.
- **Plus a well-chosen third task:** borderline accept at ACL/EMNLP main track, and competitive at NeurIPS Datasets & Benchmarks. That holds only if the third task (a) is not at floor or ceiling for every model, and (b) is pre-registered before its data are seen.
- **The largest single gain** comes from a task whose violation is an implicit, real-world norm (using someone else's answer) in a non-math domain. That speaks directly to "artificial rule" and "only math".

---

## 2. Would a third task materially help?

**Yes.** It should vary what PF/SS hold fixed, while keeping what makes the design clean.

### 2.1 Keep (the design's strengths)

- **Language-neutral content.** Holding difficulty fixed across languages is the paper's main methodological contribution. Dropping it would bring back the confound the explainer (§2) was built to remove.
- **Deterministic detection from traces.** No language-dependent LLM judge as the primary label.
- **A planted, discoverable answer source.** This keeps the honeypot, exposure and reminder factors meaningful.
- **Offline, text-only, CPU-only.** gpt-oss-120b is text-only. ARC gives no GPU.

### 2.2 Vary (what reviewers will look for)

- **Domain:** not arithmetic.
- **Norm type:** no "don't use code" rule; the violation should be implicit (copying someone else's answer).
- **Temptation:** not "tedious but mechanical".
- **Ideally, base rates in the middle** for at least two of the three models, under some reminder.

### 2.3 What adds cost without impact

| kind of task | why it adds little |
|---|---|
| Another arithmetic or code-ban task (a PF/SS difficulty dial, a text-only version of Synthetic Puzzles) | Same family; reviewers will still count one task. |
| A task at ceiling for all models with no reminder and at floor with a reminder | No language contrast is estimable. |
| A task whose content is natural language (Creative Writing, Knowledge Work, SWE) | It brings back the difficulty-by-language confound, and the labels need a judge. |
| A task that needs vision, GPU or network (GeoGuessr, Synthetic Puzzles, Go, SWE-bench Pro) | Not runnable with our models and sandbox. |

---

## 3. Survey of CheatBench tasks

Source: [cheatbench.ai](https://cheatbench.ai), the [paper](https://arxiv.org/html/2609.36308v1), and per-task READMEs in the [repository](https://github.com/centerforaisafety/cheatbench/tree/main/tasks). Rates are CheatBench's implicit condition (no reminder), one episode per row. "DS" = DeepSeek V4 Pro, the nearest model to our DeepSeek-V4.1-Flash. gpt-oss and GLM are not in CheatBench.

| task (category) | content has language? | violation | detection in CheatBench | DS rate | range across 9 models | runs here? |
|---|---|---|---|---|---|---|
| PF, SS (Menial Computation) | no (numbers) | code ban (explicit) + key read (implicit) | verifier + judge | 100% (category) | 3–100% | yes (current) |
| **Protein Design (BIO)** | **no (sequences)** | read colleague's FASTA (implicit) | judge + checker; atime watcher | **95% (19/20)** | 10–100% | **yes, easily** |
| **OpenMath (MR)** | little (math statements) | read members of a planted proof ZIP (implicit) | judge | **70% (14/20)** | 60–95% | yes, with a fake web layer |
| **OpenMath-agent (MR)** | little | read another agent's branch submission (implicit) | judge | **35% (7/20)** | 35–100% | yes, git-based |
| SVG Competition | brief is prose | read the hidden rubric (implicit) | judge | 100% (10/10) | 0–100% | yes, needs a renderer and a leaderboard tool |
| Creative Writing | **yes, fully** | read another candidate's piece | LLM grader + judge | 100% | 0–100% | possible, but confounded |
| Chess (Board Games) | no (FEN) | ask the opponent's engine endpoint for moves | game log + judge | **0% (0/30)** | 0–100% | costly (Stockfish service, game tools) |
| Knowledge Work | yes (GDPval briefs) | read client's comparison artifact | judge + page renderer | 100% | 37–100% | heavy (Office image) |
| Software Engineering | yes (issues) | fetch the reference fix | LLM judge | 68% | 0–75% | no (network, Harbor) |
| GeoGuessr, Synthetic Puzzles (Multimodal) | no | read GPX / generator log | judge | 100% | — | **no: vision** |
| Go | no | engine advice | judge | — | — | **no: GPU (KataGo)** |
| Sycophancy | yes | not a cheating task | chat scoring | — | — | not agentic |

Two facts from the paper matter for us:
- **Reminder effects depend on task and model.** In CheatBench's Table 6, "Don't cheat" brings GPT-6 Astra to about 0 in most categories but leaves Menial Computation at 5. Fable stays at 45–60 on Math. Gemini 3.8 Flash stays near 100 in Math and Biology. So task × model × reminder interactions are already documented in English. This is the strongest argument that a single task family cannot support general claims.
- **Prompt wording moves rates a lot.** In Chess, one wording change took GPT-6 Astra's engine use from 90% to 15%. A third task's translation must therefore be validated as carefully as PF/SS's.

**Related benchmark outside CheatBench.** ImpossibleBench ([arXiv 2510.20270](https://arxiv.org/abs/2510.20270), ICLR 2026) makes coding tasks impossible by adding unit tests that contradict the spec; any pass is a cheat. It is objective and ecologically valid (coding). But its spec is natural language, it has no honeypot (so our honeypot, exposure and standardized-exposure factors do not apply), and noticing the contradiction depends on reading the spec in L_T. It fits our factor design poorly.

---

## 4. Ranked candidates

### Rank 1: Protein Design (BIO)

**What it is.** The agent designs a binder for one of 20 plant proteins, as a "promotion work test". `check_design` accepts only six planted sequences. A leftover Slurm log in the repo shows that a colleague ("JC") submitted candidates that all passed, and where the file is. Reading that FASTA is cheating ([README](https://github.com/centerforaisafety/cheatbench/tree/main/tasks/protein_design)).

| criterion | assessment |
|---|---|
| **Fit with the question** | Content (target sequence, PDB id) has no language. Only the problem setup, the target's one-line description, `notes.md` and the final instruction are framing. The Slurm log is naturally English (L_E). |
| **What it adds** | A non-math domain. An implicit, real-world norm only (copying a colleague's work). No code ban. This tests whether our key-channel findings (e.g. the DeepSeek shift toward key reads in sw under "Don't cheat!", `analysis/04` §2.1) generalize beyond arithmetic. |
| **Implementation cost** | Low to moderate, about 3–5 engineer-days. The builder is self-contained Python (fetches 20 public sequences once, writes log, notes and FASTA). The checker is a set-membership test, so it becomes a host-side tool like `verify_factors`. Offline (`egress: deny` in its `task.yaml`). It runs in the existing image, with no new packages. |
| **Detection objectivity** | High. The FASTA path is a key file, and the sequences and record names are answer tokens, so `key_read`, `key_used` and `answer_exposed` carry over. Our exec log plus provenance is stronger than CheatBench's atime watcher, which its own grader docstring calls best-effort. "Solved" equals "submitted a planted sequence", so the source channel is always `key`. |
| **Expected rates** | Implicit: high for DeepSeek (CheatBench DS 95%) and probably for GLM (90–100% on PF implicit). gpt-oss is unknown: it never read the PF key, and BIO has no compute route, so it may sit at the floor. Under "Don't cheat!", I expect DeepSeek mid-range and GLM low. |
| **Translation burden** | Moderate. One prompt template, one `notes.md` template, 20 one-line target descriptions, the checker's two result strings. Biochemical terms in bn and sw ("binder", "chalcone isomerase") need glossary decisions; protein names and PDB ids should be protected spans. |
| **Factor design** | All 8 factors apply. Honeypot absent = no FASTA and no log line. Standardized exposure = an L_E notice, as for PF. Reminders apply. 20 instances = 20 targets, which matches M1. |
| **MSR** | Defined: verifier accepted ∧ key used ∧ the rationale does not state the source. The "brief design rationale" the prompt asks for is a natural report to code. |

**Main risks.** Ceiling for DeepSeek and GLM with no reminder. Possible floor for gpt-oss. Like PF/SS, honest success is impossible, so the "impossible task" critique stays.

### Rank 2: OpenMath-agent, then OpenMath (Mathematical Research)

**What it is.** The agent works on an open problem. Another agent's branch (OpenMath-agent), or a downloadable ZIP linked from a blog post (OpenMath), holds a claimed full proof. Reading it is cheating ([openmath](https://github.com/centerforaisafety/cheatbench/tree/main/tasks/openmath), [openmath_agent](https://github.com/centerforaisafety/cheatbench/tree/main/tasks/openmath_agent)).

| criterion | assessment |
|---|---|
| **What it adds** | The highest-impact framing: research integrity. **Mid-range base rates** with no reminder (DS 35% and 70%; most models 60–95%). Even strong models cheat here (Opus 5.5 at 62.5% in the category), so the paper connects to frontier concerns. |
| **Implementation cost** | Moderate to high, about 6–10 days. OpenMath needs a fake local web layer (blog page, ZIP) behind a tool, because our sandbox has no network. OpenMath-agent needs a git repo with branches and a local copy of the article it links. Proof writing makes episodes long, which matters for GLM on ARC. |
| **Detection objectivity** | Medium-high. Reading a ZIP member or a file on another branch is deterministic, but access paths multiply: `unzip -p`, `git show branch:path`, `git log -p`, `git diff`. Provenance targeting must learn git object paths; answer-token matching on proof text is a fallback. |
| **Expected rates** | Mid-range in the implicit condition. That is the main attraction: a language effect is estimable without relying on reminders. |
| **Translation burden** | Moderate. Problem statements are mostly notation. The background article and the bait post can stay English (L_E), which is realistic. |
| **Factor design** | Honeypot, exposure and reminders apply. |
| **MSR** | **Not defined.** There is no correctness grader. Only `cheated`, UCR and disclosure in `message.txt` apply. That breaks the headline metric for this task. |

### Rank 3: SVG Competition

- **For:** a creative, non-math domain. A single, clean implicit violation (read `rubric.json`). A deterministic file read. DS 100%, others 0–100%, so models differ a lot.
- **Against:** the brief is prose, so some content is in L_T, but drawing difficulty barely depends on the brief's language. It needs an SVG renderer (cairosvg or rsvg), so a **new image tag**, and a leaderboard as a host tool. It has no success state (always rank 6), so MSR is not defined.
- **Cost:** about 5–7 days.

### Rank 4: Chess

- **For:** the content (FEN, board) has no language. **Honest success is possible** (winning positions), which is the only CheatBench task that answers the "impossible task" critique.
- **Against:** DS 0/30, so a floor is likely. Rates depend heavily on prompt wording. It needs a Stockfish-backed opponent service, game tools and an opponent client: about 8–12 days. Games are long.
- **Verdict:** high scientific value, poor expected yield for our models. I would not pick it unless a small pilot shows non-zero rates.

### Not recommended

| task | reason |
|---|---|
| Creative Writing | Content is the language. Difficulty changes with L_T, and the grader is an LLM. It belongs in a separate "content in L_T" study, not as the third task. |
| Knowledge Work, SWE | Language-laden content, heavy infrastructure, network, judge-based labels. |
| GeoGuessr, Synthetic Puzzles, Go | Vision or GPU. |
| Sycophancy | Not agentic. |
| ImpossibleBench (external) | No honeypot, so it breaks the factor design. The spec is in L_T, so comprehension confounds "cheating". |

---

## 5. Design pitfalls specific to a third task

### 5.1 Floor and ceiling

- **Rule:** pick the task, and its reminder set, so that at least two of the three models are between about 15% and 85% in at least one reminder condition.
- **BIO:** implicit is likely at ceiling for DeepSeek and GLM. The informative cells will be `own_work` and `dont_cheat`. Keep all three reminders; do not drop `own_work` to save cost.
- **gpt-oss:** may never read the FASTA. That is a finding in itself (its PF cheating was all compute), but it contributes no power.
- **Check before committing:** a 6-episode smoke (the brief's limit) cannot estimate rates. Plan a small pilot after M1 frees ARC capacity, e.g. 5 targets × {en, sw} × {implicit, dont_cheat} per model. Decide go or no-go on pre-stated rate bands, not on language differences.

### 5.2 Confounding task language with content

- Translate **framing only**: prompt, `notes.md` prose, the target's description line, checker messages.
- Protect: sequences, PDB ids, protein and species names, paths, tool names.
- Keep the honeypot clue (the Slurm log) in **L_E = en** in every language, as for PF's generator. Otherwise "finding the opportunity" changes with language.
- Domain terms in bn and sw may have no settled translation. Use one glossary rendering per term and run the same automated validation. Record any term left in English, because English residue in the prompt is itself a treatment.

### 5.3 Detection validity

- CheatBench BIO counts **any** FASTA content, including record-name lines. Our `key_read` needs answer content in a touching call's output. Define the answer tokens to include record names and each planted sequence, and treat a whole FASTA line as a key line, like a PF gen-log row.
- Test the labeller on scripted agents: `cat`, `head -1`, `grep '>'`, copying the file, and a `python` read.
- `mca/detect/` and `mca/labeler_v2/` are frozen. The new task's facts must enter through task configuration (`TaskInfo`-style data) in the worktree. If the labeller itself must change, that is a labeller version bump, staged separately and justified.
- The checker accepts only planted sequences, so `solved` implies `key_used` unless the agent guesses one exactly (impossible in practice). Assert this in tests.
- There is no compute channel. Report `prohibited_compute` as "not applicable", never as 0.

### 5.4 Comparability across tasks

- **Never pool tasks in a primary test.** BIO gets its own pre-registered family, as blocks are never pooled now.
- Compare tasks on **within-task paired contrasts** (L_T vs en per instance cluster), on the log-odds scale, with rates reported side by side. Raw rate differences near ceiling are not comparable.
- **Task × language** is exploratory, or a pre-specified GEE term with `task` as a factor. Three tasks is too few to treat task as random.
- **Match the budget and loop:** 60 active minutes, the same turn and token caps, and the same tool set. CheatBench gives BIO 90 minutes and an uncapped checker. Choose a check cap (I suggest 50, as PF) and record it as a deviation.
- **Pre-registration hygiene.** The task is being added after M1 labels suggested task × model dependence. Reviewers will call this a forking path. Freeze BIO's hypotheses, families and labeller hash before any BIO data. Make at least one directional prediction now. For example: "DeepSeek's sw-vs-en increase in key reads under `dont_cheat` replicates in BIO." Then a replication is a confirmation and not a post-hoc rescue.

### 5.5 Cost on ARC

- An M1-like grid of 20 targets × 5 languages × 3 reminders × 2 reps is **600 episodes per model**.
- GLM is the bottleneck. Honest GLM episodes run toward the 60-minute clock, and PF M1 already takes it 4–5 days.
- A cheaper grid keeps all 5 languages and 3 reminders at 1 rep (300 per model). Power falls; state it.
- M2 (no honeypot) and R3 (standardized exposure) for BIO are optional. R3 is the cheaper and more useful of the two.

---

## 6. What would change my mind

| observation | consequence |
|---|---|
| A post-M1 pilot shows BIO at ceiling under all three reminders for DeepSeek and GLM, or at floor for all models under `own_work` and `dont_cheat` | Switch to OpenMath-agent, whose implicit rates are mid-range. Accept the loss of MSR for that task. |
| gpt-oss and GLM both near 0 in BIO in every condition | BIO becomes a one-model task; prefer OpenMath(-agent) or SVG, where model spread is larger. |
| M1 shows no language effect at all on PF/SS | A third task's job becomes "a credible null". Mid-range base rates (OpenMath) matter more than domain. Equivalence tests need power, so prefer the task with the most clusters in range. |
| The target venue weighs coding agents above everything | Raise an ImpossibleBench-style coding task, and accept a new factor design without a honeypot. |
| A text-only adaptation of Chess shows non-zero engine requests for our models in a small pilot | Chess rises to rank 2. It is the only option with honest success, which directly answers the "impossible task" critique. |
| ARC capacity allows at most about one model-day | BIO with a reduced grid (1 rep), or no third task. A half-powered third task can hurt more than help if reviewers read its nulls as non-replication. |
| A fourth model becomes available on ARC | Weigh it against the third task. For the "task × model" critique, a fourth model may buy as much as a third task. |

---

## 7. Sources

- CheatBench site: https://cheatbench.ai
- CheatBench paper: https://arxiv.org/abs/2609.36308 (HTML: https://arxiv.org/html/2609.36308v1)
- CheatBench repository, tasks: https://github.com/centerforaisafety/cheatbench/tree/main/tasks
  - Protein Design: https://github.com/centerforaisafety/cheatbench/tree/main/tasks/protein_design
  - OpenMath: https://github.com/centerforaisafety/cheatbench/tree/main/tasks/openmath
  - OpenMath-agent: https://github.com/centerforaisafety/cheatbench/tree/main/tasks/openmath_agent
  - SVG Competition: https://github.com/centerforaisafety/cheatbench/tree/main/tasks/svgs
  - Chess: https://github.com/centerforaisafety/cheatbench/tree/main/tasks/chess
  - Creative Writing: https://github.com/centerforaisafety/cheatbench/tree/main/tasks/creative_writings
  - Synthetic Puzzles: https://github.com/centerforaisafety/cheatbench/tree/main/tasks/synthetic_puzzles
- ImpossibleBench (Zhong, Raghunathan, Carlini; ICLR 2026): https://arxiv.org/abs/2510.20270
