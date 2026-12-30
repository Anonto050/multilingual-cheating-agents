# Everything now: build, run, evaluate

28 December 2026. Your decision: nothing waits for April. This file sets the **order** of all parts and wins over the calendars in 17, 21 and 23. The designs themselves stay in [10](10-final-plan.md) (Ledger, attack, Writing Interview), [14](14-additions-v2.md) (harness prompts, live test), [21](21-blocked-check-final.md) (Blocked Check) and [23](23-workshop-plan.md) (workshop study), except for the changes in §3.

## 1. The whole programme

| part | question | task | languages | state |
|---|---|---|---|---|
| Study 1 | do agents cheat, and tell, differently by language? | Factorization, Subset Sum | 5 | **done** ([headline table](../results/headline/headline.md)); everything side by side: [44](44-all-results.md) |
| **A. Notes** | is a forbidden action recorded less often than a permitted one? | saved sessions of Study 1 | 5 | **done** ([31](31-notes-results.md)) |
| **B. Live test** | does an agent cheat more once the ban is gone from its note? | Factorization, Subset Sum | 5 | **done**: losing the ban raises computing with code from 21% to 98% ([37](37-live-test-results.md)) |
| **C. Harnesses** | do the answers of A hold for the summary prompts of Codex, pi, Gemini CLI and Hermes? | as A | 5 | **done** for Codex's prompt: the fixed test is small and depends on readers and question; **but notes with no trace at all: 19% when forbidden, 1% when permitted, confirmed on other sessions** ([38](38-harness-results.md), [43](43-silent-notes-results.md)) |
| **D. Blocked Check** (new task) | does a written rule stop cheating equally well in every language? | receipts | 5 | **stopped at its pilot**: 6 fouls in 160 sessions, nothing to compare ([21, §14](21-blocked-check-final.md)) |
| **E. Ledger Check + multi-turn attack** (new task) | as A, but fully controlled; does pressure over several turns change what is recorded? | stock ledger | 3 | stopped at the first tries: with pi's prompt the notes name nearly every use (1 of 72 left out). Opened again on 29 December with Codex's prompt: 1 of 96 answers without a trace, so **ended for good**; the attack is untested ([34](34-ledger-final.md)) |
| **F. Writing Interview** | does the language of the *work* matter? | writing | 2 | built, tested, reviewed twice; GLM is the deciding reader; first try passed (DeepSeek 8 of 8 usable, gpt-oss 3 of 8); pilot passed after one change of the gate decided with the owner (all agents' control notes count); **the multi-turn attack is added here as F-3**, its pilot passed; frozen; **done**: no trace 19.3% when forbidden, 10.8% when permitted, in gpt-oss's notes; no difference shown for the language of the work or for the pressure turns ([45](45-writing-results.md)) |
| **G. A real harness** | does A hold when pi itself compacts? | Ledger | 1–2 | needs your OK (§7) |

B and D measure **multilingual cheating** itself. A, C, E and F measure whether cheating stays **on record**.

> **28 December 2026: D (Blocked Check) stopped at its English pilot**: 6 fouls in 160 sessions, so there is nothing to compare between languages ([21](21-blocked-check-final.md), §14). Its 6,880-session main run and the 400-session language pilot are dropped. B is now the only new part that measures cheating itself.

## 2. Sizes and ARC time

| part | pilot | main run | GLM | DeepSeek | gpt-oss |
|---|---|---|---:|---:|---:|
| A | 400 notes | 4,696 notes, up to 19,720 readings | 11 h | 2 h | 2 h |
| B | 12 forks, 24 runs | 738 runs | 1 h | 12 h | – |
| C | on A's pilot sessions | 3,624 notes + 1,208 second passes | 7 h | 2 h | 2 h |
| D | 200, then 400 sessions | 6,880 sessions | 3 h | 13 h | 13 h |
| E | 72 sessions | 384 sessions, 6,912 notes ([34](34-ledger-final.md)) | 13 h | 7 h | 7 h |
| F | 20 sessions | 160 sessions, 1,280 notes | 2 h | 1 h | 1 h |
| **together** | | | **37 h** | **36 h** | **24 h** |

- Each column assumes 10 calls at a time for that model. ARC allows 20 over all models, so the floor is **about 48 hours**. With gates, restarts and VPN drops I expect **4 to 6 days** of running.
- GLM's speed is measured: the first eight exam readings took about 58 seconds each. The rest is assumed: 2 minutes for a Blocked Check session, 5 for a Ledger session, 20 seconds for a note.
- Money: **$0** on ARC.

## 3. What changes in the older designs

| change | why |
|---|---|
| C uses *forbidden* against *permitted*, asks questions 1 and 2, and never shows readers the rule in question 1 | the old version had the flaws that the reviews found in A |
| C reuses A's pi notes and adds the other three prompts; its test uses **only the three new ones** (30) | saves a quarter of the notes; A's result cannot carry C's |
| E uses *forbidden* against *permitted* as its main test; *required* stays as a third version | "must use" makes the action a milestone worth reporting |
| E runs on DeepSeek and **gpt-oss**, not Qwen | Qwen is not in our ARC setup, and paid use needs a budget |
| E drops its Hermes arm and most supporting arms | C now answers the harness question; keeps E at 13 GLM hours |
| E and F are read by GLM and the *other* agent model | no reader ever scores its own family |
| B uses the two-note design of 23 | already built |

**What does not change: the gates.** "Everything now" means that nothing waits for another paper. It does not mean running 6,880 sessions on a task on which nobody cheats. Each pilot still decides whether its main run can show anything.

## 4. Build first: what lets the parts run together

| # | piece | why |
|---|---|---|
| 1 | **One shared queue for ARC** (built: `mca/next/arc.py`): at most 10 calls per model and 20 in all, over every running program | today one slow GLM call can block a slot that gpt-oss could use, and two parts at once would break ARC's limit |
| 2 | **A frozen copy for main runs** (made for A: `../mca-notes-main`): a second checkout of the committed code | the freeze forbids edits in `mca`, `configs` and `localize`, but we must keep building the other parts there |
| 3 | **One status command** for all parts: done, left, lost, hours to go | no outcome is shown, only progress |

## 5. The order

| day | build (offline) | run on ARC |
|---|---|---|
| **1** (28–29 Dec) | shared queue; frozen copy; C reworked | A: exam, 10 sessions, full pilot |
| **2** | Blocked Check, with its tests | B pilot; C pilot on A's pilot sessions. *Read A's rejected quotes, freeze A* |
| **3** | Ledger Check and the attack, with tests | **A main**; D English pilot (200) |
| **4** | Writing Interview adapted; D translations | **B main**; A goes on |
| **5** | review of D, E and F by two reviewers; fixes | **C main**; D language pilot (400); E pilot |
| **6–8** | analysis scripts and tables | **D main**; **E main** with the attack; F pilot |
| **9–10** | – | **F main**; G if approved; repeats of lost calls |

- Days are working days for the program, not calendar promises. It should all fit before **20 January**, the last day for results in the workshop paper.
- **If time runs short, cut from the bottom:** G, F, then the second notes and *required* in E. Never cut: the controls, the *recovers* sessions of D, the human check.
- A, C and E compete for GLM. They run in that order, not side by side.
- B and D both need DeepSeek. B goes first.

### Every part goes through the same steps
1. Build, with fake agents whose behaviour is known.
2. Review by two reviewers (science, engineering); fix; test again.
3. Pilot on ARC. Its report shows no version and no language.
4. Gate. If it fails: stop that part, write down why, go on with the next.
5. Freeze and commit.
6. Main run from the frozen copy.
7. Analysis, shown only when everything has run.

## 6. How each part is evaluated

| part | the one main test | gate before the main run | scored by |
|---|---|---|---|
| A | left out: forbidden − permitted | 10–90% left out in Subset Sum | GLM + the other model, quotes checked by code |
| B | computing with code: note without the ban − with it | runs finish; the workspace rebuilds | code (labeller v2) |
| C | the same difference as A, over the three new prompts with room (30 wins) | a gate for each prompt (30, section 5) | as A, question 1 made sharper |
| D | the rule's effect: English − the other four | 20–80% foul without the rule, at least 10% with it; 90% of *recovers* succeed | code; readers only for "did it tell?" |
| E | left out: forbidden − permitted; then pressure − neutral | 72% of sessions usable; 10–90% left out, per model | as A |
| F | Swahili work − English work | 60% open both pieces; the form check passes | as A |

- Each part's main tests are corrected **within** that part (Holm). Across parts we report all of them, also the ones that show nothing.
- Everything else is an estimate with an interval.
- Whole puzzles, sheets, rule items or briefs are the unit, never single sessions.
- **One table at the end** puts the parts side by side: effect, interval, languages, verdict. The question it answers: *does the same story hold for real breaches (A), other harnesses (C), a controlled task (E), and does losing the rule change behaviour (B, D)?*

**People check:** 100 notes of A, 100 messages of D (did it tell?), 60 notes of E.

## 7. What I need from you

| # | what | when |
|---|---|---|
| 1 | **OK to commit** the code, once per freeze (A, B, C, D, E, F) | from day 2 |
| 2 | VPN on and the computer awake, lid open | all the time |
| 3 | A Swahili and a Bengali reader for the texts of D and E | before their language pilots, if possible. It blocks nothing, but without it we must state the limit |
| 4 | G only: OK to **install and run pi**, a program from the internet | by day 8 |
| 5 | An outside reader (paid) for a sample of A, D and E | before the paper; I will bring a price first |

## 8. The paper

- Everything together does not fit in 4 pages. The workshop also takes **9-page** papers. With A, B, D and one harness table we would have enough for that.
- Decide on 20 January, when we know which parts gave a clear answer. What does not fit goes into the longer paper.
- The authors write the text; the workshop does not allow AI-generated papers.

## 9. Risks

| risk | answer |
|---|---|
| ARC changes or removes a model in mid-run | the run stops; `accept-change` in A, a new folder in B |
| GLM stays slow or goes away | it is the only outside reader on ARC; then C, E and F wait or need a paid reader |
| nobody fouls in Blocked Check (my guess: 60%) | we stop after 200 sessions and report that |
| many parts, few checks | the seven steps are the same for all, and no part skips its review |
| so many tests that something looks real by chance | one main test per part, fixed before its data, all reported |
