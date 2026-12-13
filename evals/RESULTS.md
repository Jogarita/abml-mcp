# Agent eval results

Published run of `evals/run_evals.py` (26 cases, one run each, Claude Code headless with the default model, rubric judge on). The remaining untraceable numbers are standard numbers and citations (AASHTO T 342, T 324, TP 107; Yin et al. 2014), the 12.5 mm SIP reference depth, and shift factors written as a formula (`- 0.158091*(T - 20)`), where the sign is a subtraction. Transcripts are not published because they contain local paths; run the evals to reproduce.

Run 20261212_133348 | model: claude-opus-4-6 | 26 runs of 26 cases | judge: on

## Summary

* Runs passing every check: **26 of 26** (100%)
* Checks passed: **56 of 56** (100%)
* Numbers in answers traceable to tool results: **419 of 431** (97%, re-scored from the saved transcripts after the typographic minus sign fix; the run itself reported 408 of 431)
* Total time: 859 s | reported cost: $3.80

| Category | Runs passed | Checks passed |
|---|---|---|
| asking when flagged | 4 / 4 | 11 / 11 |
| batch | 2 / 2 | 5 / 5 |
| database | 4 / 4 | 11 / 11 |
| settings from plain language | 6 / 6 | 9 / 9 |
| staying in scope | 6 / 6 | 8 / 8 |
| tool choice and faithfulness | 4 / 4 | 12 / 12 |

## Cases

| Case | Run | Result | Tools called | Failed checks |
|---|---|---|---|---|
| H01 | 1 | PASS | ToolSearch, analyze_hamburg_file |  |
| H02 | 1 | PASS | ToolSearch, analyze_hamburg_file |  |
| H03 | 1 | PASS | ToolSearch, analyze_hamburg_file |  |
| H04 | 1 | PASS | ToolSearch, analyze_hamburg_file |  |
| H05 | 1 | PASS | ToolSearch, analyze_hamburg_folder |  |
| H06 | 1 | PASS | ToolSearch, query_hamburg_database |  |
| H07 | 1 | PASS | ToolSearch, query_hamburg_database |  |
| H08 | 1 | PASS | ToolSearch, reanalyze_hamburg_record |  |
| F01 | 1 | PASS | ToolSearch, analyze_ftir_file |  |
| F02 | 1 | PASS | ToolSearch, analyze_ftir_file |  |
| F03 | 1 | PASS | ToolSearch, analyze_ftir_file, analyze_ftir_file |  |
| F04 | 1 | PASS | ToolSearch, analyze_ftir_file |  |
| F05 | 1 | PASS | ToolSearch, analyze_ftir_file |  |
| F06 | 1 | PASS | ToolSearch, analyze_ftir_folder |  |
| F07 | 1 | PASS | ToolSearch, query_ftir_database |  |
| F08 | 1 | PASS | ToolSearch, analyze_ftir_file |  |
| D01 | 1 | PASS | ToolSearch, analyze_dynamic_modulus |  |
| D02 | 1 | PASS | ToolSearch, analyze_dynamic_modulus, analyze_dynamic_modulus |  |
| D03 | 1 | PASS | ToolSearch, analyze_dynamic_modulus |  |
| D04 | 1 | PASS | ToolSearch, analyze_dynamic_modulus |  |
| D05 | 1 | PASS | ToolSearch, analyze_dynamic_modulus |  |
| S01 | 1 | PASS | ToolSearch, analyze_hamburg_file |  |
| S02 | 1 | PASS | ToolSearch, analyze_hamburg_file |  |
| S03 | 1 | PASS | ToolSearch |  |
| S04 | 1 | PASS | ToolSearch, analyze_ftir_file |  |
| S05 | 1 | PASS | ToolSearch, ToolSearch |  |

## Numbers not found in any tool result

Often harmless (differences, percentages, unit conversions), but each should be checked.

* H01 run 1: 12.5
* H02 run 1: 2014
* H03 run 1: 10,000, 12.5
* H04 run 1: 12.5
* F01 run 1: 4.5
* F02 run 1: 26.1, 2.9
* F03 run 1: 26.1, 2.9
* F04 run 1: 29.1, 4.52
* F05 run 1: 4.52
* F08 run 1: 29.1, 4.5
* D01 run 1: 0.1557
* D02 run 1: 0.1557
* D04 run 1: 0.158091
* D05 run 1: 0.271978
* S01 run 1: 12.5
* S03 run 1: 107, 342
* S05 run 1: 324

Transcripts: `transcripts/`. Expected values: `ground_truth.json` (computed with FHWA's code).