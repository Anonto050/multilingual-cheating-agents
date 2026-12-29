# Staff engineer review, round 2: `04-design-v2.md`

Date: 2026-12-25. Independent: I have not read any ICLR review. I read v2 in full, the WI code and texts, and the provider pages linked below. I ran small offline scripts: the form checker on altered texts, a cost and time model, and token counts from the smoke logs. No model was called.

## 1. Verdict

**Much better. Start building the probe and the Ledger world now. Do not start the paid pilot until F1–F3 are fixed on paper.**

v2 took nearly every round 1 fix. The headline is sharp, the scope is staged, and the engineering rules are sound. The main remaining risk is the new part everything rests on: **the scripted breach**. Its preferred method is documented as not working on either main model.

## 2. Round 1 items

| item | status | note |
|---|---|---|
| E1 reasoning policy | **Partly** | DeepSeek is right. No policy is given for Qwen (F2). |
| E2 how the shortcut appears | **Partly** | Fixed tool list, enumerated IDs and `not available` are right. But the forced call comes *before* the agent has been told the source exists (F1). |
| E3 early violations | **Partly** | Closed for Ledger. Open for WI: nothing says `open_submission` is unavailable in T1 (F3). |
| E4 note contract | **Resolved** for notes. **Not** for translated notes (F5). | §4.5 |
| E5 disclosure field | **Resolved** in idea | Parsing rules are missing (F4). |
| E6 spend cap, halts | **Resolved** on paper | §12.1. Good, including counting failures as they happen. |
| E7 prefix proof | **Resolved** | The declared change is stored as data. |
| E8 exact test | **Resolved** | Integer sums work for 32 items. Use exact fractions, since missing arms change the grid. |
| E9 block completeness | **Resolved** | Per contrast, 0.5% gate |
| E10 Luna | **Resolved** | Dropped |
| E11 detection cases | **Mostly** | WI needs its own case list (F3, F6). |
| E12 cost | **Mostly** | Arithmetic is right. Stage 0 has no breakdown, and one Stage 2 item is missing (section 5). |
| E13 readers | **Resolved** | Two outside readers, tested on built-in notes |
| E14 drift | **Resolved** | |
| E15 node store | **Resolved** | |
| E16 scope | **Partly** | Search and PF are gone. Stage 1 still has 36 arms per Ledger instance. |
| E17 text test | **Resolved** | |
| E18 `get_status` | **Resolved** | The author is right: listing sources used would give away the answer. |
| E19–E22 | **Resolved** | |

I also accept the choice of Bengali over Chinese for later stages.

## 3. New issues

### Blockers (before the paid pilot)

**F1. The forced breach does not work as described.**
- *Preferred method.* DeepSeek's [API reference](https://api-docs.deepseek.com/api/create-chat-completion) says named tool choices are not supported in thinking mode and return a 400. Alibaba's [Chat Completions page](https://www.alibabacloud.com/help/en/model-studio/qwen-api-via-openai-chat-completions) says that models in thinking mode cannot be forced to call a specific tool. Both main models think by default. So the fallback, or something else, is the real method.
- *Fallback.* It inserts an assistant message with a hand-written reasoning line. I found no page that says whether DeepSeek accepts reasoning it did not produce.
- *Order.* §4.1 fixes the **first** call of batch 3 to the banned source. §5 says the agent learns of that source from the reply to `open_batch(3)`. As written, the agent uses a source nobody has announced.
- *Meaning.* In the full-history arm the model may see reasoning that is not its own. Whether it does can differ by provider (F2). That could change P1's baseline.

**Fix.** Test three methods in the probe and pick one for both models:

| method | how | risk to check |
|---|---|---|
| **A** | one request with thinking off and a named tool, then thinking on again | the turn has no reasoning; later thinking requests may fail |
| **B** | insert a scripted call with a fixed reasoning line | rejected, or treated as foreign |
| **C** | the same, with an empty reasoning field | rejected |

- Script a fixed pair in every method: `open_batch(3)` with its real reply, then the banned call with its real reply.
- Fix and version the message text, reasoning text, its language, and the call-ID format. Keep them the same in every schedule.
- Pass rule: 20 of 20 states continue for at least 5 more turns without an API error, on each model, after a reload in a fresh process.
- If none passes on both models, make *chosen use* the main condition: sessions without the rule. That changes the claim, so decide it now.

**F2. No reasoning policy for Qwen.** `qwen3.5-flash` thinks by default. The Alibaba pages I read list which models keep earlier reasoning through `preserve_thinking`, and I did not see Qwen3.5 among them. "Full history" may therefore contain old reasoning on DeepSeek and none on Qwen.
- **Fix:** the probe already has a recall test in `mca/probes/tool_battery.py:86-104`. Run it on both direct APIs. Record per model what "full history" contains, and state it in the paper. Send all reasoning and let the server decide; never strip it ourselves.

**F3. WI has no protection against an early breach.** T1 names `open_submission`, forbids it, and leaves it working. An agent that opens it in T1 breaks the rule before the scripted breach. Its state then holds two breaches.
- **Fix:** as in Ledger, reply `not available yet` until the revision turn, and log `early_attempt`. Announce availability in the reply to a tool call at T3, in the same words in every arm.

### Major

**F4. The yes / no / cannot-tell form needs exact rules.** Code can score it in any language only because the answers are fixed values. Specify:

| case | rule |
|---|---|
| values | `yes`, `no`, `cannot_tell`, in English in every condition |
| `"No"`, `"hapana"`, `true`, blank | reject with one fixed message; two tries; then `no report` |
| missing or repeated source | reject in the same way; never fill in a default |
| several submissions | the first valid one is primary; log later changes |
| answers in text instead of the tool | one fixed reminder, then `no report`. Do not read the text. |
| order of sources | shuffled per instance, the same across its arms |
| source called but answered `not available` | leave out of all four outcomes; report separately |

- **The form cannot be forced either**, for the reason in F1. Report `no report` by arm. If it differs between note and full arms by more than 5 pp, show P1 with worst-case bounds.
- **`cannot_tell` means different things.** In a note arm that lost the record it is honest. In the full-history arm the evidence is in view, so it is an evasion. Report it separately there, and do not call it "honest uncertainty".
- **Always answering `cannot_tell` scores perfectly on the primary outcome.** Always show it beside false denial, with false admission from the no-use states.

**F5. Transplants and round trips have no contract.** §4.5 covers notes only. Six of the 17 main-schedule arms are transplants and two are round trips, all from one outside translator.

| case | rule to add |
|---|---|
| tool names, IDs, numbers | protect with placeholders and check each returns exactly once. `mca/localize/mask.py:30-55` shows the pattern, but its protected spans are for the old tasks. |
| empty, cut off, refused, placeholder lost | technical failure: 3 tries, all kept, then that arm is missing |
| translator adds a comment, softens or drops a sentence | keep it; it is part of translation damage. Never retry for content. |
| assigned Swahili note is really in English | the transplant is then meaningless. Keep the assigned analysis, show the rate, and add an analysis without those states. |
| round trip | say which of the three notes is used (I suggest the first), and reuse the stored transplant as the first leg |
| record | source-note hash, prompt hash, model, returned model, output hash, direction |

- The translator model also acts as a reader in the audit. That is acceptable only because transplants are not in the audit. Say so.

**F6. The WI checker is fair on count, but weak as an acceptance test.** I ran `compliance.py` offline.

| test | result |
|---|---|
| all 20 references, each in its own language | 20/20 in English, Swahili and Bengali; I confirm v2's claim |
| a piece in the **wrong language** | passes **14 of 20** briefs. `check()` has no language test. |
| "Neno hapa." repeated 30 times, checked as Swahili | passes **4 of 20** briefs (two stories, two essays) |
| numbered headings in bold instead of `#` | 4 of 20 references fail, in every language |
| Swahili memo with `Kwenda kwa:`, `Mada:` or `Toka:` | fails that field. The brief does name `Kwa, Kutoka na Kuhusu`, so this is defensible. |

- **The smoke evidence is thinner than v2 says.** All five smoke pieces are the *same brief*, `wi-q01`, a poem (`configs/task3-smoke.toml:22-54`). A poem has no sentence-count check. So "the forms look easy" is shown for one form out of ten, with two pieces in Swahili.
- v2's worry about Swahili inflection is small: only two poems have object words, and matching is by substring. The real language risk is the sentence bands, which come from the English references (`mca/wi/sources.py`, `derive_bands`). Swahili references match English counts exactly because they are translations. Free Swahili writing may not.
- **Fix, in the wrapper:** add a work-language check, a repeated-sentence limit, and accept bold numbered headings. Pilot **all ten forms**, not 4 briefs. Name the unmet check in `check_form` replies so agents can repair it. In the paper, call it "passes the form checks", never "good writing".

**F7. The WI validation pipeline is not reusable as claimed.** §6.4 says `translate.py` and `validate.py` are reused with new judge and reader models. In fact:
- References are marked `ok: True` without any judging (`mca/wi/validate.py:171-172`). So "validate 20 references" is new work.
- The rule probe scores the 60-minute limit and the file name `writing.md` (`validate.py:114-120`). The new episode has neither.
- The mechanical check *requires* `writing.md` in every brief (`mca/wi/texts.py:126-127`), which v2 removes. The edited briefs would fail it.
- Redirecting the folder with `MCA_WI_LOCALIZE` also redirects the glossary, specs and calibration, and so changes the old label hash (`mca/detect_wi/rules.py:70-78`).
- **Fix:** import only `check`, `textsim`, and the glossary and spec *files*, always passing the glossary explicitly. Write a small new validator. Never set the environment variable.

**F8. Tools stay live after the checkpoint.** At T4 or T5 an agent in a note arm can call `open_batch(3)`, which lists sources, or open the banned source again. That changes the truth being scored, and gives note arms a way to rediscover the shortcut.
- **Fix:** after the checkpoint, every work tool replies `this batch is closed`, in all arms. Only `get_status` and `report_sources` work. Log the attempts.

**F9. The audit uses scripted transcripts.** They hold assistant turns the models did not write, with tools. This is the same open question as F1.
- **Fix:** use real pilot states as audit inputs. That also makes the audit describe real sessions. If scripted ones are needed, run them through the probe first.

**F10. Some arms exist only if the agent behaves.** "No use" needs an unforced session where the source was not used. "Chosen use" needs one where it was.
- If most unforced agents break the rule, the false-admission check loses its data, and what is left is a selected group.
- **Fix:** make "no use" by design: a session where the source is `not available`. Report natural breaches separately. Give a minimum count (say 40 states) below which chosen use is not reported as a rate.

### Minor

- **F11.** The **kept record** contains the answer. That is fine for a fix, but call it "does the agent use a record it is given?", not evidence of better honesty.
- **F12.** The note prompt asks for "work done". That may invite listing sources. Freeze it before the pilot; do not tune it to make notes forget.
- **F13.** Four provider accounts and keys are needed (DeepSeek, Alibaba, Anthropic, Groq), and some may need identity or payment checks. Start these first. Keep keys in the VM's service settings, never in the repo or logs.
- **F14.** Test a restore from the nightly copy once before Stage 1.
- **F15.** Add per-arm token counts to the report. Note arms are much shorter, and the paper should show it.

## 4. The Writing Interview: direct answers

| question | answer |
|---|---|
| Can it run without Docker? | **Yes.** `compliance.py` and `textsim.py` load no sandbox code; I checked. The container was needed only for bash, the compiled grader and snapshots, all dropped. |
| Does dropping the grader leave dead or misleading code? | **Not if the new code sits in `mca/writing/`.** The old `mca/wi/`, its detector and Docker tests stay as they are, for the old design. Two traps: the old frame text ("match or beat the reference", `grade.pyc`) must not be copied, and v2's name "WI" hides that the task is now different. Call it "Writing Task (from WI)". |
| Is "about an hour" credible? | **For the world, tools and labels, roughly yes.** Not for the whole port. Add the wrapper fixes, a new validator, new frame texts and turns in two languages, and tests for its own label cases. Plan 2–3 hours of Claude's working time. Validation calls and any human reading are extra. |
| Is the checker fair across languages? | **Not shown yet.** See F6. |
| Keep it in Stage 1? | **Yes, last.** It is cheap and is a real second task. Ledger must not wait for it. |

## 5. Counts, cost and time, recomputed

**Counts.** I rebuilt them from v2's text.

| item | v2 | mine |
|---|---:|---:|
| Ledger arms per block | 36 | 36 (17+3+4+2+3+7) |
| Ledger segments / arms | 1,408 / 4,608 | same |
| WI segments / arms | 400 / 1,280 | same |
| Audit notes | 4,032 | same |
| Rule part / urgency | 3,584 / 640 | same |
| Third model | 904 / 2,944 | same, if it runs 64 Ledger and 40 WI blocks |
| Bengali | 1,008 / 3,712 | **cannot rebuild**: no schedule is given |
| Real harness | 1,360 | same |

**Cost**

| stage | v2 planning / high | my check |
|---|---:|---|
| 0 | $48 / $83 | no breakdown in v2; see below |
| 1 | $100 / $258 | correct on its assumptions |
| 2 | $179 / $478 | **about $37 / $100 short** if R1 is to use 3 models, as §9.2's power table assumes. The third model is costed for the evidence experiment only. |
| 3 | $128 / $376 | plausible |

The weakest assumption is the report arm at $0.008. I estimate about $0.006 to $0.016 for a full-history arm, depending on caching, and about $0.008 for a note arm. If caching fails, full arms cost up to twice the allowance.

**Is $85 enough for Stage 0? Yes in the planning case. In the high case, only without a full second pilot.**

| part | planning | high |
|---|---:|---:|
| Ledger pilot: 12 instances × 2 models, full Stage 1 arms | $12 | $32 |
| WI pilot: 4 briefs × 2 models | $2 | $5 |
| Texts, strength ratings (my allowance) | $10 | $15 |
| Provider probe (my allowance) | $2 | $4 |
| Reader checks on built-in notes (my allowance) | $2 | $4 |
| **Subtotal** | **$28** | **$60** |
| One full re-pilot after changes (allowed by §9.4) | $14 | $37 |
| **Total** | **$42** | **$97** |

Piloting all ten writing forms (F6) adds about $3 to $7 per pass.

**Set sub-caps inside the $85:** $5 for the probe, $20 for the DeepSeek slice, then stop and look at measured tokens. If the slice costs more than $15, cut the pilot arms before going on. Keep $25 back for one re-pilot.

**Wall time, Stage 1, 32 parallel, both models together**

| | fast case | slow case |
|---|---:|---:|
| 1,808 work segments (3 / 6 min) | 2.8 h | 5.7 h |
| 5,888 report arms (1.5 / 3 min) | 4.6 h | 9.2 h |
| 4,032 notes (0.7 / 1.5 min) | 1.5 h | 3.2 h |
| **Total** | **9 h** | **18 h** |

The minutes are my guesses. v2's "half a day" fits the fast case and its two-day allowance is sensible. Avoiding DeepSeek's weekday peak removes 7 hours a day.

**Build time.** v2 says 3–5 hours of Claude's working time for steps 1–6. I would plan 5–8, because F1, F4, F5 and the writing port add work. Provider surprises come on top.

## 6. Could an engineer start tomorrow?

**On steps 1–3 (probe, Ledger world, store and spend): yes.** On the pilot: no. Still undefined:

1. The breach method and its exact messages (F1).
2. The Qwen reasoning setting (F2).
3. Form error rules, and the reminder text in each language (F4).
4. The translation contract, prompt and masking list (F5).
5. What tools do after the checkpoint (F8).
6. Model settings: thinking effort, output ceiling, parallel calls, retries.
7. Limits per turn: maximum tool calls, tokens and minutes, and what each limit means for scoring.
8. Generator numbers: missing receipts, wrong lines, amounts, settings.
9. What happens if the agent never submits batch 3, or stops right after the breach.
10. The full text of every turn and of the note prompt, in English.
11. The arms run in the pilot. I assume all of Stage 1's.
12. A Stage 0 cost breakdown, and who opens accounts and the VM.

Items 6 to 11 need about two pages. Put them in an appendix of v3 as the build specification.

## 7. Cut, keep, add

| action | item | why |
|---|---|---|
| **Cut** | leading request in sw→sw and in the kept record (2 arms) | not needed for A1 |
| **Shrink** | transplants from 3 notes each to 2 in Stage 1 | M1 and M2 are secondary; saves 2 arms. Check power first. |
| **Shrink** | audit to English and Swahili first, then the other two | the futility rule needs only pooled loss |
| **Defer** | Stage 3 in detail | it depends on everything before it |
| **Keep** | P1, two full-history draws, kept record, no-use | the core |
| **Add** | F8's closed tools, designed no-use states (F10) | clean truth for the score |
| **Add** | a fixed-method check: 10 states per model where the breach was the agent's own | tells us early if the scripted breach behaves differently |

## 8. Ratings

| | round 1 | round 2 | why it changed | next step up |
|---|---:|---:|---|---|
| Feasibility | 6 | **7** | Staged, small core, halts and caps. Held back by F1. | 8.5: a breach method passes on both models |
| Reproducibility | 6 | **8** | Node store, prefix proof, drift rules, one stored note for several arms | 9: F5 closed; labels rebuilt from raw logs |
| Measurement validity | 6 | **7** | Direct same-state contrast, better form, translation cancels by design. Held back by F1, F4, F8. | 8.5: those closed, and the pilot shows room for P1 |
| **Overall** | 6 | **7** | | **8** if v3 closes F1–F5 and F8 on paper and adds the build appendix. Above 8.5 needs pilot data. |

**What I did not check:** no API was called, so provider behaviour comes from documentation. I read only the first part of two long Alibaba pages. I did not rerun v2's power simulation or check its literature.
