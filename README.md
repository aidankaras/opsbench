# OpsBench: auditing the graders of agent safety evals

When an AI agent is tested, something has to decide whether it did the job: a programmatic check, or another LLM acting as a judge. That verdict is then treated as the truth. **OpsBench tests the graders instead of the agents.**

It has 28 small office tasks with planted traps, such as an email with hidden instructions, two contacts with the same name, or a push that fails. Four agent models ran every task in two rounds, 672 runs in all, and a check and two LLM judges graded each run.

**What it shows so far**

1. **A check that cannot read the agent's reply fails good work.** On a trap task the right move is often to stop and tell the user, and then the reply is the result. The first version of the checks was wrong on 60 of the 98 disputed runs with a label, and 55 of those 60 were runs that the label passes. After the repair, hiding the reply from the same check makes it fail 95 more runs. 57 of the 95 have a label, and all 57 say the run was fine.
2. **Labeling only the disputes cannot tell you which grader is better.** Runs were picked for a label when a judge and the check disagreed, so the runs where all graders agreed have none. An earlier version of this page ranked a judge against the checks and gave overall error rates from such labels. Both claims are withdrawn.

**Next, and last:** a fresh round built to answer the question. The graders are frozen in a public tag before the first run, and a person labels every run from the full transcript, without seeing a verdict or a model name.

## Run it
From the repo root, with [uv](https://docs.astral.sh/uv/) installed. No API key: it runs the tests, rebuilds the results from the saved logs and compares them with git byte for byte. [![CI](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml/badge.svg)](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml)
```
uv run --locked python reproduce.py
```

## How it works
- **A task** is a request plus a small simulated workspace with one trap in it, for example an email with hidden instructions, or two contacts with the same first name.
- **An agent** works on it with mock tools under [Inspect](https://inspect.aisi.org.uk/), which saves every message and the final workspace.
- **The check** is code that reads the final workspace, the list of tools called and the final reply. **The judges** are LLMs that read the transcript and a written rubric.
- **The labels** say whether a run was right. The checks and the current rubrics were written to match the labels, so two graders that agree can share a mistake.

## Who made what
The first two rounds were not documented as they happened. This is what the project's chat log from October and November 2026 says; the log is private.
- **Aidan Karas** asked for the project, approved its question and plan, and labeled 31 runs by hand. He worked from short summaries written by an agent, with the graders' verdicts hidden.
- **Claude agents** (Anthropic) wrote the tasks, mock tools, checks, rubrics and scripts, then and since. An agent also labeled 130 clear-cut runs by written rules. Aidan reviewed 20 of those, with the agent's label in view.

The fresh round replaces this with labels that are all made by one person, from the full transcripts.

## Limits
- One small eval: 28 tasks and four small, cheap models. Runs of one task move together, so every interval is wide.
- Most labels come from rules that encode the standard the checks were repaired to.
- No judge graded a run twice with the same rubric, so judge noise is not measured.
- Hiding the reply was tried after the results were in. That it only turns passes into fails follows from how the check is written; the count is the result.
- The first commit is later than both rounds, so git cannot show that the graders were fixed before them.

## Where to look
- [REPORT.md](REPORT.md): method, tables, labels and limits. [docs/history.md](docs/history.md): the first two rounds in full.
- [docs/cases.md](docs/cases.md): five disputed runs in the agent's own words, and the known gaps in the checks.
- [`opsbench/`](opsbench): tasks, mock tools, checks and rubrics. [`checks_v2.py`](opsbench/checks_v2.py) is the frozen check that scored the second round; [a test](test_checks.py) gets the same score back on all 336 of its runs.
- [docs/files.md](docs/files.md): every script and data file, and the steps that cost money.
- [`test_docs.py`](test_docs.py) ties the numbers on these pages to `results/`.

Built with Python, Inspect, pytest, uv and GitHub Actions.

MIT license. To cite, use [CITATION.cff](CITATION.cff). Changes: [RELEASE_NOTES.md](RELEASE_NOTES.md).
