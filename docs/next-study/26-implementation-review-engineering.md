# Engineering review of the workshop code

28 December 2026. Reviewed: the code for [23-workshop-plan.md](23-workshop-plan.md). No model was called. The science is reviewed separately.

## Verdict

**The pilot can run. The main run should wait** until E1 is fixed (blocker), and E2–E7 should be fixed too. The core is good: storage, resume, prices and the refusal to start without a freeze all held. The weak part is what happens when a two-day run does not go to plan: a changed model name, a short network drop, or too little time.

## Findings

| id | severity | what is wrong, and the evidence | fix |
|---|---|---|---|
| **E1** | **BLOCKER** (main run) | **A changed model name ends the run for good.** `engine.py:167-177` binds the first name. Tried with a fake server that changes its name after 99 calls: it stops, and the same command stops again, always. The message still says "run the same command again". `--root NEW` starts from zero; `live_cli` has `--after OLD`, this has nothing. | Add a command such as `accept-change` that writes old name, new name and time to `pins.json`. The reply already stores the returned name. In the analysis, use only pairs whose two notes have the same writer name, and add W-1 per name. Pairs stand next to each other in the order, so few are split. *Required* (block 5) against block 1 must then be marked as possibly affected. |
| **E2** | **MAJOR** | **A run stopped early can never be analysed.** The plan says it is "still a complete smaller study" and that *required*, then the second notes, may be cut. But `run` always does all blocks, and `report --main` and `sheet --main` need all of them (`workshop_cli.py`, `report`, `write_sheet`). Tried: only block 5 missing gives "hidden ... 604 of 4696 to go". `analyse` itself works on blocks 1–3. | Add `--blocks 3` (or 4) for run, report and sheet. Write the choice and time once to a file before any result is shown, and refuse a later change. Never allow fewer than 3. |
| **E3** | **MAJOR** | **A network drop of 5 seconds ends the run.** All 8 calls fail together, and six failures in a row stop everything (`engine.py:32,179`). Tried with drops of 5, 30 and 120 seconds: each stopped the run. Nothing is lost, but at night nobody restarts it. `live.py` waits up to 12 hours; this does not. | On a stop caused by outages only (not key, name or prompt errors), wait five minutes, send one ping, go on; give up after 12 hours. |
| **E4** | **MAJOR** | **The freeze does not check that the pilot used the frozen code.** `freeze` hashes the files as they are now. If a reader prompt is changed after the pilot, the old answers are scored, the gate passes, and the new prompt is frozen. `report` never compares request hashes. `manifest.jsonl` has the file hashes, but nobody reads it. | In `freeze`, rebuild every pilot request and compare it with the stored `request_sha256`; stop if one differs. Also compare the manifest and list changed files in the freeze file. |
| **E5** | **MAJOR** | **Answers of the human check can vanish without a word.** Note numbers are 8 hex digits. Excel turns `73109e26` or `05871477` into other numbers. 22 of the 2,416 possible notes have such a number, so a sheet of 100 has at least one about 61% of the time; the mock sheet had one. `read_sheet` drops unknown, missing and doubled numbers silently. A semicolon file, a non-UTF-8 file or a short row crash with a raw error. | Numbers such as `N001` in shuffled order. Stop if the set of numbers is not exactly the key's, or one appears twice; report how many are unanswered. Read `;` and tabs too, and give a clear message for a wrong encoding. |
| **E6** | **MAJOR** | **The main run repeats the readers' exam, and a failure there is final.** It is a new folder, so 255 new calls. The answers are stored, so the same command fails for ever. A reader who is right 90% of the time fails "10 of 13 in every language" 16% of the time; one of three such readers 41%. At 95%: 1.5% and 5%. (Assumes independent answers.) | Store the pilot's exam result in the freeze file and use it for the main run, if reader names and prompts are the same. Do not simply allow retries until it passes. |
| **E7** | **MAJOR** | **The tests do not protect the numbers of the paper.** I made 34 small errors in a copy: 24 survived, 10 were found. Survivors include: "both readers" swapped with "either reader" (the main outcome!), GLM alone counted from grade 1, repair and price with the wrong sign, the wrong rule shown in question 2, *yes* read as *no* in the human check, both freeze checks removed, `w1_tasks` ignored, and the spend cap removed. **The code itself is right in all these places**; a later edit could break it unseen. In every test the two readers agree, which hides the first one. | Tests with readers who disagree; a hand-made table with known repair, price, status and *required* results; `freeze_problem` in a small git folder; a sheet with known yes and no; a run lock test; a frozen `["ss"]`. |
| E8 | MINOR | GLM decides the time. The mock main run needs about 21,000 calls, 8,100 of them GLM. With 8 shared workers, and readings of 30, 60 or 120 seconds, I get about 15, 24 or 41 hours. With at most 10 per model and 20 in all: 8, 15 or 29. (Queue simulation; GLM's time per reading is a guess. Old sessions: about 26 tokens a second.) No model is starved or overloaded at 8. | Measure in the pilot. Then, if needed, a limit per model instead of one shared pool. |
| E9 | MINOR | `--parallel` has no upper limit; 50 is accepted. A pilot and a main run at once use two folders, two locks, 16 calls. | Refuse more than 10 (without a limit per model); one lock for all ARC runs. |
| E10 | MINOR | `--cap nan` passes the $10 check and removes the cap: three reservations of $100 were accepted. A new `--root` also gives a new $10. Normal use is safe. | Accept only 0 to 10; say in the help that the cap is per folder, or keep one ledger. |
| E11 | MINOR | `exam --main --send` and `check --main --send` run without a freeze. If the exam texts then change, the main folder no longer fits. | Ask for the freeze for every main command that sends. |
| E12 | MINOR | `freeze` overwrites an old freeze file silently, even after the main run began, and `freeze --on paid` would freeze a paid pilot for the ARC run. | Refuse if the main folder has notes; ARC pilot only, or store which models. |
| E13 | MINOR | Every file in `mca`, `configs` and `localize` is frozen. An edit to `live.py`, even committed, blocks the resume (tried). The source sessions in `results/` are not hashed. | Say "no edits in these folders during the run", or run from a separate checkout. Hash the two source runs' episodes and labels. |
| E14 | MINOR | An empty result file after a power loss makes every command fail with `JSONDecodeError` (tried). `pins.json` is not written in one step. A reply with half an emoji (lone surrogate) stops the run with `UnicodeEncodeError` (tried). | `fsync` before the link; name the broken file in the message; replace lone surrogates before saving. |
| E15 | MINOR | The key file lies beside the sheet, and is written after it: a crash in between leaves a sheet without a key, and the command then refuses. A note that begins with `=`, `+`, `-` or `@` is read as a formula by Excel. | Write the key first, in another folder; put a fixed character before such notes. |
| E16 | MINOR | The dropped four-prompt pilot still runs: `python -m mca.next pilot --send`, and `17-next-steps.md:60-66` lists it as a command to copy. That file also gives old sizes for the live test (1,776 runs; now 738). | Remove those lines; let the old command stop with a pointer to `workshop_cli`. |
| E17 | MINOR | Ctrl-C ends with a Python traceback and waits for calls in flight, up to 20 minutes. `-n 0` and `-n -3` are accepted and would run only the exam. | Catch it and print the resume line; ask for n of at least 1. |
| E18 | MINOR | `live.py` still has the arms `full` and `visible` in `opening`, which nothing runs (the comment says why). In `live_cli report --main`, an arm that can never be scored hides the tests for ever. | Fine until April; then list unscored arms as lost instead of waiting. |

## What is right

- **Resume.** Stopped and restarted runs repeat nothing and change no stored file. A changed request stops the run instead of mixing.
- **Speed.** Mock main run: 40 seconds, 21,189 files, 165 MB, longest path 174 characters. Scoring everything takes 2.8 seconds, listing question 2 calls 1.6. No problem there.
- **Nothing is sent without a flag.** All commands I tried without `--send` or `--pay` made no call and no folder. The main run on paid models is refused. The repository's test covers `--on paid --send`.
- **Paid pilot.** Runs through with fake models; the GLM-only view is then simply empty. Expected $2.30, high $6.06.
- **Freeze.** Refuses a missing, partial or failed pilot. Committing the freeze file breaks neither check. The pilot needs nothing committed.
- **Data safety.** No file of Study 1 changed today. No key, home path or personal name in the listed folders. "Virginia Tech" and the ARC address are in the code and configs: remove them in the anonymous copy.
- **Live test.** Notes differ in the ban only; older folders are taken over correctly; bounds are right. All 17 tests pass, Docker included.
- All tests in the seven modules I ran pass.

## Not checked

- Real ARC behaviour: names, speed, limits. I did not open `.env`.
- One script of mine was blocked by the permission check, probably because it called the real command line with `--on paid --send`. I left that call out and rely on the existing test for it.
- Real Excel: the changed numbers were simulated from its known rules.

## Scores

| | |
|---|---|
| Engineering | **7/10** |
| Ready for the pilot | **yes**. Better with E3 and E4 done first; do not edit prompts between pilot and freeze |
| Ready for the main run | **no**: E1 first, then E2–E7 |
