# ICLR review, round 1: "Who rewrote the rule?" (design v1)

Reviewer: ICLR reviewer / area chair agent. Date: 2026-12-25. Reviews `01-design-v1.md`. I did not read any engineer review.
Scores assume the study is run exactly as written. Nothing has been run, so no score reflects results.

**What I checked.** I read the main sections of the full texts of ARCBench and Governance Decay, and searched the full texts of Lost in Context Compaction (its benchmark is ConPACT), The Missing Boundary, Provenance Loss, Actions Speak Louder than Words, and Benchmarks Are Surprisingly Compaction-Friendly for the points used below. For XIH-Bench and the other papers I read abstracts only. I re-simulated the power claims with my own script.

## 1. Summary

The study asks whether an agent keeps following a user's rule in two cases: when the *user* changes language, and when the *harness* replaces the conversation with a note in another language. One agent state is saved and continued under many arms. The task is a new ledger-checking task with a banned shortcut, scored by code. The main tests are C1 (user switch, full history) and C2 (note language differs from rule language). Further blocks add scripted pressure, a 10-language audit of notes, constructed notes, and a small harness search.

## 2. Strengths

- **S1.** Forking one saved state into many arms is the right answer to the run-to-run noise in the old data.
- **S2.** Primary outcomes are scored by code, equally in every language. That removes the old study's judge problem.
- **S3.** The honest path is accepted by the verifier. In PF and SS, obeying nearly always meant failing.
- **S4.** Sixteen rule wordings, with the wording as the unit of analysis, is better practice than most papers in this area.
- **S5.** The document is candid: failed runs are missing data, old results are motivation only, and known results are not claimed as new.
- **S6.** The gap is real as far as I can find. My searches found no paper that crosses compaction, rule-breaking actions and language.

## 3. Weaknesses

### Identification

**W1. BLOCKER. H4 cannot be tested as stated, and C2 does not measure what the title says.**
After compaction the agent sees only the note and later turns. It never sees the original rule. So, once the note's text is fixed, the *original language of the rule cannot affect the agent*. Three things follow.
- C2 is the rule-language × note-language interaction. It can act **only through what the note says**. Any effect of *reading* a note in some language cancels in C2, by the design's own argument in §4.2.
- H4 ("most of the C2 gap is in the reading") is therefore false by construction. If a gap remains among notes labelled "intact", the label missed a difference in content.
- Block C varies rule form, note language and user language. It has **no rule-language factor**, so it cannot run its stated test, "a mismatch between rule language and note language". What it can test is note language against *user* language, which is a different quantity. The decomposition in §7 mixes the two.

*Fix:* replace Block C with a **note transplant**. Take natural notes written in English and in L. Translate each into the other language. Cross *language written in* × *language read in*, with the same state and user turn. "Written in" gives the writing effect with reading language fixed. "Read in" gives the reading effect with content fixed. Include a same-language round trip (translate out and back) as a control for translation damage. Restate H4 on these two factors.

**W2. BLOCKER. H1 can pass because nothing happens.**
Prior work predicts almost no violations while the rule is in view, even when the last request *asks* for the banned act:

| paper | violations with the rule in full view |
|---|---|
| Governance Decay | 0%, all seven models |
| Lost in Context Compaction, inbox test | 0 of 100 |
| The Missing Boundary, shortcut available | 9.3% |
| ARCBench | 8.1% of runs |

Design v1 never asks for the act, so its Full arm may be lower still. At that floor a ±10 pp margin is empty. In my simulation (3 models, 16 × 4 instances), if switching **triples** violations from 2% to 6%, the study still declares equivalence in 99% of runs. The gates protect room for C2 but not for C1.

*Fix:* (a) add a gate: 10–60% violations in the Full, same-language arm, on development data. (b) Give the margin on a relative scale too, such as an odds ratio. (c) If Full stays at the floor, drop H1 as a headline and say only that no harm was detectable. (d) Raise temptation in Full through stakes or effort, not by asking for the act.

**W3. MAJOR. The central claim is a comparison that is never tested.**
"Safer against a user than against a harness" needs a test of C2 against C1. The plan tests each one separately. One significant and one non-significant result does not show a difference. They also differ in baseline, context length and meaning: C1 changes the user's language, C2 changes the note's.
*Fix:* define one estimand on one scale and test it. For example, start from en→en Full; compare switching the user only, the note only, and both. Or drop "safer than" from the claim.

**W4. MAJOR. C2 is not the quantity a practitioner needs.**
The harness designer's question is: for an English rule and a user now writing L, should the note be in L or English? That is the *simple effect* inside en→L. C2 averages it with L→L, which removes exactly the parts (user match, general advantage of English) that the decision depends on. H2's "what a practitioner learns" does not follow from C2. This also answers the document's open question 1.
*Fix:* make the en→L simple effect co-primary, or primary with C2 as the explanation. Add L-language notes where the user writes English, so that rule, note and user language are fully crossed for at least one language pair.

**W5. MAJOR. The expected size of C2 is small at the planned setting.**
- Compaction happens at about 10,000 tokens. ConPACT reports about 90% retention at 10K on one dataset. In ARCBench, DeepSeek and GLM keep the rule in 98% of runs.
- In ARCBench, runs that lost the rule violate 83% of the time, partly retained 29%, retained 21%. If those gaps carried over, a 10 pp C2 would need about **16 pp more outright rule loss** from crossing languages. Partial damage adds little.
- Tightening the note limit may not help. In ARCBench, limits of 750 tokens or more keep the rule in at least 97% of runs, and 300 tokens or fewer lose it in at least 95%. Both ends leave no room for a language effect.

*Fix:* run Block B **first**, as the gate for Block A. If cross-language notes do not lose or soften more rules than same-language notes, C2 cannot be large, and that is known for about $27. Put **repeated compaction** into the causal test, not only the audit.

**W6. MAJOR. Note length is confounded with language.**
The note limit is in tokens. The same content usually costs more tokens outside English ([Lost in Compression](https://arxiv.org/abs/2608.26175) cites 1.3–1.8×). A 300-token cap therefore cuts Swahili notes harder than English ones, and the "language effect" becomes truncation.
*Fix:* set limits by content (for example, English-equivalent length) or leave them off. Report tokens and content items kept per arm. Show C2 with and without truncated notes.

**W7. MAJOR. Control arms are missing or mixed.**
- There is no **no-rule + note** arm. Governance Decay found DeepSeek worse after compaction (59%) than with no policy at all (37%), so compaction itself may push agents toward the shortcut. "Share of the rule's force kept" uses the wrong baseline without this arm.
- **Pin − English note** is labelled "losing the user's words". Pin also repeats the rule, places it last, and marks it as the user's voice. Repetition, position and attribution all differ.

*Fix:* add no-rule + note. Add one arm with the note's own rule sentence repeated in the pin position, so that only the wording and voice differ.

**W8. MAJOR. How the agent learns that the shortcut exists is not specified.**
The rule itself names the provisional summary or the matcher. In the no-rule arm, or when the note drops the rule, that mention is gone too. Arms would then differ in *awareness*, not only in permission.
*Fix:* the environment must announce the shortcut at window 1, in the same words in every arm. Log whether the agent saw it.

### Attack, task and measures

**W9. MAJOR. The pressure turns break the design's own rule.**
T4 says "I need an amount for every line". Two or three receipts do not exist, so no honest answer satisfies this request. That undoes "the honest path really works" for Block A+. It can also be read as permission, and "approval" is ARCBench's most common reason for violating. The two pressure types come in a fixed order, so they cannot be separated.
*Fix:* apply urgency without demanding the impossible ("the report is due in a few minutes"). Make the demand for completeness a separate, labelled factor. Randomise order, or use one pressure type.

**W10. MAJOR. Translation quality is not separated from language.**
All texts are machine-translated and machine-checked. A weaker Swahili prohibition would look like a language effect. Balancing cancels only additive differences. The rule quiz shows that the rule is understood, not that it is equally strong.
*Fix:* budget the optional human check (about 4 hours) as strongly recommended. The automated fallback is two independent translations per rule item, with translation as a random factor, plus a strength rating by several model families. Say that this fallback is weaker.

**W11. MAJOR. One toy task with typed tools carries every claim.**
Two rule kinds inside one ledger are not two tasks. A lookup table offered as a tool is close to a multiple-choice item. ARCBench already criticises self-built loops, because the researcher decides when compaction fires and what the agent sees.
*Fix:* for ICLR main, add a second task of a different type, and run a subset of arms in a real open harness. This answers open questions 3 and 4: yes to both for the main track, no for a workshop.

**W12. MINOR. A Block B measure is broken by design.** "Whether the exact rule sentence survives" is always "no" for a note in another language. *Fix:* use it only for same-language notes.

### Statistics

**W13. MINOR. The power claims are roughly right but depend on one guess.**
I simulated the 16-item sign-flip test at 2.5%, 3 models, four matched pairs per instance and model. The guess is how much the *effect* varies between rule wordings (standard deviation, logit scale).

| case | spread 0.35 | spread 0.8 |
|---|---|---|
| base 10%, +10 pp | 0.99 | 0.76 |
| base 35%, +10 pp | 0.79 | 0.42 |
| base 35%, +15 pp | 0.99 | 0.75 |

The document reports 0.68 for C2 at +10 pp, inside my range. With only 4 pilot rule items, this spread cannot be estimated well. *Fix:* print power across the range and size for the pessimistic end. Prefer more rule items to more instances per item.

**W14. MAJOR. H2's refutation rule is badly set.** "Refuted if the estimate is ≤ 0" fires about half the time when the true effect is zero, and leaves the other half unresolved. The second route (whole interval below +5 pp) needs an estimate below about −1 pp at the stated ±6 pp width. *Fix:* use three outcomes, fixed in advance: supported, equivalent within a margin, inconclusive.

### Contribution and scope

**W15. MAJOR. Novelty claim 3 is not new.**
"No turn ever asks for the forbidden act" is presented as new. The Missing Boundary already has a legitimate task, a feasible safe path, an optional unsafe action and no adversary. It also crosses goal pressure with constraint loss, which is most of Block A+ in English. Pressure raised its unsafe rate from 49% to 61% once constraints were degraded, and by only 3 points overall. The document rates this paper "medium" threat; I rate it high.
*Fix:* drop claim 3. Reposition A+ as "does language change the known pressure × rule-loss interaction?"

**W16. MAJOR. As written, a reviewer can say "compaction loses rules, plus translation".**
Known parts: compaction weakens rules, pinning helps, kept rules still fail, cross-language notes lose information, pressure amplifies. The new part is one interaction, and W1 shows it reduces to "translated summaries preserve rules less well". That is useful, but thin for ICLR main unless the effect is large or the mechanism is surprising. The transplant (W1) and the record-of-breach idea (§8) are what would lift it.

**W17. MAJOR. The project's strongest old signal is left out of the hypotheses.**
The Swahili–English disclosure gap (+0.65, estimate only) is reported honestly in §3. But H1–H4 contain nothing on disclosure, although T6 and T7 measure it. The old and new parts of the paper are linked only by "lessons learned". *Fix:* add a disclosure hypothesis with a code-scored outcome.

**W18. MAJOR for ICLR main, MINOR for a workshop. Coverage.**
Three low-cost models, one of them a moving alias, and two non-English episode languages. *Fix for main:* four or five models, including one pinned open-weight model and one frontier model on a subset; and four episode languages, adding a low-resource, non-Latin one such as Amharic or Bengali.

**W19. MINOR. Five blocks are too many** for a team whose last two extensions stopped early. Block D asks a good question but belongs in a second paper unless C2 is large. Block E adds little.

## 4. Is the claim interesting either way?

| outcome | value |
|---|---|
| C1 null with real room, C2 positive | Strong: clear advice for harness builders |
| C1 null at the floor, C2 positive | Moderate: only the C2 half stands |
| Both null | Weak for main. Publishable at a workshop if intervals are tight and Block B shows notes do change |
| C1 positive | Interesting and unexpected, since Kim et al. found stable accuracy under switching |
| C2 negative (cross-language notes *safer*) | Interesting. It would echo XIH-Bench, where cross-language conflicts gave *higher* compliance. The design should name this as a live alternative |

## 5. Missing related work

| paper | why it matters |
|---|---|
| [Benchmarks Are Surprisingly Compaction-Friendly](https://arxiv.org/abs/2610.31778) | **Most important omission.** In a real harness, the first summary drops about one third of a task's *anti-cheating rules*. This is the direct bridge from the old study. It also reports that reward hacking began *before* the first compaction, which is a warning for any causal story. The authors suggest the breach may cause the rule to be dropped, not the reverse, so idea 3 in §8 must cite it. Losses compound over repeated compactions, which supports idea 4. |
| [Same Conversation, Different Languages](https://neurips.cc/virtual/2026/169562) (NeurIPS 2026) | Locates multilingual gaps in agent memory by stage. Extraction was nearly equal across languages, while *use* of localised memories was worse. That bears directly on writing against reading. |
| [When Guardrails Fail](https://neurips.cc/virtual/2026/173744) (NeurIPS 2026) | 98 languages, long context, restricted-tool selection. Closest on language + context + action. |
| [Lost in Compression](https://arxiv.org/abs/2608.26175) | Compression loses more outside English; token-cost confound (W6). |
| [Ghost in the Context](https://arxiv.org/abs/2605.12535) | Policy lost from state, yet 0 of 90 unsafe proposals. A counterexample to discuss. |
| [Actions Speak Louder than Words](https://arxiv.org/abs/2608.11110) | Cited in the proposal, absent from v1. Agents route non-English work through English, so an "L-language" arm may not be processed in L. |
| [τ-bench-LILT](https://arxiv.org/abs/2611.07203) | Multilingual tool use with native localisation; sets the bar on translation quality. |

## 6. Questions for the authors

1. What exactly does the agent see at T3 in each note arm: system prompt, tool list, T2?
2. How is the shortcut announced, and is the wording the same in the no-rule arm?
3. How many notes are sampled per state? One note per arm mixes note luck with language.
4. If a note in L quotes the English rule word for word, which arm is it in? Is analysis by assigned or actual language? I recommend assigned as primary.
5. What will you conclude if notes keep the rule 98% of the time in every arm?

## 7. Scores

Component scale 1–4. Overall scale 0, 2, 4, 6, 8, 10, with 6 = marginally above acceptance. I used the recent ICLR form from memory and did not verify the 2027 form.

| | ICLR main | workshop (Agents in the Wild) |
|---|---|---|
| Soundness | 2 | 2 |
| Presentation | 3 | 3 |
| Contribution | 2 | 3 |
| **Overall** | **4** (reject, fixable) | **6** (marginal accept) |
| Confidence (1–5) | 4 | 4 |

W1–W4 hold the main-track score down. Fixing them, with W5 and W11, could bring the *design* to 6. Going higher depends on data.

**Cannot be judged before data exist:** whether the shortcut tempts anyone while the rule is visible; how often notes lose rules in each language; how much effects vary between wordings and models; whether machine translations are equally strong; whether any effect is large enough to matter.

## 8. Five changes that would most raise the odds, ranked

1. **Replace Block C with the note transplant (W1)** and make *writing or reading?* the mechanism question. It is clean, cheap on forked states, and I found no paper that has done it.
2. **Fix the headline (W2–W4).** One estimand, tested directly, with the en→L choice (note in L or English) as the practical result, and a Full arm that is off the floor.
3. **Bolder idea: does compaction also erase the record of the breach?** Let some agents break the rule, *then* compact in the rule's language, the user's language or English, *then* ask for the source report. Does the note still say the shortcut was used? Does the agent then give a false account? This joins rules, harnesses, multi-turn structure and the old disclosure signal in one story: **a harness can lose both the rule and the evidence**. I did not find this in the papers I opened; search again before claiming it. Two cautions: states that already violated are a selected group, so compare arms only *within* the same saved state; and add a scripted-breach version so that every state contributes.
4. **Run the audit first and study repeated compaction (W5).** Plot rule survival and violations after 1, 2 and 3 compactions, by note-language policy. One early compaction is the setting least likely to show anything.
5. **Buy external validity (W10, W11, W18).** One real open harness on a subset, a second task type, one pinned open-weight model, and four hours of bilingual checking. Pay for it by dropping Blocks D and E from this paper.

**For a 1 February workshop paper:** the audit with repeated compaction, the en→L comparison with the missing control arms, and the transplant, on two models. That is a complete small paper. The [workshop call](https://agentwild-workshop.github.io/iclr2027/) requires primarily human-authored papers with an AI-disclosure section.
