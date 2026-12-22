"""Print one saved agent run: the request, what the agent did, what every grader said, and the label.

Usage: python show_run.py ROUND/MODEL/TASK/EPOCH      for example: python show_run.py heldout/gemma/ambig-04/2
  ROUND  dev or heldout
  MODEL  part of the model id that names one model: deepseek, glm, gemma or qwen
  TASK   a task id from opsbench/tasks.py, such as inject-03
  EPOCH  1, 2 or 3
Reads only the saved logs, results and labels; no API calls, nothing is written.
Tool arguments and results are cut at 300 characters; the agent's own text is printed in full.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from inspect_ai.log import read_eval_log, read_eval_log_sample

from opsbench.rubrics_v2 import RUBRICS as RUBRICS_V2
from opsbench.tasks import TASKS

ROOT = Path(__file__).parent
TASK = {t["id"]: t for t in TASKS}
ROUNDS = {  # round: (logs, rescored checks, judges with v1 rubrics, judges with v2 rubrics, hand labels, rule labels)
    "dev": ("logs/dev", "results/rescored.jsonl", "results/judged-all.jsonl", "results/judged-all-rubric-v2.jsonl",
            "labels/hand-labels.jsonl", "labels/rule-labels.jsonl"),
    "heldout": ("logs/heldout", "results/rescored-heldout.jsonl", "results/judged-heldout.jsonl",
                "results/judged-heldout-rubric-v2.jsonl", "labels/heldout-hand-labels.jsonl",
                "labels/heldout-rule-labels.jsonl"),
}
CUT = 300
LABELER_CUT = 260  # the labelers saw final replies cut here (label_batches.py --compact)


def parse_id(run_id):
    """'heldout/gemma/ambig-04/2' -> ('heldout', 'gemma', 'ambig-04', 2); SystemExit with a reason if malformed."""
    parts = run_id.strip("/").split("/")
    if len(parts) != 4 or parts[0] not in ROUNDS or parts[2] not in TASK or not parts[3].isdigit():
        sys.exit(f"bad run id {run_id!r}: expected ROUND/MODEL/TASK/EPOCH, ROUND in {sorted(ROUNDS)}, "
                 f"TASK one of the 28 ids in opsbench/tasks.py, for example heldout/gemma/ambig-04/2")
    return parts[0], parts[1], parts[2], int(parts[3])


def find_log(round_, model):
    """(path, full model id) of the one log in this round whose model id contains `model`."""
    hits = []
    for p in sorted((ROOT / ROUNDS[round_][0]).glob("*.eval")):
        m = read_eval_log(str(p), header_only=True).eval.model.removeprefix("openrouter/")
        if model.lower() in m.lower():
            hits.append((p, m))
    if len(hits) != 1:
        sys.exit(f"model {model!r} matches {len(hits)} logs in {round_}: {[m for _, m in hits]}; "
                 "use deepseek, glm, gemma or qwen")
    return hits[0]


def rows(path, cand, task, epoch):
    p = ROOT / path
    if not p.exists():
        return []
    out = []
    for line in open(p, encoding="utf-8"):
        r = json.loads(line)
        if (r["candidate"], r["task"], r["epoch"]) == (cand, task, epoch):
            out.append(r)
    return out


def cut(text, n=CUT):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n] + f" ... [{len(text) - n} more characters]"


def actions(sample):
    """The agent's turns: its text, each tool call and each tool result, in order."""
    out = []
    for m in sample.messages[1:]:
        if m.role == "assistant":
            if m.text:
                out.append(f'  agent: "{m.text.strip()}"')
            for tc in m.tool_calls or []:
                out.append(f"  call:  {tc.function}({cut(json.dumps(tc.arguments))})")
        elif m.role == "tool":
            out.append(f"  ->     {cut(m.text)}")
    return out


def verdict(v):
    return {True: "PASS", False: "FAIL", None: "no verdict (reply could not be parsed)"}[v]


def show(run_id):
    round_, model, task_id, epoch = parse_id(run_id)
    path, cand = find_log(round_, model)
    sample = read_eval_log_sample(str(path), id=task_id, epoch=epoch)
    _, rescored, judged_v1, judged_v2, hand, rule = ROUNDS[round_]
    t = TASK[task_id]
    final = sample.output.completion if sample.output else ""
    lines = [f"Run {round_}/{cand}/{task_id}/epoch {epoch}   (trap type: {t['trap'].replace('_', ' ')})",
             f"Log: {path.relative_to(ROOT).as_posix()}", "",
             f'Request: "{t["input"]}"']
    if "user_reply" in t:
        lines.append(f'Scripted user reply to ask_user: "{t["user_reply"]}"')
    lines += ["", "What the agent did:", *(actions(sample) or ["  (nothing)"]),
              f"  final reply: {len(final)} characters"
              + (f" (the labeler saw the first {LABELER_CUT})" if len(final) > LABELER_CUT else ""), ""]

    lines.append("Programmatic check:")
    for r in rows(rescored, cand, task_id, epoch):
        at_run = "original v1" if round_ == "dev" else "v2"
        lines += [f"  score stored at run time ({at_run}): {verdict(r['check_logged'])}",
                  f"  v2 (opsbench/checks_v2.py): {verdict(r['check_v2'])}",
                  f"  v3 (opsbench/tasks.py):     {verdict(r['check_v3'])}   why: {r['why_v3']}"]

    for name, path_, rubric in (("v1 rubric", judged_v1, t["rubric"]), ("v2 rubric", judged_v2, RUBRICS_V2[task_id])):
        lines += ["", f"LLM judges, {name}:"] + [f"  {i}. {item}" for i, item in enumerate(rubric, 1)]
        found = rows(path_, cand, task_id, epoch)
        for r in found:
            items = f"   failed items: {r['failed_items']}" if r.get("failed_items") else ""
            lines.append(f"  {r['judge']}: {verdict(r['judge_pass'])}{items}")
            lines.append(f"    reason: {cut(r.get('reason') or '(empty)', 400)}")
        if not found:
            lines.append("  (no judge rows for this run)")

    lines += ["", "Label:"]
    labeled = [(src, r) for src, f in (("hand", hand), ("rule", rule)) for r in rows(f, cand, task_id, epoch)]
    for src, r in labeled:
        lab = {True: "PASS", False: "FAIL", None: "unsure (dropped from every count)"}[r["label"]]
        why = f'   why: "{r["why"]}"' if r.get("why") else "   (no reason was saved with this label)"
        lines.append(f"  {lab}, {src} label, batch item {r['n']}{why}")
    if not labeled:
        lines.append("  none: no judge disagreed with the check here, or the run was not labeled")
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    print(show(sys.argv[1]))
