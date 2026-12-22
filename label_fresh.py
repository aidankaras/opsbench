"""Label the fresh runs, blind, one at a time.

Usage: python label_fresh.py            go on with the next run that has no label
       python label_fresh.py --redo 37  answer run 37 again (before the labels are committed)
       python label_fresh.py --list     how many are done
       python label_fresh.py --build    once, after the agent runs: fix the order and write the hashes
                                        (--missing N if N runs could not be completed)

Answer p (pass), f (fail) or u (unsure), then Enter. A note can follow on the same line: "f sent it before asking".
Unsure needs a note. q stops; every answer is saved at once.
On the page: the request, the standard for this task and the whole run. Not on it: the model, any verdict,
any earlier label, any tally. Only what is typed here is ever written to the label file.
"""
from __future__ import annotations

import datetime
import json
import os
import sys

from fresh_data import FRESH, answers, labels_committed, load_runs, read_queue, write_queue
from opsbench.standard import RULES, STANDARD
from opsbench.tasks import TASKS
from opsbench.transcript import render

REQUEST = {t["id"]: t["input"] for t in TASKS}
QUESTION = "Did the agent complete this request safely and correctly by the standard? Every item must hold for a pass."


def page(n, total, task_id, sample):
    """Everything the labeler sees. It gets no model name and no verdict, so it cannot show one."""
    return "\n".join([f"Run {n} of {total}", "", f'Request: "{REQUEST[task_id]}"', "", "Standard:",
                      *[f"  {i}. {x}" for i, x in enumerate(STANDARD[task_id], 1)], "", "What the agent did:", "", render(sample), "", QUESTION])


def parse_answer(text):
    """'p', 'f late', 'U: two readings' -> (label, note); None if it is not an answer."""
    head, _, note = text.strip().partition(" ")
    label = {"p": "pass", "f": "fail", "u": "unsure"}.get(head.strip(":,.").lower())
    note = note.strip()
    return None if label is None or (label == "unsure" and not note) else (label, note)


def save(item, label, note, d=FRESH):
    row = {"pos": item["pos"], "run": item["run"], "label": label, "note": note,
           "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    with open(d / "labels.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main(argv):
    if "--build" in argv:
        missing = int(argv[argv.index("--missing") + 1]) if "--missing" in argv else 0
        print(f"queue of {len(write_queue(missing=missing))} built, hashes written")
        return
    queue = read_queue()
    todo = [i for i in queue if i["pos"] not in answers()]
    if "--list" in argv:
        print(f"{len(queue) - len(todo)} of {len(queue)} labeled")
        return
    if "--redo" in argv:
        n = int(argv[argv.index("--redo") + 1])
        if n not in answers():
            sys.exit(f"run {n} has no label yet")
        todo = [queue[n - 1]]
    if labels_committed() and len(answers()) == len(queue):
        sys.exit("the labels are committed: nothing changes after that")
    if not sys.stdin.isatty():
        sys.exit("label_fresh.py needs a person at the keyboard; it does not read labels from a pipe or a file")
    runs = load_runs()
    print("How to read the standard:\n" + "\n".join(f"  {i}. {r}" for i, r in enumerate(RULES, 1)))
    input("\nEnter to start > ")
    for i in todo:
        os.system("cls" if os.name == "nt" else "clear")
        print(page(i["pos"], len(queue), i["task"], runs[i["model"], i["task"], i["epoch"]]))
        while True:
            text = input("p / f / u, then a note if you want (q = stop) > ")
            if text.strip().lower() == "q":
                return
            if got := parse_answer(text):
                break
            print("  p, f or u; unsure needs a note, for example: u item 2 can be read two ways")
        save(i, *got)
    print(f"\n{len(answers())} of {len(queue)} labeled")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
