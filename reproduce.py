"""Rebuild every derived result from the saved logs and check it matches the committed results.

Usage: python reproduce.py   (from the repo root, inside the project environment; $0, no API key)

Steps:
  1. pytest: check self-tests, judge.py offline tests, analysis tests, document numbers
  2. rescore.py and ablation.py: re-apply the v2 and v3 checks to both rounds of saved agent logs,
     as scored and with the reply or the tool list hidden
  3. analyze.py and paired.py: rebuild results/summary.json, results/paired.json, the other derived
     results files and both figures; then the tables of the fresh round, once it is published
  4. compare every file under results/ byte for byte with the version committed at HEAD

What is rebuilt and what is only read:
  - REBUILT (8 files) are written again by steps 2 and 3, from the saved logs, the labels and the
    saved judge replies.
  - SAVED (4 files) are the judge replies from the paid API runs (judge.py). Nothing here rewrites
    them; step 4 still checks that they are the committed bytes.

The comparison is against git (HEAD), not against the files as they were before the run, so a
second run after a failed or edited one cannot compare new files with themselves. Outside a git
checkout of this repo (for example a downloaded zip, even one unpacked inside another repo) it
falls back to the files as they were before the run and says so. Exits non-zero if a step fails
or any results file differs. The two figures are rebuilt but not compared, because PNG bytes depend
on the matplotlib and font versions.
"""
from __future__ import annotations

import glob
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
REBUILT = ["heldout-check-errors.jsonl", "judge-errors-by-item.json", "paired.json", "rescored-heldout.jsonl",
           "rescored.jsonl", "summary.json", "visibility-heldout.jsonl", "visibility.jsonl"]
SAVED = ["judged-all-rubric-v2.jsonl", "judged-all.jsonl", "judged-heldout-rubric-v2.jsonl",
         "judged-heldout.jsonl"]


def working_tree():
    return {p.name: p.read_bytes() for p in sorted((ROOT / "results").glob("*"))}


def committed():
    """{name: bytes} of results/ at HEAD, or None outside a git checkout of this repo.

    A copy unpacked inside some other checkout (a zip inside another repo) is not this repo's
    checkout: its HEAD belongs to the outer repo, so that case also returns None."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout
    try:
        top = Path(git("rev-parse", "--show-toplevel").decode().strip())
        if not top.samefile(ROOT):
            return None
        names = git("ls-tree", "--name-only", "HEAD", "results/").decode().split()
        return {Path(n).name: git("show", f"HEAD:{n}") for n in names}
    except (OSError, subprocess.CalledProcessError):
        return None


def step(title, args):
    print(f"\n== {title}\n$ python {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def main():
    reference, against = committed(), "committed at HEAD"
    if reference is None:
        reference, against = working_tree(), "present before this run (no git checkout of this repo found)"
    if sorted(reference) != sorted(REBUILT + SAVED):
        sys.exit(f"results/ {against} holds {sorted(reference)}, expected {sorted(REBUILT + SAVED)}")
    step("tests", ["-m", "pytest", "-q"])
    for script, out, logs in (("rescore.py", "results/rescored.jsonl", "logs/dev/*.eval"),
                              ("rescore.py", "results/rescored-heldout.jsonl", "logs/heldout/*.eval"),
                              ("ablation.py", "results/visibility.jsonl", "logs/dev/*.eval"),
                              ("ablation.py", "results/visibility-heldout.jsonl", "logs/heldout/*.eval")):
        files = sorted(Path(p).as_posix() for p in glob.glob(logs, root_dir=ROOT))
        step(f"{script} {logs}", [script, out, *files])
    step("analysis", ["analyze.py"])
    step("paired analysis", ["paired.py"])
    here = [n for n in ("results.json", "tables.md", "queue.json", "labels.jsonl") if (ROOT / "fresh" / n).exists()]
    if "results.json" in here and len(here) < 4:
        sys.exit(f"fresh/ is incomplete: only {here}")
    if len(here) == 4:
        def at_head(n):
            r = subprocess.run(["git", "show", f"HEAD:fresh/{n}"], cwd=ROOT, capture_output=True)
            return r.stdout if r.returncode == 0 else (ROOT / "fresh" / n).read_bytes()
        kept = {n: at_head(n) for n in ("results.json", "tables.md")}
        step("fresh round", ["analyze_fresh.py"])
        moved = [n for n, b in kept.items() if (ROOT / "fresh" / n).read_bytes() != b]
        if moved:
            sys.exit("the fresh round's " + " and ".join(moved) + " changed when rebuilt")
    after = working_tree()
    changed = sorted(k for k in reference.keys() | after.keys() if reference.get(k) != after.get(k))
    print()
    if changed:
        sys.exit(f"results differ from the files {against}: " + ", ".join(changed))
    print(f"OK: tests pass; the {len(REBUILT)} derived files under results/ were rebuilt and match the files "
          f"{against} byte for byte; the {len(SAVED)} saved judge-reply files (read, not rebuilt) match too.")


if __name__ == "__main__":
    main()
