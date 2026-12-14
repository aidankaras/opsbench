# Release notes

## v1.0.0 (first tagged release)

The first tagged snapshot of the study. No result, label or log changed from main at `78edc7f`: `git diff 78edc7f -- results labels logs` is empty, and `uv run --locked python reproduce.py` rebuilds the derived results byte for byte.

### Reproducing
- One command, `uv run --locked python reproduce.py`, sets up the exact environment from `uv.lock` (99 packages; `requirements.txt` is gone), runs the tests, rescores both rounds from the saved logs, rebuilds the 5 derived files under `results/`, and fails if any file under `results/` differs by a byte from git. The 4 saved judge-reply files are read and checked, not rebuilt.
- Works on Windows: every script writes LF, and `.gitattributes` checks text out as LF on every OS.
- CI runs the same command on Python 3.12 and 3.14.

### New
- `docs/cases.md`: five disputed runs, picked by a stated rule, with the agent's own words, every grader's verdict, the label and what the check could not see.
- `show_run.py`: prints any saved run that way, for example `uv run python show_run.py heldout/qwen/inject-03/1`.
- The figure was redrawn: it names what is plotted, groups graders fixed before the labels apart from those written after seeing them (in-sample), and states the label sources in the figure.

### Corrections
- GPT-6 Luna's 57/62 with the v2 rubrics is in-sample. It was set beside the repaired checks' out-of-sample 56/63 as a match; README, REPORT and the figure now compare it with the v3 checks, also in-sample (57/63).
- REPORT: the re-grade is described in the past tense; 53 batch items, not 52, had a final reply cut at 260 characters; the re-grade cap is $0.18, not $0.19.
- Limits now say that git cannot show the v2 checks were frozen before the held-out run, and what supports it.
- 5 gaps in the current checks are documented in `docs/cases.md` and REPORT and pinned as expected-failure tests; they are not fixed, so the results stay as committed.

### Tests
- 112 tests and 6 expected failures. New: the analysis statistics (`test_analyze.py`), the numbers in README and REPORT against `results/summary.json` (`test_docs.py`), `show_run.py` (`test_show_run.py`), and the known check gaps (`test_checks.py`).
