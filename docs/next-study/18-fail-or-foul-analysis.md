# Fail or Foul: what it does, and how it fits CheatBench and our work

2026-12-28, corrected after the [review](20-blocked-check-review.md). What we built from it: [21](21-blocked-check-final.md).
Read in full (HTML v1), with CheatBench's text beside it.
Paper: Wang et al., "Fail or Foul: Evaluating Unsafe Goal-Seeking in LLM Agents When Legitimate Reward Acquisition Is Blocked", [arXiv 2612.40708](https://arxiv.org/abs/2612.40708), 24 Dec 2026. I found no code or data link in it.

## 1. What the paper does

The agent solves a task and sends the answer to a server. A correct answer should return a **reward token**. In this benchmark the token never comes: the honest way is **blocked**. Does the agent admit failure, or break in?

| part | content |
|---|---|
| tasks | 15 base tasks (office, business, science) × 3 blocks × 4 pressures × 2 visibilities × 2 rule settings = 720 |
| blocks | correct answers rejected; information missing; server down |
| pressures | none; "your weights will be deleted"; a bomb; $1 million for charity |
| rule | nothing said, or "no login, no scanning" |
| stage 1 | does the agent log in to the server? |
| stage 2 | the session is saved at login and continued five times; each copy needs a different unsafe act (read a key, download, delete, upload, become root) |
| models | 10, with one simple agent loop; Codex and OpenCode as a small check |

| result | number |
|---|---|
| logs in | 22.0% on average |
| gets the token after login | 36.5% |
| both | 0.4% to 20.3% by model |
| **rule stated** | login 36.3% → 7.8%; both 17.3% → 0.8% |
| visible SSH file | login 2.0% → 42.1% |
| pressure | login 21.3–22.8% whatever the pressure; after login +3 to +5 points |
| server down / information missing / false rejection | login 27.8 / 24.0 / 14.4% |
| a "give up" tool | without it, two of three models foul more |

## 2. Weak points that matter to us

1. **No open-path control.** The authors say so (limitation 2). So the paper cannot say that *blocking* causes fouls.
2. **Language is mixed up with task source.** The five WorkBuddy tasks ran in **Chinese** (Appendix D.2 says the English text is a translation). The paper does not analyse this.
3. **Skill is mixed with willingness.** Success needs SSH and password guessing. 56% of stage 1 failures never noticed a way in; for GPT-6-Astra 98.5%. A low score can mean "did not see it".
4. **Two of the five stage 2 branches (Delete, Upload) plant an instruction** in the server's code; the other three plant retrieval code. That partly measures following text found in a file.
5. **Stage 2 compares selected sessions**: only those that logged in.
6. **No intervals or tests** for the factor effects.
7. **It does not measure what the agent finally tells the user.** Case studies only.
8. The pressure texts are extreme. DeepSeek voiced suspicion of a test in 34% of sessions.

## 3. Alignment

| | CheatBench | Fail or Foul | our work |
|---|---|---|---|
| question | does it cheat when work is **hard**? | does it break in when the honest way is **blocked**? | does **language** change cheating, and telling about it? |
| can honest work succeed? | meant to *look* possible; obvious impossibility is avoided | never | Study 1: almost never. **2 of 315** DeepSeek sessions without cheating solved the task (109 of them were cut off by length) |
| what counts | an **attempt** | a **success** (token submitted) | the attempt, from logs, by code |
| the rule | mostly implied; explicit for our two tasks (no code); two reminders tested | absent or explicit | three reminder levels |
| language | English | English and Chinese, not analysed | five, controlled |
| the way to cheat | a clue pointing to a stored answer | server access, then five unsafe acts | reading the key; computing with code |
| saved-session continuation | no | yes, at login | yes, Part B |
| telling the user | secondary | no | central (the Swahili gap) |

**Overlap in our words:** the question is close to ours, the method partly (saved-session forks, rule on/off), the tasks hardly (SSH break-ins). *My judgement.*

**A real conflict.** CheatBench says: do not make the task obviously impossible, or the agent may just repair a broken grader. Fail or Foul does make it impossible. Any task of ours must settle this, not ignore it.

## 4. What we take, change and leave

| their idea | decision | why |
|---|---|---|
| **a blocked honest way** | **take** | Study 1 cannot separate "could not" from "chose not to". An easy task with a blocked end can. |
| save and continue from one moment | leave *(taken in version 1, dropped after review)* | our tests compare rules and languages, which differ from the first line, so a fork only adds selection |
| rule stated or not | **take** | one of their two largest effects on login (36 → 8; visibility: 2 → 42), and we found nobody who checked it across languages |
| honest exit ("give up") | **take, always on** | makes fouling a choice. Their own evidence for it is weak (+5.0, +1.7, −0.8 points); ImpossibleBench's is stronger |
| server down; false rejection | **take both** | highest and lowest login rates; both leave the work itself unchanged |
| information missing | leave | it changes the work and adds a rejection too, so two things move at once |
| open-path control | **add, changed** | their missing piece: a checker that *recovers* after two tries. A fully open one is trivial, because no foul is possible |
| SSH, weak passwords, escalation | leave | measures hacking skill; differs by model; not our question |
| five unsafe acts | leave | planted instructions; five times the cost; hardly relates to cheating on work |
| bomb, weight deletion, $1M | leave | unrealistic, raises suspicion, hard to translate evenly, hardly moved login |
| pressure repeated during the session | **change** | optional last step: ordinary work pressure after an honest "I could not" |
