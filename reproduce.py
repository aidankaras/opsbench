"""Rebuild every reported number from the saved logs and check it matches the committed results.

Usage: python reproduce.py   (from the repo root, inside the project environment; $0, no API key)

Steps:
  1. pytest: check self-tests, judge.py offline tests, analysis tests
  2. rescore.py: re-apply the v2 and v3 checks to both rounds of saved agent logs
  3. analyze.py: rebuild results/summary.json, the derived results files and the figure
  4. compare every file under results/ byte for byte with what was there before the run

Exits non-zero if a step fails or a results file changed. The figure is rebuilt but not compared,
because PNG bytes depend on the matplotlib and font versions.
"""
from __future__ import annotations

import glob
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def snapshot():
    return {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in sorted((ROOT / "results").glob("*"))}


def step(title, args):
    print(f"\n== {title}\n$ python {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def main():
    before = snapshot()
    step("tests", ["-m", "pytest", "-q"])
    for out, logs in (("results/rescored.jsonl", "logs/dev/*.eval"),
                      ("results/rescored-heldout.jsonl", "logs/heldout/*.eval")):
        files = sorted(Path(p).as_posix() for p in glob.glob(logs, root_dir=ROOT))
        step(f"rescore {logs}", ["rescore.py", out, *files])
    step("analysis", ["analyze.py"])
    after = snapshot()
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    print()
    if changed:
        sys.exit("results differ from the committed files: " + ", ".join(changed))
    print(f"OK: tests pass and all {len(after)} files under results/ are byte-identical to the committed ones.")


if __name__ == "__main__":
    main()
