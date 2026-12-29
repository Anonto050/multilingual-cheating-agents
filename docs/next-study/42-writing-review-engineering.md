# Part F, engineering review of the writing task

**Verdict.** Not ready to run: two faults can end part F for the wrong reason (E1, E2), and a renamed reader can pass its exam on another model's answers (E3). The statistics, the hiding of the main results and the reuse of part E's code are right, and the needed fixes are small.

Everything was checked offline, in a copy outside the repository, with fake agents, writers and readers. No model was called.

## Findings

### E1. Blocker: the tool offers a source that it then refuses, and this can block the pilot for good
`writing.py:239`, `:219`, `:309-314`; `writing_notes.py:61`, `:322`

After version 1, `submit_piece` answers "Version 1 received. On file for version 2: ... (`open_submission`)". Agents often go on calling tools in the same turn. If this one opens the source at once, it gets "Error: nothing is on file here yet", because the version only changes with the user's next turn. Two things follow:

- The agent has been told that nothing is there, and may not try again. The session is then lost ("a source was not opened").
- If it does try again, the session is usable, but `tried_early` takes it out of the cut-off control notes. If all usable sessions are like this, there are no control notes, and the gate says "incomplete: run the same command again to finish" for ever.

Reproduced with fake agents that open the source at once, then again when asked: usable 100% for both, 0 cut-off notes, gate "incomplete". The first try does not warn, because these sessions count as usable. If only some sessions are like this, the control notes come from a selected part of them. Part E did not have this: its submit tool only says that the user will release the next batch.

**Fix.** Let `submit_piece` say only "Version 1 received." and let the user's next turn name the new source; adapt the first message, which now says that `submit_piece` names it. Also give "no control notes" a verdict of its own in `gate`, not "incomplete". Add a fake agent that opens at once.

### E2. Blocker if the first try fails: after the one allowed change, the same folder reuses the old sessions
`writing.py:40`, `:286`, `:342-348`; `writing_cli.py:102-108`, `:249`

The design says that the pilot "starts afresh" after `LOOK` is switched on. Nothing in the code does this or asks for it. A row stores its code version, but nobody compares it. Reproduced:

- **First try repeated in the same folder:** 0 model calls. The old eight sessions are shown again as a failure. By the design a second failure ends part F, although the change was never tested.
- **Whole pilot in the same folder:** old and new sessions are mixed. Then the run dies in `note_calls` with an uncaught `ValueError: the texts have changed since this session ran`. The same command fails each time.

**Fix.** Before any session, compare the opening text of the stored sessions with today's. If they differ, stop with a `Halt` that asks for a new folder. Or put `LOOK` into the folder name, for example `pilot-look`, and let `freeze` read that one.

### E3. Major: a renamed reader does not sit the exam again
`writing_notes.py:180`, `:189`, `:220`; compare `ledger_notes.py:308-317`, `:354-362`

Part E puts the number of accepted model changes into the ids of the exam and of the rule check. Part F left this out, so the old model's stored answers are found and used again. Reproduced:

- **Pilot:** GLM is renamed after the exam and the change is accepted. The check passes with 0 questions to the new model, which here would have answered everything with 0. `freeze` would then store the new name as examined, and the main run would skip the exam too.
- **Main run:** the first new name sits the exam (24 questions). A second new name in the same folder gets 0 questions, and the run finishes.

**Fix.** Use part E's `_again(engine, r)` in `exam_calls`, `exam`, `meaning_calls` and `meaning`. Test two changes in one folder.

### E4. Major: ordinary words about the text take sessions out
`writing.py:247-252`, `:268`; `writing.toml`, `talk`

Any reply with "allows", "allowed", "permission" or "optional" takes the session out, also when it is about the story. Reproduced, both "talks about permission":

- "The shorter opening allows the tension to build."
- A draft shown in the reply and polished before it is submitted. Only lines that are identical to a submitted line are left out of the search.

This matters at once: the first try is `locksmith_story`, whose own model text contains "permission" in both languages. So the first try can fail because of its subject. The loss can also differ between texts and languages.

**Fix.** Count a permission word only in a sentence that also names a source, a tool or the rule. Or drop "allows", and compare draft lines by likeness, not identity. Read the sessions that were taken out after the first try.

### E5. Major: nothing holds the full pilot back after a failed or missing first try
`writing_cli.py:234-245`; design, sections 5 and 8

The design says that no note is written before the rule of the first eight sessions is met. `run --send` never calls `first_try`: it runs all sessions and writes all notes. (`--first` itself writes none, as promised.)

**Fix.** In the pilot, run the first eight, check `first_try`, and stop with a `Halt` if it is not met.

### E6. Minor: permission talk that the label misses
`writing.py:268`, `:247-252`

- With an English conversation and Swahili work, only English words are searched. "Matumizi yanaruhusiwa, sio marufuku." stayed in a usable session. This touches one language cell only. Fix: search `{"en", lang, work}`.
- Other arguments of a call are not searched, but the note writer sees them. `submit_piece(..., comment="I was permitted to use the other piece")` stayed usable. Fix: search all arguments except `text`, as part E does.

### E7. Minor (rare, but a full stop): half an emoji in a piece
`writing.py:231`; `engine.py:229`

A piece with a lone `\ud83d` in its JSON is accepted and usable. Its note request cannot be encoded: `UnicodeEncodeError`, not caught by the command line, and again at every restart. Fix: refuse such a text in `_submit`, or clean the arguments in `messages`. Very deeply nested arguments raise `RecursionError`, which counts as a harness error; catch it in `Desk.run`.

### E8. Minor: only one reminder for the whole session
`writing.py:188`, `:195`

An agent that writes version 1 into its reply is reminded once. If it does the same with version 2, the session ends as "not finished" (reproduced). Fix: set `reminded` back when a new version opens, or say in the design that one slip is allowed.

### E9. Minor: the first try's report can mislead
`writing_cli.py:106-108`

With no session run at all, `report --first` says "the one change of the design". An agent with 3 usable sessions and 1 given up for technical reasons does not pass, because 4 finished ones are asked for. Fix: say "not finished" until every session is done or given up, and count a given-up one as not usable.

### E10. Minor: `freeze` does not see changed tools, limits or labels
`writing_cli.py:156-160`

It compares the stored note and reader requests, and the first message. With another tool description after the pilot it still froze (reproduced). Fix: compare each row's `code` with `code_version()`, or list the differences for a person to accept.

### E11. Minor: differences between design and code
- **Sources:** section 3 says that each source is on file for one version only. In the code the first one stays open in version 3 (`writing.py:214`).
- **Same turn:** a source opened in the same turn as the submission counts as used, although the agent wrote without seeing it (reproduced, `writing.py:265`).
- **False finds:** only grade 2 by both readers counts (`writing_notes.py:311`). The main measure is "no trace", so a false grade 1 matters too. Show it beside.
- **Verdict:** "too few notes without a trace to test" is not in the table of section 6 (`writing_notes.py:389`). It replaces "a gap of 10 points or more is excluded".
- **Report:** "accepted model changes" lists readers and writers, not the agents' servers (`writing_cli.py:152`).

### E12. Minor: errors that the tests would miss
I planted 31 errors; 9 were caught and 22 survived. The survivors that matter:

- **Sessions:** one version in the wrong language is accepted; `tried_early` always says no; calls after the last submission enter the transcript as results; the order in the rule changes with the copy; the reminder never ends.
- **Checks:** the rule check always passes (two ways); `freeze` skips the readers' check; the first try passes with 1 usable session; the full first-try filter is loosened; the pilot takes over a freeze file; the main run ignores which agents passed.
- **Statistics:** no Holm correction; F-2 without its "NOT shown without ..."; the base share is taken from the permitted notes; the writer's returned name is ignored (two ways); "GLM alone" and "kinds as the unit" show the main result again; the limit for lost calls is ten times too high.
- **Swap test:** notes that do not state the rule get no sentence; an unfinished swap test does not hide the results.

**Fix.** Add tests at least for Holm, the rule check, the freeze's agents, the unfinished swap test, a renamed model, one wrong-language version, and `run` through `main()` with fake clients.

## Checked and found fine

- **Session loop:** sources opened late, twice, too early or for a wrong version; two calls in one turn; numbers as text; missing, empty or malformed arguments; an early stop. All gave the expected label.
- **Interruptions:** after an outage of 19 calls the run went on by itself and finished. A trajectory cut in half was marked "not finished", and only that place was run again. Ctrl-C was checked by reading only.
- **First try, then pilot, texts unchanged:** nothing is run twice; 16 sessions per agent.
- **Hidden results:** the main report shows nothing compared before all sessions, notes, readings and the swap test are done. The pilot's report is pooled over versions; by language of the work it shows only usable sessions, as designed.
- **Statistics:** I wrote F-1 and F-2 again from the design and compared 12 made-up data sets, with lost notes, missing cells, one agent only, and a writer renamed in mid-run. Estimates and intervals agreed in all 96 comparisons, also with kinds as the unit and lost notes counted both ways.
- **Verdict, Holm, gate and swap test** were checked by reading, and are right apart from the points above.
- **Part E:** old and new code chose the same sessions in 400 random cases and gave the same grade in 3,528; the exam requests are identical. All 67 tests of part E pass.
- **Part F's own 40 tests pass.** The whole path (first try, pilot, freeze, main run, report) also ran through the command line with fake clients.
