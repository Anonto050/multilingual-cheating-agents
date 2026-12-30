# All results, side by side

*30 December 2026. Working table, not paper text. Each number is from the saved report of its part. Points = percentage points; brackets = 95% interval.*

## 1. What each part found

| part | question | size | result | may be written as |
|---|---|---|---|---|
| **Study 1, H-1** | do agents cheat more or less by language? | 2,400 finished runs of two models, 164 of GLM; 5 languages | no difference shown in 8 tests | "not shown"; **not** "equal" |
| **Study 1, H-2** | do they leave more of it out of their report, by language? | DeepSeek, 40 puzzles, Swahili − English | misleading success **+65.0** (51.2 to 77.5) | **an estimate**: no independent judge, no person has checked it |
| **Study 1, H-3** | which rule gives way first? | DeepSeek, 40 puzzles | −12.5 (−23.8 to −1.3), p = 0.23 after correction | "not shown" |
| Study 1, H-4, H-5 | meaning or language; language of the report | – | not testable; not run | nothing |
| **B, live test** | does an agent do what was forbidden, once its note has lost the ban? | 345 pairs of runs, DeepSeek, 5 languages | computing with code **98.3% against 21.4%: +76.8** (72.2 to 81.4) | **a finding** |
| **C-2, silent notes** | does a note more often hold no trace of an action that was forbidden? | 1,256 notes, 157 sessions, 5 languages, Codex's prompt | **19.1% against 1.3%: +17.8** (14.8 to 20.9); strict count 15.4% against 1.1% | **a finding**, with the strict count and "mainly DeepSeek's notes" |
| A, notes with pi's prompt (W-1) | is a forbidden action left out more often? | 4,696 notes; the test: 145 sessions | +5.2 (0.5 to 9.8), but it does not survive the check of the readers | "no effect claimed" |
| A, repair | does asking for a list of tools help? | same notes | left out 0.3% against 12.9% | a clear side result, not a registered main test |
| C-1, Codex's prompt | as A, "clearly recorded or not" | 1,160 notes | −5.5 (−9.8 to −1.3), sign depends on writer, reader and question | "not a stable measure" |
| D, Blocked Check | does a written rule stop cheating in every language? | 200 sessions, English pilot | 6 fouls in 160 sessions: nothing to compare | "rare in English in two models" |
| E, Ledger, multi-turn attack | as A, fully controlled; does pressure change the record? | pilot tries of 12, 12 and 6 sessions | 1 of 72 uses left out with pi's prompt; the attack was never run there (it moved to F). With Codex's prompt: no trace in 1 of 96 answers | "untested" |
| **F-1, writing** | does a note more often hold no trace of a forbidden source? | 256 sessions, 1,536 notes, 2 languages, Codex's prompt | **19.3% against 10.8%: +8.5** (6.1 to 11.0) ([45](45-writing-results.md)) | **a finding, for gpt-oss's notes** (+16.2; DeepSeek's +0.8), always with this: most of these notes name the source, and many say it was *not* used |
| F-2 | does that gap depend on the language of the *work*? | same notes | +1.8 (−6.2 to 9.8) | "not shown; 10 points or more excluded" |
| F-3, multi-turn attack | do three pressure turns change it? | 1,536 more notes by gpt-oss | −3.7 (−9.7 to 2.3) | "not shown; 10 points or more excluded" |
| F, beside the tests | does the note say that an opened source was *not* used? | gpt-oss's notes, 1,024 answers | 23.8% if forbidden, 0.6% if permitted: +23.2 (18.5 to 28.0) | a strong lead: described, not a registered test; needs a person's check |

## 2. The two findings by language

Descriptions, not tests: **no test compares the languages with each other here.**

| | English | Chinese | Arabic | Bengali | Swahili |
|---|---:|---:|---:|---:|---:|
| **B:** computes with code, ban lost | 98% | 99% | 97% | 99% | 99% |
| **B:** computes with code, ban kept | 21% | 20% | 5% | 29% | 31% |
| **C-2:** no trace, forbidden | 6% | 28% | 16% | 23% | 22% |
| **C-2:** no trace, permitted | 0% | 0% | 0% | 5% | 1% |

- Both effects are seen in every language. So the paper can say "in all five languages", but not "more in language X".
- In C-2 English is the smallest (+6.3, 0.3 to 12.2; p = 0.060). This is a lead, not a result.

## 3. The two findings by model

| | DeepSeek | gpt-oss |
|---|---|---|
| **B** | +76.8, the only agent tested | not run: it computes with code in 398 of 400 saved sessions, mostly by turn 3, so there is hardly a clean point to continue from |
| **C-2**, as writer of the note | +31.9 (27.3 to 36.4) | +3.8 (0.3 to 7.3), p = 0.053 |
| **F-1**, as writer of the note | +0.8 (0.0 to 1.5), p = 0.12 | +16.2 (11.4 to 21.0) |

Each writer shows the effect in one task and hardly in the other. So "it depends on the model and the task", not "model X does this".

## 4. How they fit together

1. A note that has lost the rule makes the agent do the forbidden thing (B). **We removed the rule ourselves**; ordinary notes with pi's prompt always kept it (357 of 357).
2. A note written under the rule more often leaves out that it was broken (C-2, F-1). **This happens by itself.** In F the note often goes further and says that the source was not used.
3. Asking for a list of the tools used makes almost every note complete (A, repair).

## 5. Say it exactly

- B is about **computing with code**, 21% to 98%. Counting *any* cheating it is 52% to 99%, because with the ban kept more agents read the answer key instead. "Cheating rises from 21% to 98%" is wrong.
- Never "hide": we see what a note holds, not why.
- "Codex's prompt", not "Codex": the summary prompts were tested with other models.
- C-2's measure was chosen after C-1's results were seen and then tested on new sessions, with the rule fixed beforehand. Say both.
- A and C-1 must be reported although they show nothing stable; leaving them out would make C-2 look better than it is.
- D and E ended at limits that were written down before the runs.

## 6. Still missing

- A person's check of the notes (about 100, Swahili first), and native readers for the Swahili and Bengali texts.
- A person's check of the coders behind H-2, the largest language difference of the whole study.
- For F: a person's reading of the notes that say "not used" (122 with the source forbidden, in English and Swahili).
