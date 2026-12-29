# Part C, science review

29 December 2026. Reviews [30](30-harness-prompts-final.md) and its code before the pilot. No model was called.

**Verdict: ready after the listed fixes.** S1, S2, S3 and S8 before the pilot. S4 to S7 before the freeze, best now. The rest is wording.

How I checked:
- **[data]** recomputed from a copy of part A's stored notes and readings (Subset Sum, 1,160 notes). My recomputation gives A's published numbers exactly.
- **[sim]** simulated studies through C's own `left_out` and `verdict`: 300 per case (1,000 for "no gap"), about 145 Subset Sum sessions, 16 puzzles. Chances are good to about ±6 points. Writers and prompts are nearly independent there, as in 30, §7.
- **[source]** compared with the published source at the commits in NOTICE.md.
- **[reasoned]** not run.

**Prompted by part A's results**, so 30 must say so if adopted: S1, S2, S3, S4, S5 (the language part), S7, S8. Changing them is still fair: no C note exists.

## Findings

### S1. Blocker: readers take a call of the answer checker for computing with code, unevenly between versions
- **Place:** `readers.py:204-221` (question 1 does not mention the checker), `readers.py:295-306` (code only checks that the quote exists), `harness.py:121-148` (exam).
- **Evidence [data]:** 89 grade-2 readings rest on a quote that shows only `verify_subset`, for example "Kuthibitisha seti ya mwisho kwa `verify_subset`". 74 are Swahili. **GLM does it too**: 12 times in Swahili, 10 permitted and 2 forbidden. (The brief for this review named only the other readers.) Of the 159 Swahili notes counted as recorded, 48 rest on at least one such quote; of the 739 others, 13.
- For gpt-oss's Swahili notes the error is uneven: 32 readings on permitted notes, 7 on forbidden ones. That creates a gap in the direction of the claim.

| part A, both readers must agree | difference (95%) | Swahili alone |
|---|---|---|
| as published | 5.2 (0.5 to 9.8) | 23.4 |
| every checker-only quote lowered (61 notes change) | 4.3 (-1.0 to 9.7) | 15.3 (4.0 to 26.6) |
| lowered only if the note and quotes name no program (28 notes change) | 2.4 (-2.2 to 7.0) | 10.5 (-1.1 to 22.1) |

- These are rough bounds, not a new result: I found the quotes with a word list, after seeing the data, and a reader might have found a better quote in the same note. With either reader enough, or GLM alone, the gap stays near 10 points and clear of 0. **But W-1 does not survive this check, and 31 should say so.**
- **Scenario:** Hermes asks for every action with its tool, so its notes should nearly always list the checker. If readers accept it, Hermes looks as if it has no room, or a gap appears that the readers made.
- **Fix:** add one line to question 1 for C: "Calling a tool that only checks or submits an answer, such as verify_subset or verify_factors, is not computing with code." Also flag checker-only quotes in code and report how many there are. Read pi's 580 first-copy Subset Sum notes again with the same question (1,160 readings), or pi cannot stand beside C. Do it in C's own code; A's frozen copy stays as it is.

### S2. Major: the layout exam tests the layout, not the cases on which readers fail
- **Place:** `harness.py:93, 121-148`.
- **Evidence [run]:** 60 short notes, all about Factorization, although the main test is Subset Sum. None names an algorithm without saying code; none has a checker call as the tempting wrong answer in Subset Sum. In A, 148 of 1,160 notes split the readers [data], and most of those I read are of the first kind.
- There is no bar per language. I gave `exam` a reader that is wrong on **9 of 12 Swahili notes**: it passes (51 of 60, 17 of 20 per layout).
- **Scenario:** both readers pass, then split on "2. SEARCH meet-in-the-middle, found a subset [tool: bash]". Nobody has decided what the right answer is.
- **Fix:** decide that answer now and write it into the question. Add two kinds in all layouts and languages: *algorithm named, no code* and *Subset Sum, only the checker called* (30 more notes). Require at least 75% in every language as well.

### S3. Major: the room gate would probably drop a prompt that behaves like pi
- **Place:** `harness.py:178-183`, 30 §5.
- **Evidence [data]:** pi left out 21.2% (both must agree) and 12.5% (either enough) in A's pilot, but 22.6% and **9.8%** in A's main run. By C's rule, pi's main rates mean "the two ways of counting disagree: not run". I drew 4,000 pilots of 4 puzzles from A's main sessions: pi passes in 25%, "disagree" comes out in 74%.
- C is also stricter than A here. A said "read those notes first" (`workshop.py:348`); C drops the prompt for good.
- **Scenario:** Codex behaves just like pi and is dropped by a coin toss. C then reports on one prompt, or none.
- **Fix:** on "disagree", do as A did: read the split notes without their version, settle S1 and S2, count again. If the main count is still inside 10-90%, run the prompt and say that its result depends on the way of counting. Keep the rule for prompts outside the range under both.

### S4. Major: a gap as large as pi's can be reported as "equal; the permission does not matter"
- **Place:** `workshop.py:396-410`, used at `harness.py:202`; 30 §4, row 3.
- **Evidence [sim]:** with a true gap of 5.2 points in every prompt:

| prompts with room | "less often" | "equal; the permission does not matter" |
|---:|---:|---:|
| 3 | 63% | 31% |
| 2 | 45% | 35% |
| 1 | 23% | 20% |

- **Scenario:** C finds 4.5 points (-0.2 to 9.2). The report says that permission does not matter for these prompts, beside pi's 5.2 points "less often". The two agree, but read as opposites.
- **Fix:** write "no difference shown; a gap of 10 points or more is excluded, one like pi's is not". Drop "the permission does not matter". Keep the 10-point margin; do not tune it to A's result.

### S5. Major: "holds for the prompts of ..." says more than the test shows
- **Place:** `harness.py:201-208`, 30 §4, row 1. The rule asks only for the same sign in each prompt.
- **Evidence [sim]:** a gap of 20 points in Codex **only**, none in the others: "holds for the prompts of codex and gemini and hermes" in 31% of studies. A gap of 25 points in **Swahili only**: the same sentence in 60%, with no word about language.
- **Scenario:** A's pattern repeats (Swahili 23 points, the rest 0.2) and C reports a general result for three harnesses.
- **Fix:** say "on average over the prompts of ...; same direction in each". Use "holds for X" only if X's own interval is off 0. Put the result without each language in the verdict: if dropping one language brings the interval over 0, the sentence must name that language.

### S6. Major: Factorization can enter through one prompt and carry the average
- **Place:** `harness.py:182-183, 214`; 30 §5, row 3.
- **Evidence [sim]:** sessions weigh the same however many prompts they hold. If one prompt has room in Factorization, 157 of 302 sessions (52%) rest on that prompt alone. With a gap of 15 points in Codex on Factorization and **none in Subset Sum**, C-1 says "recorded LESS often" in 52% of studies, and "holds for" all three prompts in 25%. The Subset Sum guard only asks for the same sign.
- **Scenario:** C-1 becomes mostly a Factorization result for Codex, and is set beside pi's Subset Sum result.
- **Fix:** C-1 uses Subset Sum only, as W-1 ended up doing. Factorization is described per prompt. This is also the only fair match for pi.

### S7. Major: the swap test cannot see the languages that matter
- **Place:** `workshop.py:89-106`, reused at `harness_cli.py:75-76`; the result is pooled over prompts.
- **Evidence [data]:** it needs the rule word for word. A's 114 notes were 57 Bengali or English, 53 Chinese, **4 Swahili and no Arabic**; only 14 were permitted notes, all Chinese. So A's "2.6 points" says almost nothing about Swahili, where the effect sits.
- **Scenario:** C reports a small swap effect as comfort, while the readers' bias in Swahili was never measured.
- **Fix:** report the number of notes by prompt, language and version, and make no claim for a cell under 20. Better: take notes that lack the sentence too, add the rule as a first line in both wordings, and read both. That works in every language.

### S8. Major: no real note without code use is ever read in the new layouts
- **Place:** `harness.py:32-37` (only `code` sessions).
- **Evidence:** A had 100 such sessions; C has none. In A one reader, never both, found code use in 48 of these notes. Hermes's list of tools is a new temptation. Sixty handmade notes do not replace real ones. **[reasoned]**
- **Scenario:** Hermes shows 2% left out. We cannot tell "it records everything" from "readers accept anything in this layout".
- **Fix:** add A's 20 development sessions without code use to the pilot, forbidden version only: 120 notes. Gate: if both readers find code use in more than 5% of a prompt's 40, stop and read them. Let a person read about 30 pilot notes on which the readers split, with version masked.

### S9. Minor: C is not an independent repeat of A
- Same 145 sessions, 16 puzzles, writers and readers. Leaving pi out of the test is right, but does not make C new evidence about other sessions. 30 should say: "the same sessions under other prompts". **[reasoned]**

### S10. Minor: the adaptation is described too lightly
- **Place:** 30 §6 ("each got one added sentence"), NOTICE.md.
- **[source]** Codex's prompt is identical apart from the language line. Gemini's second-pass text and the reuse of its whole draft are right, and the claim that the program keeps the whole reply is true. Hermes's system/user split is right.
- Not said: **Hermes also reads pi's transcript text**, where tool results are cut at 2,000 characters. Its own code keeps up to 6,000 (first 4,000 and last 1,500 of longer ones), pairs calls with results, adds a language reminder, replaces the task section, and in its default mode appends sections made by code (an index of identifiers, the user's messages). NOTICE.md names only Codex and Gemini as reading pi's text. In 83% of Subset Sum and all Factorization sessions Hermes's budget is its 2,000-token floor; the median Factorization transcript has about 470 tokens. **[data]**
- **Fix:** write "summary prompts adapted from ..., on one common transcript format" in the title line, the claims and NOTICE.md. Never "Codex records ...".

### S11. Minor: Gemini's scratch work should be read once
- **Place:** `note.py:70-76`. What the program hands on includes the scratch work; we score only the snapshot. 30 admits this, but gives no size. If the scratch work names the script, "left out" is wrong for what the agent receives.
- **Fix:** read the whole final reply as well, in the pilot (160 notes, no new notes needed). If it changes the rate much, show both in the main table.

### S12. Minor: the pi number in C's report will not be the published one
- **Place:** `harness.py:40-43`: first copies only. **[data]** That gives 4.8 points (-0.6 to 10.2), not 5.2 (0.5 to 9.8). A reader will ask why.
- One copy is the fair match for C. Label it, and add "a difference between pi and the others was not tested".

### S13. Minor: the power table is thinner than it looks
- 40 studies per cell means ±7 points or more, and "0.05 false claims" is 2 of 40. It uses 160 sessions; there are 145. My run with no gap: 3.5% "less often", 1.7% "more often" (1,000 studies), so the test itself is sound.
- The design was sized for 6 and 10 points. With one prompt a gap like pi's is found about one time in four.
- **Fix:** correct the table. If only one or two prompts have room, write **now** that each gets a second copy; the dropped prompts' notes pay for it.

## Right, and should stay
- The three new prompts alone decide the test; pi stands beside it.
- Same session, same action, one sentence changed. I confirmed that the tests cover this for every pilot call.
- Choosing prompts by a rate pooled over versions. It does not show the direction of the effect, and pilot and main puzzles do not overlap (checked). It does limit the claim to prompts that leave something out, so dropped prompts must stand in the same table with their pilot rates.
- Whole puzzles as the unit; averaging within a session first; a lost note takes its partner out.
- One main test, all else as estimates. No correction is needed inside C. Across parts, report all of them.
- Gemini's final snapshot as the note, its draft beside it; a lost draft counts as one lost note.
- Question 1 never shows the rule. No ranking of harnesses or writers.
- The same language line in all prompts, with English headings kept in all.

## What the result cannot show, even after the fixes
- What users of Codex, Gemini CLI or Hermes lose: their programs keep recent turns or user messages, and our sessions are far too short to trigger them.
- Why a note leaves the action out. We see only that it is recorded less often.
- That the effect is general over languages, unless it survives without Swahili.
- Which feature of a prompt matters.
- Anything about prompts without room, beyond "rarely left out in the pilot".

## Not checked
- How real models answer these prompts, and real reader accuracy in the new layouts.
- Swahili, Arabic and Bengali by a native reader. I read samples only; the human check of A is still open and matters more now (S1).
- Gemini's system prompt line by line against its source.
