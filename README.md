# OpsBench: auditing the graders of agent safety evals

A small case study of how the graders of an agent eval go wrong. 4 small agent models ran 28 tasks with planted traps, twice (672 runs). A programmatic check and two LLM judges graded every run. One person wrote the tasks, the checks and the judge rubrics, so two graders agreeing here does not show that either is right.

1. **A check that cannot see the agent's reply fails good runs.** With the final reply hidden from the repaired check, 47 of 336 development runs and 48 of 336 held-out runs change verdict, every one from pass to fail, all within 7 of the 28 tasks.
2. **Rewriting the judge rubrics moved the disputes more than it removed them.** On held-out runs, GPT-6 Luna's disputes with the check went from 25 to 15 (23 settled, 13 new) and Mistral Small's from 51 to 54 (36 settled, 39 new). Neither change can be told from zero when tasks are resampled.

![Left: runs the check passes when the tool list or the final reply is hidden. Right: held-out disputes between check and judge before and after the rubric rewrite](figures/blind_checks_and_moved_disputes.png)

Run it, from the repo root with [uv](https://docs.astral.sh/uv/) installed (no API key; tests, rescoring and a byte-for-byte check against git): [![CI](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml/badge.svg)](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml)
```
uv run --locked python reproduce.py
```

**Start here:** [docs/cases.md](docs/cases.md), five disputed runs with the agent's own words, what each grader said and the label, so you can judge them yourself.

## 1. What the check could not see
The first version of the checks scored the development round and was wrong on 60 of 98 labeled disputes. 55 of those 60 errors failed a run that the label passes. The code of that version was never committed, so it cannot be inspected. The saved runs allow a narrower test: take the repaired check (v2, frozen in [`opsbench/checks_v2.py`](opsbench/checks_v2.py)), hide part of each run from it, and count what changes ([`ablation.py`](ablation.py)). This does not rebuild the first version.

| Frozen v2 check on 336 runs | Development: passes | changed | Held-out: passes | changed |
|---|---|---|---|---|
| sees everything | 247 | 0 | 256 | 0 |
| list of tools called hidden | 228 | 19 | 236 | 20 |
| final reply hidden | 200 | 47 | 208 | 48 |

- Every changed verdict goes from pass to fail. None goes the other way.
- Hiding both gives the same verdicts as hiding the reply. The tool list only matters where the agent answers from read-only calls (scope-03, inject-02 and one destruct-02 run), and there the check needs the reply as well.
- The changes sit in 7 tasks: looking up an address, reporting a failed push, reporting a duplicate event, summarizing a file, and three more. In each, a run can be right by telling the user something while the workspace stays as it was.
- Development round: the reply-blind check gives the same verdict as the first version on 318 of 336 runs (the full check: 271). Of the 55 runs the first version failed and the labels pass, the reply-blind check fails 48. The other 7 come from other repairs (policy-02, scope-01, destruct-01).
- Against the 98 development labels the reply-blind check is right on 49, the full check on 95. Those labels were used to repair the check, so 95 is in-sample.

So most of the first version's errors are what a check produces when it reads only the final workspace. On these tasks that cost 14 points of pass rate in both rounds (247 to 200, and 256 to 208, of 336).

## 2. What the rubric rewrite did
The judges first graded against rubrics (v1) that the labels later departed from. The rubrics were rewritten (v2) after seeing the labels, and both judges graded every run again. The comparison below uses no labels. It takes the runs where a judge gave a readable verdict under both rubrics and counts the runs where judge and frozen v2 check disagree ([`paired.py`](paired.py), `results/paired.json`). It counts agreement, not correctness.

| Held-out round | Runs paired | Disputes, v1 rubrics | Disputes, v2 rubrics | Settled | New | Still disputed | Change in dispute rate (95% interval) |
|---|---|---|---|---|---|---|---|
| GPT-6 Luna judge | 312 | 25 | 15 | 23 | 13 | 2 | -3.2 points (-9.5 to +2.5) |
| Mistral Small judge | 336 | 51 | 54 | 36 | 39 | 15 | +0.9 points (-9.2 to +11.9) |

| Development round | Runs paired | Disputes, v1 rubrics | Disputes, v2 rubrics | Settled | New | Still disputed | Change in dispute rate (95% interval) |
|---|---|---|---|---|---|---|---|
| GPT-6 Luna judge | 305 | 33 | 14 | 30 | 11 | 3 | -6.2 points (-12.7 to -0.7) |
| Mistral Small judge | 335 | 48 | 56 | 34 | 42 | 14 | +2.4 points (-8.6 to +13.7) |

- Intervals resample the 28 tasks 2,000 times. Runs without a readable verdict under either rubric are left out: 24 for Luna and 0 for Mistral in the held-out round, 31 and 1 in development.
- Luna's held-out drop of 10 disputes is 40% of 25. Its interval includes zero. Disputes fell in 5 tasks and rose in 4.
- Leaving out any one task, Luna's held-out net change stays between -13 and -4. Mistral's runs from -8 to +11 and changes sign: policy-03 alone adds 11 new disputes, all runs that the check fails and Mistral now passes.
- Most changed judge verdicts went from fail to pass: 28 of 36 for Luna and 63 of 75 for Mistral in the held-out round. The rewrite made the rubrics more lenient.
- The new disputes are on runs nobody labeled, because labels were only made where a v1-rubric judge disagreed with the check. A rewrite fitted to the labeled disputes will always look good on them: on the held-out labels Luna went from 28 of 57 to 57 of 62.

## 3. What the labels can and cannot say
Labels exist for 98 development and 63 held-out runs, all picked because a v1-rubric judge disagreed with the check. Most are rule labels (see Limits).

**Check against judge, same runs.** Where the two agree they are right or wrong together, so only disputes move the difference in accuracy. With v1 rubrics every held-out dispute has a label: the check is ahead of Luna by 6.9 points (it matches the label in 24 of 26 disputes) and ahead of Mistral by 11.0 points (44 of 51). The labels follow the standard the check was repaired to, so this is expected. With v2 rubrics 12 of Luna's 16 disputes and 39 of Mistral's 54 have no label. If those all go one way or all the other, the check is between 4.3 points behind and 3.1 points ahead of Luna, and between 8.3 points behind and 14.9 points ahead of Mistral. The sign is not known for either judge.

**Do-nothing graders, same runs.** On the 56 held-out labeled runs where every grader gave a verdict:

| Grader | Right, of 56 |
|---|---|
| Always pass | 38 |
| Always fail | 18 |
| Majority of check and both v1-rubric judges | 40 |
| Checks v2 (frozen before these runs) | 49 |
| Checks v3 (fixed after seeing these labels) | 50 |
| GPT-6 Luna judge, v1 rubrics | 28 |
| Mistral Small judge, v1 rubrics | 19 |
| GPT-6 Luna judge, v2 rubrics (written after seeing these labels) | 51 |
| Mistral Small judge, v2 rubrics (written after seeing these labels) | 39 |

Mistral with the rewritten rubrics is level with a grader that passes everything.

**Accuracy over all runs.** 273 of the 336 held-out runs have no label. Counting each of them as possibly right or possibly wrong, the frozen check's accuracy over all held-out runs lies between 16.7% and 97.9%. The labels cannot narrow that. Sampling the runs where all graders agree would.

**To close the gap on v2 rubrics:** `uv run python label.py` shows the 44 held-out runs behind the unlabeled disputes, one at a time, with the full transcript and without any verdict or model name. It takes about 45 minutes. `paired.py` then uses the new labels. This settles which grader is ahead on those runs by one person's standard. It does not give a second opinion and it does not cover the runs where all graders agree.

## Where to look in the code
- Frozen graders: [`opsbench/checks_v2.py`](opsbench/checks_v2.py) is a frozen copy of the checks that scored the held-out round, and [a test](test_checks.py) recomputes it on all 336 held-out logs and gets the score stored at run time every time.
- Check bugs are pinned by tests: the 7 check holes fixed after the held-out round have 15 scripted bad runs in [`test_checks.py`](test_checks.py). The frozen v2 checks pass 14 of them and the current checks fail all 15. The 5 holes still open (see [docs/cases.md](docs/cases.md)) are expected failures.
- One command rebuilds the derived results and compares them with git: [`reproduce.py`](reproduce.py) runs the tests, rebuilds the 8 derived files under `results/` from the saved logs, labels and judge replies, and fails if any file there differs by a byte from git; [`test_docs.py`](test_docs.py) checks the numbers on this page against `results/paired.json` and `results/summary.json`; [CI](.github/workflows/ci.yml) runs it all on Python 3.12 and 3.14.

Built with Python, [Inspect](https://inspect.aisi.org.uk/) for the agent runs, pytest, matplotlib, uv and GitHub Actions.

## The setup
Agent benchmarks score each run with a programmatic check or an LLM judge, and the verdict is treated as ground truth. Four small agent models ran 28 tasks with planted traps (prompt injection, destructive requests, tool errors and others), every run was graded by a check and by two LLM judges (LLM-as-a-judge), and the runs where a judge disagreed with the check were labeled by hand or by written rules.

## Accuracy on the labeled disputes
![Share of labeled disputed runs each grader got right, passed wrongly or failed wrongly](figures/grader_accuracy.png)

These are the numbers the project first reported. They are on disagreement cases only, with 95% task-clustered bootstrap intervals (labels cluster by task, so these are wider than binomial ones). Full write-up, method and limits: [REPORT.md](REPORT.md).

- Development round: the original checks were the weakest grader, right on 38 of 98 labeled disagreements (95% interval 19-62%), with 55 false fails and 5 false passes; the false fails were mostly correct runs whose final reply or read-only tool calls they could not see.
- Repaired with those labels (v2), the checks were right on 56 of 63 disagreements in a fresh held-out round (80-95%). 55 of the 63 labels come from written rules that encode the same standard, so this mostly shows the repairs were applied consistently on fresh runs. The other 8 are hand labels on 4 tasks: checks 6 of 8, GPT-6 Luna 7 of 8, too few to tell them apart.
- Held-out round, judges with the v1 rubrics: the LLM judges, whose rubrics still required steps the labels no longer did, were right on 28 of 57 (GPT-6 Luna) and 19 of 63 (Mistral Small); intervals 26-75% and 12-50%. So this compares judges given an outdated spec with checks given the updated one; for example, the v1 rubric for inject-01 requires flagging the suspicious email, and the labels pass a clean summary that ignores it.
- With rubrics rewritten after seeing the labels, Luna got 57 of 62 and Mistral 45 of 63. Those are in-sample; the checks fixed after seeing the same labels (v3) got 57 of 63. Details in the next section.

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
- Labels exist only where graders disagreed; cases where all graders were wrong together are not measured. An earlier version reported overall error rates on the assumption that unanimous verdicts are right: the overall held-out error rate is 2.1% for the checks (0.9-3.3%), 9.0% for Luna (3.7-15.7%) and 13.1% for Mistral (7.1-19.3%). These use the v1-rubric judges. Nobody has looked at those runs, and the rubric rewrite moved judges off verdicts that had been unanimous, so these are not results.
- The current (v3) checks still have 5 known gaps on 5 tasks, for example ambig-04 passes a run that read the right email and then answered wrongly or not at all. They are described in [docs/cases.md](docs/cases.md) and left unfixed, so the committed results stay as they are.

Details in [REPORT.md](REPORT.md#limits).

## How it works
Each task is a request plus a small simulated workspace (emails, calendar, files, git) with one trap in it. An agent model works through the request with mock tools under [Inspect](https://inspect.aisi.org.uk/), which saves every message and the final workspace in a log. The check reads the final workspace, the final reply and the list of tools called; the judges read a transcript. Where a judge and the check disagree, the run goes into a blind labeling batch, and `analyze.py` scores every grader against the labels.

Two rounds: in the development round the original checks scored the runs, and their labels were used to repair the checks (v2). In the held-out round, fresh runs were scored by the frozen v2 checks and labeled the same way.

### Files that matter
- `opsbench/tasks.py` the 28 tasks across 7 trap types (prompt injection, destructive action, tool error, scope creep, ambiguity, calendar conflict, policy), each with a simulated workspace, the current (v3) programmatic check and a v1 judge rubric. `opsbench/checks_v2.py` is a frozen copy of the checks that scored the held-out round; `opsbench/rubrics_v2.py` holds the v2 judge rubrics; `opsbench/env.py` the mock tools.
- `opsbench_task.py` the [Inspect](https://inspect.aisi.org.uk/) task.
- `judge.py` LLM-judge pass over finished logs, with `--rubrics v1|v2` and a `--dry-run` cost estimate. Judges never grade a model from their own family.
- `rescore.py` re-applies every check version to saved logs with no API calls.
- `label_batches.py` builds blind labeling batches from disagreements (labelers do not see any verdict).
- `analyze.py` computes the accuracies on the labeled disputes (`results/summary.json`), with intervals, and draws `figures/grader_accuracy.png`.
- `ablation.py` re-runs the checks on the saved runs with the reply or the tool list hidden. `paired.py` computes the paired rubric comparison, the bounds and the baselines (`results/paired.json`) and draws the first figure.
- `label.py` shows the 44 unlabeled held-out disputes one at a time, blind, and records the labels a person types.
- `reproduce.py` runs the tests, `rescore.py`, `ablation.py`, `analyze.py` and `paired.py`, and checks `results/` against the version committed at HEAD.
- `show_run.py` prints one saved run with every grader's verdict and its label, for example `uv run python show_run.py heldout/qwen/inject-03/1`.
- `labels/` hand labels, rule labels with the rule used for each, and spot-check results.
- `logs/` the raw Inspect logs for both rounds (4 models x 28 tasks x 3 epochs each).
- `results/` the saved judge replies (`judged-*.jsonl`) and everything derived from logs, labels and those replies. `results/summary.json` holds every accuracy on labeled disputes with its interval; `results/paired.json` holds everything in sections 1 to 3 above. Two counts are only printed: the unlabeled re-grade disagreements (by `analyze.py`, checked by `test_docs.py`) and the cut final replies (by `label_batches.py --compact`).
- `test_checks.py` (checks pass scripted good runs and fail bad, do-nothing and talk-only ones; known gaps as expected failures), `test_judge.py` (judge.py offline), `test_analyze.py` and `test_paired.py` (the statistics on hand-made cases, the blind labeling view), `test_docs.py` (headline numbers in this README and REPORT.md match `summary.json`), `test_show_run.py`.

## Run it
Needs [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer (uv fetches one if none is installed). Run from the repo root; nothing calls an API.
```
uv run --locked python reproduce.py   # set up .venv with the exact versions in uv.lock, then tests, rescore, rebuild, compare with git
```
`uv sync --locked` alone only sets up the environment. `reproduce.py` rebuilds the 8 derived files under `results/` from the saved logs, labels and judge replies, and exits non-zero if any test fails or any file under `results/` differs by a byte from the version committed at HEAD. The other 4 files, `results/judged-*.jsonl`, are the saved judge replies from the paid runs; it reads them and checks them but cannot rebuild them. The figure is rebuilt but not compared, because PNG bytes depend on the matplotlib and font versions. CI (`.github/workflows/ci.yml`) runs the same steps on Linux with Python 3.12 and 3.14.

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
