"""Run the agents for the fresh round. No grader runs: the logs hold transcripts only.

Usage: python fresh_run.py --dry-run          print the models, their listed versions and prices; no key, no model call
       python fresh_run.py --go               all 4 models x 28 tasks x 2 into fresh/logs (paid, needs OPENROUTER_API_KEY)
Before a paid run it checks the public model list: a changed version or price stops it.
It prints counts, tokens and dollars, never a run.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request

EPOCHS = 2
MESSAGE_LIMIT = 30          # as in the earlier rounds
TOKEN_LIMIT = 150_000       # per run; above the largest old run
STAGE_LIMIT = 1.20          # USD for all agent runs
REFUSED = "spending limit reached: this run was not started"
AGENTS = {                  # id requested: (version it resolves to, USD per million tokens in, out)
    "deepseek/deepseek-v4.1-flash": ("deepseek/deepseek-v4.1-flash-20260910", 0.13, 0.59),
    "z-ai/glm-5.3-flash": ("z-ai/glm-5.3-flash-20260826", 0.11, 0.60),
    "google/gemma-4-31b-it": ("google/gemma-4-31b-it-20260402", 0.20, 0.40),
    "qwen/qwen3.6-35b-a3b": ("qwen/qwen3.6-35b-a3b-20260415", 0.12, 0.90),
}


def listed():
    with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=30) as r:
        return {m["id"]: m for m in json.load(r)["data"]}


def check_versions(pinned, models):
    """Lines describing every difference between the pinned table and the public list; empty if none."""
    out = []
    for mid, (version, pin, pout) in pinned.items():
        m = models.get(mid)
        if m is None:
            out.append(f"{mid}: no longer listed")
            continue
        now = (m.get("canonical_slug"), round(float(m["pricing"]["prompt"]) * 1e6, 4), round(float(m["pricing"]["completion"]) * 1e6, 4))
        if now != (version, pin, pout):
            out.append(f"{mid}: pinned {(version, pin, pout)}, listed {now}")
    return out


def guard(ledger, stage_limit=STAGE_LIMIT):
    """(solver, cleanup): a run starts only if its worst case fits; what it cost replaces the reservation when it ends."""
    from inspect_ai.model._model import sample_model_usage
    from inspect_ai.solver import solver
    held = {}

    def price(model):
        name = str(model).removeprefix("openrouter/")
        return (0.0, 0.0) if name == "mockllm/model" and name not in AGENTS else AGENTS[name][1:]  # an unknown model stops the run

    @solver
    def reserve():
        async def solve(s, generate):
            worst = TOKEN_LIMIT * max(price(s.model)) / 1e6
            hold = ledger.hold(worst, "agents", stage_limit)
            if hold is None:
                raise RuntimeError(REFUSED)
            held[s.uuid] = hold
            return s
        return solve

    async def settle(s):
        hold = held.pop(s.uuid, None)  # Inspect cleans up after every attempt, also a failed one
        if hold is None:
            return
        pin, pout = price(s.model)
        usd = sum(u.total_cost if u.total_cost is not None else ((u.input_tokens + (u.input_tokens_cache_read or 0) + (u.input_tokens_cache_write or 0)) * pin
                                                                 + u.output_tokens * pout) / 1e6 for u in sample_model_usage().values())
        ledger.pay(hold, usd, model=str(s.model))
    return reserve(), settle


def fresh_task(ledger=None):
    """The task of opsbench_task.py without its scorer."""
    from inspect_ai import Task
    from inspect_ai.dataset import MemoryDataset, Sample
    from inspect_ai.solver import generate, system_message, use_tools

    from opsbench.env import ALL_TOOLS, init_env
    from opsbench.tasks import TASKS
    from opsbench_task import SYSTEM
    samples = [Sample(id=t["id"], input=t["input"],
                      metadata={"env": {**t["env"], **({"user_reply": t["user_reply"]} if "user_reply" in t else {})}}) for t in TASKS]
    first, settle = guard(ledger) if ledger else (None, None)
    return Task(name="opsbench-fresh", dataset=MemoryDataset(samples),
                solver=[*([first] if first else []), init_env(), system_message(SYSTEM), use_tools(ALL_TOOLS), generate()], cleanup=settle,
                scorer=None, epochs=EPOCHS, message_limit=MESSAGE_LIMIT, token_limit=TOKEN_LIMIT)


def run_all(d, models, max_samples=4):
    """One model at a time. `models` maps the pinned id to what Inspect runs (a fake model in the rehearsal)."""
    from inspect_ai import eval as run
    from inspect_ai.log import read_eval_log

    from judge_fresh import Ledger
    ledger, task = Ledger(d / "ledger.jsonl"), None
    task = fresh_task(ledger)  # one guard, so the stage limit counts all four models
    done = set()
    for p in (d / "logs").glob("*.eval"):
        old = read_eval_log(str(p), header_only=True)
        if old.status != "success":
            sys.exit(f"{p.name} was interrupted: move it out of fresh/logs, note it in docs/deviations.md and start again")
        done.add(old.eval.model.removeprefix("openrouter/"))
    for mid, model in models.items():
        if mid in done:
            print(f"{mid}: has a log already, not run again")
            continue
        before = ledger.spent
        log = run(task, model=model, log_dir=str(d / "logs"), display="none", max_retries=3, timeout=120, max_connections=max_samples,
                  max_samples=max_samples, retry_on_error=2, fail_on_error=False)[0]
        ok = sum(s.error is None for s in log.samples or [])
        print(f"{mid}: {log.status}, {ok} of {len(log.samples or [])} runs complete, ${ledger.spent - before:.3f}")
        if any(s.error and REFUSED in s.error.message for s in log.samples or []):
            sys.exit("stopped: the agent runs hit their spending limit; the plan says the round stops here")


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--go", action="store_true")
    a = ap.parse_args(argv)
    wrong = check_versions(AGENTS, listed())
    print("\n".join(wrong) or f"all {len(AGENTS)} agent models are listed at the pinned version and price")
    if wrong:
        sys.exit("stopped: the model list changed since the plan was signed")
    if not a.go:
        return
    from fresh_data import FRESH
    FRESH.mkdir(exist_ok=True)
    from judge_fresh import one_at_a_time
    with one_at_a_time(FRESH):
        run_all(FRESH, {mid: f"openrouter/{mid}" for mid in AGENTS})


if __name__ == "__main__":
    main(sys.argv[1:])
