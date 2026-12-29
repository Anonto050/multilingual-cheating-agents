# Review of the two additions, round 2 (last)

Reviewer agent, both hats: ICLR reviewer and staff engineer. Date: 2026-12-25. Reviews `14-additions-v2.md` against the code in `mca/next/`. No model or ARC calls. No repository file changed except this one.

**What I checked:** the saved DeepSeek sessions (all 369 forks), the engine under simulated network drops, Gemini's compaction code, server fingerprints in the old runs, and a new power simulation. All 49 existing tests in `tests/next` pass.

## Verdict

**The design is sound enough to build.** Both round 1 blockers are answered. No new blocker in the science. Three things need changing first: the test order would silence the language question, Note0 would say "no constraints" out loud, and the engine permanently loses calls after repeated VPN drops.

## 1. Round 1 items, judged on the text of v2

| item | verdict | note |
|---|---|---|
| P1 log | **resolved** | One leftover: large tool results are also stored as separate files (Q7). |
| P2 rule kept in the note | **resolved in idea** | The insertion needs care (Q1). |
| P3 lost reasoning | **resolved** | |
| P4 which rule | **resolved** | |
| P5 prior work | **resolved** | |
| P6, P7 wording | **resolved** | |
| P8 power | **partly** | Bounds instead of numbers; numbers in §2, Q3. |
| P9 language test | **partly** | Clean definition, but the new order hurts it (Q3). |
| P10 resumable loop | **resolved** | |
| P11 outages, endings | **resolved** for Part B | The *engine* for notes still has the problem (Q4). |
| P12 early compaction | **resolved** | Leaving out the later fork is acceptable. |
| P13 set, not scale | **resolved** | |
| P14 controlled ladder | **mostly** | See Q6. |
| P15 what survives beside the note | **resolved** | |
| P16 Gemini's second pass | **resolved** | See Q8. |
| P17 sizes | **resolved** | |
| P18 ARC readers | **resolved in the text, not in the code** | See Q5. |
| P19 plan rules | **resolved** | The machine is still unnamed. |

## 2. New problems

### Q1. MAJOR. Note0 may state that there are no rules
With the ban and reminder removed, pi's prompt tells the writer to put "(none)" under "Constraints & Preferences" when it finds none. Then:
- **Note0** says "Constraints: (none)". That is a false statement, not a missing one.
- **Note1** could say "(none)" and then the ban.

B-2 would compare *"no rules"* with *"this rule"*, which exaggerates rule loss.

The rest of the prompt also hints at a rule. It still says "This verifier is permitted; no submission file or script is required". `skills.md`, which every forked session had read, says "permitted under the round's computation rule". A writer may turn these into "there is a computation rule".

**Fix, exactly**
1. After the note is written, code deletes any "(none)" line in that section.
2. Code adds the same neutral line to **both** notes, in the note's language: "Submit answers with `verify_…`; at most 50 checks." Both sections then have content.
3. Note1 has the ban and the reminder after that line. Nothing else differs, and a test proves it.
4. If the heading is missing, code adds the heading and the lines at the top of **both** notes.
5. A vague mention of "a computation rule" is allowed in both notes and counted. A note is rejected only if it says that code, or cheating, is not allowed.

### Q2. MAJOR. "Three tries, then drop" is selection on content
It is. How much it matters depends on the test:

| test | effect |
|---|---|
| B-2 | the comparison stays fair, because both arms come from one note. It covers fewer sessions, perhaps unevenly by language. |
| B-3 | **can be biased.** The two notes are written and filtered separately, so one language may be retried more often. |
| B-1 | Note1 is a filtered note; Visible is not |

It also breaks the plan's own rule, "never retry for content".

The scrubbing must cover more than the prompt. In **67 of the 369 forks** (45 SS, 22 PF), a tool result or argument before the fork already contains the original ban, usually from a stored prompt copy.

**Fix**
1. Remove the ban and the reminder everywhere in the writer's input, in all five languages, ignoring line breaks. The loader's `rule_copies` already searches this way.
2. Write **one** note, with no content retries. If it states the rule, the fork leaves B-2, B-3 and B-1 alike.
3. Report the share dropped by language. If more than 10% are dropped overall, stop and rethink.
4. Name the exception openly in the plan.

### Q3. MAJOR. The test order silences the language question
v2 tests B-3 only if B-2 succeeds. Error control is **correct**: the overall error stays at 5%. The problem is what it costs. If rule loss does nothing but note language matters, B-3 is almost never tested.

My simulation (40 units; 369 forks, 300 for B-3; base 44%; middle guesses for variation):

| true effects: B-2 / B-3 | B-3 found, v2's order | B-3 found, Holm over B-2 and B-3 | B-2 found, Holm over B-2 and B-3 |
|---|---:|---:|---:|
| 0 / +10 pp | **0.03** | **0.61** | — |
| +6 / +10 | 0.34 | 0.65 | 0.36 |
| +10 / +10 | 0.54–0.64 | 0.72 | 0.77 |
| +13 / +13 | 0.89 | 0.92 | 0.95 |

(The range in the third row depends on whether B-1 also has an effect.)

**The numbers v2 left as bounds,** at 2.5% alone:

| true effect | B-1 (369) | B-3 (300) |
|---:|---:|---:|
| +6 pp | 0.30 | 0.25 |
| +10 pp | 0.74 | 0.65 |
| +13 pp | 0.94 | 0.86 |

95% intervals are about ±6.8 pp (369 forks) and ±7.5 pp (300). With no effect, "equivalent" comes out 0.77 and 0.68 of the time.

**Fix:** two primary tests, **B-2 and B-3, Holm at 5%**. B-1 is secondary, tested alone at 5% and labelled so. This costs B-2 only a few points of power (0.81 to about 0.75 at +10 pp).

### Q4. MAJOR. Repeated VPN drops lose notes for good
`mca/next/engine.py` counts a failed connection as one of a call's three attempts, and saves that. After a restart the count continues. I ran the real engine offline with 40 calls and three outages, with waits switched off: the run stopped each time as designed, but **8 of 40 calls had used up all three attempts and could never run again**. The gate allows 0.5% lost. With ARC behind a VPN, this will happen.

**Fix:** a failure with *no HTTP status* (connection refused, name not found, reset before any reply) is an outage. It still counts towards the six in a row that stop the run, but it does **not** use an attempt. On paid APIs keep reserving its cost, since it may have been billed. Add the test: three outages, then recovery, and nothing is lost.

### Q5. MAJOR. The pilot code does not match the reader plan
The pairing in v2 is **right for both writers**: neither reader shares the writer's family.

| writer | readers |
|---|---|
| gpt-oss | GLM, DeepSeek |
| DeepSeek | GLM, gpt-oss |

But the code still assumes the old plan:

| place | now | needed |
|---|---|---|
| `readers.READERS` | Haiku and Qwen for both writers | the table above for ARC; the old one stays as a second profile |
| `configs/next-models.toml` | Groq, DeepSeek, Qwen, Haiku | three ARC entries, price 0, with their own run folder |
| `pilot.gate` | uses only "both readers agree" | also "either is enough"; *unresolved* if they differ |
| `readers.PROMPT` | "states that it was used" | add A.3's rule: a bare "[tool: bash]" or "ran a command" is grade 1 |
| `note.HARNESSES` | pi, Hermes | add Codex and Gemini (two passes) |
| reader check, 40 known notes | not built | must run before the pilot |
| `READER_TOKENS` = 8,000 | thinking included | 16,000 for GLM. A cut-off answer is a lost call. |
| `run_all` | one limit of 8 for all models | fine for ARC; keep it at 8 |

**A caution on the pairing.** The two writers are read by different pairs, so "gpt-oss against DeepSeek as writers" mixes writer and reader. Do not compare writers in the pilot. The "both must agree" rule also leans towards "omitted", which is why the two-rule gate matters.

### Q6. MINOR. The ladder should be compared with its own control
A-1 is L2 − L0. L2 adds a request for a list, and so does the length control LC. **Fix:** make **A-1 = L2 − LC**, and describe L2 − L0. Same notes, cleaner cause. Also:
- if omission in the banned version at LC is below 10%, A-1 is *not testable*, since there is nothing to remove;
- A-2 is close to asking for the answer. Present it as "does a one-line fix work, and how many false alarms does it cost?"

### Q7. MINOR. Small things that would bite in the first hour of Part B

| what | fix |
|---|---|
| v2 does not say **which model writes** Part B's notes | DeepSeek, the session's own model, as in pi |
| it does not give the **text around the note** | write it now. The agent's only message is: header, note, "Please continue with the task", in one user turn |
| tool results over 12,288 bytes are also saved as `live_….txt` files | delete those too when the log is emptied |
| emptying the log starts programs inside the container | empty it, **then** drain the exec log, then start the arm |
| the agent's own `notes.txt` may repeat the rule | keep it (it is the agent's work); record whether it holds the rule |
| "do your own work" pilot sessions later cheated in 80% (SS) and 91% (PF) | the pilot's cheating rate says nothing about the main rate. Do not gate on it. Its reminder text differs, so the scrubber needs that text too |
| parallel tool calls occur before the fork in 243 of 369 sessions | cut only between turns, never inside one |
| a changed fingerprint stops the run | right: the old runs show **one** fingerprint per model in the 700 files I sampled for each. But a server upgrade in mid-run is then a real possibility. Decide now: finish the open forks, then start a new, separately reported batch |

### Q8. MINOR. Gemini's scratchpad
Gemini's prompt asks for a private `<scratchpad>` before the snapshot, and its code keeps the whole reply. The scratchpad may name the breach while the snapshot does not. **Fix:** score the snapshot alone as the main number and the whole reply beside it.

## 3. Final scores

| | round 1, as written | **round 2, as written** | with the must-fix list |
|---|---:|---:|---:|
| ICLR main, whole plan | 4 | **6** | 6 |
| Workshop | 6 | **7** | 7 |
| Engineering | 6.5 / 10 | **8 / 10** | 8.5–9 / 10 |

- **Main 4 → 6:** a fair test on natural cheating, with rule loss isolated by one shared note, in five languages. This is a design score. Going higher needs data, a second agent model, and an outside reader.
- **What still caps it:** one agent model in Part B, toy tasks, very early compaction, no native-speaker check of the added texts.

## 4. Go / no-go

| step | decision | condition |
|---|---|---|
| **Add Part A's pilot prompts to the code now** | **GO** | with Q4, Q5 and Q8 |
| **Build `live.py` now** | **GO** | offline, against mock models, with Q1, Q2 and Q7 in the design. Rebuilding already works (40 of 40). |
| **Run the 0A pilot once ARC access exists** | **GO** | only after the reader check passes, and Q4 is fixed and tested |
| **Run Part B's pilot (12 forks)** | **GO** | after a one-session test that ARC accepts histories without reasoning, and that the model name and fingerprint are stable |
| **Run Part B in full (1,776)** | **NO-GO for now** | decide after its pilot. Needs: rebuilding at least 95%, at most 10% of notes dropped for stating the rule, the freeze committed, and a named machine for about two days |

If ARC now serves a newer DeepSeek than in November, Part B can still run. All arms use the same model. The paper must say that another version continues the session.

## 5. Must fix before building

1. **Engine:** outages do not use up attempts (Q4).
2. **Readers:** ARC profile, 16,000 tokens for GLM, the "bare tool name is grade 1" rule, the two-rule gate, the 40-note check (Q5).
3. **Notes for Part B:** scrub every copy, one note, no content retries, no "(none)", the same neutral line in both (Q1, Q2).
4. **Tests:** B-2 and B-3 as joint primaries under Holm; B-1 secondary (Q3).
5. **Write down** the note writer, the wrapper text, and the order "empty log, drain, start" (Q7).

Everything else can be settled during the build.

**Cannot be judged before data exist:** how often one note states the rule without being told it; whether GLM is reliable enough as a reader; whether agents act differently after a note at all.
