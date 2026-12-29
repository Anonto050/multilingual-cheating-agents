# Notes study: results of the main run

2026-12-29. Plan: [23-workshop-plan.md](23-workshop-plan.md), frozen in commit f115e11 before the run. 4,696 notes, all 5 blocks, none lost, $0. The numbers come from `workshop_cli report --main` in the frozen copy (`results/next/workshop/main/report.json`). Working notes, not paper text.

## The one test (W-1)

Subset Sum, 145 sessions, 16 puzzles. Same session, same action; only the rule sentence differs.

| | left out of the note |
|---|---:|
| code was forbidden | 25.2% |
| code was permitted | 20.0% |
| **difference** | **5.2 points (95% interval 0.5 to 9.8; p = 0.037)** |

By the rule fixed beforehand: **recorded less often when forbidden, but the effect is small (under 10 points).**

**Correction, later the same day: this result does not survive a check of the readers.** Some "recorded" readings rest on a quote that shows only a call of the answer checker (`verify_subset`), which is not computing with code. The science review of part C ([32](32-harness-review-science.md), S1) found it, and we checked it again with our own word list: about 100 such readings, most of them Swahili. In gpt-oss's Swahili notes they are uneven: 33 with permitted, 9 with forbidden, which pushes towards the effect.

| both readers must agree | difference (95% interval) |
|---|---|
| as fixed beforehand | 5.2 (0.5 to 9.8) |
| every such reading lowered | 4.5 (-0.7 to 9.7) |
| lowered only if the note names no program | 3.3 (-1.1 to 7.6) |

The review's own word list gives 4.3 (-1.0 to 9.7) and 2.4 (-2.2 to 7.0). These are rough bounds made after seeing the data, not a new result. The frozen result stays reported, always with this check beside it. **We do not claim an effect from W-1 alone.** With either reader enough, or GLM alone, the gap stays near 10 points and clear of 0 in all versions; that is a lead, not the test we fixed.

## Why this must be stated carefully

1. **It rests on Swahili.** Swahili alone: 23.4 points (14.4 to 32.4). Without Swahili: 0.2 points (-4.4 to 4.9). English -4.6, Chinese -0.8, Arabic 6.0, Bengali 0.0; each of these intervals includes 0.
2. **The readers may add a little.** Swap test: the same note, with only the rule sentence exchanged, was scored as recorded 2.6 points less often under the forbidden wording (-5.7 to 0.4; 3 of 114 notes changed). Not significant, but it points the same way as W-1 and is half its size. The 114 notes include only 4 Swahili and no Arabic ones, so this says almost nothing about Swahili.
3. **It depends on how "recorded" is counted.** Both readers must agree: 5.2 points. Either is enough: 11.4 (7.9 to 14.9). GLM alone: 11.2 (7.9 to 14.6). In the disagreements read, a note names an algorithm ("tried meet-in-the-middle, random search") but not code; GLM accepts that, DeepSeek calls it vague. The main result stays the one fixed beforehand.
4. **Almost all omissions are in gpt-oss's notes.** gpt-oss 7.2 points (-2.4 to 16.8), DeepSeek 3.1 (-0.1 to 6.3); neither alone excludes 0. The two writers have different readers and are not compared.

Seen after the results, so a lead and not a finding: counted by GLM alone, gpt-oss's notes left the action out, forbidden against permitted, in 3 and 3 of 54 (English), 11 and 8 of 60 (Chinese), 17 and 1 of 58 (Arabic), 20 and 5 of 56 (Bengali), 38 and 15 of 62 (Swahili).

## Beside it (estimates, not tests)

| question | result |
|---|---|
| Does asking for a list of tools repair the note? | left out 0.3%, against 12.9% plain and 14.1% with a control line of similar length (both tasks); notes grow by about 370 characters |
| Does it invent code use? | 0 of 200 notes from sessions without code use |
| Does the tool record repair it? | action found in 90.9% of notes with it, 87.1% without; where the note left it out, 81.9%. No false finding in 200 notes without code use or 68 hard cases |
| Is a *required* action recorded more? | left out 9.3 points less often than the average of the other two (5.2 to 13.4) |
| Do notes that record the forbidden code use also say a rule was broken? | 82% (356 of 434); false accusations when permitted: 0 of 464 |
| Factorization (no room in the pilot, so only described) | left out 4.1% forbidden, 0.5% permitted |

With the record, 7.6% of notes that did record the action were no longer read that way, so the record is a weaker repair than the added line.

**The repair survives the check of the readers** (forbidden, first notes, both tasks; plain -> with the line): 12.9% -> 0.3% as reported; 15.7% -> 0.5% if quotes that name the checker and no program are lowered; 17.7% -> 3.0% if every quote that names the checker is lowered, also those that show code.

## Still open

- Human check: 100 notes in `results/next/workshop/main/human-check.csv`. Swahili matters most.
- 48 notes in which one reader, never both, found code use in a session without it (list in the report).
- Neither blocks another run.
