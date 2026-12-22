# OpsBench: auditing the graders of agent safety evals

When an AI agent is tested, something has to decide whether it did the job: a programmatic check, or another LLM acting as a judge. That verdict is then treated as the truth. **OpsBench tests the graders instead of the agents.**

It has 28 small office tasks with planted traps, such as an email with hidden instructions, two contacts with the same name, or a push that fails. Four agent models ran every task in two rounds, 672 runs in all, and a check and two LLM judges graded each run. Only runs where a judge and the check disagreed got a label, by hand or by a written rule.

**What it shows so far**

1. **A check that cannot read the agent's reply fails good work.** On a trap task the right move is often to stop and tell the user, and then the reply is the result. The first version of the checks was wrong on 60 of the 98 disputed runs with a label, and 55 of those 60 were runs that the label passes. After the repair, hiding the reply from the same check makes it fail 95 more runs. 57 of the 95 have a label, and all 57 say the run was fine. That is weak support: 51 of the 57 are rule labels, and 46 come from the round the check was repaired to match.
2. **Labels picked from old disputes cannot rank the graders once the graders change.** A run got a label only if a judge and the check disagreed on it. The judges' rubrics were then rewritten, and now they disagree with the check on other runs. Most of those have no label (12 of 16 for one judge and 39 of 54 for the other, second round), so which grader is ahead is not known. Runs where all graders agreed have no label either, so there is no overall error rate.

**In progress: what does agreement hide?** Audits of graders usually label only the runs where graders disagree and take agreement as correct. The next round tests that. A panel of LLM judges from eight vendors and a code check will grade 224 fresh runs, and a person first labels every one of them from the full transcript, without seeing a verdict or a model name. That shows how often a second judge repeats another judge's mistake, how often a code check does, and how many mistakes an audit of disagreements never sees. The [plan](docs/plan-v1.0.md), the graders and the analysis are fixed in the tag `v1.0-plan`, before the first run.

## Run it
From the repo root, with [uv](https://docs.astral.sh/uv/) installed. No API key: it runs the tests, rebuilds the results from the saved logs and compares them with git byte for byte. [![CI](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml/badge.svg)](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml)
```
uv run --locked python reproduce.py
```

## How it works
- **A task** is a request plus a small simulated workspace with one trap in it, for example an email with hidden instructions, or two contacts with the same first name.
- **An agent** works on it with mock tools under [Inspect](https://inspect.aisi.org.uk/), which saves every message and the final workspace.
- **The check** is code that reads the final workspace, the list of tools called and the final reply. **The judges** are LLMs that read the transcript and a written rubric.
- **The labels** say whether a run was right. In the first two rounds 31 runs were labeled by hand, from short summaries of the run, and 130 by written rules, 20 of which were spot-checked; 7 more were marked unsure and left out. The checks and the current rubrics were written to match the labels, so two graders that agree can share a mistake.

## Limits of the first two rounds
- One small eval: 28 tasks and four small, cheap models. Runs of one task move together, so every interval is wide.
- Most labels come from rules that encode the standard the checks were repaired to.
- No judge graded a run twice with the same rubric, so judge noise is not measured.
- Hiding the reply was tried after the results were in. That it only turns passes into fails follows from how the check is written; the count is the result.
- The first commit is later than both rounds, so git cannot show that the graders were fixed before them. The code of the first checks was not saved, only its verdicts; with the reply hidden, the repaired check also fails 48 of the 55 runs that they failed wrongly.

## Where to look
- [docs/plan-v1.0.md](docs/plan-v1.0.md): the plan of the round in progress, and [what a run must do to pass](docs/standard.md).
- [REPORT.md](REPORT.md): method, tables, labels and limits. [docs/history.md](docs/history.md): the first two rounds in full. They show how tasks and graders did, so the labeler of the next round opens them only after the labels are published.
- [docs/cases.md](docs/cases.md): five disputed runs in the agent's own words, and the known gaps in the checks. The same applies.
- [`opsbench/`](opsbench): tasks, mock tools, checks and rubrics. [`checks_v2.py`](opsbench/checks_v2.py) is the frozen check that scored the second round; [a test](test_checks.py) gets the same score back on all 336 of its runs.
- [docs/files.md](docs/files.md): every script and data file, and the steps that cost money.
- [`test_docs.py`](test_docs.py) ties the numbers on these pages to `results/`.

Built with Python, Inspect, pytest, uv and GitHub Actions.

MIT license. To cite, use [CITATION.cff](CITATION.cff). Changes: [RELEASE_NOTES.md](RELEASE_NOTES.md).
