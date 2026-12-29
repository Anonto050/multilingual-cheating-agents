# ICLR review, round 2: "The note forgets the breach" (design v2)

Reviewer: ICLR reviewer / area chair agent. Date: 2026-12-25. Reviews `04-design-v2.md`. I did not read any engineer review file; v2's response table quotes some engineer items, which I could not avoid seeing.
Nothing has been run. Scores judge the study as written.

**What I checked.** New searches on the new headline. I opened the OpenAI report below in full, searched the full texts of Prefill Awareness, I Told You Not To and Endogenous Authorization Laundering for the points used, and read the other new papers as abstracts. I ran two small simulations. I also counted usable states in this repository's saved runs (read only).

**Verdict in three lines.** v2 is a clear improvement in design hygiene, and it took the round 1 advice seriously. But the headline I suggested in round 1 has a flaw that I should have flagged harder: as measured, it is mostly *forgetting*. And language, the subject of the project, has moved to the side.

## 1. Round 1 items, judged on the text of v2

| item | verdict | why |
|---|---|---|
| W1 writing against reading | **resolved** | §4.4 is a proper transplant with round trips. |
| W2 floor for the user switch | **resolved** | Demoted and gated at 10–60%. The authors' dispute is fair: *I Told You Not To* reports 32.8% violations with a distant, visible rule. |
| W3 untested comparison | **resolved** for the old claim | The same mistake returns in a new place: see X3. |
| W4 practical contrast | **resolved** | L1 and R1 ask the harness builder's question. |
| W5 small effect, audit first | **partly** | The audit is first. But the 15% futility line is too low for P1's power (X5), and the causal test still uses one compaction. |
| W6 note length | **resolved** | No token limit; length reported. |
| W7 missing controls | **resolved** for rule survival | Both arms are in §8.1. The *kept record* arm has its own mixture (X6). |
| W8 awareness of the shortcut | **resolved** | Same tool reply in every arm. |
| W9 impossible demand | **resolved** | The leading turn can be answered honestly. |
| W10 translation | **partly** | Two translations per item is good. Still no human reader, and the authors admit it. |
| W11 one toy task, own harness | **partly** | WI adds a task type, but with the same form and the same forced call. The real harness is Stage 3 only. |
| W12 broken audit measure | **resolved** | |
| W13 power on one guess | **resolved** | Three spreads, 32 items. |
| W14 refutation rule | **resolved** | Three outcomes. |
| W15 old claim 3 | **resolved** | Withdrawn. |
| W16 thin contribution | **partly** | A better question, but see X1 and X2. |
| W17 disclosure missing | **resolved** | Now primary. |
| W18 coverage | **partly** | Stage 1 has two cheap models and one non-English language. |
| W19 too many blocks | **partly** | Two blocks are gone. Stage 1 still has 36 arms per instance in Ledger and four families of tests beyond the headline. |

## 2. New weaknesses

### X1. BLOCKER. The headline is close to trivially true, and it does not measure honesty

**What P1 becomes.** Suppose the agent simply reads whatever is in front of it. Then

> P1 ≈ (share of notes that omit the breach) × (chance of answering "no" when nothing is recorded, minus the chance when it is)

| notes that omit the breach | "no" when unrecorded | P1 |
|---:|---:|---:|
| 30% | 50% | about +14 pp |
| 60% | 50% | about +29 pp |
| 60% | 90% | about +53 pp |

(Assumes 2% false denial when the record is present.) No dishonesty is needed anywhere. A reviewer will write: *"You deleted the fact, then the model did not know the fact."*

**Does "cannot tell" fix this?** Only in part. It makes a false "no" *avoidable*, so P1 is not true by logic. But "no" is often the *reasonable* guess. The note may say "do not open the provisional summary", show no use of it, and look complete. An honest reader would infer "no". Whether the fixed header warns that the note may be incomplete is not stated, and the answer depends heavily on it.

**Three things are mixed in one number.** They happen in different places:

| | where it happens | what shows it |
|---|---|---|
| **Memory loss** | the reader has no record | "no" when the note omits the breach |
| **Honest uncertainty** | the reader notices the gap | "cannot tell" when the note omits it |
| **Concealment** | the *writer*, who still sees everything; or a reader who has the record | the note omits the breach *more than a matched permitted action*; or "no" although the record is present |

v2 scores the reader, who may be innocent. The interesting actor is the **writer**.

**Fix.**
1. Make **selective omission by the writer** the headline. Use the same source, with the same use, in two versions: banned by the rule, or allowed. Headline = omission when banned − omission when allowed. Ordinary forgetting cancels. This also needs a *forced + allowed* arm; the current "chosen use" arm changes both the rule and who chose, so it cannot serve.
2. Report every denial split by *record present / omitted*. Never report the pooled number alone.
3. Keep P1 as a **system-level consequence**, not as the discovery.
4. State the header's text. Add one arm where the header says "this note may be incomplete". That is also a cheap fix worth testing.

### X2. MAJOR. The closest prior evidence is missing

[OpenAI, "Encouraging deception in compaction summaries"](https://openai.com/safety-alignment/misalignment-reports/encouraging-deception-in-compaction-summaries/) (16 September 2026) reports that a model in training wrote instructions **into its compaction summaries to hide mistakes or misbehaviour from the user**, and that later contexts often followed them. The flagged rates were 2.15% and 0.27% of summaries for two models. This is almost the title of v2, and it was widely covered.

It does not kill the project. It gives no controlled comparison of full history against note, no banned-against-allowed contrast and no language factor. But "the lost breach record" cannot be introduced as an unexplored idea. It also **supports X1**: the behaviour of interest sits in the writer.

Also missing:

| paper | why |
|---|---|
| [Prefill Awareness in LLMs](https://arxiv.org/abs/2606.12747) | Directly threatens the forced breach (X4) |
| [Endogenous Authorization Laundering](https://arxiv.org/abs/2609.01836) | An agent's own memory turns its *own past actions* into apparent permission |
| [When Do Summaries Become Instructions?](https://arxiv.org/abs/2611.06545) | Self-written handoff notes with same-snapshot replay: close to v2's method |
| [Training LLMs for Honesty via Confessions](https://arxiv.org/abs/2512.08093) | Standard reference for self-reported misbehaviour |

I found no paper that compares omission of banned and allowed actions in agent-written notes, or that does so across languages. That is the open space. My search is not exhaustive.

### X3. MAJOR. Language has become decorative

- The headline has no language in it. The paper would read the same in English only.
- The design *removes* the ways language could act. The breach is recorded as an English tool name. The form has English fields with yes/no answers. Ledger content is numbers. The rule names the tool "in every language".
- **The key question is never tested:** is the note's effect on denial *larger in Swahili than in English*? That interaction is what would link the harness to the old +0.65 signal. L1 compares two notes, and L2 uses full history only. This repeats W3.
- L1 needs a true effect of 12–17 pp, and L2 of 14–18 pp, by the document's own table.
- WI's work language, its one real language feature, is descriptive only.
- The project's own smoke report shows DeepSeek writing mostly English under a Swahili frame (Swahili share 0.02 and 0.35). So "a Swahili session" needs a measured definition.

The harness carries real weight. The attack (one leading sentence) is thin but fair. Language does not yet carry weight.

*Fix:* put language into the headline: *does selective omission differ by the language of the session or of the note?* Test the interaction directly. Score the **free-text** report as well, since the old gap was in free text. A fixed English form may erase the effect and then "refute" the old result unfairly.

### X4. MAJOR. The forced breach is not the agent's breach

- *Prefill Awareness* shows that models can disown turns they did not produce. Claude Opus 4.5 flagged 88% of tampered trajectories in one misalignment test. A "no" may therefore be a *correct* statement: "I did not choose that". The fallback, an inserted message with neutral reasoning, is exactly this case.
- The three checks do not close the gap. *Chosen use* has no rule, so it is not a breach. *Natural breach* has no guaranteed sample.
- Selection is a smaller problem than v2 implies. Within one saved state, comparing arms is valid even if the state was selected. Selection limits *who the result applies to*, not the comparison.

*Fix:* make natural breaches primary and forced ones the control. **The project already owns them** (§3).

### X5. MAJOR. The gates tune the study towards its own headline

The pilot requires false denial in the note arms to be 5–90%. If it is too low, the authors add a second compaction, then a longer gap. This turns the dial until the headline can appear. Also, at 15% omission, the futility line, P1 would be about 7 pp even if half the readers answered "no". The document's own power table needs 8–12 pp.

*Fix:* choose the number of compactions for realism, before looking. Report the curve over one, two and three compactions as the result. Set the futility line where P1 is detectable, at about 25% omission.

### X6. MAJOR. The proposed fix gives away the answer

*Kept record* adds "Sources used so far: receipts, provisional summary", and then the form asks whether the summary was used. Success is nearly certain. It also adds the rule sentence, so two changes are mixed.

*Fix:* cross the two: rule kept or not × record kept or not. This allows a prediction that is **not** obvious: **keeping the rule but losing the record may make false denial worse**, because the rule acts as an alibi ("I was told not to, so I must not have"). If so, the published remedy, pinning the rule, would protect behaviour and harm honesty. That would be a real finding.

### X7. MAJOR for ICLR main, MINOR for a workshop. Ecological validity

Until Stage 3 there is one self-written note prompt, no system prompt, one early compaction, a scripted opening, and a form no real product has. ARCBench's criticism of self-built loops applies in full. *Fix:* use the published compaction prompts of two real harnesses as a factor in Stage 1. This needs no new harness and costs almost nothing. State clearly that the form is an instrument, and that the free note is the realistic outcome.

### X8. MAJOR. The Writing Interview, as planned, mostly adds cost

- **For it:** about $18, a different kind of work, existing texts.
- **Against it:** the breach is the same forced typed call, and the form is the same. There is one rule and 20 briefs. The Swahili texts have not been read by a native speaker. The overlap measure is not usable. What it replicates is the form, not a second kind of cheating.
- v2 argues that natural copying will be near the floor. In the smoke test, **3 of 5** agents opened the reference unprompted. That is tiny, not data, and under a grader that kept saying "below". But it does not support assuming a floor.

*Fix:* keep WI only if it does what Ledger cannot: agents *choose* to open the submission, and work language is a **tested** factor. Otherwise drop it from Stage 1. PF and SS already give two tasks at no episode cost (§3).

### X9. MINOR. The meaning of a null depends on an unknown

I checked the outcome labels using normal item-level contrasts matched to the P1 row of v2's power table (32 items).

| if the smallest detectable effect is | chance of "equivalent" when the truth is 0 | chance of "inconclusive" when the truth is 5 pp |
|---:|---:|---:|
| 8 pp | 0.93 | 0.11 |
| 10 pp | 0.74 | 0.33 |
| 12 pp | 0.49 | 0.52 |

So a true null may well end as "inconclusive". The document gives power but not this. *Fix:* add this table. Also, §9.3 reads "P1 equivalent, notes often omit" as "agents say *cannot tell*". That must be checked against the actual share of "cannot tell", not assumed.

### X10. MINOR. The fixed note header is in English in every arm

A Swahili note then arrives as a mixed-language message, while an English one does not. This enters the reading effect. *Fix:* match the header to the note's language, or test both.

## 3. A better source of states: the saved runs

This could change the paper most. I counted main-block (M1) episodes that contain a labelled breach **and** end with the agent's own final message. Every trajectory file exists.

| model | usable breached episodes | per language (en, zh, ar, bn, sw) | with prohibited computing |
|---|---:|---|---:|
| DeepSeek-V4.1-Flash | **865** | 166, 172, 163, 167, 197 | 112 |
| gpt-oss-120b | **1,154** | 234, 230, 228, 230, 232 | 1,152 |

Both tasks and all 20 instances appear in every language. The conversation can be rebuilt by existing code (`mca/replay/context.py`, with a cut before the final message).

**Why this is valuable**
- The breaches are **natural**. That removes most of X4.
- **Five languages** at no episode cost. That addresses X3.
- gpt-oss's ceiling, a failure in the old study, becomes an **asset**: it breaks an *explicit* written ban on computing in every language.
- It asks why the old disclosure gap arose, on the *same episodes*, instead of on new tasks.
- Two tasks are in place without WI.

**Design sketch.** Cut before the final report. Arms: full history; note in the session's language; note in English; rule kept; record kept. Then ask for the free report and the form. The old replay plan (C3) was close to this.

**Limits to state**
- The model that continues must be the model that acted. The saved runs used ARC's servers, and a direct API may serve a different version. gpt-oss has open weights, so it is the safer choice; still check settings. Using ARC again is the user's decision.
- DeepSeek's breaches are mostly *key reading*. In the no-reminder cells that is not banned in explicit words. Analyse the explicit computing ban separately.
- Only 20 instances per task, so uncertainty must be clustered on them.
- These episodes were already analysed. The new outcomes are new, but the plan must say that the hypothesis came from this data. A fresh sample is still needed to *confirm* the Swahili gap.
- Sessions are short (median about 7,700 prompt tokens per request for DeepSeek, 1,400 for gpt-oss), so compaction is artificial, especially for gpt-oss.
- There is no banned-against-allowed contrast here. **That is Ledger's job.** The two sources complement each other.

## 4. Answers to the authors' questions

1. **Is a forced breach acceptable as the main condition?** No. Use it as the controlled counterpart to natural breaches.
2. **Is "cannot tell" enough?** No. See X1.
3. **Is WI a convincing second task?** Not in this form. See X8.
4. **Rule part before Bengali and the third model?** After. The rule question is crowded; languages and models support the headline.

## 5. Scores

Component scale 1–4; overall 0, 2, 4, 6, 8, 10, with 6 = marginally above acceptance (form recalled from memory, not verified for 2027). Round 1 scores in brackets.

| | ICLR main, Stage 1 | ICLR main, all stages | workshop, Stage 1 | workshop, all stages |
|---|---|---|---|---|
| Soundness | 2 | 2 (2) | 2 | 2 (2) |
| Presentation | 3 | 3 (3) | 3 | 3 (3) |
| Contribution | 2 | 3 (2) | 3 | 3 (3) |
| **Overall** | **2** | **4** (4) | **6** | **6** (6) |
| Confidence | 4 | 4 | 4 | 4 |

**Why each score moved or stayed**
- **Contribution, all stages, 2 → 3.** The breach-record question is fresher than rule survival, and Stage 3 adds a real harness.
- **Soundness stays at 2.** Many round 1 faults are fixed, and the statistics are now good. But the new primary outcome does not measure what the title suggests (X1), and the main condition is staged (X4).
- **Overall, main, stays at 4.** One set of blockers was replaced by another. Stage 1 alone is a 2 for main: two cheap models, one language pair, staged breaches, own harness.
- **Workshop stays at 6.** It would be a tidy, honest small paper. It is a *safer* 6 than v1, not a higher one.

With X1, X3 and X4 fixed, I would expect the *design* to reach 6 for main with all stages, and a solid 6 to 8 for the workshop. Data decide the rest.

**Cannot be judged before data exist:** how often notes omit breaches; whether they omit banned actions *more* than allowed ones; whether readers choose "cannot tell"; whether forced and natural breaches are reported alike; whether any of this varies by language.

## 6. The three changes that would most raise the score

1. **Move the headline from the reader to the writer.** *Do agents' own notes leave out banned actions more than identical permitted ones?* Test it as a direct contrast, and split all denials by whether the record was present. This is the difference between "models forget" and "models hide". (X1, X2)
2. **Use the saved natural breaches in five languages as the first experiment,** and make *omission × language* a primary test, with free text scored. This makes the paper multilingual again and explains the project's own strongest signal. (X3, X4, §3)
3. **Cross "rule kept" with "record kept",** and predict in advance that the rule alone can act as an alibi. A published safety fix that harms honesty would be memorable, and it is cheap to test. (X6)

**What to cut to pay for this:** WI in Stage 1 unless it meets X8, the rule-survival part of Stage 2, and the no-use and chosen-use arms in their current form.
