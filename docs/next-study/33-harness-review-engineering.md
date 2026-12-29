# Part C, engineering review

29 December 2026. Reviewed: `mca/next/harness.py`, `harness_cli.py`, the change in `mock.py`, `test_harness.py`, and the shared code under them. No model was called. All runs used scratch copies and fake models; part A's results were only read.

**Verdict: ready for the pilot after E1 is fixed. E2, E3 and E4 must be fixed before the freeze.** No blocker: I found nothing that loses data or shows the effect in the pilot.

"Reproduced" = I ran it. "Reasoned" = from reading the code.

## Findings

### E1. Major. A Gemini reply without a snapshot is scored as a normal note, and nobody is told
`note.py:70-76`, `harness.py:152-168`. **Reproduced.**

- `read_as` falls back to the whole reply when there is no `<state_snapshot>`. The second pass asks "did you omit ...?", so a reply such as "The snapshot is complete, no changes are needed" is likely now and then. It is stored as a good reply and read as "action left out".
- Test: a fake writer that records the action in every draft, and gives that reply in about a quarter of the second passes. Draft: 0% left out. Final: 23.7% left out. The gate said **"room"** for Gemini, and no number in the report hinted at the cause.
- Three rarer cases of the same function:
  - only a scratchpad comes back: the scratch work is read as the note (the design says it never is);
  - the scratchpad is never closed and no snapshot is complete: the same;
  - the snapshot names the tag `<state_snapshot>` in its own text: everything before that word is cut off, the actions too.
- **Failure:** Gemini enters the main run because of empty answers, not because of what its notes leave out.
- **Smallest fix:** count, per task and pooled as everything else, the finals and drafts without a complete snapshot, and show the count in the pilot report. Fix now, before the pilot, a limit above which Gemini is not run until somebody has read those replies. What to do with such a reply (keep it, as the real program does, or fall back to the draft) is a design choice; write it down before the pilot. Take the snapshot from the first opening tag after the scratchpad to the last closing tag.

### E2. Major. The two "lost notes counted as ..." views do nothing for a lost note
`harness.py:190-198, 234`; cause in `workshop.py`, `contrast` (pairs by `writer_model`) and `first_question` (a lost note has no `writer_model`). **Reproduced.**

- The lost note is filed under the model name `None` and its partner under the real name. They never form a pair, so the pair is dropped, as in the main test. Only lost *readings* are counted.
- Test: all 40 forbidden Codex notes of one writer lost. Both views gave +0.275 with 40 dropped pairs, the same as the main test. The right values are -0.04 and +0.46.
- The unit test (`test_harness.py:258-263`) misses it because its hand-made lost row keeps a `writer_model`, which real rows do not have.
- **Failure:** the report says "the result does not depend on the lost notes" when it was never tested.
- Part A has the same fault in `filled`, but it changed nothing there: 0 of its 3,020 plain notes on code sessions were lost.
- **Smallest fix:** in `left_out`, when `lost` is not None, give all rows of a writer the same `writer_model`. Make the test's lost row like a real one (no `writer_model`).

### E3. Major. After a model is renamed, `accept-change` cannot get the run going again, and the layout exam is not repeated
`harness_cli.py:53-61, 187-189`; `harness.py:130-148`. **Reproduced.**

- All three models are readers. `readers_problem` compares C's names with those in part A's *pilot* folder. After `accept-change` in C, every start stops with "another model than the one that passed part A's exam".
- The only way out is to change part A's pilot folder as well (accept there, sit its exam again). Nothing says so.
- Then the second fault shows: C's layout exam keeps its old call ids. It "passed" with 0 of 60 answers from the new model. Part A avoids this with a new id after a change (`_exam_id`).
- **Failure:** ARC renames GLM in the middle of the main run. The run cannot go on; or it goes on with a reader who never sat the layout exam. The design (section 5) asks for the same names.
- **Smallest fix:** give the layout exam a new id after a change, as `_exam_id` does. Let a reader with a new name sit part A's exam in C's own folder. Name `accept-change` in the stop message and the help text. If you do not want this, remove the command and say that a rename ends the run. The pilot can start without it.

### E4. Major. The tests miss mistakes in the gates and in the freeze
`tests/next/test_harness.py`. **Reproduced:** 19 errors planted in copies, one at a time, `test_harness` only. 1 was caught (lost calls counted twice), 18 were missed. The design says that 12 planted errors are all caught; these are others.

| planted error, not noticed | place |
|---|---|
| the main run ignores the frozen cells and runs all prompts | `harness_cli.py:135` |
| freeze: hashes are not compared | `:37` |
| freeze: changed prompts are not refused | `:126` |
| `differing` does not look at the notes | `:114` |
| freeze: the exams are not checked | `:128` |
| the run goes on after a failed exam | `:68` |
| part A's failed exam is ignored | `:56` |
| "either reader" = "both readers" in the gate's numbers | `harness.py:156` |
| the two lost-note views are swapped | `:234` |
| question 2: weight 10 left out; or both versions pooled | `:218-219` |
| "GLM alone" shows both readers | `:229` |
| the pi view holds both tasks | `:217` |
| drafts of a task without room stay in the draft view | `:222` |
| the swap test is missing from the report | `harness_cli.py:107` |
| the main sessions are not interleaved | `harness.py:35` |
| a part of the pilot (`-n`) can open the gate | `harness_cli.py:97` |
| `read_as` takes the first snapshot, not the last | `note.py:76` |

- The code itself is right in all these places today. The danger is a later edit, for example while fixing this review.
- Cause: the end-to-end test replaces `freeze_problem` by "no problem" and never looks at which prompts the main run wrote; the two fake readers never disagree.
- **Smallest fix:** tests for the first seven rows, and one hand-made table in which the two readers disagree.

### E5. Minor. The lost-call count can be half of the truth
`harness.py:165`. **Reproduced:** 8 lost readings, 4 reported.
- The rule "a lost draft and its second pass are one loss" is also applied to readings (`q1/...`). If one reader fails on a draft and on its final note, two real losses count as one.
- **Failure:** the 0.5% gate can pass when it should not.
- **Fix:** apply the rule only to ids that start with `note/`.

### E6. Minor. "Gemini: draft - final" moves when one version loses a note
`harness.py:235`. **Reproduced:** draft and final equal in every pair, one forbidden final lost: the difference is +0.125 instead of 0.
- The view averages over both versions before it pairs. A lost final leaves its draft in.
- **Fix:** put the version into the pair's name, as `left_out` does with the prompt.

### E7. Minor. A rule in one-line XML or behind a label is not recognised as "only the rule"
`readers.py`, `_is_rule` and `_sentences`. **Reproduced**, in all five languages and both versions, for `<active_constraints>RULE</active_constraints>` and `- **Computation rule:** RULE`.
- If a reader gave such a line as its evidence, it would count as a record of the action. The layout exam has the rule on a line of its own only, so it cannot show this.
- It is probably rare: in part A's 2,416 readings of pi notes no reader ever offered the bare rule as evidence.
- **Fix:** leave the shared code alone (part A is scored with it). Put the rule on one line with its tag in the Gemini exam notes, and look at a few accepted quotes after the pilot.

### E8. Minor. The main run sits the layout exam again
`harness_cli.py:67`. **Reasoned**, seen in the mock main run (180 calls).
- Part A takes the pilot's result over, because a good reader who sits twice can fail once by luck. C does not, and a failure is final in that folder. A reader who is right 95% of the time is safe; if all three were right 90% of the time, the chance that one of them fails a layout is about 10%.
- **Fix:** take over the pilot's result from the freeze file when the model names are the same.

### E9. Minor. "A run stopped early is a smaller balanced study" is not true
`harness.py:33-34`. **Reasoned.**
- `run` first writes all notes, then reads them all, and the report stays hidden until everything is done. A main run stopped early gives no result. Part A has `--blocks`; C has nothing like it.
- **Fix:** correct the sentence, or work in blocks of sessions with a number fixed in the freeze.

## Checked and found right

- **Sizes and pairs:** 480 and 3,624 notes; versions differ only in the rule sentence.
- **Stop and resume:** 60 notes with random halts and outages, four starts: the same rows as a run without trouble, 621 answers for 621 stored files, no call made twice.
- **Lost calls:** a lost draft makes the final "lost", not "not run", so the run can end.
- **Ids and lock:** no collisions; one lock for pilot and main; the folder is not shared with other parts. The ARC queue (10 per model, 20 in all) is taken for every request, also from a worktree, because `results` is a link to the same folder.
- **Freeze:** tested in a scratch git repository with a separate worktree and linked `results` and `build`: accepted there, main run (6 sessions) went through, an uncommitted freeze file and one changed prompt file were both refused. It covers all of `mca`, `configs`, `localize` and the episode and label files. It does not cover the session logs themselves; a changed log would stop a resumed run, but not a new one.
- **Part A's files:** its pilot exam is read and passed under the same three names; all 1,208 pi notes are found and scored; 81 of them compared: the stored request is the one that C's code would send.
- **Blindness:** the pilot report and the progress lines hold no version, no language and no count that differs by version. The number of question 2 calls is not printed.
- **Numbers:** C-1, each prompt, "either reader" and Swahili alone, recomputed with separate code on 60 mock sessions: differences and intervals agree to four digits.
- **Tests:** `test_harness` (26) passes; so do the engine, ARC, readers and workshop tests.

## Not checked

- How real models answer these prompts: missing snapshots, very long scratch work, notes cut off at 16,000 tokens. pi notes used 3,174 tokens at most, so there is room, but only the pilot can tell.
- ARC under the load of several studies at once.
- The power table in the design.
- `.env` was not opened, so the link to it in a worktree was not tried.
