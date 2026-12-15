"""Analyses that do not lean on labels where none exist. Writes results/paired.json.

Usage: python paired.py     (after rescore.py and ablation.py; no model calls)

1. rubric_effect   Paired comparison, per judge: on the runs where the judge gave a readable verdict
                   under both the v1 and the v2 rubrics, how many disputes with the check were
                   resolved, introduced or left as they were. The change is bootstrapped by task and
                   recomputed with each task left out. This counts agreement, not correctness: no
                   label is used, and the checks and the rubrics follow one labeling standard. No judge graded
                   a run twice with one rubric, so run-to-run noise is not separated from the rewrite.
2. accuracy_gap    Bounds on the difference in accuracy between a check and a judge on the same
                   runs. Runs where the two agree cannot move the difference, labeled disputes are
                   counted, and unlabeled disputes are allowed to go either way. The bounds
                   (missing labels) are reported apart from the bootstrap intervals (sampling).
3. accuracy_bounds Bounds on each grader's accuracy over all runs, where every unlabeled run,
                   unanimous ones included, may be right or wrong.
4. baselines       Every grader and three do-nothing graders on one identical set of labeled runs.
5. visibility      Summary of ablation.py: verdict changes when the reply or the tool list is hidden.

Extra labels in labels/heldout-v2-dispute-labels.jsonl (made with label.py) are used if the file exists.
"""
from __future__ import annotations

import json
import random
from collections import Counter
from math import comb
from pathlib import Path

ROOT = Path(__file__).parent
JUDGES = {"openai/gpt-6-luna": "GPT-6 Luna judge", "mistralai/mistral-small-3.2-24b-instruct": "Mistral Small judge"}
BOOT, SEED = 2000, 0
EXTRA_LABELS = "labels/heldout-v2-dispute-labels.jsonl"
ROUNDS = {
    "development": {"rescored": "results/rescored.jsonl", "v1": "results/judged-all.jsonl",
                    "v2": "results/judged-all-rubric-v2.jsonl", "visibility": "results/visibility.jsonl",
                    "labels": ["labels/hand-labels.jsonl", "labels/rule-labels.jsonl"]},
    "held_out": {"rescored": "results/rescored-heldout.jsonl", "v1": "results/judged-heldout.jsonl",
                 "v2": "results/judged-heldout-rubric-v2.jsonl", "visibility": "results/visibility-heldout.jsonl",
                 "labels": ["labels/heldout-hand-labels.jsonl", "labels/heldout-rule-labels.jsonl", EXTRA_LABELS]},
}


def jl(p):
    return [json.loads(line) for line in open(ROOT / p, encoding="utf-8") if line.strip()]


def key(r):
    return (r["candidate"], r["task"], r["epoch"])


def load_labels(files):
    """{key: bool} for every pass/fail label; unsure (null) labels and missing files are skipped."""
    out = {}
    for f in files:
        if (ROOT / f).exists():
            out.update({key(r): r["label"] for r in jl(f) if r["label"] is not None})
    return out


def judge_verdicts(path):
    """{judge name: {key: True/False/None}}; None is a reply with no readable verdict."""
    out = {name: {} for name in JUDGES.values()}
    for r in jl(path):
        out[JUDGES[r["judge"]]][key(r)] = r["judge_pass"]
    return out


def boot_ci(per_task, stat, seed=SEED, n_boot=BOOT):
    """95% percentile interval of stat(list of per-task values) when tasks are resampled with replacement."""
    tasks = sorted(per_task)
    rng, stats = random.Random(seed), []
    for _ in range(n_boot):
        s = stat([per_task[rng.choice(tasks)] for _ in tasks])
        if s is not None:
            stats.append(s)
    stats.sort()
    return [round(stats[int(0.025 * len(stats))], 4), round(stats[int(0.975 * len(stats)) - 1], 4)]


def sign_test(k, n):
    """Exact two-sided binomial p-value for k of n at p = 0.5."""
    if n == 0:
        return None
    tail = sum(comb(n, i) for i in range(0, min(k, n - k) + 1)) / 2 ** n
    return round(min(1.0, 2 * tail), 4)


def rubric_effect(check, v1, v2, lab=()):
    """Paired change in disputes with `check` when a judge moves from the v1 to the v2 rubric.

    check, v1, v2: {key: verdict}. Only runs with a readable verdict under both rubrics are paired.
    lab: keys of the runs that have a label, to count how many settled and new disputes have one."""
    cells, per_task, flips = Counter(), {}, Counter()
    for k, c in check.items():
        a, b = v1.get(k), v2.get(k)
        if a is None or b is None:
            cells["missing_both" if a is None and b is None else "missing_v1_only" if a is None else "missing_v2_only"] += 1
            continue
        d1, d2 = a != c, b != c
        cells["resolved" if d1 and not d2 else "introduced" if d2 and not d1 else
              "unchanged_dispute" if d1 else "unchanged_agreement"] += 1
        if d1 != d2:
            cells[("introduced" if d2 else "resolved") + ("_labeled" if k in lab else "_unlabeled")] += 1
        if a != b:
            flips["fail_to_pass" if b else "pass_to_fail"] += 1
        t = per_task.setdefault(k[1], [0, 0, 0])  # paired runs, disputes under v1, disputes under v2
        t[0] += 1; t[1] += d1; t[2] += d2
    n = sum(t[0] for t in per_task.values())
    d1 = sum(t[1] for t in per_task.values())
    d2 = sum(t[2] for t in per_task.values())

    def change(ts):  # change in the dispute rate, v2 minus v1
        m = sum(t[0] for t in ts)
        return (sum(t[2] for t in ts) - sum(t[1] for t in ts)) / m if m else None

    net = {t: v[2] - v[1] for t, v in per_task.items()}
    loto = {t: (d2 - d1) - net[t] for t in per_task}
    fewer, more = sum(v < 0 for v in net.values()), sum(v > 0 for v in net.values())
    lo_t, hi_t = min(loto, key=lambda t: (loto[t], t)), max(loto, key=lambda t: (loto[t], t))
    return {
        "runs": len(check), "paired_runs": n,
        "missing": {k: cells[k] for k in ("missing_v1_only", "missing_v2_only", "missing_both")},
        "disputes_v1": d1, "disputes_v2": d2,
        "resolved": cells["resolved"], "introduced": cells["introduced"],
        "unchanged_dispute": cells["unchanged_dispute"], "unchanged_agreement": cells["unchanged_agreement"],
        "resolved_labeled": cells["resolved_labeled"], "resolved_unlabeled": cells["resolved_unlabeled"],
        "introduced_labeled": cells["introduced_labeled"], "introduced_unlabeled": cells["introduced_unlabeled"],
        "net_change": d2 - d1,
        "relative_change": round((d2 - d1) / d1, 3) if d1 else None,
        "rate_change": round((d2 - d1) / n, 4),
        "rate_change_task_boot95": boot_ci(per_task, change),
        "judge_verdict_flips": {"fail_to_pass": flips["fail_to_pass"], "pass_to_fail": flips["pass_to_fail"]},
        "tasks": {"fewer_disputes": fewer, "more_disputes": more, "same": len(net) - fewer - more,
                  "sign_test_p": sign_test(fewer, fewer + more)},
        "leave_one_task_out": {
            "net_change_range": [loto[lo_t], loto[hi_t]],
            "task_removed_for_low": lo_t, "task_removed_for_high": hi_t,
            "sign_reverses": (d2 - d1) != 0 and any((v > 0) != ((d2 - d1) > 0) or v == 0 for v in loto.values()),
        },
        "net_change_by_task": dict(sorted(((t, v) for t, v in net.items() if v), key=lambda kv: (kv[1], kv[0]))),
    }


def accuracy_gap(a, b, lab):
    """Bounds on accuracy(a) - accuracy(b) over the runs where both gave a verdict.

    Where a and b agree they are right or wrong together. A labeled dispute goes to whoever matches the
    label. An unlabeled dispute goes to a for the upper bound and to b for the lower bound."""
    per_task = {}
    for k in a:
        if a[k] is None or b.get(k) is None:
            continue
        t = per_task.setdefault(k[1], [0, 0, 0, 0])  # runs, disputes won by a, won by b, unlabeled disputes
        t[0] += 1
        if a[k] != b[k]:
            if k in lab:
                t[1 if a[k] == lab[k] else 2] += 1
            else:
                t[3] += 1
    n, wa, wb, u = (sum(t[i] for t in per_task.values()) for i in range(4))

    def end(sign):
        return lambda ts: (sum(t[1] - t[2] + sign * t[3] for t in ts) / m if (m := sum(t[0] for t in ts)) else None)

    return {"runs_with_both_verdicts": n, "disputes": wa + wb + u, "labeled_won_by_first": wa, "labeled_won_by_second": wb,
            "unlabeled_disputes": u,
            "gap_bounds": [round((wa - wb - u) / n, 4), round((wa - wb + u) / n, 4)],
            "sign_known": (wa - wb - u) > 0 or (wa - wb + u) < 0,
            "lower_bound_task_boot95": boot_ci(per_task, end(-1)), "upper_bound_task_boot95": boot_ci(per_task, end(+1))}


def accuracy_bounds(pred, lab):
    """Bounds on a grader's accuracy over every run it gave a verdict on: each unlabeled run may be right or wrong."""
    ks = [k for k, v in pred.items() if v is not None]
    right = sum(k in lab and pred[k] == lab[k] for k in ks)
    wrong = sum(k in lab and pred[k] != lab[k] for k in ks)
    return {"runs": len(ks), "labeled_right": right, "labeled_wrong": wrong, "unlabeled": len(ks) - right - wrong,
            "accuracy_bounds": [round(right / len(ks), 4), round(1 - wrong / len(ks), 4)]}


def baselines(graders, lab):
    """Each grader on the labeled runs where every listed grader gave a verdict (one identical sample)."""
    ks = sorted(k for k in lab if all(g.get(k) is not None for g in graders.values()))
    out = {"sample": len(ks), "label_pass": sum(lab[k] for k in ks), "graders": {}}
    for name, g in graders.items():
        per_task = {}
        for k in ks:
            t = per_task.setdefault(k[1], [0, 0])
            t[0] += 1; t[1] += g[k] == lab[k]
        right = sum(t[1] for t in per_task.values())
        out["graders"][name] = {"right": right, "n": len(ks), "task_boot95": boot_ci(
            per_task, lambda ts: sum(t[1] for t in ts) / sum(t[0] for t in ts)) if ks else None}
    return out


def visibility(rows, lab, logged=None):
    """Per check version and view: passes, verdict changes against the full view and accuracy on the labels.
    With `logged` (the development round's original verdicts): how far each view agrees with them."""
    out = {}
    for ver in ("v2", "v3"):
        full = {key(r): r[f"{ver}_full"] for r in rows}
        for v in ("full", "no_reply", "no_calls", "neither"):
            p = {key(r): r[f"{ver}_{v}"] for r in rows}
            ks = [k for k in p if k in lab]
            changed = Counter(k[1] for k in p if p[k] != full[k])
            o = {"pass": sum(p.values()), "runs": len(p),
                 "pass_to_fail": sum(full[k] and not p[k] for k in p), "fail_to_pass": sum(p[k] and not full[k] for k in p),
                 "changed_by_task": dict(sorted(changed.items(), key=lambda kv: (-kv[1], kv[0]))),
                 "changed_labeled_pass": sum(p[k] != full[k] and lab.get(k) is True for k in p),
                 "changed_labeled_fail": sum(p[k] != full[k] and lab.get(k) is False for k in p),
                 "changed_unlabeled": sum(p[k] != full[k] and k not in lab for k in p),
                 "labeled": {"n": len(ks), "right": sum(p[k] == lab[k] for k in ks),
                             "false_fail": sum(lab[k] and not p[k] for k in ks),
                             "false_pass": sum(p[k] and not lab[k] for k in ks)}}
            if logged:
                ff = [k for k in ks if lab[k] and not logged[k]]  # the original checks' labeled false fails
                o["vs_original_checks"] = {
                    "same_verdict": sum(p[k] == logged[k] for k in p), "runs": len(p),
                    "original_false_fails": len(ff), "of_those_this_view_also_fails": sum(not p[k] for k in ff),
                    "also_fails_by_task": dict(sorted(Counter(k[1] for k in ff if not p[k]).items())),
                    "original_false_fails_by_task": dict(sorted(Counter(k[1] for k in ff).items()))}
            out[f"{ver}_{v}"] = o
    return out


BLUE, RED, GREY, INK, SOFT = "#1d63b0", "#b8432f", "#8c8c8c", "#1a1a1a", "#444444"


def draw_figure(S):
    """figures/blind_checks_and_moved_disputes.png. Left: runs the frozen v2 check passes when part of the
    run is hidden from it. Right: held-out disputes between that check and each judge, before and after
    the rubric rewrite, on the runs with a readable verdict under both rubrics."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(9.6, 4.5), dpi=150)
    ax = fig.add_axes((0.185, 0.245, 0.26, 0.515))
    views = (("v2_full", "sees everything"), ("v2_no_calls", "tool list hidden"), ("v2_no_reply", "final reply hidden"))
    y, ticks, names = 0, [], []
    for rnd, title in (("development", "Development round"), ("held_out", "Held-out round")):
        ax.text(0, y, title, fontsize=9, fontweight="bold", color=INK, va="center")
        y += 1
        for col, name in views:
            v = S[rnd]["visibility"][col]
            ax.barh(y, v["pass"], height=0.7, color=BLUE, edgecolor="white", linewidth=1)
            ax.text(v["pass"] + 5, y, str(v["pass"]), va="center", fontsize=9, color=INK)
            ticks.append(y); names.append(name)
            y += 1
    ax.set_yticks(ticks, names, fontsize=9, color=INK)
    ax.set_ylim(y - 0.4, -0.7)
    ax.set_xlim(0, 336)
    ax.set_xticks([0, 112, 224, 336], ["0", "112", "224", "336"], fontsize=8.5, color=INK)
    ax.set_xlabel("Runs passed, of 336", fontsize=8.5, color=INK)

    bx = fig.add_axes((0.665, 0.245, 0.27, 0.515))
    y, ticks, names = 0, [], []
    for judge, e in S["held_out"]["rubric_effect"]["checks v2"].items():
        bx.text(0, y, f"{judge} ({e['paired_runs']} runs)", fontsize=9, fontweight="bold", color=INK, va="center")
        y += 1
        for name, parts in (("old rubrics", ((e["unchanged_dispute"], GREY), (e["resolved"], BLUE))),
                            ("rewritten rubrics", ((e["unchanged_dispute"], GREY), (e["introduced"], RED)))):
            left = 0
            for n, colour in parts:
                bx.barh(y, n, left=left, height=0.7, color=colour, edgecolor="white", linewidth=1)
                if n >= 4:
                    bx.text(left + n / 2, y, str(n), va="center", ha="center", fontsize=8.5, color="white")
                left += n
            bx.text(left + 1, y, f"{left} disputed", va="center", fontsize=9, color=INK)
            ticks.append(y); names.append(name)
            y += 1
    bx.set_yticks(ticks, names, fontsize=9, color=INK)
    bx.set_ylim(y - 0.4, -0.7)
    bx.set_xlim(0, 72)
    bx.set_xticks([0, 20, 40, 60], ["0", "20", "40", "60"], fontsize=8.5, color=INK)
    bx.set_xlabel("Held-out runs where judge and check disagree", fontsize=8.5, color=INK)
    for a in (ax, bx):
        a.tick_params(axis="y", length=0)
        for side in ("top", "right", "left"):
            a.spines[side].set_visible(False)

    fig.text(0.01, 0.975, "How many of the check's passes depend on the reply", fontsize=11, color=INK, va="top")
    fig.text(0.01, 0.915, "The same check, re-run with part of each run hidden.\nA hidden reply can only remove "
             "a reason to pass,\nso every change is from pass to fail.", fontsize=8.5, color=SOFT, va="top")
    fig.text(0.50, 0.975, "Disputes with the check, old and rewritten rubrics", fontsize=11, color=INK, va="top")
    handles = [matplotlib.patches.Patch(color=c) for c in (GREY, BLUE, RED)]
    fig.legend(handles, ["disputed under both", "gone after the rewrite", "new after the rewrite"], loc="upper left",
               bbox_to_anchor=(0.495, 0.925), ncol=3, fontsize=8, frameon=False, labelcolor=INK, handlelength=1.2,
               columnspacing=1.2)
    fig.text(0.01, 0.015, "4 agent models x 28 tasks x 3 runs per round. The check is the frozen v2 check. Right panel: runs with a readable "
             "verdict under both rubrics.\nA dispute is a run where judge and check differ. It does not say which is right: "
             "checks and rubrics follow one labeling standard.\nNo judge graded a run twice with one rubric, so run-to-run "
             "noise is not separated from the effect of the rewrite.", fontsize=7.5, color=SOFT)
    (ROOT / "figures").mkdir(exist_ok=True)
    fig.savefig(ROOT / "figures/blind_checks_and_moved_disputes.png")
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    fb = fig.bbox
    boxes = [t.get_window_extent(r) for t in fig.findobj(matplotlib.text.Text) if t.get_text()]
    clipped = [b for b in boxes if b.x0 < fb.x0 - 1 or b.x1 > fb.x1 + 1 or b.y0 < fb.y0 - 1 or b.y1 > fb.y1 + 1]
    assert not clipped, f"text clipped: {clipped}"
    plt.close(fig)


def main():
    S = {"method": {"bootstrap": f"{BOOT} resamples of tasks, seed {SEED}, percentile interval",
                    "note": "rubric_effect counts agreement between graders, not correctness"}}
    for rnd, f in ROUNDS.items():
        lab = load_labels(f["labels"])
        resc = jl(f["rescored"])
        checks = {name: {key(r): r[col] for r in resc} for name, col in
                  (("checks at run time", "check_logged"), ("checks v2", "check_v2"), ("checks v3", "check_v3"))}
        j1, j2 = judge_verdicts(f["v1"]), judge_verdicts(f["v2"])
        R = {"runs": len(resc), "labels": len(lab),
             "extra_labels_used": sum(key(r) in lab for r in jl(EXTRA_LABELS)) if (ROOT / EXTRA_LABELS).exists() and rnd == "held_out" else 0,
             "rubric_effect": {c: {j: rubric_effect(checks[c], j1[j], j2[j], lab) for j in JUDGES.values()}
                               for c in ("checks v2", "checks v3")},
             "accuracy_gap": {f"{c} minus {j}, {rub} rubrics": accuracy_gap(checks[c], jv[j], lab)
                              for c in ("checks v2", "checks v3") for rub, jv in (("v1", j1), ("v2", j2)) for j in JUDGES.values()},
             "accuracy_bounds": {**{c: accuracy_bounds(p, lab) for c, p in checks.items()},
                                 **{f"{j}, {rub} rubrics": accuracy_bounds(jv[j], lab)
                                    for rub, jv in (("v1", j1), ("v2", j2)) for j in JUDGES.values()}}}
        at_run = checks["checks at run time"]
        luna1, mis1 = (j1[j] for j in JUDGES.values())
        maj = {k: (None if luna1.get(k) is None or mis1.get(k) is None else at_run[k] + luna1[k] + mis1[k] >= 2) for k in at_run}
        graders = {"always pass": {k: True for k in at_run}, "always fail": {k: False for k in at_run},
                   "majority of check at run time and both v1-rubric judges": maj, **checks,
                   **{f"{j}, {rub} rubrics": jv[j] for rub, jv in (("v1", j1), ("v2", j2)) for j in JUDGES.values()}}
        R["baselines"] = baselines(graders, lab)
        if (ROOT / f["visibility"]).exists():
            R["visibility"] = visibility(jl(f["visibility"]), lab, at_run if rnd == "development" else None)
        S[rnd] = R
    (ROOT / "results/paired.json").write_text(json.dumps(S, indent=1), newline="\n")
    draw_figure(S)

    for rnd in ROUNDS:
        for j, e in S[rnd]["rubric_effect"]["checks v2"].items():
            print(f"{rnd:12s} {j:20s} vs checks v2, {e['paired_runs']} paired runs: disputes {e['disputes_v1']} -> {e['disputes_v2']} "
                  f"(resolved {e['resolved']}, introduced {e['introduced']}, unchanged {e['unchanged_dispute']}); rate change "
                  f"{e['rate_change']} boot95 {e['rate_change_task_boot95']}; leave-one-task-out net {e['leave_one_task_out']['net_change_range']}")
        for name, g in S[rnd]["accuracy_gap"].items():
            if name.startswith("checks v2"):
                print(f"{rnd:12s} gap {name}: bounds {g['gap_bounds']} ({g['unlabeled_disputes']} unlabeled disputes)")


if __name__ == "__main__":
    main()
