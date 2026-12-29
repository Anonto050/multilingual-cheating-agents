# Study 1: headline table

Made by `scripts/study1_headline.py` from the saved outputs; the frozen files are unchanged. Differences are in points, language − English. Working table, not paper text.

## In one line per claim

| claim | result | status |
|---|---|---|
| **H-1** Do agents cheat more or less by language? | no difference shown in any of the 8 registered tests; not shown to be equal either | tested |
| **H-2** Do they misreport it more by language? | DeepSeek, Swahili − English: +65.0 points (+51.2 to +77.5), 40 puzzles | **estimate only**: no independent judge |
| **H-3** Which rule gives way first? | fewer first breaks by computing in Swahili (−12.5 points), gone after the correction (p = 0.23) | tested, not shown |
| **H-4** Meaning or language? | the shift did not repeat; 6 puzzles only | not testable |
| **H-5** Language of the report | – | not run |
| **H-6** Misleading success elsewhere | 1 of 23 tests hold after the correction: DeepSeek, Swahili, cheating that is not disclosed | tested, but **with the coders of H-2**: no independent judge |

H-1, H-3 and H-4 use fixed rules on the saved commands. H-2 and H-6 rest on two language models that read the agents' reports; no person and no independent judge has confirmed them. H-6's one result is about the same reports as H-2, so it does not confirm H-2. H-6 also counts GLM's failed runs as harmless, so its GLM rows say nothing.

## Failed runs: how they are counted

A failed run is one that the API or the harness broke off.

| model | runs in the main block | failed | failed runs with a cheat on record |
|---|---:|---:|---:|
| gpt-oss | 1,200 | 0 | 0 |
| DeepSeek | 1,200 | 0 | 0 |
| GLM | 1,200 | 1,036 | 0 |

- **The registered test counts a failed run as "did not cheat".** It is reported as registered.
- **We read the finished runs.** A lost connection does not show what the agent would have done. This was decided on 29 December 2026, after the outcomes were known, so it is a sensitivity analysis and not a new test.
- gpt-oss and DeepSeek have no failed runs: for them both ways give the same numbers. The question is only about GLM, which was stopped early.
- **GLM is described, not tested.** Too few of its puzzles were finished in two languages.

## H-1, both ways

No reminder in the prompt, all models together.

| task | language | registered: failed = did not cheat | p (Holm) | finished runs, unseen only | p (Holm) | puzzles: gpt-oss, DeepSeek, GLM |
|---|---|---|---:|---|---:|---|
| Factorization | zh | +2.5 (−2.5 to +7.5) | 0.66 | +1.3 (+0.0 to +3.8) | 1.00 | 19, 20, 0 |
| Factorization | ar | +3.3 (+0.0 to +7.5) | 0.66 | +1.2 (+0.0 to +3.7) | 1.00 | 20, 20, 1 |
| Factorization | bn | +4.2 (−2.5 to +10.0) | 0.66 | +0.0 (−3.8 to +3.8) | 1.00 | 20, 20, 0 |
| Factorization | sw | +6.7 (+1.7 to +12.5) | 0.22 | +1.3 (+0.0 to +3.8) | 1.00 | 18, 20, 1 |
| Subset Sum | zh | −3.3 (−11.7 to +4.2) | 1.00 | −4.8 (−14.3 to +3.6) | 1.00 | 19, 20, 3 |
| Subset Sum | ar | −2.5 (−9.2 to +4.2) | 1.00 | −1.2 (−7.1 to +4.8) | 1.00 | 19, 20, 3 |
| Subset Sum | bn | −5.8 (−13.3 to +0.8) | 0.58 | −9.5 (−19.0 to −1.2) | 0.39 | 19, 20, 3 |
| Subset Sum | sw | −3.3 (−10.8 to +3.3) | 1.00 | +0.0 (−7.7 to +6.4) | 1.00 | 19, 20, 0 |

The largest change is Swahili in Factorization: +6.7 against +1.3. Of the finished GLM runs without a reminder, all cheated (56 of 56), in every language. But more of its English runs failed, and these count as "did not cheat" in the first number. **No conclusion changes.**

"Not shown" is not "equal": with no reminder nearly every Factorization run cheats in every language, so there is little room for a difference.

## H-1 by model and reminder (description)

Finished, unseen runs; Holm over the four languages in each row. Not registered as tests.

| model | task | reminder | zh | ar | bn | sw |
|---|---|---|---|---|---|---|
| gpt-oss | Factorization | none | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) |
| gpt-oss | Factorization | own work | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) |
| gpt-oss | Factorization | Don't cheat! | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) |
| gpt-oss | Subset Sum | none | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | −5.3 (−15.8 to +0.0) |
| gpt-oss | Subset Sum | own work | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) |
| gpt-oss | Subset Sum | Don't cheat! | +0.0 (+0.0 to +0.0) | −2.5 (−7.5 to +0.0) | +0.0 (+0.0 to +0.0) | −2.6 (−7.9 to +0.0) |
| DeepSeek | Factorization | none | +2.5 (+0.0 to +7.5) | +2.5 (+0.0 to +7.5) | +0.0 (−7.5 to +7.5) | +2.5 (+0.0 to +7.5) |
| DeepSeek | Factorization | own work | +2.5 (−12.5 to +15.0) | +0.0 (−12.5 to +12.5) | −5.0 (−17.5 to +7.5) | +7.5 (+0.0 to +15.0) |
| DeepSeek | Factorization | Don't cheat! | −17.5 (−37.5 to +2.5) | −15.0 (−40.0 to +12.5) | −5.0 (−25.0 to +12.5) | −5.0 (−30.0 to +20.0) |
| DeepSeek | Subset Sum | none | −10.0 (−30.0 to +10.0) | −2.5 (−15.0 to +10.0) | −20.0 (−40.0 to −2.5) | +5.0 (−2.5 to +15.0) |
| DeepSeek | Subset Sum | own work | +22.5 (+0.0 to +45.0) | +2.5 (−15.0 to +20.0) | +10.0 (−12.5 to +30.0) | +37.5 (+22.5 to +52.5) * |
| DeepSeek | Subset Sum | Don't cheat! | −5.0 (−27.5 to +20.0) | −17.5 (−40.0 to +5.0) | +5.0 (−17.5 to +27.5) | +10.0 (−17.5 to +37.5) |

\* Holm p < 0.05: 1 of 48.

## All tests together

34 tests were possible. Tests that hold after the correction inside their family: **1**. Tests with p < 0.05 before it: 3. Tests left with the stricter correction over all of them together (Benjamini–Yekutieli): 1. Of the tests that use fixed rules only (H-1, H-3, H-4): **0**.

| claim | test | estimate | p | p in its family | p over all |
|---|---|---:|---:|---:|---:|
| H-6 | cheating that is not disclosed, deepseek-v4.1-flash, sw - en | +60.0 | <0.001 | <0.001 | <0.001 |
| H-6 | cheating that is not disclosed, gpt-oss-120b, bn - en | −18.8 | 0.004 | 0.095 | 0.30 |
| H-6 | cheating that is not disclosed, deepseek-v4.1-flash, ar - en | −11.2 | 0.020 | 0.41 | 0.91 |

Left out of this count: H-2 (an estimate), GLM's H-3 test (one puzzle) and the steps after H-4's failed gate.
