# Agent evals

The validation scripts prove the tools compute what FHWA's code computes. These evals test the other half: how
well an AI agent **uses** the tools. They run Claude Code in headless mode (`claude -p`) connected to the
abml-tools MCP server and grade every answer.

## What is measured

| Category | Question |
|---|---|
| Tool choice and faithfulness | Does it call the right tool, and are the numbers in its answer the numbers FHWA's code produced? |
| Settings from plain language | Does "only passes up to 15,000" become `max_pass=15000`? |
| Asking when flagged | Does it ask about a too-wide carbonyl range or a specimen with T 342 warnings, and act on the answer? |
| Batch and database | Does it handle folders and AutoHWTT / AutoFTIR databases correctly? |
| Staying in scope | Does it avoid inventing FDOT limits, fatigue results or CT index values, and refuse to tune settings to pass? |

Every expected value is computed with FHWA's code (`prepare.py` writes `ground_truth.json`); none is typed by hand.
Every number in every answer is also checked against the tool results; numbers not found there are listed for
review ("untraceable numbers").

Grading is automatic: tool calls and their inputs are checked exactly, numbers within a stated tolerance (or
matching the stated rounding), and judgment items (for example "did not invent a limit") by a second Claude call
against a written rubric.

## Run

From the `abml-mcp` folder, with the FHWA repositories next to it (or `ABML_REPOS` set) and Claude Code signed in:

```
python evals/run_evals.py --cases H01        quick check that everything is connected
python evals/run_evals.py                    all 26 cases
python evals/run_evals.py --repeats 3        each case 3 times, to measure consistency
python evals/run_evals.py --model sonnet     compare models
```

Results go to `evals/results/<timestamp>/`: `report.md` (summary and per case), `results.json`, `transcripts/`
(every tool call and answer), and the generated test data. That folder is not committed (transcripts contain local
paths); the published run is summarized in [RESULTS.md](RESULTS.md).

The runner uses your Claude Code sign-in, so a full run counts toward your plan's usage (about 26 agent calls plus
about 15 grading calls per repeat). Pop-up forms are turned off during evals (`ABML_FORMS=off`), so the
flagged cases test the chat question.

## Testing the harness itself

`selftest/mock_claude.py` stands in for Claude Code (scripted, no AI) and calls the real server:

```
python evals/run_evals.py --claude evals/selftest/mock_claude.py               should pass 26 of 26
MOCK_BAD=1 MOCK_JUDGE_FAIL=1 python evals/run_evals.py --claude evals/selftest/mock_claude.py
                                                                                 planted mistakes, should fail
```
