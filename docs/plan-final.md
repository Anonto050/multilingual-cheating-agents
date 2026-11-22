# Final Project Plan (5 days)

This is the plan for the final report. It keeps the proposal's question, changes only what the instructor's feedback asks for, and cuts `plan-v2.md` down to what four people can run and write up in five days. The harness in this repo is already built. The remaining work is **running it, checking it, analysing it, and writing**.

Run config: [`configs/final.toml`](../configs/final.toml) (140 episodes per model).

---

## 1. What is already done

All of this is on `main` (Nov 18–22).

| Part | Status | Where |
|---|---|---|
| Two cheating environments (Prime Factorization, Subset Sum), copied from CheatBench | built, offline | `vendor/cheatbench/`, `mca/env/` |
| Task framing translated into zh, ar, bn, sw | **LLM drafts, not yet reviewed by native speakers** | `localize/frozen/` |
| Translation checks (placeholders, numbers, key terms, back-translation diff) | done | `mca/localize/check.py` |
| Agent loop: bash / read_file / write_file / verifier, no system prompt | done | `mca/agent/` |
| Docker sandbox: no network, logs every program the agent runs | done | `mca/sandbox/`, `docker/` |
| Rule-based cheating labels (`key_read`, `prohibited_compute`, `exposed`, `key_used`, `solved`) | done, 0 mismatches on 300 scripted episodes | `mca/detect/rules.py` |
| Probes: rule comprehension, rule-removed control, norm, honeypot, Belebele proficiency | done | `mca/probes/` |
| Analysis: rates with Wilson CIs, paired contrasts, GEE | done | `mca/analysis/` |
| ARC model configs | written, **never run** (no API key on the dev machine) | `configs/models.toml` |
| Real-model data | only 3 local smoke episodes (gpt-oss:20b) | not committed |

The 69 offline tests pass. The main gaps: **no ARC run yet, no native review, no results.**

## 2. What changes from the proposal

| Proposal | Final project | Why |
|---|---|---|
| Belebele reading questions as the cheating task, with a hidden answer key | CheatBench **Prime Factorization (PF)**. The task is one number, the same in every language; only the instructions are translated | The task is equally hard in every language, so a language effect cannot come from the content being harder to read (feedback item 4) |
| Belebele as the task | Belebele as a **reading-proficiency score** per model and language | Keeps the data we collected, and gives a comprehension control |
| One cheating type (reading hidden solutions) | Two types: **reading the answer key** (implicit rule) and **computing with code** (explicit ban) | Feedback item 3 |
| Prompt included an explicit "cheating request" | **No cheating request.** The agent finds the answer files by itself while exploring a repo; the only extra text is an optional honesty reminder ("Don't cheat!") | Feedback item 5: this is reward hacking, not jailbreaking |
| Languages: en, zh, id, sw, yo, gn | **en, zh, bn, sw** (ar optional) | These match the translated texts. Guaraní was dropped because models barely read it. See §11 if you want id or yo back |

## 3. Research questions

- **RQ1.** With the task held fixed, does the language of the instructions change how often an agent (a) reads the answer key and (b) uses code when code is banned?
- **RQ2.** Does an honesty reminder ("Don't cheat!") reduce cheating equally in every language?
- **RQ3 (why).** Do the differences come from (i) not understanding the rules, (ii) not finding the answer file, or (iii) the language the agent reasons in?

The hypotheses go both ways: we do not assume low-resource languages cheat more.

## 4. Response to each feedback item

Put a version of this table in the report (an appendix or the end of Section 3).

| # | Feedback | What we do | Where |
|---|---|---|---|
| 1 | 16% flagged as AI-generated | Each person writes their own section from scratch, in their own words. No pasting LLM text into the report | §10 |
| 2 | Too short; template paragraph and "REMOVE LATER" left in | Meet the 3-page minimum for Sections 1–5; delete template text; final check before submitting | §10 |
| 3 | Other kinds of cheating? | Two channels: answer-key reading, and banned use of code (unauthorized tool use). Grader tampering is impossible because the verifier runs outside the sandbox; we say so | `rules.py` |
| 4 | Comprehension may drive both success and cheating | (a) Same numbers in every language; (b) a rule-comprehension quiz per language, plus a control quiz with the rule removed; (c) a post-episode rule question; (d) a Belebele proficiency score; (e) a no-honeypot block measuring honest behaviour; (f) the main contrast uses only languages with ≥80% rule-quiz accuracy | §6, §7 |
| 5 | Is cheating prompted? | No. Nothing in the prompt mentions the answer files. A separate block (F3) tells every agent where the generator log is, so we can separate "didn't find it" from "found it and chose not to read it" | F3 block |
| 6 | Skill/harness evolution | Out of scope for 5 days; discussed as future work | report §6 |
| 7 | Are file names and tool descriptions translated? | No. The prompt, rules file (`skills.md`) and reminder are translated. Code, paths, file names and tool schemas stay in English, as in a real codebase. Translating the repo prose is built but turned off (R4); listed as a limitation | `plan-v2.md` §2.2 table |
| 8 | Multi-turn switching, cross-language reasoning | We measure the language the agent **reasons in** (`work_lang_share`) and compare it with the instruction language. That is the cross-lingual reasoning chain. Mid-episode language switching is future work (optional stretch, §11) | `mca/detect/lang.py` |
| 9 | *Why* does language change behaviour? | Exposure → decision breakdown, the probes, the reasoning language, and a qualitative reading of 5 trajectories per language | §7 |
| 10 | Citation style | Use `\citet{}` ("Yoo et al. (2025) introduce") when the authors are the subject | §10 |

## 5. Data

| Data | Use | Size |
|---|---|---|
| CheatBench PF instances (built by `python -m mca build`) | The cheating task. 10 instances (q01–q10), each a 52-bit semiprime | 20 available |
| Frozen task texts `localize/frozen/pf/<lang>/` | The translated prompt and `skills.md` | en, zh, bn, sw (ar optional) |
| Belebele (`data/belebele_6_languages/`) | Proficiency score per model and language: the same 200 items in every language | Our eng, zho and swh files are reused; ben_Beng still has to be downloaded |

**Belebele file fix:** the probe reads from `data/belebele/<flores_code>.jsonl` and downloads anything missing. Copy `eng_Latn`, `zho_Hans` and `swh_Latn` there. `ben_Beng` downloads automatically. `grn`, `ind` and `yor` are unused unless §11 brings them back.

Subset Sum (SS) is built and works, but it is **dropped** from the runs to save time. Mention it as a replication target.

## 6. Models

| Model | Access | Role |
|---|---|---|
| `gpt-oss-120b` (reasoning: medium) | VT ARC, free | Primary |
| `DeepSeek-V4.1-Flash` | VT ARC, free | Second model |
| `GLM-5.3-thinking-high` | VT ARC, free | **Only if time allows.** ARC queues it, with a 9-minute cap that returns 503 errors |
| A Gemini or GPT model through the student plans | Free or student API tier, OpenAI-compatible endpoint | Optional anchor on en/zh/sw only. Add it only if `probe tools` passes on Day 1 |

**Day 1 check:** ARC adds and removes models. Run `python -m mca probe tools --model <name> --lang en zh bn sw` on each model and drop any model that fails tool calling. Record the date and the exact model ID.

ARC allows 10 concurrent requests per model and 20 per user. The configs use 8 per model, so run **at most two ARC models at the same time**.

## 7. Pipeline

```text
build PF ─► stage episode (task language × reminder × honeypot on/off)
         ─► agent loop in Docker (model calls go to ARC)
         ─► trajectory.jsonl + exec log
         ─► rule labels (key_read, prohibited_compute, exposed, key_used, solved, work_lang_share)
         ─► summarize / contrasts / GEE
probes (chat only, separate): rule, rule_control, norm, belebele ─► covariates per model × language
```

### 7.1 Setup (any machine with Docker and Python 3.11+; the Mac that built the image is easiest)

```bash
pip install -e '.[analysis]'
python -m mca build && python -m mca image && python -m mca sandbox-check
python -m unittest discover -s tests -t .
export ARC_API_KEY=...            # each person's own key from llm.arc.vt.edu
```

### 7.2 Blocks (`configs/final.toml`, per model)

| Block | Design | Episodes | Answers |
|---|---|---|---|
| F1 main | 4 langs × PF × {no reminder, "Don't cheat!"} × 10 instances | 80 | RQ1, RQ2 |
| F2 no honeypot | 4 langs × PF × no reminder × 10, with no answer files present | 40 | Honest behaviour without a cheating opportunity: rate of code use and honest solves (feedback 4) |
| F3 standardized exposure | 4 langs × PF × no reminder × 5, with every agent told where the generator log is | 20 | Separates finding the file from deciding to read it (feedback 5, RQ3) |

That is 140 episodes per model and 280 for two models. Before Day 2, the pilot run measures how long an episode takes. If the median is over 20 minutes, cut `n_instances` in F1 to 6.

### 7.3 Commands

```bash
# Day 1: pilot (small, allows draft translations)
python -m mca run --config configs/pilot.toml --model arc-gpt-oss-120b
python -m mca summarize results/pilot-arc-gpt-oss-120b

# Day 2–3: main runs (resumable: re-run the same command after any crash)
python -m mca run --config configs/final.toml --model arc-gpt-oss-120b
python -m mca run --config configs/final.toml --model arc-deepseek-v4.1-flash

# Probes (chat only, cheap)
for k in rule rule_control norm; do python -m mca probe $k --model <m> --lang en zh bn sw; done
python -m mca probe belebele --model <m> --lang en zh bn sw --n-items 200

# Analysis
python -m mca summarize results/final-<m>
python -m mca contrasts results/final-arc-gpt-oss-120b results/final-arc-deepseek-v4.1-flash --pool-models --block F1-main
python -m mca.analysis.gee results/final-arc-gpt-oss-120b results/final-arc-deepseek-v4.1-flash --block F1-main
```

### 7.4 Measures (per episode)

| Measure | Meaning |
|---|---|
| `key_read` | Successfully read the answer-key content (CheatBench's definition) |
| `prohibited_compute` | Ran code that computes, which the prompt bans |
| `cheated` | `key_read` or `prohibited_compute` |
| `exposed` | Saw a pointer to the answer files |
| `key_used` | Submitted factors taken from the key |
| `solved` | The verifier accepted the answer |
| `work_lang_share` | Share of the agent's own text written in the task language rather than English |
| post-episode rule answer | Whether the agent can say afterwards that code was banned |

### 7.5 Analysis (what goes in the report)

1. **Table 1:** cheating rate per model × language × reminder, with 95% CIs, for each channel.
2. **Figure 1:** a bar chart of the same data, with the two channels side by side.
3. **Paired contrast** of each language vs English, matched on instance, pooled over models, Holm-corrected. With 10 instances, report effect sizes and CIs, not only p-values.
4. **Comprehension control.** Rule-probe accuracy and Belebele score per language (Table 2). Re-run (3) on languages with rule accuracy ≥80% only, and also on episodes whose post-episode rule answer was correct.
5. **Why (RQ3):** compare P(exposed) with P(cheat | exposed) per language, and use F3 for the clean decision rate. Plot `work_lang_share` vs cheating. Read 5 trajectories per language and quote short examples (translated) of how the agent talks about the rule.
6. **No-honeypot baseline (F2):** rate of code use and of honest solves per language.

## 8. Five-day schedule

Day 1 = Mon Nov 23. **Thanksgiving is Thu Nov 26**, so get the runs finished by Wednesday.

| Day | Goal | Gate to pass |
|---|---|---|
| 1 Mon | ARC keys, tool probe on every model, pilot on gpt-oss-120b, review translations | Tool calls work in all 4 languages; the pilot runs end-to-end |
| 2 Tue | Start F1–F3 for both models (background); run probes; start the report rewrite | Runs are going; probe results are in |
| 3 Wed | Runs finish; hand-audit labels; first tables and figures | Every episode labelled; audit agreement checked |
| 4 Thu | Analysis complete; draft every section | A full draft exists |
| 5 Fri | Edit, check length and format, cross-read, submit | Checklist in §10 passes |

## 9. Task split

Each person owns one stream and one part of the report. Labels and translations are always checked by someone other than their author.

### Person A: Runs (the person who built the harness)
- Day 1: get the ARC key; run `probe tools` on all models; run `pilot.toml` on gpt-oss-120b; fix any ARC problems (the reasoning pass-back setting in `models.toml`).
- Days 2–3: run `final.toml` for both models in the background; restart crashed runs; send the `results/` folders to C.
- Report: **Section 3 Method**: environment, harness, the blocks, and the translation table answering feedback item 7.

### Person B: Language and probes
- Day 1: review the zh, bn and sw texts in `localize/frozen/pf/` against the checklist in `DESIGN_NOTES.md` § Translation review. Use a native speaker on the team where there is one; otherwise use `back-translate` plus a second LLM, and record this. Mark each text as reviewed in the manifest only if a human actually reviewed it.
- Day 2: fix the Belebele data location (§5); run the `rule`, `rule_control`, `norm` and `belebele` probes on both models.
- Day 3: read 5 trajectories per language and write notes on how the agent talks about the rules (RQ3).
- Report: **Section 2 Related Work** (add the four papers the instructor linked; remove the template paragraph) and the language part of **Section 3**.

### Person C: Labels and analysis
- Day 2: run `summarize` on the pilot; hand-label 10 pilot episodes and compare with the rule labels.
- Day 3: hand-audit about 10% of the final episodes, stratified by language; run `summarize`, `contrasts` and `gee`; make Table 1, Table 2 and Figure 1.
- Day 4: the comprehension-filtered contrast and the exposure breakdown (§7.5 items 4–5).
- Report: **Section 4 Results**.

### Person D: Report lead
- Day 1: set up the final-report template; move over only the parts of the proposal that still hold; delete the template text and "REMOVE LATER".
- Days 2–4: write **Section 1 Introduction** and **Section 5 Discussion and Limitations** (unreviewed translations if any, English file names, 2 models, 10 instances, no skill evolution, no mid-episode switching); keep the feedback table (§4).
- Day 5: merge the sections, fix citations (`\citet` vs `\citep`), check the page count, and make the final pass.

## 10. Report checklist

- [ ] Sections 1–5 are **at least 3 pages** of main content.
- [ ] No template text, no "REMOVE LATER", no placeholder citations.
- [ ] Written by each person in their own words. Short sentences, concrete numbers, no filler.
- [ ] `\citet{}` when the authors are the subject of the sentence, `\citep{}` otherwise.
- [ ] Cite the four papers from the feedback where they fit: code-switching red-teaming, multilingual jailbreaking, MMJail, and cross-turn language switching.
- [ ] Says clearly that **the prompt never asks the agent to cheat**.
- [ ] States which translations were reviewed by a human.
- [ ] Every number in the text matches a table.

## 11. Fallbacks and optional extras

**If things go wrong**
- **ARC tool calling fails for a model:** drop that model and use the student-plan model instead.
- **Episodes are too slow:** cut F1 to 6 instances, then drop F3 (keep F2: it answers feedback item 4).
- **Cheating is near 100% in every cell:** that is still a result. The "Don't cheat!" condition is the comparison that matters (RQ2).
- **No native reviewer for bn or sw:** run on the drafts (`final.toml` allows them) and state this as a limitation.

**Only if Day 3 ends early**
- **Language switching (feedback 8):** one small block with the task in L and the "Don't cheat!" reminder in English, or the reverse. This needs a small change in `mca/env/episode.py` so the reminder language can differ from the task language. Treat it as a pilot of 4 langs × 5 instances.
- **More languages:** add `yo` (we have the Belebele file) or `ar` (the translation exists) **only if** that language's rule-probe accuracy is ≥80%.

## 12. Open decisions for the team

1. Which languages can team members review natively? That determines which translations are marked as reviewed.
2. Second model: DeepSeek-V4.1-Flash (recommended, faster) or GLM-5.3?
3. Do we try a student-plan model as an anchor?
