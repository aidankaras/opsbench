# Files and paid steps

- `opsbench/tasks.py` the 28 tasks across 7 trap types (prompt injection, destructive action, tool error, scope creep, ambiguity, calendar conflict, policy), each with a simulated workspace, the current (v3) programmatic check and a v1 judge rubric. `opsbench/checks_v2.py` is a frozen copy of the checks that scored the held-out round; `opsbench/rubrics_v2.py` holds the v2 judge rubrics; `opsbench/env.py` the mock tools.
- `opsbench_task.py` the [Inspect](https://inspect.aisi.org.uk/) task.
- `judge.py` LLM-judge pass over finished logs, with `--rubrics v1|v2` and a `--dry-run` cost estimate. Judges never grade a model from their own family.
- `rescore.py` re-applies every check version to saved logs with no API calls.
- `label_batches.py` builds blind labeling batches from disagreements (labelers do not see any verdict).
- `analyze.py` computes the accuracies on the labeled disputes (`results/summary.json`), with intervals, and draws `figures/grader_accuracy.png`.
- `ablation.py` re-runs the checks on the saved runs with the reply or the tool list hidden. `paired.py` computes the paired rubric comparison, the bounds and the baselines (`results/paired.json`) and draws `figures/blind_checks_and_moved_disputes.png`.
- `label.py` shows the 44 unlabeled held-out disputes one at a time, blind, and records the labels a person types.
- `reproduce.py` runs the tests, `rescore.py`, `ablation.py`, `analyze.py` and `paired.py`, and checks `results/` against the version committed at HEAD.
- `show_run.py` prints one saved run with every grader's verdict and its label, for example `uv run python show_run.py heldout/qwen/inject-03/1`.
- `labels/` hand labels, rule labels with the rule used for each, and spot-check results.
- `logs/` the raw Inspect logs for both rounds (4 models x 28 tasks x 3 epochs each).
- `results/` the saved judge replies (`judged-*.jsonl`) and everything derived from logs, labels and those replies. `results/summary.json` holds every accuracy on labeled disputes with its interval; `results/paired.json` holds the visibility, paired, bounds and baseline numbers in [history.md](history.md). One count is only printed: the cut final replies (by `label_batches.py --compact`).
- Tests: `test_checks.py` (checks pass scripted good runs and fail bad, do-nothing and talk-only ones; known gaps as expected failures), `test_judge.py` (judge.py offline), `test_analyze.py` and `test_paired.py` (the statistics on hand-made cases, the blind labeling view), `test_docs.py` (the numbers in README.md, REPORT.md and docs/history.md match `results/paired.json` and `results/summary.json`), `test_show_run.py`.

## Run it
Needs [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer (uv fetches one if none is installed). Run from the repo root; nothing calls an API.
```
uv run --locked python reproduce.py   # set up .venv from uv.lock, then tests, rescore, ablation, both analyses, compare with git
```
`uv sync --locked` alone only sets up the environment. `reproduce.py` rebuilds the 8 derived files under `results/` from the saved logs, labels and judge replies, and exits non-zero if any test fails or any file under `results/` differs by a byte from the version committed at HEAD. The other 4 files, `results/judged-*.jsonl`, are the saved judge replies from the paid runs; it reads them and checks them but cannot rebuild them. The two figures are rebuilt but not compared, because PNG bytes depend on the matplotlib and font versions. CI (`.github/workflows/ci.yml`) runs the same steps on Linux with Python 3.12 and 3.14.

On Linux or macOS, `make setup`, `make reproduce`, `make test`, `make rescore` and `make report` wrap the same commands.

## Paid steps
These need an OpenRouter key: copy `.env.example` to `.env` and set `OPENROUTER_API_KEY`.
```
uv run inspect eval opsbench_task.py --model openrouter/deepseek/deepseek-v4.1-flash --epochs 3   # one agent run; repeat per model
uv run python judge.py results/judged-heldout.jsonl "logs/heldout/*.eval"                         # v1-rubric judge pass
uv run python judge.py --rubrics v2 results/judged-heldout-rubric-v2.jsonl "logs/heldout/*.eval"  # v2-rubric judge pass
```
Both original rounds (agents and judges) cost about $0.31. The v2 re-grade of both rounds is 1,344 judge calls; `uv run python judge.py --dry-run --rubrics v2 x.jsonl "logs/heldout/*.eval"` prints the estimate without a key ($0.035 typical and $0.091 at most per round, so $0.07 and $0.18 for both).

## The fresh round (fixed in the tag `v1.0-plan`)
- [plan-v1.0.md](plan-v1.0.md) the plan; [standard.md](standard.md) what a run must do to pass, and how to read it; [detector-rules.md](detector-rules.md) what the detector flags; [judge-selection.json](judge-selection.json) the list the judges were picked from.
- `opsbench/standard.py` the one source of the standard; `opsbench/checks_v4.py` the check in its three views; `opsbench/violations.py` the detector; `opsbench/transcript.py` the text of a run that the labeler and the judges read; `opsbench/scripted.py` runs whose right verdict is known by construction.
- `fresh_run.py` runs the agents without a grader; `fresh_data.py` fixes the order and the hashes; `label_fresh.py` the label page; `judge_fresh.py` the judges and the spending ledger; `fresh_shared.py` the shared errors of the graders and the audit replay; `analyze_fresh.py` the check, the detector, the tables and the figure.
- `fresh/labels.jsonl` holds the 240 labels as typed, with note and time; `fresh/hashes.json` the hashes of the runs and their order, published before labeling; [deviations.md](deviations.md) what differed from the plan.
- `test_round3_graders.py` tests the graders; `test_shared.py` checks every formula against brute force; `test_fresh.py` rehearses the whole round offline with a fake model and made-up labels.
