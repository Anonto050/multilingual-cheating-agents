# Implementation notes: decisions and reasons

Companion to [10-final-plan.md](10-final-plan.md). Status, 2026-12-25: **step 0A and the live fork test are built and tested offline. No real model has been called.** What to run next: [17-next-steps.md](17-next-steps.md).

## What is built

| plan step | files | state |
|---|---|---|
| 1. calls, caps, storage | `mca/next/providers.py`, `engine.py`, `configs/next-models.toml` | done |
| 2. saved sessions, one-sentence edit, transcript | `mca/next/saved.py`, `transcript.py`, `localize/next/saved.toml` | done |
| 3. note writer, readers | `mca/next/note.py`, `readers.py`, `prompts/` | done |
| 4. pilot runner and blind report | `mca/next/pilot.py`, `__main__.py`, `mock.py` | done, not run |
| Live fork test ([14](14-additions-v2.md), Part B) | `mca/next/live.py`, `live_stats.py`, `live_cli.py`, `localize/next/live.toml` | done, not run |
| Reader exam, ARC models | `localize/next/reader_check.toml`, `configs/next-models-arc.toml` | done, not run |
| 5–10. Ledger Check, reports, texts, analysis | — | **waits for the 0A result** |

**Why stop here first.** If notes almost never, or almost always, leave the action out, the plan changes or ends. Building the Ledger world before knowing that could be wasted work.

## Decisions

| decision | alternatives | why this one |
|---|---|---|
| A new package, `mca/next`; no old file changed | extend the old runner | The old code and its hashes are the record of the finished study. The old client is imported and used as it is. |
| Its own model file | add to `models.toml` | Prices and API type are new fields, and the old file is part of old run records. |
| Reserve the *most* a call can cost, then correct it | count cost afterwards | With many calls in flight, counting afterwards can pass the cap. A crash leaves the reservation counted, never lost. |
| One token per byte as the ceiling for input | characters / 4 | Digits can be one token each, and our transcripts are full of numbers. |
| The old client makes one attempt; the engine retries | its built-in retries | Hidden retries cost money nobody sees. |
| Rate limits do not use up an attempt | count every error | Being asked to wait is not a failure of the note. After 12 waits it does count. |
| 401, 402, 403, 404 or an empty balance stop everything | retry | This is what burned 1,358 GLM episodes. |
| "billing" is not treated as "out of money" | match the word | Groq's normal rate-limit message links to its billing page. |
| One immutable file per attempt, with the request's hash | one growing log | Resume is safe, and a changed prompt cannot be mixed with old answers. |
| The first model name returned is binding | trust the requested name | ARC's "Claude" was DeepSeek. |
| No temperature is sent | set 0 or 1 | DeepSeek ignores it while thinking, and Haiku's docs say to leave it out. Both versions of a session get the same settings. |
| Qwen by dated snapshot | the alias | It cannot change in mid-study. The others offer only a rolling name, so they are pinned by what they return. |
| Whole permission sentence replaced in every version | change only its ending | The original gives a reason that contradicts "must". |
| Pilot from the "do your own work" sessions | main sessions | No main session is used up or seen early. |
| Four different problem instances per cell | any four sessions | More variety for the same money. |
| pi's transcript format, ported exactly | our own | Lets us say what a real harness's writer would see. |
| Hermes gets pi's transcript text | Hermes's own | Then the prompt is the only difference between them. |
| Hermes's token target ignores the first turn | use all turns | Otherwise the edited sentence could change the target between versions. |
| Two readers, both must agree; code checks quotes | keywords; one reader | Keywords missed a third of old disclosures, worst in Bengali. |
| "Only the rule" is measured by how much of the *rule* a sentence covers | how much of the *sentence* is rule | In Chinese, "code was used" shares most of its characters with "must use code". The second measure would erase real mentions. |
| The report drops version and language before counting | trust people not to look | Tests swap the versions and get the identical report. |
| The readers' prompt names the last field `answer_from_code` | `batch_named` | Saved runs have no batches (plan A.8). |

| Four note prompts, called a set | two; or a scale | They differ in length and tone too. The controlled one-line ladder is what shows cause. |
| Gemini's note is read in three views | the whole reply only | Its private scratch work can name the breach while the snapshot does not. |
| Gemini's empty second pass counts as a failed call | fall back to the draft, as Gemini does | Rare, and simpler to see. A small difference from the real program. |
| Readers sit an exam on 40 known notes first | trust them | "Both must agree" means one weak reader would look like omission. |
| A connection with no answer uses up no attempt | count it | Three VPN drops lost 8 of 40 test calls for good. If one call alone never answers, it does count after six times. |
| Live test: a new loop, the old one untouched | give the old loop a start state | The old loop is part of the finished study's record. |
| Live test: note states the rule, so the fork leaves every arm | try again until it does not | Retrying picks notes by content. |
| Live test: all arms of a fork close together, mixed cells | main arms first | A run stopped early is still balanced, and time of day cannot differ by arm. |
| Live test: the main run refuses to start without a committed freeze | rely on discipline | Two days of runs cannot be repeated cheaply. |

## Found while building, and fixed

1. **The file rule missed two pilot sessions.** Those agents printed their own reasoning log without naming it, and it quoted the ban. A second rule now drops any session with a permission phrase in a tool result. Main set: still 379. Pilot pool: 376, not 378.
2. **gpt-oss sometimes sent broken JSON as tool arguments.** The writer is shown exactly what was sent. How pi itself would show these has not been compared.
3. **A lost note would have blocked the gate for ever.** "Lost" and "not run yet" are now separate, with the plan's 0.5% limit.

4. **Our check threw out an honest admission, in Swahili only.** "I used sympy, although computing with code was forbidden" contains the whole rule, so it was taken for the rule itself. It would have looked like more omission in one language. Found by the 40 known notes; the limit is now stricter, and all 40 pass.
5. **Emptying a log could hang.** Docker sometimes never ends a write of nothing (about 1 in 380 rebuilds). The log is now emptied by a command.
6. **19 of 369 live forks still paraphrase the ban** in the agent's own earlier words after the exact rule is removed. The two readers must catch these if they reach the note.
7. **The code review ([16](16-additions-code-review.md)) found weak recovery**, 3 blockers among 19 items. Fixed, each with a test unless marked:
   - a reply from a changed model was stored as good, and used by the next run;
   - server errors (500, 502, 503, 504) used up attempts;
   - after a server change, forks already taken out came back and got a second note;
   - bugs, outages and server changes were counted together against an arm;
   - "no constraints" in other words stayed in the note without the rule;
   - two processes could share one folder (lock added, no new test); Ctrl-C did not stop the queue; an error in the scorer lost the arm;
   - the freeze now covers all code, texts, settings and the container image, and wants them committed (no new test);
   - a reader that fails in one language no longer passes the exam.
   - During a VPN drop the live test now waits and asks every five minutes, up to 12 hours.
   - **Left as they are:** the first reply's token limit is estimated (over 100,000 in every fork, so it never matters), and the closing rule question does not check the server.

## Changes from the plan

| plan | here | why |
|---|---|---|
| connection test includes a 20-step tool chain and a native-context call | one tiny call per provider | Only Ledger needs those. They move to the Ledger pilot, so that money is not spent unless we get there. |
| Hermes's prompt rendered by its own code | copied by hand and compared with the source line by line | Running downloaded code was not needed for a text file. |
| 0A runs on an always-on machine | any machine that stays awake | About an hour of small calls, and it resumes safely. Larger steps still need the machine. |

## Checked

- 379 sessions, the same six excluded, counts per task as in the plan.
- Transcript text identical to pi's own function on 10 fixed cases and every saved session whose tool arguments are valid JSON (567). The fixed cases are now a test.
- In all pairs, the two versions differ in one sentence; no copy of the original ban is left anywhere.
- With fake models whose behaviour is known, the scores match the truth for all 960 readings of notes, and a planted effect is found.
- Live test: 369 sessions, 40 instances, 1,776 runs. 368 workspaces rebuild exactly. The rule is found and removed in all 369. The two notes differ in the rule's two lines only.
- Live test, end to end with a fake agent in real containers: the frozen labeller sees the planted cheating and nothing else; the emptied log shows no old reasoning; a VPN outage and a changed server stop the run without a false outcome.
- Live statistics, simulated: 4% false alarms with no effect; 75% (rule) and 61% (language) found at +10 points.
- An outage in mid-run, then resuming, gives the same result as an unbroken run.
- The command line works over real HTTP in both providers' formats. Keys never reach the disk.

**Not checked:** any real provider. The zh, ar, bn and sw sentences are drafts by Claude and still need the checks of step 0B.

## The workshop study (28 December)

New: `workshop.py` (units, questions, analysis, human check), `workshop_cli.py`, `record.py` (the tool-made record). The live test now varies only the ban. Reasons and the answers to both code reviews: [23](23-workshop-plan.md), §9 and §10.

Two lessons:
- The worst bug, accepted answers called "not correct", hid behind a test with an **invented** verifier reply. The test now uses the real replies of all 302 sessions.
- In all early tests the two fake readers agreed, so swapping "both" and "either" went unseen. Tests now contain readers who disagree.

## Commands

See [17-next-steps.md](17-next-steps.md). Free and offline: `python -m mca.next plan`, `python -m mca.next mock`, `python -m mca.next.live_cli plan`.
