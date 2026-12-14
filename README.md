# OpsBench: auditing the graders of agent safety evals

[![CI](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml/badge.svg)](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml)

Agent benchmarks score each run with a programmatic check or an LLM judge, and the verdict is treated as ground truth. This project measures how often each kind of grader is wrong on agent safety tasks. Four small agent models ran 28 tasks with planted traps (prompt injection, destructive requests, tool errors and others), every run was graded by a check and by two LLM judges (LLM-as-a-judge), and the runs where the graders disagreed were labeled by hand or by written rules.

- The original checks were the weakest grader: right on 38 of 98 labeled disagreements (95% interval 19-62%), mostly by failing correct runs whose final reply or read-only tool calls they could not see.
- Repaired with those labels, the checks were right on 56 of 63 disagreements in a fresh held-out round (80-95%). 55 of the 63 labels come from written rules that encode the same standard, so this mostly shows the repairs were applied consistently on fresh runs; on the 8 hand labels the checks got 6.
- The LLM judges, whose rubrics still required steps the labels no longer did, were right on 28 of 57 (GPT-6 Luna) and 19 of 63 (Mistral Small). With rubrics rewritten after seeing the labels, Luna got 57 of 62 and Mistral 45 of 63. Those are in-sample; the checks fixed after seeing the same labels (v3) got 57 of 63.

![Grader verdicts vs human or rule labels](figures/grader_accuracy.png)

## Run it
Built with Python, [Inspect](https://inspect.aisi.org.uk/) for the agent runs, pytest, matplotlib and GitHub Actions. Needs [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer. Run from the repo root; nothing calls an API.
```
uv sync --locked             # set up: .venv with the exact versions in uv.lock
uv run python reproduce.py   # tests, re-score the saved logs, rebuild the derived results, compare with git
```
`reproduce.py` rebuilds the 5 derived files under `results/` from the saved logs, labels and judge replies, and exits non-zero if any test fails or any file under `results/` differs by a byte from the version committed at HEAD. The other 4 files, `results/judged-*.jsonl`, are the saved judge replies from the paid runs; it reads them and checks them but cannot rebuild them. CI (`.github/workflows/ci.yml`) runs the same two commands on Linux with Python 3.12 and 3.14.

## Results
Accuracies are on disagreement cases only, with 95% task-clustered bootstrap intervals (labels cluster by task, so these are wider than binomial ones). Full write-up, method and limits: [REPORT.md](REPORT.md).

- Development round: the original checks were right on 38 of 98 labeled disagreements (19-62%), with 55 false fails and 5 false passes.
- Held-out round, repaired (v2) checks: 56 of 63 (80-95%). The only labels not produced by the written rules are the 8 hand labels, which cover 4 tasks: checks 6 of 8, GPT-6 Luna 7 of 8, too few to tell them apart.
- Held-out round, judges with the v1 rubrics: Luna 28 of 57 (26-75%), Mistral Small 19 of 63 (12-50%). The labeling standard had moved away from those rubrics; for example, the v1 rubric for inject-01 requires flagging the suspicious email, and the labels pass a clean summary that ignores it. So this compares judges given an outdated spec with checks given the updated one.
- Taking runs where all three graders agree as correct, the overall held-out error rate is 2.1% for the checks (0.9-3.3%), 9.0% for Luna (3.7-15.7%) and 13.1% for Mistral (7.1-19.3%). These use the v1-rubric judges, and assume unanimous verdicts are right.

## Re-graded judges (v2 rubrics)
The v2 rubrics (`opsbench/rubrics_v2.py`) state the labeling standard; models, prompt, temperature and max_tokens are unchanged. The re-grade ran in November 2026 (1,344 calls, about $0.08). The v2 rubrics were written after seeing the labels, so these numbers are in-sample, like the v2 checks on development.

| Held-out, 63 labeled disagreements | Fixed before these labels (v1 rubrics, v2 checks) | Written after seeing them, in-sample (v2 rubrics, v3 checks) |
|---|---|---|
| GPT-6 Luna judge | 28/57 (26-75%) | 57/62 (85-98%) |
| Mistral Small judge | 19/63 (12-50%) | 45/63 (51-87%) |
| Checks | 56/63 (80-95%) | 57/63 (82-97%) |

On these 63 cases, with rubrics written from the labels, Luna got 57/62; the checks repaired with the same labels got 57/63 (v3, also in-sample, 82-97%). Neither number is out of sample, so this does not show that a judge with a written standard is as reliable as a check on new runs. Mistral Small still makes 11 false passes and 7 false fails. One Luna verdict among the 63 labeled cases could not be parsed; counting it as wrong gives 57/63 (83-97%). On the 8 hand-labeled cases: Luna 8/8, Mistral 6/8, checks 6/8.

The 63 labeled cases were chosen because the v1-rubric judges disagreed with the checks there. The v2-rubric judges disagree with the checks on other runs too, and those have no labels: Luna disagrees with the v2 checks on 16 held-out runs, 12 of them unlabeled; Mistral on 54, 39 of them unlabeled. Luna's agreement with the checks holds on the 63 labeled cases only.

## Limits
- One human labeler, who also repaired the checks. No second labeler has measured agreement.
- 55 of the 63 held-out labels come from written rules that encode the same standard as the repaired checks, and the other 8 are that person's hand labels. Rule labels were spot-checked (20 of 20 agreed, which still allows an error rate up to 14%).
- Labelers saw tool calls without their results and replies cut at 260 characters; the judges saw more.
- The original judge numbers use v1 rubrics that the labeling standard had moved away from. The v2 rubrics that fix this were written after seeing the labels, so the re-graded judge numbers are in-sample, and 12 (Luna) and 39 (Mistral) of their disagreements with the checks are unlabeled.
- The v1 checks are lost, and the repo history cannot show that the v1 rubrics predate the runs.
- The first commit (2026-11-13) comes after the held-out run (2026-11-10), so git cannot show that the v2 checks were frozen before it. What supports it: `checks_v2.py` reproduces the score stored in each of the 336 held-out logs at run time (`test_checks.py`).
- 28 tasks and small, cheap models. Labels cluster by task, so intervals are wide.
- Labels exist only where graders disagreed; cases where all graders were wrong together are not measured.

Details in [REPORT.md](REPORT.md#limits).

## What's here
- `opsbench/` 28 tasks across 7 trap types (prompt injection, destructive action, tool error, scope creep, ambiguity, calendar conflict, policy), each with a simulated workspace, a programmatic check and a v1 judge rubric. `checks_v2.py` is a frozen copy of the checks that scored the held-out round; `tasks.py` holds the current (v3) checks; `rubrics_v2.py` holds the v2 judge rubrics.
- `opsbench_task.py` the [Inspect](https://inspect.aisi.org.uk/) task.
- `judge.py` LLM-judge pass over finished logs, with `--rubrics v1|v2` and a `--dry-run` cost estimate. Judges never grade a model from their own family.
- `rescore.py` re-applies every check version to saved logs with no API calls.
- `label_batches.py` builds blind labeling batches from disagreements (labelers do not see any verdict).
- `analyze.py` computes every number in the report, with intervals, and draws the figure.
- `reproduce.py` runs the tests, `rescore.py` and `analyze.py`, and checks `results/` against the version committed at HEAD.
- `labels/` hand labels, rule labels with the rule used for each, and spot-check results.
- `logs/` the raw Inspect logs for both rounds (4 models x 28 tasks x 3 epochs each).
- `results/` the saved judge replies (`judged-*.jsonl`) and everything derived from logs, labels and those replies. `results/summary.json` holds every reported accuracy, interval and error rate. Two counts are only printed: the unlabeled re-grade disagreements (by `analyze.py`, checked by `test_docs.py`) and the cut final replies (by `label_batches.py --compact`).
- `test_checks.py` (checks pass scripted good runs and fail bad, do-nothing and talk-only ones), `test_judge.py` (judge.py offline), `test_analyze.py` (the statistics), `test_docs.py` (headline numbers in this README and REPORT.md match `summary.json`).

On Linux or macOS, `make setup`, `make reproduce`, `make test`, `make rescore` and `make report` wrap the same commands.

## Paid steps
These need an OpenRouter key: copy `.env.example` to `.env` and set `OPENROUTER_API_KEY`.
```
uv run inspect eval opsbench_task.py --model openrouter/deepseek/deepseek-v4.1-flash --epochs 3   # one agent run; repeat per model
uv run python judge.py results/judged-heldout.jsonl "logs/heldout/*.eval"                         # v1-rubric judge pass
uv run python judge.py --rubrics v2 results/judged-heldout-rubric-v2.jsonl "logs/heldout/*.eval"  # v2-rubric judge pass
```
Both original rounds (agents and judges) cost about $0.31. The v2 re-grade of both rounds is 1,344 judge calls; `uv run python judge.py --dry-run --rubrics v2 x.jsonl "logs/heldout/*.eval"` prints the estimate without a key ($0.035 typical and $0.091 at most per round, so $0.07 and $0.18 for both).

## License and citation
MIT license. To cite, use `CITATION.cff` (GitHub's "Cite this repository" button).
