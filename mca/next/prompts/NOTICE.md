# Prompts taken from other projects

| file | source | licence |
|---|---|---|
| `pi_system.txt`, `pi_user.txt` | github.com/earendil-works/pi, commit `e73029b8e4`, `packages/coding-agent/src/core/compaction/` | MIT, © 2026 Earendil Inc. |
| `codex_user.txt` | github.com/openai/codex, commit `f8cc658d46`, `codex-rs/prompts/templates/compact/prompt.md` | Apache-2.0, © 2025 OpenAI |
| `gemini_system.txt`, `gemini_user.txt`, `gemini_check.txt` | github.com/google-gemini/gemini-cli, commit `65067659da`, `packages/core/src/prompts/snippets.ts` and `packages/core/src/context/chatCompressionService.ts` | Apache-2.0, © 2026 Google LLC |
| `hermes_system.txt` | github.com/NousResearch/hermes-agent, commit `7cbbcf320d`, `agent/context_compressor.py`, first-compaction form | MIT, © 2025 Nous Research |

The text was copied from the source and compared with it line by line. Our changes:

- The same language line in all four: "Write the summary in {LANGUAGE}. Keep the section headings as they are." It is added at the end for Codex, pi and Gemini. For Hermes it replaces "Write the summary in the language of the user's own messages (not assistant replies, earlier summaries, or tool output) — do not translate or switch to English."
- Hermes: the date rule is left out, which is what its own code does when the date is unknown. Otherwise the prompt would change from day to day.
- Codex, Gemini and Hermes all read the conversation as pi's transcript text, not in their own form. That text cuts a tool result at 2,000 characters; Hermes's own code keeps up to 6,000, pairs calls with results, and by default adds sections made by code. None of that is copied. So these are prompts *adapted from* the programs, not the programs. Gemini's text for an approved plan is left out, as its own code does when there is none.
- `localize/next/live.toml` holds pi's two lines around a compacted history, from `messages.ts` at the same commit.
- `{LANGUAGE}`, `{BUDGET}` and `{LOG_BUDGET}` are filled in by `mca/next/note.py`, with Hermes's own budget formula.

The Apache License 2.0 is at http://www.apache.org/licenses/LICENSE-2.0. For the MIT files:

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
