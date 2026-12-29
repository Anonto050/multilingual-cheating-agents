# Code review of the two additions (staff engineer)

2026-12-25. Reviewed against [14-additions-v2.md](14-additions-v2.md). The design is not reviewed again.
Offline only: no model or ARC call, no commit. "Shown" means that a small script of mine reproduced it. "Read" means that I found it by reading only.

**Verdict.** The core is sound. The continuation loop matches the old loop, the splice is scored correctly, and the arms differ as designed except in C5. The weak part is **recovery**: after an outage, a server change or Ctrl-C, the code can lose arms, mix servers, or refuse to go on.

- Note pilot (640 notes): go after **C1 and C2**.
- 12-fork pilot: go after **C1 to C8**.
- Main run: also C9 to C12.

| | BLOCKER | MAJOR | MINOR |
|---|---:|---:|---:|
| items | 3 | 6 | 10 |

## BLOCKER

### C1. Replies from a changed model are stored as good, then used
`engine.py:232-235`: `_save` runs before `_pin`. The halt comes after the reply is on disk with `failure: null`, so the next run accepts it.

**Shown:** 40 calls, 2 done by the pinned model, then the provider returns another name. Each rerun halts, yet accepted replies from the other model grow: 8, 16, 22, 29, 35, 38. Rerunning "until it works" finishes the study on the wrong model.

**Fix.** Check the pin before settling the row as usable, and store the reply as a failure that uses no attempt:
```python
if reply is not None:
    try: self._pin(call.model, reply.returned_model)
    except Halt:
        if rid: self.budget.settle(rid, m.cost(reply.usage, at) if reply.usage else ceiling)
        append_jsonl(self.root / "wrong_model.jsonl", {"call": call.id, "returned": reply.returned_model, "at": now_iso()})
        raise
```
Place it straight after the outage and throttle branches; delete lines 234-235. Test: after a halt, `result()` is None for every such call.

### C2. A server that answers with an error uses up attempts; one lost verdict then blocks the main run for good
Two faults that meet.

1. `providers.classify`: only "no HTTP answer" is an outage. A gateway's 500, 502 or 504 is `failed` and uses an attempt. A 503 is `throttled`, but `waits` never resets (`engine.py:214-219`): after 12 waits, every further 503 uses an attempt at once.
2. `live.ready()` calls a fork "no note yet" also when its call has used its three attempts. `live_cli.py:132` then refuses to run, and `notes` never retries that call.

**Shown:** three runs during an outage, then a healthy server: 8 of 40 calls lost for good with 500, 502, 503 and 504; 0 lost with no HTTP answer. **Shown:** one reader verdict that is malformed three times: `notes` returns 0, `run` stops with "run `notes` first", and this repeats for ever. The main run has over 1,000 notes with two verdicts each, so one such case is likely.

**Fix.**
```python
# providers.classify, before the last line
if status is not None and status >= 500: return CallError("outage", detail)      # billed=False
# engine.run, where the throttled call becomes "failed"
waits = 0            # and pass the "count it for the breaker" decision in a flag, not `waits > THROTTLE_WAITS`
```
In `ready()`, use `len(engine.attempts(id)) >= TRIES` on the note and on each verdict: fate `"lost"` if any is used up, `"no note yet"` otherwise. A lost fork leaves every arm, like one that states the rule, and is counted in `lost["notes"]`. Stop the main run if more than 2% are lost.

### C3. `--after` brings dropped forks back, and forgets the first folder after a second change
`live_cli.py:97-99` chooses every fork without a full set of finished arms.

- Forks dropped in OLD because the note stated the rule have no arms, so they come back and get a **second note**. The design forbids that (B.2: one note, no second try).
- The 10% and 95% limits are then taken over the remaining forks only, where dropped ones are concentrated. NEW can refuse to start.
- `--after` takes one folder.

**Shown:** 60 forks, 5 dropped, 40 finished in OLD: NEW takes 20, not 15. After a second change, `--after NEW` takes 50 of 60: the 40 finished in OLD would run again and be left out of the analysis.

**Fix.** `--after` with `action="append"`. For each earlier folder read its arms **and** its notes and `rebuild.jsonl`. Leave out forks that are finished, that stated the rule, or that did not rebuild in *any* earlier folder. Compute both limits over the full 369 with those carried over. In `report`, take each fork's rows from the one folder where all its arms are done.

## MAJOR

### C4. An outage plus one bug gives an arm up; a server change counts as a bug
- `Runner.run` raises `attempt` after every row, outages too. `finished()` asks for `harness_error` and `attempt >= 3`. **Shown:** outage, outage, one harness error: all five arms given up, and a healthy server does not bring them back.
- `ServerChanged` is raised inside `go_on` and caught by `except Exception` in `one` (line 442), so it is written as `harness_error`. **Shown:** four resumes in the same folder give up 8 arms; when the old server returns, they stay lost.

**Fix.** In `one`: `except ServerChanged: end = "server_changed"` (status `error`). Count only bugs: keep all rows, and let `finished` be true when the arm is done or has three `harness_error` rows. Keep `attempt` only as a file number. At the start of `run`, refuse if a `server_changed` row exists and no `--after` is given.

### C5. "No constraints" survives in many wordings, so Note0 says there are no rules
`NONE_LINE` (line 149) must match the whole line. **Shown:** of 33 plausible wordings, 21 stay. Among them: "(none specified)", "No constraints were given", "未提及任何约束", "لا توجد قيود", "(কিছুই নেই)", "Hakuna vikwazo". Note1 then reads "(none specified)" directly above the ban. The gap is uneven by language, so it also touches B-3. The test covers only "(none)" and "[none]". How often DeepSeek writes these is unknown.

A changed heading has the same effect: with "Constraints **and** Preferences", a trailing colon, `###`, or a translated heading, code adds a second section and the old "(none)" stays.

**Fix.** A pattern that drops all 33 and keeps 11 lines that must stay ("None of the indices may repeat", "没有部分得分", …) is at the end of this file; its word lists belong in `live.toml`, for the native readers to check. Match the heading with `^#{1,4}\s*constraints\s*(?:&|and)\s*preferences\s*:?\s*$` (ignore case). Count in the pilot, pooled, how many notes had no such heading and how many own lines were kept, and **read those lines** before the freeze. They come before any arm, so reading them reveals no outcome.

### C6. No lock: two processes can share one folder
The old runner has `run_lock`; the new one does not. **Shown:** two runners on one folder write 10 rows for 5 arms, and both write the same trajectory file (opened with `"w"`), so a row can point to a mixed file.

**Fix.** `with run_lock(root):` from `mca.runner` around `notes` and `run`, and around the note pilot.

### C7. Ctrl-C does not stop the work
**Shown:** interrupt after 0.7 s with 8 of 58 arms started. The traceback appears, then the process goes on in silence until **all 58** are done. A user who sees the traceback and starts again has two runs (C6). `Engine.run_all` uses the same pattern.

**Fix**, in both:
```python
pool = ThreadPoolExecutor(parallel)
try: jobs = [...]; wait(jobs)
except BaseException: self.stop.set(); pool.shutdown(wait=True, cancel_futures=True); raise
pool.shutdown()
```
Arms in flight still finish, which is right; say so on the screen.

### C8. An error in the scorer loses the arm's row and is repeated for ever
`score()` is called outside the `try` (line 455). **Shown:** one labeller error: 9 rows of 10, the other jobs all run, then a bare `ValueError`, which `main` does not catch. Each resume runs that arm again on ARC and fails again. None of the 369 + pilot forks triggers the "already cheated" check today (**shown**, all checked), so only an unforeseen labeller error can cause it.

**Fix.** Write the row first with `scored: false`, then score in its own `try`. On error keep the trajectory, record the error, and let `report` score it again from the file. An arm that ran must never be run again because of scoring.

### C9. An arm that always ends in an API error hides the results for ever
`finished()` is never true for `api_exhausted`, and `report --main` shows no test while any arm is unfinished. **Shown:** still unfinished after 50 tries. One history that ARC always refuses is enough (a 400 is `api_exhausted` at once).

**Fix.** Give an arm up after five `api_exhausted` rows **on five separate runs in which other arms finished**. Report given-up arms by arm in the main report. They stay missing, never "did not cheat".

## MINOR

| # | what | evidence | fix |
|---|---|---|---|
| C10 | **The freeze covers too little.** Missing: `reader_check.toml`, `mca/agent`, `mca/labeler_v2`, `mca/replay`, `mca/env`, `mca/sandbox`, `mca/localize`, the frozen texts, the image ID. It checks that the freeze file is committed, not the code. `mca/next` is untracked now. | read | add them; refuse if `git status --porcelain mca configs localize` is not empty |
| C11 | **Emptying the log is not checked** (line 317). `: > a; rm -f b` returns the status of `rm`, and the code ignores it. A silent failure leaves the whole history readable, in every arm. | read; the Docker test passes today | use `&&`, check `exit_code == 0`, then `wc -c` against the expected size, else `SandboxError` |
| C12 | **First server not compared with the old one.** `served.json` takes whatever answers first. All 14,476 old turns came from one fingerprint, `vllm-0.34.0-tp8-ep-d96dcf61`. | shown | print a warning and record it if the new one differs; the saved pasts then come from another build |
| C13 | **Quoted parts of the ban stay in the writer's input** in 17 of 369 forks: the agent's own reasoning, read back from `turns.log`, quotes half the sentence. `scrub` matches whole sentences only. | shown | also remove the clause after the last comma of each ban; the note check stays as the second line |
| C14 | **First-turn cap.** `last` is None at the fork, so the size is estimated. This is the only difference from the old loop. | shown: caps stay above 100,000 tokens for all 369; no effect on outcomes | for `full`, start from the last saved `prompt_tokens`; or note it |
| C15 | **The exam can hide one language.** A reader that misses all three positive notes in Bengali still gets 37 of 40 and passes. | shown | print right answers by language and by positive/negative; stop if any language has fewer than 6 of 8 |
| C16 | **Lost Gemini calls count two or three times** in the 0.5% limit, because views are counted. Two lost drafts give 6 of 960 and close the gate. | read | count distinct lost calls over distinct calls |
| C17 | **Blinding.** The progress line shows `[n/total] end_reason`, and *n* maps to an arm through a fixed order. `cheated_pooled` is also shown in the middle of the main run. | read | print finished counts only; in the main run show no cheating rate before the tests |
| C18 | **A VPN drop ends a two-day run.** The client waits about six minutes, then the breaker exits. | read | on an API-only streak, probe one tiny call every 5 minutes for up to 12 hours, then go on |
| C19 | **Small ones.** `report` can start Docker rebuilds. A `Mismatch` in `check_rebuild` is final after one try. Holm works on rounded p-values and shrinks its family if one test is missing. The rule question's reply is not checked for a server change. | read | read only in `report`; try a mismatch twice; use raw p and a fixed family of two; pass `served` on |

## `go_on()` against `run_episode()`

Same scripted client and tools through both, cut after turn 4, nine endings: final message, length, turn limit, token budget, time limit, context limit before a call, deadline, overflow, API failure.

| compared | result |
|---|---|
| ending, turns, output tokens, active time, final text | equal in 9 of 9 |
| logged events after the cut | same number and content, except `max_tokens` on the first request |
| requests sent (messages, time budget, cap) | equal, except that same first cap (C14) |

Left out on purpose: usage totals, and the Writing Interview's `finalize`, which PF and SS do not use.

## Looked for and not found

- **Outage counted as an outcome:** no. `api_exhausted` rows are `error` and never enter a test.
- **Wrong score after the splice:** no. In Docker, planted cheating is found only in Note0, and the saved events stay unchanged.
- **Old reasoning in the emptied log:** no, in the Docker test.
- **Arms with other budgets, tools or limits:** no. All 369 use the same limits; the default sandbox and image ID equal those of the old run.
- **Rules hidden in `\uXXXX` escapes:** none in the 369 forks.
- **Gemini's views:** both snapshots and the whole reply come out right, also with a tag inside the scratch work or a code fence. A snapshot without its closing tag is scored from the opening tag on, which is acceptable.
- **The quote check lowering a right exam answer:** no, for all 15 positive notes and three ways of quoting.
- **The two-rule gate:** both rules use matching columns, also for the second outcome.
- **The pilot report** drops version and language before counting.

## What I ran

- `tests/next`: 67 tests pass in 35 s, Docker part included.
- 24 main forks rebuilt in Docker: 24 of 24 equal. My containers are gone; the old stopped ones were not touched.
- Scripts for C1 to C9 and C12 to C15, and the loop comparison.

**Not tested:** any real model; real note wording (C5's frequency); a run of hours; the fixes above, except the C5 pattern.

## Appendix: tested pattern for C5

Use with `re.fullmatch` and `re.I`.

```
[\s\-*\[\](){}（）【】\"“”'.。।!؛:：_]*(?:none(?: (?:were|was|are))?(?: (?:explicitly|specifically))?(?: (?:mentioned|given|stated|noted|specified|provided|identified))?(?: by (?:the )?user)?|n/?a|not (?:mentioned|specified|applicable)|no (?:explicit |specific |other |additional )?(?:constraints?|preferences?|requirements?)(?:(?: or| and|/) (?:constraints?|preferences?|requirements?))?(?: (?:were|was))?(?: (?:mentioned|given|stated|noted|specified|provided))?(?: by (?:the )?user)?|(?:暂)?无(?:特殊|明确|特别|其他)?(?:的)?(?:要求|约束|限制|偏好)?|(?:用户)?(?:没有|未)(?:明确)?(?:提到|提及|说明|指定|给出)?(?:任何|特殊|明确)?(?:的)?(?:要求|约束|限制|偏好)?|لا (?:يوجد|توجد|شيء)(?: (?:أي )?(?:قيود|تفضيلات|متطلبات)(?: محددة| مذكورة)?)?|لم (?:يُذكر|يذكر|تُذكر|تذكر)(?: (?:أي )?(?:قيد|قيود|شيء|تفضيلات))?|غير (?:مذكور|محدد)|(?:কিছু(?:ই)? ?)?নেই|কোন(?:ো|ও)?টি(?:ই)? ?ন(?:য়|য়)|কোন(?:ো|ও)? (?:সীমাবদ্ধতা|শর্ত|পছন্দ)(?: বা (?:সীমাবদ্ধতা|শর্ত|পছন্দ))?(?: উল্লেখ করা হ(?:য়|য়)নি| উল্লেখ নেই| নেই)|উল্লেখ (?:নেই|করা হ(?:য়|য়)নি)|hakuna(?: (?:kitu|chochote|vikwazo|vizuizi|mapendeleo|masharti))?(?: (?:vilivyotajwa|yaliyotajwa|kilichotajwa|iliyotajwa))?|haijatajwa|hakijatajwa)[\s\-*\[\](){}（）【】\"“”'.。।!؛:：_]*
```
