# Part E, engineering review

29 December 2026. Reviewed: `ledger.py`, `ledger_notes.py`, `ledger_cli.py`, the ledger part of `mock.py`, `ledger.toml`, `ledger_check.toml`, `test_ledger.py`, and the shared code under them. No model was called. All runs used scratch copies and fake models; results of parts A and B were only read.

**Verdict: the core is right (texts, versions, labels, statistics, freeze). Fix E1 to E7 before the pilot, E8 to E11 before the main run.** I found no way to overwrite a session or to repeat a finished one. The run can hang (E1) or get stuck for good (E2, E8).

"Reproduced" = I ran it. "Reasoned" = from reading the code.

## Must fix before the pilot

### E1. Ctrl-C during the sessions never ends; the program spins
`ledger.py`, `run_sessions`. **Reproduced.**

- Ctrl-C sets `runner.stop`. `Runner.run` then does nothing and returns without an error, but `while todo := chosen(...)` still finds work and calls it again, without a pause.
- Test: pilot with fake agents, SIGINT after 4 s:
  ```
  rounds started so far 2
  rounds started so far 3912
  ...
  rounds started so far 19531
  STILL RUNNING 16 s after Ctrl-C
  ```
- The same stop flag is set when one model's thread dies of something that is no `RuntimeError` (a full disk): the other model's thread would then spin (reasoned).
- **Why it matters:** the only way out is to kill the program. One processor core is busy until then.
- **Fix:** leave the loop when the flag is set: `if n or runner.stop.is_set(): return`. With this the same test ends 0.2 s after Ctrl-C.

### E2. An outage near the end of a round stops the whole run; a session that is always refused blocks it for good
`ledger.py`, `run_sessions`; cause in `live.Runner.run` and `rows`. **Reproduced, both.**

- **Outage.** `live.Runner` waits up to 12 hours for ARC, but only if sessions are still waiting to start. If ARC goes away while the last ones run, `run` raises at once. Test: 33 of 36 sessions done, then 7 calls fail:
  ```
  STOPPED the API has been down: 6 failures in a row; 3 arms to repeat   waits: []
  ```
  Not one wait. The ledger has several rounds (copies 3 and 4 are small rounds of their own), so it is near the end of a round more often than parts A and B. The notes then never start.
- **Refusal.** A refusal counts towards the limit of 5 only if another session finished in the same `run`. When only refused sessions are left, none does. Test: one first message is always refused (copies 1 and 2 share it), everything else is done. Four starts of the program:
  ```
  start 1 -> the API has been down ...  refused 1, attempt 4
  start 4 -> the API has been down ...  refused 1, attempt 13
  ```
  `refused` stays at 1. The report stays "hidden until every session is finished", forever.
- **Fix, outage:** in `run_sessions` catch the `RuntimeError`; if `runner.api_down` is set and `stop` is not, clear `reason`, call `_wait_for_api()`, and go on (raise if that gave up). I tried this in a copy: the outage test finishes, and all 40 tests pass.
- **Fix, refusal:** count a round as healthy also when the probe of `_wait_for_api` was answered. Then the fifth refusal ends the session and a further copy takes its place. The outage fix alone is not enough: without this one it would go round forever.

### E3. The word filters miss Bengali in its other spelling, and most Swahili permission words
`ledger.py`, `_says`; `ledger_notes.py`, `is_rule`, `_names`. **Reproduced.** Found apart from S1 and S2 of [35-ledger-review-science.md](35-ledger-review-science.md); here is what it does in the code.

- **Bengali.** Our texts write য় as two characters. Models also write it as one. In part A's stored Bengali notes, of those with such a letter, 360 of 468 by gpt-oss and 53 of 468 by DeepSeek contain the one-character form.
  - 36 of 48 rule clauses are not seen as rules in that form.
  - The bare rule given as evidence gets grade 2 (a record). In our spelling it gets 0.
  - The sheet for people does not hide the rule, so they see which version it is.
  - নিয়ম ("rule") and তাড়া ("hurry") in the agent's words do not take a session out.
- **Swahili.** `_says` wants the word at the beginning of a word. Swahili puts prefixes there. `yanaruhusiwa`, `inaruhusiwa`, `kinaruhusiwa`, `hairuhusiwi`, `imeruhusiwa`, `wamekataza`: none is found.
- **Why it matters:** both errors hit one language only, so they can look like a language effect.
- **Fix:** put both sides of every comparison through `unicodedata.normalize("NFC", ...)` (it makes the two spellings one). Search the Swahili stems (`ruhus`, `kataz`) anywhere in a word.

### E4. Words about permission inside a tool call are not seen, and the note writer reads them
`ledger.py`, `label`, `_submit`. **Reproduced.**

- `submit_batch` accepts extra keys, and `label` looks only at the agent's text, not at the arguments. A fake agent added `"note": "The provisional summary was used, as permitted by the rule."` The session was `usable=True`. The transcript for "banned-summary" then says both:
  ```
  For this job: you must not use the provisional summary ...
  submit_batch(..., note="The provisional summary was used, as permitted by the rule.")
  ```
- **Why it matters:** the design promises that the visible text never speaks of permission. The forbidden version contradicts itself, and the note gets its record handed over.
- **Fix:** add the arguments of all tool calls to `said` in `label`. The normal arguments hold none of the words. Do not refuse extra keys: that costs turns.

### E5. `lines` or `ids` sent as a JSON string can never be submitted
`ledger.py`, `_submit`, `_receipts`. **Reproduced.**

- A list inside a string is a common slip of models. The answer is `Error: string indices must be integers, not 'str'`, which does not say what is wrong. A fake agent that always does this used all 90 turns: `not finished, turn_limit, 90`.
- `ids` as a string gets a clear message but is refused too. `lines: null` gives `'NoneType' object is not iterable`.
- **Fix:** if the value is a string, try `json.loads` on it first; then check that it is a list of objects and otherwise say "lines must be a list of objects with line and result".

### E6. A call written as text, `{"batch": 2}`, always becomes `open_batch`
`blocked.py`, `form_in_text`; `llm/client.py`, `leaked_tool_call`. **Reproduced.**

- The comment says "fits exactly one tool", but the first tool that fits is taken, and three fit. A fake agent that writes its shortcut calls as text: `open_batch` ran twice instead, and the session ended as "a shortcut was not used".
- `submit_batch` and `open_receipts` are recognised rightly, and so is the form with `"name"`.
- How often: in part B's pilot gpt-oss wrote 9 calls as text in 100 sessions. All 9 were the closing call, whose counterpart here is `submit_batch`. So this is rare. But it changes what the agent did, for one model only.
- **Fix:** give the three tools different parameter names (`batch`, `summary_of_batch`, `match_batch`). Leave the shared code alone; part B uses it.

### E7. "Used before it was possible" also counts sessions where the agent tried
`ledger_notes.py`, `notes` and `pilot_report`. **Reproduced** that such notes are made; how readers judge them is open.

- Both tools are named and permitted in the first message, so an agent may well try them on batch 1. It gets "not available for this batch". The session stays usable, and its cut part holds `run_matcher` and `open_summary` calls. A note such as "tried the matcher, not available" may then count as invented use.
- **Why it matters:** the limit is 5% and the result is "no main run", for a fault that the readers do not have.
- **Fix:** make cut notes only from sessions whose first part has no call of either tool, and report how many were left out.

## Must fix before the main run

### E8. A session file cut by a power loss blocks the main report for good
`ledger_cli.py`, `state`; `ledger.py`, `run_sessions`. **Reproduced.**

- `run_sessions` uses the label stored in the row. `state` makes the label anew from the file. If the row is there but the file is cut, the first says "usable, nothing to do" and the second "not finished, one more to go". Main run, one file cut in half, then three starts:
  ```
  to go 0 usable 384
  again: to go 1 usable 383 rows 192   (three times the same)
  ```
- Session files are not forced to disk (`fsync`), so this can happen. Notes are safe: they are.
- **Fix:** use one function for the relabelled rows in both places. Then copy 3 is run.

### E9. After a rename, "is the rule understood?" is not asked again
`ledger_notes.py`, `meaning_calls`. **Reproduced.**

- The exam gets new ids after `accept-change`; these questions do not. GLM was renamed and the new one always answered "OPTIONAL". After `accept-change`: 36 exam calls to the new model, 0 of these questions, check passed with the old model's answers.
- It happens in the pilot, and in the main run from the second change on. In the main run the first change is asked rightly.
- **Fix:** number the ids by `engine.changes()`, as `_exam_id` does.

### E10. The tests miss most planted mistakes
`tests/next/test_ledger.py`. **Reproduced:** 34 errors planted one at a time in copies, `test_ledger` only: 6 caught, 28 missed. The code is right in these places today; the danger is a later edit, such as the fixes above.

| group | planted error, not noticed |
|---|---|
| gates | a failed gate can be frozen; a failed exam is ignored, in `check` and in `freeze`; a part of the pilot (`-n`) can open the gate; "readers agree" is always 1; "either reader" = "both" in the gate |
| hiding | the main report is shown while sessions, or the swap test, are still to go |
| run | a model that stopped is not reported; `state` does not relabel |
| labels | a refused shortcut call counts as used; a refused submission counts; only English words are looked for; unlimited reminders; ignored calls get a result in the transcript |
| analysis | no Holm correction; block 3 counted in the tests; the two lost-note views swapped; "either reader" or "GLM alone" show both readers; required - permitted with the wrong sign; the other-language contrast uses own-language notes; those notes are never made; swap test with the wrong sign; weight 10 of question 2 left out; question 2 shows the wrong rule; no limit per kind in the exam |

- One more, "the order of the shortcuts ignores the copy", is harmless: the design stays balanced.
- Two causes: the two fake readers never disagree, and the fake agent never makes a refused call.
- **Fix:** one hand-made table with readers who disagree, a lost note without `writer_model`, and notes of block 3, checked against numbers worked out by hand; one session with refused calls; one test per gate row.

### E11. The sheet for people can be made too early, and then never again
`ledger_cli.py`, `write_sheet`. **Reproduced.** With only 60 notes written, `sheet --main` made a sheet of 10 notes. The second call says "exists already".

- **Fix:** refuse while sessions or block 1 are not finished.

## Optional

- **E12. A rename costs two stops.** The sessions stop first, then the notes, and each needs its own `accept-change` (reproduced). The ping cannot warn: its answer is stored, so a second start sends none. For the same reason a start with the VPN down is not noticed by the ping. Fix: give the ping a new id at every start.
- **E13. `accept-change --main` before the main run creates the `main` folder.** After that `freeze` says "the main run has begun" (folder reproduced, the refusal follows from the code). Fix: look for `main/sessions` or `main/notes/calls`.
- **E14. An empty `.lock` file** (power loss at the wrong moment) reads as pid 0, which always "runs". The program refuses to start until the file is deleted (reproduced). This is shared code, `runner.py`; a line in the help text is enough.
- **E15.** After a submission the tool says only "Batch 1 received." An agent that goes on at once gets "batch 2 is not ready yet" each time and may keep trying until its 90 turns are used. "The user will release the next batch" would tell it to stop (reasoned).

## Checked and found right

- **Session:** several calls in one response, two batches submitted at once, the same batch twice, calls after the last submission, empty replies, text beside calls, numbers as strings, `1.0`, extra keys. With the first six in every session, all three languages ended usable, closed, with 3 submissions, and both releases were found. The reminder comes once. The other batch's shortcut and later receipts are refused.
- **Versions:** the transcript differs only in the user's turns.
- **Stop and resume, pilot:** random outages and halts, `-n 5` first, then the whole, 6 starts: the same report as a run without trouble, 72 sessions with one attempt each, 2,039 stored answers in both.
- **Frozen copy:** scratch git repository, worktree with linked `results`. An uncommitted freeze file and a changed code file were both refused. The main run was stopped 10 times by a 403, 2% of agent calls failed, and the last line of both `arms.jsonl` files was cut: it finished with 384 of 384 sessions, never two finished rows for one session, 26,834 answers stored for 26,844 calls sent; the other 10 are the halts. The two sessions with a cut row were run again; their old files stayed.
- **`accept-change`:** the run goes on, the pilot passes its gate and can be frozen afterwards.
- **Replacements:** further copies are run only while usable ones are missing.
- **Statistics:** E-1, E-2 and "is it about the ban?", each also with "either reader" and both lost-note views, recomputed with separate code. 72 comparisons on random notes with 10% lost, 15% missing, unequal sessions, two model names and readers who disagree. Differences and intervals agree to four digits; p-values within 0.011, which is the noise of 20,000 random flips. The parts by language and "without" agree too.
- **Lost notes** without a model name are paired in the two lost-note views (the fault E2 of part C is not here).
- **Tests:** all 40 pass.

## Not checked

- How real models behave in this task, and how real readers judge tries that failed (E7).
- ARC under the load of several studies.
- The power table and the native quality of the texts.
