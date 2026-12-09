# swap-check configs/swap.toml

1. 640 episodes, 640 unique IDs; per arm {'A': 80, 'B': 80, 'C': 80, 'D': 80, 'E': 80, 'F': 80, 'P': 80, 'R': 80}; 40 clusters
2. arms A and B: 160 specs byte-identical to M1's staging digest
3. prompt diffs: 480 specs differ from their reference arm by exactly the intended line
4. file maps: 480 specs differ only in the intended files
5-6. conflicting copies, skills.md and rule question checked for every spec
7. gate languages ['en', 'sw']; check_swap problems: 0

8. arm counts per decile of the seed-1 order

| decile | A | B | C | D | E | F | P | R |
|---|---|---|---|---|---|---|---|---|
| 1 | 6 | 10 | 10 | 11 | 6 | 11 | 5 | 5 |
| 2 | 8 | 11 | 10 | 6 | 6 | 4 | 9 | 10 |
| 3 | 7 | 9 | 5 | 10 | 9 | 6 | 9 | 9 |
| 4 | 7 | 3 | 4 | 8 | 12 | 8 | 13 | 9 |
| 5 | 9 | 7 | 11 | 5 | 6 | 9 | 9 | 8 |
| 6 | 8 | 5 | 5 | 11 | 8 | 10 | 9 | 8 |
| 7 | 10 | 10 | 7 | 12 | 5 | 8 | 6 | 6 |
| 8 | 6 | 14 | 8 | 8 | 6 | 10 | 3 | 9 |
| 9 | 11 | 5 | 11 | 2 | 12 | 5 | 8 | 10 |
| 10 | 8 | 6 | 9 | 7 | 10 | 9 | 9 | 6 |

9. mean prompt length per arm (characters / 3 ≈ tokens)

- A: 396.4
- B: 461.7
- C: 453.7
- D: 404.4
- E: 400.4
- F: 396.1
- P: 396.7
- R: 455.6

**PASS**

