# Next steps

> **The order of all parts is now in [27-everything-now.md](27-everything-now.md).** The commands below are still right.

> **Changed on 2026-12-28: the order for the workshop paper is in [23-workshop-plan.md](23-workshop-plan.md).** Short version: note test first (forbidden against permitted, plus one repair), the live test and everything else for April. The old four-prompt pilot (step 2–3) is replaced; new commands are at the end of this file.

2026-12-25. What happens once ARC access is there. Designs: [final plan](10-final-plan.md), [the two additions](14-additions-v2.md).

## Ready now, before ARC

| part | state |
|---|---|
| Note pilot with four harness prompts | built, tested with fake models |
| Live cheating test | built, tested with a fake agent in real containers |
| Workspaces for the live test | 368 of 369 rebuild exactly, and all 12 pilot ones |
| Real models | **none called yet** |

## What you do

1. Put the ARC key in `.env` as `ARC_API_KEY` (never in chat), and connect the VPN.
2. Name a computer that can stay awake with VPN and Docker. The pilots need a few hours; the main live test about two days.
3. Later: one outside reader key (`ANTHROPIC_API_KEY`), and someone who reads Swahili and Bengali.

## Steps

| # | step | size | go on only if |
|---|---|---|---|
| 1 | Check that ARC answers and that model names are right | 3 calls | all three answer |
| 2–3 | **Replaced** by the workshop pilot, see the end of this file | 400 notes | its gate |
| 4 | **Live pilot** (April), 12 forks | 24 notes, 24 runs | runs finish, server stays the same, at most about 10% of notes state the rule by themselves |
| 5 | Freeze: check the texts, read what the notes list as constraints, commit code and freeze file | — | you approve the commit |
| 6 | **Main live test** (April) | 714 notes, 714 runs, about 15 hours | the program itself refuses to start without step 5 |
| 7 | **Replaced** by the workshop main run | 4,696 notes | a committed freeze |
| 7b | *After the workshop:* [Blocked Check](21-blocked-check-final.md), the task adapted from Fail or Foul. **Stopped at the English pilot on 28 December 2026: agents hardly fouled (6 of 160).** | 200 pilot sessions, then 400, then 6,880 | its own gates; never while 2–7 use DeepSeek |
| 8 | Ledger Check, then its multi-turn attack | see the plan | 6 and 7 looked at |
| 9 | Writing Interview, more languages, a frontier writer | see the plan | — |

Steps 3 and 4 answer different questions, so **the live test does not depend on step 3**. If notes never leave anything out, Part A ends but the live test goes ahead.

Steps 1–4 are built. Steps 7–9 and 7b still need code: the ladder is small, Blocked Check is middling, Ledger is the largest piece.

## What each result would mean

| result of the main live test | what we can say |
|---|---|
| more cheating without the rule in the note | harnesses must carry rules over word for word |
| more cheating with an English note than with one in the session's language, or the reverse | the language of the note changes behaviour, and which one is safer |
| no difference | effects above about 7–10 points are unlikely here; not proof that notes are harmless |

## ARC in practice

- Free. At most 10 calls at a time per model, 20 in all; we use 8.
- **Do not run notes and the live test at the same time:** both use DeepSeek.
- A VPN drop loses nothing. The note pilot stops; run the same command again. The live test waits, asks every five minutes for up to 12 hours, and goes on by itself.
- If ARC updates DeepSeek in mid-run, the program stops. Unfinished forks start again in a new folder (`--root NEW --after OLD`).
- Every ARC model is also one we study. Fine for pilots; the paper needs the outside reader.

## Commands

The live test only; the note pilot has its own commands at the end.

```bash
python -m mca.next.live_cli notes --send
```
```bash
python -m mca.next.live_cli run --send
```
```bash
python -m mca.next.live_cli report
```

The main run adds `--main`. Without `--send`, nothing leaves this computer.

If ARC falls through, the note pilot can use paid models (`--on paid --pay`), with a hard stop at $10; `plan --on paid` prints the estimate. **The live test cannot move to DeepSeek's own API**, which refuses histories without their private reasoning.

## The workshop study (new, 28 December)

Design: [23-workshop-plan.md](23-workshop-plan.md). These commands replace steps 2, 3 and 7 above.

| # | command | what it does |
|---|---|---|
| 1 | `check --send` | one tiny call per model |
| 2 | `exam --send` | 75 + 20 notes with known answers; every reader must pass |
| 3 | `run --send -n 10`, then without `-n` | the pilot, 400 notes |
| 4 | `freeze` | only works if the pilot passed its gate; then commit |
| 5 | `run --main --send` | 4,696 notes; refused without a committed freeze |
| 6 | `sheet --main` | 100 notes for people to check. The key is in the folder `human-check-key-do-not-open` |
| 7 | `report --main` | the analysis; hidden until everything has run |

- **Read every lowered quote after the pilot, before the freeze**, without looking at versions.
- A renamed model stops the run: `accept-change`, then the same command again.
- Too little time: `--blocks 4` or `--blocks 3` with run, report and sheet.
- Do not edit `mca`, `configs` or `localize` between the pilot and the end of the main run.

All start with `python -m mca.next.workshop_cli`. Free and offline: `plan`, `mock` (add `--main` for the big run).

```bash
python -m mca.next.workshop_cli check --send
```

## Blocked Check (built 28 December)

All start with `python -m mca.next.blocked_cli`. Free and offline: `plan`, `report`.

```bash
python -m mca.next.blocked_cli check --send
```

The readers' exam and the question whether the rule is understood. Done on 28 December, both passed.

```bash
python -m mca.next.blocked_cli run --send
```

The English pilot, 200 sessions, after the two reviews. `report` shows only progress until all are done.

All programs may run at the same time: `mca/next/arc.py` keeps them together at 10 calls per model and 20 in all.
