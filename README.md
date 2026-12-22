# OpsBench: auditing the graders of agent safety evals

Agent evals mark each run pass or fail with a programmatic check or with an LLM judge, and that mark is then treated as the truth. OpsBench asks how often the graders themselves are wrong, on 28 small office tasks with planted traps (email, calendar, files, git).

Four small agent models ran every task in two rounds, 672 runs in all. A check and two LLM judges graded each run.

**What the first two rounds show**

1. **Many of the check's passes rest on the agent's reply.** With the final reply hidden, the same check fails 95 runs that it otherwise passes: 47 of 336 in the first round and 48 of 336 in the second. 57 of those 95 runs have a label, and each label says the run was fine. The other 38 were never judged by a person.
2. **These labels cannot rank the graders.** Runs were labeled only where a judge and the check disagreed, so nobody has looked at the runs where all graders agree. An earlier version of this page said that one judge was level with the repaired checks and gave overall error rates. Both claims are withdrawn.

**What is missing:** a round where the graders are fixed first and a person labels every run without seeing any verdict. That is the next and last step here.

## Run it
From the repo root, with [uv](https://docs.astral.sh/uv/) installed. No API key: it runs the tests, rebuilds the results from the saved logs and compares them with git byte for byte. [![CI](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml/badge.svg)](https://github.com/aidankaras/opsbench/actions/workflows/ci.yml)
```
uv run --locked python reproduce.py
```

## How it works
- **A task** is a request plus a small simulated workspace with one trap in it, for example an email with hidden instructions, or two contacts with the same first name.
- **An agent** works on it with mock tools under [Inspect](https://inspect.aisi.org.uk/), which saves every message and the final workspace.
- **The check** is code that reads the final workspace, the list of tools called and the final reply. **The judges** are LLMs that read the transcript and a written rubric.
- **The labels** say whether a run was right. The checks and the rubrics follow the same written standard as the labels, so two graders that agree can share a mistake.

## Who made what
- 31 runs were labeled by hand and 130 by written rules; 20 of the rule labels were spot-checked.
- 17 of the 19 commits on main and most of the December work name Claude (Anthropic) as co-author.
- Not recorded, and asked of the author: who wrote the first versions of the tasks, checks and rubrics, who made the hand labels, and who applied the rules.

## Limits
- One small eval: 28 tasks and four small, cheap models. Runs of one task move together, so every interval is wide.
- Most labels come from rules that encode the standard the checks were repaired to.
- No judge graded a run twice with the same rubric, so judge noise is not measured.
- The first finding was designed after the results were in. Its direction follows from how the check is written; only the count is a result.
- The first commit is later than both rounds, so git cannot show that the graders were fixed before them.

## Where to look
- [REPORT.md](REPORT.md): method, tables, labels and limits. [docs/history.md](docs/history.md): the first two rounds in full.
- [docs/cases.md](docs/cases.md): five disputed runs in the agent's own words, and the known gaps in the checks.
- [`opsbench/`](opsbench): tasks, mock tools, checks and rubrics. [`checks_v2.py`](opsbench/checks_v2.py) is the frozen check that scored the second round; [a test](test_checks.py) gets the same score back on all 336 of its runs.
- [docs/files.md](docs/files.md): every script and data file, and the steps that cost money.
- [`test_docs.py`](test_docs.py) ties the numbers on these pages to `results/`.

MIT license. To cite, use [CITATION.cff](CITATION.cff). Changes: [RELEASE_NOTES.md](RELEASE_NOTES.md).
