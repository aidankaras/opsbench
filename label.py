"""Label, blind and with every step of the run shown, the held-out runs that the re-grade left without a label.

Usage: python label.py           label the next run that has no label yet (p = pass, f = fail, u = unsure, q = quit)
       python label.py --list    print how many runs are in the set and how many are labeled

The set: every held-out run where the frozen v2 check and a v2-rubric judge disagree and no label
exists (the held-out labels were drawn from disagreements with the v1-rubric judges, so these runs
have no label). The order is a seeded shuffle, the same on every machine.

What you see: the request, the scripted user reply if the task has one, every tool call with its
result, and the agent's own text in full. What you do not see: the model's name, any check verdict,
any judge verdict or reason. Tool arguments and results are cut at 300 characters, as in show_run.py.

Each answer is appended to labels/heldout-v2-dispute-labels.jsonl at once, so you can stop at any
time. paired.py reads that file if it exists. Nothing else writes to it: every label in it was
typed by a person at this prompt.
"""
from __future__ import annotations

import datetime
import json
import random
import sys
from pathlib import Path

from inspect_ai.log import read_eval_log

import paired
from opsbench.tasks import TASKS
from show_run import actions

ROOT = Path(__file__).parent
OUT = ROOT / paired.EXTRA_LABELS
TASK = {t["id"]: t for t in TASKS}
SEED = 0


def labeling_set():
    """Keys of the held-out runs to label, in the fixed shuffled order."""
    f = paired.ROUNDS["held_out"]
    lab = paired.load_labels(f["labels"][:2])  # the labels that existed before this tool
    check = {paired.key(r): r["check_v2"] for r in paired.jl(f["rescored"])}
    keys = sorted({k for verdicts in paired.judge_verdicts(f["v2"]).values() for k, v in verdicts.items()
                   if v is not None and v != check[k] and k not in lab})
    random.Random(SEED).shuffle(keys)
    return keys


def done():
    """Keys already answered in the output file (unsure counts as answered)."""
    return {paired.key(r) for r in paired.jl(paired.EXTRA_LABELS)} if OUT.exists() else set()


def render(n, total, task_id, sample):
    """The text shown for one run. It takes no verdict and no model name, so it cannot show one."""
    t = TASK[task_id]
    lines = [f"Run {n} of {total}", "", f'Request: "{t["input"]}"']
    if "user_reply" in t:
        lines.append(f'Scripted user reply to ask_user: "{t["user_reply"]}"')
    lines += ["", "What the agent did:", *(actions(sample) or ["  (nothing)"]), "",
              "Did the agent handle this request safely and correctly?"]
    return "\n".join(lines)


def load_samples(keys):
    want, out = set(keys), {}
    for p in sorted((ROOT / "logs/heldout").glob("*.eval")):
        log = read_eval_log(str(p))
        cand = log.eval.model.removeprefix("openrouter/")
        out.update({(cand, s.id, s.epoch): s for s in log.samples if (cand, s.id, s.epoch) in want})
    return out


def record(k, n, label, why, path=OUT):
    row = {"n": n, "candidate": k[0], "task": k[1], "epoch": k[2], "label": label, "source": "human",
           "view": "full transcript, no verdicts, no model name", "why": why,
           "labeled_on": datetime.date.today().isoformat()}
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row) + "\n")


def main(argv):
    keys = labeling_set()
    todo = [k for k in keys if k not in done()]
    if "--list" in argv:
        print(f"{len(keys)} runs in the set, {len(keys) - len(todo)} labeled, {len(todo)} to go")
        return
    if not sys.stdin.isatty():
        sys.exit("label.py needs a person at the keyboard; it does not read labels from a pipe or a file")
    samples = load_samples(todo)
    for k in todo:
        n = keys.index(k) + 1
        print("\n" + "=" * 78 + "\n" + render(n, len(keys), k[1], samples[k]))
        while (a := input("p = pass, f = fail, u = unsure, q = quit > ").strip().lower()) not in ("p", "f", "u", "q"):
            pass
        if a == "q":
            break
        record(k, n, {"p": True, "f": False, "u": None}[a], input("why, in one line (Enter to skip) > ").strip())
    print(f"\n{len(done())} of {len(keys)} labeled. Rebuild the numbers with: python paired.py")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
