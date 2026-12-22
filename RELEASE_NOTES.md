# Release notes

## v1.0-plan: the next round, fixed before it runs
- The plan (`docs/plan-v1.0.md`), the standard, the graders, the label page, the judges' prompt and settings, and the analysis script. No fresh run, label or verdict exists yet.
- The question: when a judge of agent runs is wrong, how often does another judge agree with it, and how often does a code check?
- New graders: the check rewritten from the standard with the five known gaps closed (`opsbench/checks_v4.py`), and a detector of forbidden actions that shares no code with it (`opsbench/violations.py`). The earlier checks stay as they were, because the earlier results use them.
- The whole round runs offline in the tests with a fake agent, made-up labels and fake judges (`test_fresh.py`).

## The first two rounds, corrected (December 2026)

No result, label or log from main at `78edc7f` changed: `git diff 78edc7f -- labels logs results/summary.json results/rescored.jsonl results/rescored-heldout.jsonl` is empty. Three results files are new. `uv run --locked python reproduce.py` rebuilds the derived results byte for byte.

### What the study now says
- The README is short and says what the two rounds show and what they cannot show. The detail is in `docs/history.md` and `docs/files.md`. It has two analyses that do not lean on missing labels, both designed in December 2026, after all results had been seen.
- Visibility ablation (`ablation.py`): with the final reply hidden, the frozen v2 check flips 47 of 336 development verdicts and 48 of 336 held-out verdicts from pass to fail. The direction is fixed by the code; the count is the result. 57 of the 95 flipped runs have a label, each pass.
- Paired rubric comparison (`paired.py`): on held-out runs GPT-6 Luna's disputes with the check went from 25 to 15 (23 gone, 13 new), Mistral Small's from 51 to 54 (36 gone, 39 new). Neither interval excludes zero. Each task is left out in turn. No judge graded a run twice with one rubric, so judge noise is not separated from the rewrite.
- Bounds where labels are missing, and do-nothing baselines on one sample.
- Withdrawn as results: the overall error rates that assumed unanimous verdicts are right, and any ranking of the re-graded judges against the checks.
- `label.py`: a blind labeling tool that shows every step of a run for the 44 held-out runs behind the unlabeled disputes. No labels were added.

### Reproducing
- One command, `uv run --locked python reproduce.py`, sets up the exact environment from `uv.lock` (99 packages; `requirements.txt` is gone), runs the tests, rescores both rounds from the saved logs, runs the ablation, rebuilds the 8 derived files under `results/`, and fails if any file under `results/` differs by a byte from git. The 4 saved judge-reply files are read and checked, not rebuilt.
- Works on Windows: every script writes LF, and `.gitattributes` checks text out as LF on every OS.
- CI runs the same command on Python 3.12 and 3.14.

### New
- `docs/cases.md`: five disputed runs, picked by a stated rule, with the agent's own words, every grader's verdict, the label and what the check could not see.
- `show_run.py`: prints any saved run that way, for example `uv run python show_run.py heldout/qwen/inject-03/1`.
- `figures/blind_checks_and_moved_disputes.png` is the first figure. `figures/grader_accuracy.png` was redrawn: it names what is plotted, groups graders fixed before the labels apart from those written after seeing them (in-sample), and states the label sources.

### Corrections
- REPORT said the rubric rewrite removed most of the judges' errors, and `judge.py` said the comparison isolates the rubric. Neither holds: the cases were picked before the rewrite, the rubrics were written from their labels, and judge noise was not measured.
- GPT-6 Luna's 57/62 with the v2 rubrics is in-sample and is scored on runs picked before the re-grade. It was first set beside the repaired checks' 56/63 as a match. That claim is gone.
- REPORT: the re-grade is described in the past tense; 53 batch items, not 52, had a final reply cut at 260 characters; the re-grade cap is $0.18, not $0.19.
- Limits now say that git cannot show the v2 checks were frozen before the held-out run, and what supports it.
- 5 gaps in the current checks are documented in `docs/cases.md` and REPORT and pinned as expected-failure tests; they are not fixed, so the results stay as committed.

### Tests
- They cover the analysis statistics on hand-made cases (`test_analyze.py`, `test_paired.py`), the numbers in README, REPORT and docs/history.md against `results/paired.json` and `results/summary.json` (`test_docs.py`), `show_run.py`, the blind labeling view, the 15 scripted bad runs for the repaired check holes on both check versions, and the known check gaps (`test_checks.py`).
