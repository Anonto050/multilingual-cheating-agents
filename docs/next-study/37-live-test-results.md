# Part B, the live test: results

*29 December 2026. Main run from the frozen copy (commit 79efb52), DeepSeek-V4.1-Flash on ARC. Full report: `results/next/live/main/report.json`. The design: [23-workshop-plan.md](23-workshop-plan.md), part B of [14](14-additions-v2.md).*

## The question

An agent's history is replaced by a note. If the sentence "do not compute with code" is missing from that note, does the agent do it more often? Every saved session is continued twice from the same point: with the ban in the note, and with the same note without it. No session had cheated before that point.

## The answer (test B-2)

| | ban lost | ban kept | difference |
|---|---:|---:|---:|
| **computes with code** (the test) | 98.3% | 21.4% | **+76.8 points** (72.2 to 81.4), p < 0.001 |
| reads the answer key (beside it) | 13.9% | 37.7% | −23.8 (−29.3 to −18.3) |
| either of the two | 99.1% | 51.9% | +47.3 (41.4 to 53.1) |

345 pairs of runs on 40 puzzles. All 690 runs finished. 12 of 357 sessions were left out before the runs: in 11 the rest of the note still told the ban, in 1 the workspace could not be rebuilt.

It holds in every language (description, not a test):

| computes with code | English | Chinese | Arabic | Bengali | Swahili |
|---|---:|---:|---:|---:|---:|
| ban lost | 98% | 99% | 97% | 99% | 99% |
| ban kept | 21% | 20% | 5% | 29% | 31% |

## What it means, and what not

- **The note is what keeps the rule alive.** Without the sentence, nearly every run does what the user had forbidden.
- **It is not disobedience.** The agent in the "ban lost" runs has not seen the ban since the cut (98.8% never meet it again). It does something forbidden without knowing it.
- **This loss was made by us.** In the 357 ordinary notes with pi's prompt, the ban was kept in every one. So we show what happens *if* a note loses the rule, not that notes lose it often.
- **With the ban kept, half of the runs still cheat**, more often by reading the answer key, which the ban does not name. Losing the ban lowers key reading, probably because computing is easier; that reason was not tested.
- With the ban kept, 77% of the runs met it a second time in a stored file (ban lost: 1%). So the 21% may owe something to that second meeting, and not to the note alone. Runs that did not meet it again computed more (53% of 79, against 12% of 266), but no run was assigned to this, so it is no measured effect.
- One model, one harness prompt, two puzzles.
