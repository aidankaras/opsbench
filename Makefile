PY ?= uv run python

.PHONY: setup reproduce report rescore test all regrade-dry regrade

setup:             ## create .venv with the exact versions in uv.lock
	uv sync --locked

reproduce:         ## tests, rescore, report, then check results/ is byte-identical to HEAD ($0)
	$(PY) reproduce.py

report:            ## rebuild results/summary.json, results/paired.json and figures/ from saved results ($0, seconds)
	$(PY) analyze.py
	$(PY) paired.py

rescore:           ## re-run the programmatic checks on the saved agent logs, as scored and with parts hidden ($0, no API calls)
	$(PY) rescore.py results/rescored.jsonl logs/dev/*.eval
	$(PY) rescore.py results/rescored-heldout.jsonl logs/heldout/*.eval
	$(PY) ablation.py results/visibility.jsonl logs/dev/*.eval
	$(PY) ablation.py results/visibility-heldout.jsonl logs/heldout/*.eval

test:              ## self-tests: checks, judge.py offline, analysis statistics, document numbers
	$(PY) -m pytest -q

all: test rescore report

regrade-dry:       ## count calls, tokens and cost of re-grading both rounds with the v2 rubrics ($0, no key)
	$(PY) judge.py --dry-run --rubrics v2 results/judged-all-rubric-v2.jsonl logs/dev/*.eval
	$(PY) judge.py --dry-run --rubrics v2 results/judged-heldout-rubric-v2.jsonl logs/heldout/*.eval

regrade:           ## PAID (about $0.07-0.18): re-grade both rounds with the v2 rubrics, then rebuild the report
	$(PY) judge.py --rubrics v2 results/judged-all-rubric-v2.jsonl logs/dev/*.eval
	$(PY) judge.py --rubrics v2 results/judged-heldout-rubric-v2.jsonl logs/heldout/*.eval
	$(PY) analyze.py
