"""The files of the fresh round and how they join. No grader is imported here.

fresh/logs/*.eval    agent runs, no verdicts          private until the labels are pushed
fresh/queue.json     what the labeler sees, in order  private until the labels are pushed
fresh/hashes.json    sha256 of the two above          pushed before labeling starts
fresh/labels.jsonl   what the labeler typed           no model and no task in it
"""
from __future__ import annotations

import hashlib
import json
import random
import secrets
import subprocess
from pathlib import Path

from opsbench.transcript import final_reply

PLANNED, REPEATS, MIN_GAP = 224, 16, 100
FRESH = Path(__file__).parent / "fresh"


def load_runs(d=FRESH):
    """{(model, task, epoch): sample}. Raises if a log holds a score or a run is there twice."""
    from inspect_ai.log import read_eval_log
    out = {}
    for p in sorted((d / "logs").glob("*.eval")):
        log = read_eval_log(str(p))
        for s in log.samples or []:
            k = (log.eval.model.removeprefix("openrouter/"), s.id, s.epoch)
            if s.scores:
                raise ValueError(f"{p.name} holds scores; fresh logs must not")
            if s.error is None:
                if k in out:
                    raise ValueError("a run is in the logs twice")
                out[k] = s
    return out


def graded_view(sample):
    """The env a check reads: the final workspace, the final reply and the tool calls of each turn."""
    from opsbench.checks_v4 import turns
    return {**(sample.store.get("env") or {}), "final": final_reply(sample), "turns": turns(sample.messages)}


# ---- the queue -------------------------------------------------------------------------------------
def build_queue(keys, seed):
    """Eight passes, each with one run of every task in a shuffled order, and 16 hidden repeats late in the queue."""
    rng = random.Random(seed)
    by_task = {}
    for k in sorted(keys):
        by_task.setdefault(k[1], []).append(k)
    for runs in by_task.values():
        rng.shuffle(runs)
    order = []
    for n in range(max(map(len, by_task.values()))):
        one = [runs[n] for runs in by_task.values() if n < len(runs)]
        rng.shuffle(one)
        while order and len(one) > 1 and one[0][1] == order[-1][1]:  # never the same task twice in a row
            rng.shuffle(one)
        order += one
    total = len(order) + REPEATS
    early = order[:4 * len(by_task)]
    for _ in range(20_000):
        picked, tasks, models = [], set(), {}
        for k in rng.sample(early, len(early)):
            if k[1] not in tasks and models.get(k[0], 0) < REPEATS // 4 and len(picked) < REPEATS:
                picked.append(k)
                tasks.add(k[1])
                models[k[0]] = models.get(k[0], 0) + 1
        if len(picked) < REPEATS:
            continue
        slots = sorted(rng.sample(range(total - total // 3, total), REPEATS))
        queue, rest = [None] * total, iter(order)
        for slot, k in zip(slots, sorted(picked, key=order.index)):
            queue[slot] = k
        queue = [k or next(rest) for k in queue]
        first = {k: i for i, k in reversed(list(enumerate(queue)))}
        if (all(s - first[k] >= MIN_GAP for s, k in zip(slots, sorted(picked, key=order.index)))
                and all(a[1] != b[1] for a, b in zip(queue, queue[1:]))):
            break
    else:
        raise SystemExit("no order meets the rules of the plan: too many runs are missing")
    return [{"pos": i + 1, "run": f"r{rng.getrandbits(40):010x}", "model": k[0], "task": k[1], "epoch": k[2],
             "repeat_of": first[k] + 1 if first[k] != i else None} for i, k in enumerate(queue)]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_queue(d=FRESH, missing=0, seed=None):
    """Build the queue once, after the logs exist, and write the hashes that are pushed before labeling.

    The seed is drawn here and kept in the private queue file: from a public one anybody could work out which
    model and which repeat is behind a label. Missing runs must be named, so that none is lost unseen."""
    if (d / "queue.json").exists():
        raise SystemExit("the queue exists already; it is built once")
    runs, seed = load_runs(d), seed or secrets.token_hex(16)
    if PLANNED - len(runs) != missing:
        raise SystemExit(f"{len(runs)} of {PLANNED} runs are complete; to go on without the rest: --build --missing {PLANNED - len(runs)}")
    q = build_queue(runs, seed)
    (d / "queue.json").write_text(json.dumps({"seed": seed, "queue": q}, indent=0) + "\n", encoding="utf-8", newline="\n")
    files = [*sorted((d / "logs").glob("*.eval")), d / "queue.json"]
    (d / "hashes.json").write_text(json.dumps({p.relative_to(d).as_posix(): sha(p) for p in files}, indent=1) + "\n", encoding="utf-8", newline="\n")
    return q


def read_queue(d=FRESH):
    return json.loads((d / "queue.json").read_text(encoding="utf-8"))["queue"]


def hashes_hold(d=FRESH):
    """The logs and the queue are exactly the files whose hashes were written, no more and no fewer."""
    want = json.loads((d / "hashes.json").read_text(encoding="utf-8"))
    have = [*(d / "logs").glob("*.eval"), d / "queue.json"]
    return {p.relative_to(d).as_posix(): sha(p) for p in have} == want


# ---- labels ----------------------------------------------------------------------------------------
def read_jsonl(path):
    return [json.loads(line) for line in open(path, encoding="utf-8")] if Path(path).exists() else []


def answers(d=FRESH):
    """{queue position: last row typed for it}"""
    return {r["pos"]: r for r in read_jsonl(d / "labels.jsonl")}


def git(d, *args):
    r = subprocess.run(["git", *args], cwd=d, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def labels_committed(d=FRESH):
    return git(d, "ls-files", "--error-unmatch", "labels.jsonl") is not None and git(d, "diff", "--quiet", "HEAD", "--", "labels.jsonl") is not None


def published(d, name):
    """The file is committed as it stands, and pushed if the repo has a remote."""
    if git(d, "ls-files", "--error-unmatch", name) is None or git(d, "diff", "--quiet", "HEAD", "--", name) is None:
        return False
    return not git(d, "remote") or bool(git(d, "branch", "-r", "--contains", git(d, "log", "-1", "--format=%H", "--", name)))


def require_committed_labels(d=FRESH):
    """Stops unless every position is answered and the label file is committed, and pushed if the repo has a remote.
    Every grader calls this first."""
    q, a = read_queue(d), answers(d)
    if set(a) - {i["pos"] for i in q} or any(r["label"] not in ("pass", "fail", "unsure") for r in a.values()):
        raise SystemExit("the label file holds a row that the label page cannot have written")
    missing = [i["pos"] for i in q if i["pos"] not in a]
    if missing:
        raise SystemExit(f"{len(missing)} of {len(q)} runs have no label yet: no grader runs before all are labeled")
    if any(a[i["pos"]]["run"] != i["run"] for i in q):
        raise SystemExit("the label file belongs to another queue")
    if not labels_committed(d):
        raise SystemExit("the label file is not committed: no grader runs before it is")
    if not published(d, "labels.jsonl"):
        raise SystemExit("the labels are committed but not pushed: no grader runs before they are public")
    if not published(d, "hashes.json"):
        raise SystemExit("the hashes of the logs and the queue are not published")
    if not hashes_hold(d):
        raise SystemExit("a log or the queue changed since the hashes were written")


def labels(d=FRESH):
    """({run key: 'pass' | 'fail' | 'unsure'} from first labels, {key: note}, [(first position, second, label, label) of each repeat])"""
    q, a = read_queue(d), answers(d)
    key = lambda i: (i["model"], i["task"], i["epoch"])  # noqa: E731
    first = {key(i): a[i["pos"]]["label"] for i in q if i["repeat_of"] is None}
    notes = {key(i): a[i["pos"]]["note"] for i in q if i["repeat_of"] is None}
    return first, notes, [(i["repeat_of"], i["pos"], first[key(i)], a[i["pos"]]["label"])
                          for i in q if i["repeat_of"] is not None]
