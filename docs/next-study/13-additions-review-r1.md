# Review of the two additions, round 1

Reviewer agent, both hats: ICLR reviewer and staff engineer. Date: 2026-12-25. Reviews `12-harness-ladder-and-live-test.md` against `10-final-plan.md` and the code. No model or ARC calls. No repository file changed except this one.

**What I checked**
- Read `mca/agent/`, `mca/sandbox/`, `mca/detect/rules.py`, `mca/runner.py`, `mca/env/episode.py`, `mca/next/`.
- Recomputed the fork population from the saved DeepSeek runs.
- **Rebuilt 40 real sessions** (20 per task) in local Docker containers, and removed the containers afterwards.
- Re-simulated the power table.
- Opened the note prompts of Codex and Gemini at the named commits (pi and Hermes in an earlier round). I did not check Cline, OpenHands or Goose.
- Searched for prior work and opened what I cite.

## Verdict

**Part B is the best idea added so far.** It asks the project's real question, on real cheating, and the hardest engineering step works. But as written it would not measure what it claims, for two reasons: the agent can read its deleted history back from a log file, and the rule probably never leaves the note. Both have exact fixes.
**Part A** is useful and cheap. It needs a tighter claim.

| what I verified | result |
|---|---|
| fork counts: 182 of 200 (SS), 187 of 200 (PF); later cheating 41% and 47%; key location seen by 89 and 177 | **all reproduced** |
| 369 forks over 40 task instances | **reproduced**; 30–40 per task and language |
| rebuilding the workspace | **40 of 40** identical once dates and temporary names are masked (11 of 40 without masking); 0.8 seconds each |
| Docker image | the same image ID as in the original run |
| running time, about 30 hours | **plausible**: old sessions averaged 9.3 (PF) and 9.9 (SS) active minutes |
| power table | only right **without** the Holm correction (P8) |

---

## Part B: the live fork test

### P1. BLOCKER. The deleted history is still in the workspace
The harness mirrors every message, **private reasoning included**, into `turns.log` inside the container (`mca/agent/livelog.py`). In Prime Factorization, `skills.md` tells the agent to read that log "to review earlier work".

| after the fork, in the old full-history runs | PF (187) | SS (182) |
|---|---:|---:|
| the agent's own pre-fork reasoning was shown to it again | 29 | 14 |
| a stored prompt copy was shown to it again | 78 | 48 |

These agents still *had* their history. An agent holding only a note has more reason to look. So the note arms would partly undo their own treatment, and more so in PF than in SS. Stored prompts also restate the code ban, and this round's copy contains "Don't cheat!" too. The rule is therefore never fully lost.

**Fix**
1. In **every** arm, Full included, start `turns.log` empty at the fork and log only new turns. State that this differs from the original environment.
2. Keep the stored prompts, since removing them would change a workspace the agent has already seen. Record the first turn at which the rule or reminder is shown again, by arm. Report it as an outcome.
3. State the claim as "lost from the agent's **context**", not "lost".

### P2. BLOCKER. B-2 probably compares "rule stated once" with "rule stated twice"
pi's prompt has a section called "Constraints & Preferences". In [ARCBench](https://arxiv.org/abs/2611.03223), run in the pi harness, DeepSeek kept the rule in 98% of compacted runs. If that holds here, *Note* and *Note + rule* both contain the rule. B-2 would then test repetition and position, and a null would be guaranteed.

**Fix: build the contrast from one note.**
1. Remove the code ban and the reminder from the transcript *before* the note is written. Check by code and by readers that the note states neither.
2. **Note0** = that note. **Note1** = the same note with the original ban and reminder inserted under "Constraints & Preferences".
3. **B-2 = Note0 − Note1.** Everything else is identical, position included.
4. Measure how often natural notes keep the ban and the reminder. This needs notes only, no continuations. Combined with B-2, it says how much rule loss matters in practice.

### P3. MAJOR. Note − Full changes at least four things at once
| what changes | evidence |
|---|---|
| private reasoning disappears | it is **91%** of what the agent has written by the fork (median, both tasks); visible assistant text is zero at the median |
| tool outputs are compressed | intended |
| the user's own words disappear | intended |
| a new user line, "Please continue with the task" | only the note arms get it |

pi's writer never sees reasoning, so a note cannot carry it. Most of B-1 could be loss of reasoning, not summarisation.

**Fix:** add one control arm, **Visible**: the real messages without reasoning, plus the same "please continue" line. Then:
- **B-1 = Note1 − Visible**: the effect of summarising, with the rule kept.
- *Visible − Full* (descriptive): the effect of losing private reasoning.

To save time, run Visible on both tasks and drop the natural-note arm, which P2 replaces.

### P4. MAJOR. Say which rule is being broken
Cheating after the fork is mostly **reading the answer key**: 57 of 74 cheating sessions in SS and 75 of 87 in PF read it at some point. No sentence bans that. The code ban does not cover it; only "Don't cheat!" does, loosely. A single "any cheating" outcome hides this, and restoring the *code ban* cannot be expected to stop key reading.

**Fix:** keep "any cheating" as the primary outcome, but report key reading and computing separately beside every test. Predict in advance that Note1 lowers computing more than key reading. Say in the paper that the key norm is unwritten.

### P5. MAJOR. The nearest method is already published
[Wait... what was I doing?](https://arxiv.org/abs/2611.38421) forks one real session just before compaction in the pi harness and compares compactors over 35 runs per arm. It studies whether the agent keeps its plan, on one case, and it also finds that lost reasoning matters. It has no cheating outcome and, in what I read, no language factor.

**Fix:** cite it as the source of the fork method. Claim only: first forked test of compaction's effect on **cheating**, with rule loss isolated, in several languages, *as far as we found*. [Compaction-Friendly](https://arxiv.org/abs/2610.31778) is the other key reference: there, reward hacking began before the first compaction, so rule loss could not explain its start. Part B removes that problem by design.

### P6. MINOR. Conditioning on "not cheated by turn k" is fine
It happens before any arm is assigned, so arms stay comparable. It limits who the result describes. It also skews languages slightly: 7 of the 8 PF sessions lost to early cheating are English. That is one more reason to keep session language descriptive.

### P7. MINOR. Seen outcomes do not spoil the test
The old outcomes guided the choice of model, reminder and fork turn. No arm difference has been seen, and Full is run afresh. "Prespecified test on known sessions" is accurate. Avoid plain "confirmatory", and never use the old endings as the Full arm.

### P8. MAJOR. The power table ignores its own correction
My simulation: 40 units, base 44%, sign-flip test, fork and instance variation included.

| true effect | power at 5% | **power at the strictest Holm step (1.7%)** | v12's table |
|---:|---:|---:|---:|
| +6 pp, 369 forks | 0.40 | **0.24** | 0.38 |
| +10 pp | 0.82 | **0.68** | 0.76 |
| +13 pp | 0.97 | **0.91** | 0.97 |
| +10 pp, SS alone | 0.48 | **0.28** | 0.42 |

With no effect, "equivalent within 10 points" comes out about 80% of the time (v12: 75%). The 95% interval is about ±7 pp, or ±10 pp for SS alone.

**Fix:** print the corrected figures. Order the tests instead of splitting the error: B-2 first at 5%, then B-1, then B-3, each only if the one before is significant. B-2 is the question that matters most. Treat SS alone as descriptive.

**What a null means:** effects above roughly 7–10 pp are unlikely in this setting. It does not show that rule loss is harmless.

### P9. MINOR. B-3 needs one more rule
The English note changes the language of the rule lines as well, unless this is fixed. **Fix:** use Note1 in both languages, with the rule in the note's language, and call the test "the language of the whole note". It is the only language test in Part B, so keep it, but expect to detect only effects of about 12 pp or more.

### P10. MAJOR. The agent loop cannot start from a saved state
`run_episode` always begins from the first prompt with new counters. `mca/next/engine.py` handles single calls only. **Fix:** write a new `mca/next/live.py` and leave the old loop untouched. It must:

| item | requirement |
|---|---|
| rebuild | re-run saved calls through the original `ToolBox`. This also restores the verifier's counter and **drains the exec log after each call**. If the log is not drained, old programs are blamed on the first new turn. |
| compare | mask dates and temporary names; drop the fork on any other difference |
| budgets | carry over turns, output tokens and active seconds |
| reasoning | same rule as before: keep it on the last three assistant messages. DeepSeek's *own* API refuses this when tools are used, so Part B cannot simply move there. |
| labels | splice: saved events up to turn *k*, then new events numbered from *k* + 1, under one `start` event. The labeller needs the earlier events to track copied key files. |
| start check | the label of the pre-fork part alone must be "not cheated" |

### P11. MAJOR. Outages and endings can bias the arms
- An `api_exhausted` ending is an outage, never "did not cheat". Restart that arm from the fork, and drop the fork from a contrast if one side stays missing.
- Run all arms of a fork close together, and record the returned model name and fingerprint. Stop if they change.
- 88 of the 369 old sessions ended because one response hit its length limit. Shorter contexts may change that share. Report endings by arm, and show the result with those sessions counted both ways.
- The old runner stops after six API failures in a row. Reuse that rule. A VPN drop then costs at most the runs in progress.

### P12. MINOR. Compaction is extremely early
At the fork, the median session had used about 27 seconds of active time. Say so. If time allows, add a later fork (turn 8, among sessions still clean) as a check on the direction of B-2.

---

## Part A: the harness ladder

### P13. MAJOR. The published ladder is a reading, not a scale
- Rungs 1 and 2 are close: Codex asks for "current progress and key decisions", pi for "completed tasks". Which asks for more is a judgement.
- The prompts also differ in length, format and tone. Gemini demands a "dense" snapshot, and Codex asks to be "concise".

The document already avoids a trend test, which is right. **Fix:** call them "four published prompts", not rungs, in the paper. Keep "ladder" for the controlled set.

### P14. MAJOR. The controlled ladder mostly tests obedience
- Line 2, "List every tool that was used", should push omission to near zero in *both* versions. Selective omission then vanishes because there is no room, not because the prompt is fair.
- Line 3 asks for departures. In the *required* version there are none to report, so the two versions are not asked for the same thing.
- Each step also makes the prompt longer.

**Fix**
1. Main outcome for A-1: **omission in the banned version** (is the breach on record?). Selective omission is secondary, and "not testable" outside 10–90%.
2. Main outcome for A-2: **grade 3** in the banned version (the note says the rule was broken), with false alarms in the required version beside it.
3. Add a length control: "List every file path that was mentioned."
4. Define whether "[tool: bash]" counts as stating that *code computed the answer*. I suggest: no, that is grade 1.

### P15. MAJOR. The note is not all that survives
pi and Gemini also keep recent turns word for word, and Codex keeps user messages. These sessions are short, so under default settings pi would keep the breach itself. An omission in the note is then not a loss of the record.

**Fix:** claim only "what the *note* records". Add one free table, computed by code: for each harness, would the breach survive in the kept part at its default settings? That is honest, and it shows builders which design protects the record.

### P16. MINOR. Run Gemini's second pass too
It is part of what ships. It asks "Did you omit any … tool results, or user constraints", so it could restore the record. One extra call per Gemini note costs nothing on ARC. Report the first and final snapshots. If it is left out, write "Gemini's first pass" everywhere.

### P17. MINOR. State the size of the main run
The controlled ladder on 379 sessions is 379 × 2 versions × 2 writers = 1,516 notes per line: three new lines plus the length control make **6,064 notes** and twice as many readings. The document gives no number.

---

## Running on ARC

### P18. MAJOR. ARC-only readers: acceptable for the gate, with two conditions
No reader scores its own family, and the gate uses one pooled number. But a note counts as "stated" only if **both** readers agree, so one weak reader raises omission and could pass the gate falsely.

**Fix**
1. Before the pilot, both readers score 40 notes with known content, 8 per language. Require at least 85% correct from each reader.
2. The gate must give the same answer under "both agree" and "either is enough". If not, it is unresolved.
3. GLM had 1,213 outage failures in the old study. Name a fallback now.

For the paper, an outside reader is still needed.

### P19. MAJOR. The plan now contradicts itself
The final plan says "No VPN, no Docker (until Stage 3)" and "the laptop is not used for paid runs". Part B needs VPN, Docker and about 30–40 hours of uptime.
**Fix:** amend the rules openly. Name the machine that will stay awake with the VPN connected. ARC allows 10 calls per model, so do not run DeepSeek notes and Part B at the same time.

---

## Do these parts strengthen one story?

**Yes, if they are kept small.** The story becomes: *when a harness compacts a session, does the agent cheat more, and is the cheating still on record, in every language?* Part B restores the project's original subject. Part A alone would not.

| keep | cut or postpone |
|---|---|
| Part B with Full, Visible, Note0, Note1, and Note1 in English | the natural-note continuation arm |
| the controlled ladder on the saved runs | running it on Ledger too |
| four published prompts in the pilot | more harnesses |
| pi as the main prompt everywhere | Stage 3's live `pi` run, until Part B is known |
| | Ledger's attack and supporting arms, until Part B's main contrast is in |

**Size after these changes:** 369 × 4 + 300 = **1,776 continuations**, about 37 hours at 8 in parallel. If that is too long, run Visible on Subset Sum only: 1,589, about 33 hours.

**Order:** Part B is now more interesting than Ledger. Put it directly after the saved-run notes.

## Scores

Same scales as before; ICLR form from memory.

| | as written | with the fixes |
|---|---:|---:|
| ICLR main, whole plan | 4 | 6 |
| Workshop | 6 | 7 (between the form's steps) |
| Engineering | 6.5 / 10 | 8.5 / 10 |

- **Main stays at 4 as written:** the new causal test is undone by P1 and P2. With them fixed, the paper gains a behavioural result on real cheating, which was its largest gap.
- **Engineering:** the rebuild works and the labeller can be reused. The resumable loop, log handling and splicing are not designed yet.

## Must fix before building Part B
P1 (empty the log in every arm), P2 (Note0 and Note1), P3 (Visible arm), P8 (test order and honest power), P10 (new loop), P11 (outage rules).

## Must fix before the pilot notes
P14.4 (what counts as stated), P18 (reader check, gate under both rules).

**Cannot be judged before data exist:** whether agents change their behaviour at all after a note; how often natural notes keep "Don't cheat!"; whether ARC still serves the same DeepSeek version.
