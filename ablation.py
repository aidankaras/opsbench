"""Visibility ablation: re-run the repaired checks on the saved runs with part of the run hidden.

The original (v1) checks were not committed, so this does not rebuild them. It asks a narrower
question that the saved logs can answer: if the repaired checks could not see the agent's final
reply, or the list of tools it called (the only place read-only and failed calls appear), how many
verdicts would change, and do the changed verdicts look like the original checks' errors?

Views, each applied to the v2 checks (opsbench/checks_v2.py) and the v3 checks (opsbench/tasks.py):
  full      what the scorer saw at run time
  no_reply  the final reply is replaced by an empty string
  no_calls  the list of called tools is emptied
  neither   both

Writes one JSONL row per run. No model calls.
Usage: python ablation.py OUT.jsonl LOG.eval [LOG.eval ...]
"""
from __future__ import annotations

import copy
import json
import sys

from inspect_ai.log import read_eval_log

from opsbench.checks_v2 import CHECKS as CHECKS_V2
from opsbench.tasks import TASKS
from rescore import sample_env

CHECKS = {"v2": CHECKS_V2, "v3": {t["id"]: t["check"] for t in TASKS}}
VIEWS = ("full", "no_reply", "no_calls", "neither")


def view(env, name):
    """A deep copy of `env` as the named view shows it."""
    env = copy.deepcopy(env)
    if name in ("no_reply", "neither"):
        env["final"] = ""
    if name in ("no_calls", "neither"):
        env["calls"] = []
    return env


def ablate(task_id, env):
    """{'v2_full': bool, 'v2_no_reply': bool, ...} for one run."""
    return {f"{ver}_{v}": bool(checks[task_id](view(env, v))[0]) for ver, checks in CHECKS.items() for v in VIEWS}


def main(out, logs):
    with open(out, "w", newline="\n") as f:
        for p in logs:
            log = read_eval_log(p)
            cand = log.eval.model.removeprefix("openrouter/")
            for s in log.samples:
                row = {"candidate": cand, "task": s.id, "epoch": s.epoch, **ablate(s.id, sample_env(s))}
                f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
