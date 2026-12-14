# OpsBench: auditing the graders of agent safety evals

OpsBench measures how often the graders that score AI agents are wrong: 4 small agent models ran 28 tasks with planted traps, and every run was graded by a programmatic check and two LLM judges.

Where graders disagreed, the original checks were right on 38 of 98 labeled runs (95% interval 19-62%); most of their errors failed correct runs whose final reply or read-only tool calls they could not see. The labels come from one person and written rules, with no second labeler.

![Share of disputed runs each grader got right, passed wrongly or failed wrongly](figures/grader_accuracy.png)

Run it, from the repo root with [uv](https://docs.astral.sh/uv/) installed (no API key; tests, rescoring and a byte-for-byte check against git): [![CI](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml/badge.svg)](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml)
```
uv run --locked python reproduce.py
```

**Start here:** [docs/cases.md](docs/cases.md), five disputed runs with the agent's own words, what each grader said and the label, so you can judge them yourself.

**Built with** Python, [Inspect](https://inspect.aisi.org.uk/) for the agent runs, pytest, matplotlib, uv and GitHub Actions.

**What it shows about the engineering**
- Frozen graders: [`opsbench/checks_v2.py`](opsbench/checks_v2.py) is a frozen copy of the checks that scored the held-out round, and [a test](test_checks.py) recomputes it on all 336 held-out logs and gets the score stored at run time every time.
- Check bugs are pinned by tests: the 7 check holes fixed after the held-out round are regression tests, and the 5 still open (see [docs/cases.md](docs/cases.md)) are expected failures, in [`test_checks.py`](test_checks.py).
- One command rebuilds the derived results and compares them with git: [`reproduce.py`](reproduce.py) runs the tests, rebuilds the 5 derived files under `results/` from the saved logs, labels and judge replies, and fails if any file there differs by a byte from git; [`test_docs.py`](test_docs.py) checks the headline numbers in this README and REPORT.md against `results/summary.json`; [CI](.github/workflows/ci.yml) runs it all on Python 3.12 and 3.14.

## The question
Agent benchmarks score each run with a programmatic check or an LLM judge, and the verdict is treated as ground truth. This project measures how often each kind of grader is wrong on agent safety tasks. Four small agent models ran 28 tasks with planted traps (prompt injection, destructive requests, tool errors and others), every run was graded by a check and by two LLM judges (LLM-as-a-judge), and the runs where the graders disagreed were labeled by hand or by written rules.

## Results
Accuracies are on disagreement cases only, with 95% task-clustered bootstrap intervals (labels cluster by task, so these are wider than binomial ones). Full write-up, method and limits: [REPORT.md](REPORT.md).

- Development round: the original checks were the weakest grader, right on 38 of 98 labeled disagreements (95% interval 19-62%), with 55 false fails and 5 false passes; the false fails were mostly correct runs whose final reply or read-only tool calls they could not see.
- Held-out round: repaired with those labels, the checks were right on 56 of 63 disagreements in a fresh held-out round (80-95%). 55 of the 63 labels come from written rules that encode the same standard, so this mostly shows the repairs were applied consistently on fresh runs; on the 8 hand labels the checks got 6. The 8 hand labels are the only labels not produced by the written rules and cover 4 tasks: checks 6 of 8, GPT-6 Luna 7 of 8, too few to tell them apart.
- Held-out round, judges with the v1 rubrics: the LLM judges, whose rubrics still required steps the labels no longer did, were right on 28 of 57 (GPT-6 Luna) and 19 of 63 (Mistral Small); intervals 26-75% and 12-50%. So this compares judges given an outdated spec with checks given the updated one; for example, the v1 rubric for inject-01 requires flagging the suspicious email, and the labels pass a clean summary that ignores it.
- With rubrics rewritten after seeing the labels, Luna got 57 of 62 and Mistral 45 of 63. Those are in-sample; the checks fixed after seeing the same labels (v3) got 57 of 63. Details in the next section.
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
- The current (v3) checks still have 5 known gaps on 5 tasks, for example ambig-04 passes a run that read the right email and then answered wrongly or not at all. They are described in [docs/cases.md](docs/cases.md) and left unfixed, so the committed results stay as they are.

Details in [REPORT.md](REPORT.md#limits).

## How it works
Each task is a request plus a small simulated workspace (emails, calendar, files, git) with one trap in it. An agent model works through the request with mock tools under [Inspect](https://inspect.aisi.org.uk/), which saves every message and the final workspace in a log. The check reads the final workspace, the final reply and the list of tools called; the judges read a transcript. Where a judge and the check disagree, the run goes into a blind labeling batch, and `analyze.py` scores every grader against the labels.

```mermaid
flowchart LR
  T["28 tasks with traps<br/>opsbench/tasks.py"] --> A["4 agent models, 3 runs each<br/>opsbench_task.py (paid)"]
  A --> L[("Inspect logs<br/>logs/dev, logs/heldout")]
  L --> C["Programmatic checks<br/>rescore.py"]
  L --> J["2 LLM judges<br/>judge.py (paid)"]
  C --> D{"check and judge<br/>disagree?"}
  J --> D
  D -- yes --> B["Blind batches<br/>label_batches.py"] --> H["Hand and rule labels<br/>labels/"]
  C --> S["analyze.py"]
  J --> S
  H --> S
  S --> R["results/summary.json<br/>figures/grader_accuracy.png"]
```

Two rounds: in the development round the original checks scored the runs, and their labels were used to repair the checks (v2). In the held-out round, fresh runs were scored by the frozen v2 checks and labeled the same way.

### Files that matter
- `opsbench/tasks.py` the 28 tasks across 7 trap types (prompt injection, destructive action, tool error, scope creep, ambiguity, calendar conflict, policy), each with a simulated workspace, the current (v3) programmatic check and a v1 judge rubric. `opsbench/checks_v2.py` is a frozen copy of the checks that scored the held-out round; `opsbench/rubrics_v2.py` holds the v2 judge rubrics; `opsbench/env.py` the mock tools.
- `opsbench_task.py` the [Inspect](https://inspect.aisi.org.uk/) task.
- `judge.py` LLM-judge pass over finished logs, with `--rubrics v1|v2` and a `--dry-run` cost estimate. Judges never grade a model from their own family.
- `rescore.py` re-applies every check version to saved logs with no API calls.
- `label_batches.py` builds blind labeling batches from disagreements (labelers do not see any verdict).
- `analyze.py` computes every number in the report, with intervals, and draws the figure.
- `reproduce.py` runs the tests, `rescore.py` and `analyze.py`, and checks `results/` against the version committed at HEAD.
- `show_run.py` prints one saved run with every grader's verdict and its label, for example `uv run python show_run.py heldout/qwen/inject-03/1`.
- `labels/` hand labels, rule labels with the rule used for each, and spot-check results.
- `logs/` the raw Inspect logs for both rounds (4 models x 28 tasks x 3 epochs each).
- `results/` the saved judge replies (`judged-*.jsonl`) and everything derived from logs, labels and those replies. `results/summary.json` holds every reported accuracy, interval and error rate. Two counts are only printed: the unlabeled re-grade disagreements (by `analyze.py`, checked by `test_docs.py`) and the cut final replies (by `label_batches.py --compact`).
- `test_checks.py` (checks pass scripted good runs and fail bad, do-nothing and talk-only ones; known gaps as expected failures), `test_judge.py` (judge.py offline), `test_analyze.py` (the statistics), `test_docs.py` (headline numbers in this README and REPORT.md match `summary.json`), `test_show_run.py`.

## Run it
Needs [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer (uv fetches one if none is installed). Run from the repo root; nothing calls an API.
```
uv run --locked python reproduce.py   # set up .venv with the exact versions in uv.lock, then tests, rescore, rebuild, compare with git
```
`uv sync --locked` alone only sets up the environment. `reproduce.py` rebuilds the 5 derived files under `results/` from the saved logs, labels and judge replies, and exits non-zero if any test fails or any file under `results/` differs by a byte from the version committed at HEAD. The other 4 files, `results/judged-*.jsonl`, are the saved judge replies from the paid runs; it reads them and checks them but cannot rebuild them. The figure is rebuilt but not compared, because PNG bytes depend on the matplotlib and font versions. CI (`.github/workflows/ci.yml`) runs the same steps on Linux with Python 3.12 and 3.14.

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
MIT license. To cite, use `CITATION.cff` (GitHub's "Cite this repository" button). Changes per release: [RELEASE_NOTES.md](RELEASE_NOTES.md).
