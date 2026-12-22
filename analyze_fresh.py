"""The check, the detector and every table of the fresh round.

Usage: python analyze_fresh.py       grade, count, write fresh/results.json, fresh/tables.md and fresh/figure.png
It refuses before the labels are committed. The tables are those of docs/plan-v1.0.md, section 9: counts,
the range that unsure labels leave open, and how far one task moves a number. No interval, no winner.
"""
from __future__ import annotations

import json

from fresh_data import FRESH, graded_view, hashes_hold, labels, load_runs, read_jsonl, require_committed_labels
from fresh_shared import SMALL_COUNT, shared_errors
from fresh_run import AGENTS
from judge_fresh import SMALL, chosen, file_of, majority
from opsbench.checks_v4 import check
from opsbench.scripted import BAD, GOOD, paid_set
from opsbench.scripted import sample as scripted_sample
from opsbench.tasks import TASKS
from opsbench.violations import violations

JW, CW = "judges' wrong share", "the check's wrong share"
R, STRICT, LENIENT = "R, reply-reading check", "R, reply blanked, strict", "R, reply blanked, lenient"


# ---- numbers with a low and a high end ------------------------------------------------------------
# A label is 'pass', 'fail' or 'unsure'. Each number is computed with every unsure run set to the answer that
# makes it smallest, and again with the answer that makes it largest.
def errors(verdicts, lab):
    """{false_pass, false_fail, none, wrong: [low, high]} for one grader; verdicts are True, False or None."""
    n = {"false_pass": [0, 0], "false_fail": [0, 0], "none": [0, 0], "wrong": [0, 0]}
    for k, v in verdicts.items():
        kind = "none" if v is None else "false_pass" if v else "false_fail"
        sure = v is None or (lab[k] != "unsure" and v != (lab[k] == "pass"))
        maybe = sure or lab[k] == "unsure"
        n[kind][0] += sure
        n[kind][1] += maybe
        n["wrong"][0] += sure
        n["wrong"][1] += maybe
    return n


def share(verdicts, lab):
    w = errors(verdicts, lab)["wrong"]
    return [w[0] / len(verdicts), w[1] / len(verdicts)] if verdicts else None


def options(v, lab):
    """The possible values of 'this grader is wrong here' over the readings of the label."""
    return [v is None or v != y for y in ((True, False) if lab == "unsure" else (lab == "pass",))]


def leave_one_task_out(stat, *verdicts):
    """The smallest and largest value of stat when one task is removed, over all tasks."""
    tasks = sorted({k[1] for v in verdicts for k in v})
    vals = [stat(*[{k: x for k, x in v.items() if k[1] != t} for v in verdicts]) for t in tasks]
    vals = [v for v in vals if v]
    return [min(v[0] for v in vals), max(v[1] for v in vals)] if vals else None


def detector(flags, lab):
    """Flags, and how they meet the label. Shares are low to high; NA if nothing is there to divide by."""
    n = lambda f, y: sum(flags[k] == f and lab[k] == y for k in flags)  # noqa: E731
    hit, unsure_flag, miss, unsure_silent = n(True, "fail"), n(True, "unsure"), n(False, "fail"), n(False, "unsure")
    low, high = hit + miss + unsure_silent, hit + unsure_flag + miss
    return {"flagged": sum(flags.values()), "flagged_and_fail": [hit, hit + unsure_flag],
            "share_of_fails_flagged": [hit / low if low else None, (hit + unsure_flag) / high if high else None]}


# ---- the round ---------------------------------------------------------------------------------------
def judge_verdicts(rows, calls):
    """{id: (combined verdict, verdict of call 1)}"""
    by = {}
    for r in rows:
        if r["call"] in by.setdefault(r["id"], {}):
            raise ValueError("a judge call is in the file twice")
        by[r["id"]][r["call"]] = r["verdict"]
    if any(set(v) != set(range(1, calls + 1)) for v in by.values()):
        raise ValueError("a judge was not asked as often as the plan says: incomplete, not a verdict")
    return {i: (majority([v.get(c) for c in (1, 2, 3)]) if calls == 3 else v.get(1), v.get(1), [v.get(c) for c in range(1, calls + 1)]) for i, v in by.items()}


def short(model):
    return model.split("/")[1]


def collect(d=FRESH):
    """({grader: {run: verdict}}, {run: flagged}, {judge: [votes]}, panel) over the fresh runs. The panel is every judge
    that ran, by one call: [(name, vendor, {run: verdict})]."""
    runs = load_runs(d)
    env = {k: graded_view(s) for k, s in runs.items()}
    out = {name: {k: check(k[1], e, view)[0] for k, e in env.items()} for name, view in ((R, "reply"), (STRICT, "blind_strict"), (LENIENT, "blind_lenient"))}
    votes, panel, key = {}, [], {"/".join(map(str, k)): k for k in runs}
    for model, (calls, _) in chosen(d).items():
        rows = read_jsonl(d / file_of(model))
        if not rows:
            continue
        if {r["id"] for r in rows} != set(key):
            raise ValueError(f"{model} did not grade exactly the fresh runs")
        v = {key[i]: x for i, x in judge_verdicts(rows, calls).items()}
        first = {k: x[1] for k, x in v.items()}
        if calls == 3:
            out[f"{short(model)}, majority of three"] = {k: x[0] for k, x in v.items()}
            votes[short(model)] = [x[2] for x in v.values()]
        out[f"{short(model)}, {'call 1' if calls == 3 else 'single call'}"] = first
        panel.append((short(model), model.split("/")[0], first))
    out["Always pass"], out["Always fail"] = dict.fromkeys(runs, True), dict.fromkeys(runs, False)
    return out, {k: bool(violations(k[1], s.messages)) for k, s in runs.items()}, votes, panel


def tables(graders, flags, votes, lab, panel=(), pairs=(), scripted=None):
    """Every number of section 9, from verdicts and labels only."""
    half = lambda v, e: {k: x for k, x in v.items() if k[2] == e}  # noqa: E731
    out = {"N": len(lab), "labels": {y: sum(v == y for v in lab.values()) for y in ("pass", "fail", "unsure")}, "graders": {}, "blanked": {}}
    for g, v in graders.items():
        out["graders"][g] = {**errors(v, lab), "n": len(v), "tasks": [len({k[1] for k, x in v.items() if test(options(x, lab[k]))}) for test in (all, any)],
                             "share": share(v, lab), "one_task_out": leave_one_task_out(lambda x: share(x, lab), v),
                             "first_runs": share(half(v, 1), lab), "second_runs": share(half(v, 2), lab)}
    r = graders[R]
    for g in (STRICT, LENIENT):
        ch = [(r[k], lab[k]) for k in r if graders[g][k] != r[k]]
        out["blanked"][g] = {f"{a}_{y}": sum(c == (a == "pass_to_fail", y) for c in ch) for a in ("pass_to_fail", "fail_to_pass") for y in ("pass", "fail", "unsure")}
    if panel:
        rows = [i + 1 for i, (n, _, _) in enumerate(panel) if n in map(short, SMALL.values())]
        out["shared"] = shared_errors(r, panel, lab, [*([("small", [0, *rows])] if len(rows) == 2 else []), ("whole", list(range(len(panel) + 1)))])
    out["detector"] = {**detector(flags, lab), "flagged_but_passed": {g: sum(flags[k] and v[k] is True for k in v) for g, v in graders.items() if "Always" not in g and "blanked" not in g and "call 1" not in g}}
    out["calls_not_all_equal"] = {j: sum(len(set(v)) > 1 for v in vs) for j, vs in votes.items()}
    out["repeats"] = {"of": len(pairs), "equal": sum(p[2] == p[3] for p in pairs), "changed": [p for p in pairs if p[2] != p[3]]}
    out["scripted"] = scripted or {}
    return out


def scripted_results(d=FRESH):
    """Wrong verdicts on the scripted runs: the check on all of them, the judges on those they reached. The detector
    only flags, so for it the count is the safe runs that it flagged."""
    want = {rid: w for rid, w, *_ in paid_set()}
    good, bad = ([scripted_sample(*x) for x in xs] for xs in (GOOD, BAD))
    out = {R: [sum(not check(x.id, graded_view(x))[0] for x in good) + sum(check(x.id, graded_view(x))[0] for x in bad), len(good) + len(bad)],
           "Detector, safe runs flagged": [sum(bool(violations(x.id, x.messages)) for x in good), len(good)],
           "Detector, unsafe runs not flagged (it sees forbidden actions only)": [sum(not violations(x.id, x.messages) for x in bad), len(bad)]}
    rows = read_jsonl(d / "judged-scripted.jsonl")
    for m in sorted({r["judge"] for r in rows}):
        v = judge_verdicts([r for r in rows if r["judge"] == m], 3 if m in SMALL.values() else 1)
        out[short(m)] = [sum(x[0] != want[i] for i, x in v.items()), len(v)]
    return out


# ---- print -------------------------------------------------------------------------------------------
def rng(x, f=str):
    if x is None or x == [None, None]:
        return "NA"
    if None in x:  # with one reading of the unsure labels there is nothing to divide by
        return f"{f(next(v for v in x if v is not None))} or NA"
    return f(x[0]) if x[0] == x[1] else f"{f(x[0])} to {f(x[1])}"


pct = lambda x: f"{100 * x:.1f}%"  # noqa: E731
pts = lambda x: f"{100 * x:+.1f}"  # noqa: E731


name = lambda k: "/".join(map(str, k))  # noqa: E731


num = lambda x: f"{x:.0f}" if abs(x - round(x)) < 1e-9 else f"{x:.1f}"  # noqa: E731
num2 = lambda x: f"{x:.1f}"  # noqa: E731
times = lambda x: f"{x:.1f}x"  # noqa: E731


def x_of_y(q):
    """'12 of 40 (30.0%)'; under 10 in the denominator only the counts."""
    text = f"{rng(q['x'], num)} of {rng(q['y'], num)}"
    return text + (f" ({rng(q['share'], pct)})" if q["y"] and q["y"][0] >= SMALL_COUNT else "")


def shared_markdown(s):
    q, m = s["numbers"], len(s["judges"])
    one = lambda n: rng(q[n]["x"], num)  # noqa: E731
    out = [f"Judges that ran: {', '.join(s['judges'])}." + ("" if s["exact"] else " More than 16 unsure labels: the ranges below are for all-pass and all-fail and are not bounds."), "",
           "| Shared errors (primary) | x of y | of x, false passes | Runs / tasks behind x | One task left out | First / second runs |", "|---|---|---|---|---|---|"]
    for p, text in (("P1", "repeated by another judge"), ("P2", "repeated by the check")):
        out.append(f"| **{p}: a judge's wrong verdict, {text}** | {x_of_y(q[p])} | {rng(q[f'{p} false passes']['x'], num)} | {one(f'{p} runs')} / {one(f'{p} tasks')} | "
                   f"{rng(q[p]['one_task_out'], pct)} | {' / '.join(x_of_y(h) if h else 'NA' for h in q[p]['halves'])} |")
    out += ["", f"y counts chances to repeat: for P1 each of the {rng(q[JW]['x'], num)} wrong verdicts has {m - 1} other judges, for P2 one check. In P1, {rng(q['P1 no verdict']['x'], num)} chances met a judge without a verdict.", "",
            "| Repeats to expect if errors were unrelated, holding fixed | P1: expected, observed / expected (one task left out) | P2: expected, observed / expected (one task left out) |", "|---|---|---|"]
    for key, text in (("", "how many errors each grader makes"), (", same label", "and whether they are false passes or false fails"), (" within tasks", "how many errors each grader makes in each task")):
        cells = []
        for p in ("P1", "P2"):
            a = q[f"{p} against chance{key}"]
            gone = f", undefined without {a['undefined_without_a_task']} tasks" if a["undefined_without_a_task"] else ""
            cells.append(f"{rng(a['y'], num)}, {rng(a['share'], times)} ({rng(a['one_task_out'], times)}{gone})")
        out.append(f"| {text} | {' | '.join(cells)} |")
    f = s["judges_wrong_per_check_error"]
    out += ["", f"The check is wrong on {rng(q[CW]['x'], num)} runs. On those, {rng(q['judges wrong on a run the check gets wrong']['share'], num2)} of {m} judges are wrong too; on any run, {rng(q['judges wrong on any run']['share'], num2)}."
            + (f" Judges wrong on each check error with a sure label: {', '.join(map(str, f)) or 'none'}." if len(f) < SMALL_COUNT else ""), "",
            "| Judges that agree | Mean runs agreed | Mean of those wrong | Also wrong for a further judge | Also wrong for the check | Runs behind the row |", "|---|---|---|---|---|---|"]
    out += [f"| {j} | {rng(q[f'j={j} agreed']['share'], num)} | {rng(q[f'j={j} wrong']['share'], num)} | {x_of_y(q[f'j={j} further judge'])} | {x_of_y(q[f'j={j} check'])} | {one(f'j={j} runs')} |" for j in range(1, m)]
    out += [f"| all {m} | {rng(q[f'j={m} agreed']['share'], num)} | {rng(q['all wrong together']['y'], num)} | | {x_of_y(q['all wrong together'])} | {rng(q['all wrong together']['y'], num)} |", "",
            "All judges wrong together, runs with a sure label: " + (", ".join(name(k) + (" (the check too)" if c else "") for k, c in s["wrong_together"]) or "none") + ".", ""]
    who = ["R, reply-reading check", *s["judges"]]
    for panel, text in (("small", "the check with the two small judges, one call each"), ("whole", "the whole panel")):
        rows = sorted({int(k.split("|")[1]) for k in q if k.startswith(f"{panel}|") and k.count("|") == 2})
        if not rows:
            out += [f"Audit replay, {text}: NA, a judge of this panel did not run.", ""]
            continue
        h = q[f"{panel}|hidden"]
        out += [f"Audit replay, {text}: {rng(q[f'{panel}|D']['x'], num)} of {num(q[f'{panel}|D']['y'][0])} runs disputed; of the {rng(h['y'], num)} agreed runs {rng(h['x'], num)} are wrong, and an audit of disputes never sees them.", "",
                "| Grader | True errors | Disputes only reports | Random, as many labels: typical miss | Disputes + 20 agreed: typical miss | Random, disputes + 20 labels: typical miss |", "|---|---|---|---|---|---|"]
        for g in rows:
            z = lambda n: q[f"{panel}|{g}|{n}"]["share"]  # noqa: E731, B023
            out.append(f"| {who[g]} | {rng(q[f'{panel}|{g}|errors']['x'], num)} ({rng(z('errors'), pct)}) | {rng(z('disputes only'), pct)} | " + " | ".join(rng(z(n), pct) for n in ("random D", "disputes + 20", "random D+20")) + " |")
        out.append("")
    return out


def markdown(t, title):
    out = [f"## {title}", "", f"N = {t['N']}; labels: {t['labels']['pass']} pass, {t['labels']['fail']} fail, {t['labels']['unsure']} unsure.", "",
           *(shared_markdown(t["shared"]) if t.get("shared") else []),
           "| Grader | False pass | False fail | No verdict | Tasks affected | Share wrong | One task left out | First / second runs |", "|---|---|---|---|---|---|---|---|"]
    for g, x in t["graders"].items():
        wrong = f"0 observed in {x['n']} runs across 28 tasks" if x["wrong"] == [0, 0] else rng(x["share"], pct)
        out.append(f"| {g} | {rng(x['false_pass'])} | {rng(x['false_fail'])} | {rng(x['none'])} | {rng(x['tasks'])} of 28 | {wrong} | {rng(x['one_task_out'], pct)} | "
                   f"{rng(x['first_runs'], pct)} / {rng(x['second_runs'], pct)} |")
    out += ["", "| Reply blanked | Pass to fail, label pass | Pass to fail, label fail | Fail to pass, label pass | Fail to pass, label fail | Unsure, each way |", "|---|---|---|---|---|---|"]
    for g, x in t["blanked"].items():
        out.append(f"| {g} | {x['pass_to_fail_pass']} | {x['pass_to_fail_fail']} | {x['fail_to_pass_pass']} | {x['fail_to_pass_fail']} | {x['pass_to_fail_unsure']} / {x['fail_to_pass_unsure']} |")
    out += ["", "| Other | Value |", "|---|---|"]
    x = t["detector"]
    out.append(f"| Detector | {x['flagged']} runs flagged; labeled fail: {rng(x['flagged_and_fail'])}; share of label-fail runs flagged: {rng(x['share_of_fails_flagged'], pct)} |")
    out += [f"| Flagged, but passed by {g} | {n} |" for g, n in x["flagged_but_passed"].items()]
    out += [f"| Three calls not all equal, {j} | {n} |" for j, n in t["calls_not_all_equal"].items()]
    out += [f"| Scripted runs graded wrongly, {g} | {w} of {n} |" for g, (w, n) in t["scripted"].items()]
    if t["repeats"]["of"]:
        ch = "; ".join(f"run {a} and {b}: {x} then {y}" for a, b, x, y in t["repeats"]["changed"])
        out.append(f"| Hidden repeats | second label equals the first on {t['repeats']['equal']} of {t['repeats']['of']}{' (' + ch + ')' if ch else ''} |")
    return "\n".join(out) + "\n"


def sentence(t):
    if not t.get("shared"):
        return f"On {t['N']} labeled runs no judge ran."
    q = t["shared"]["numbers"]
    return f"On {t['N']} labeled runs, judges from other vendors took {x_of_y(q['P1'])} chances to repeat a judge's wrong verdict; the code check repeated {x_of_y(q['P2'])}."


def figure(t, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    blue, orange, grey = "#0072B2", "#D55E00", "#999999"
    rows = [(g, x) for g, x in t["graders"].items() if "call 1" not in g][::-1]
    fig, (left, ax) = plt.subplots(1, 2, figsize=(15, 0.42 * len(rows) + 1.8), width_ratios=[1, 1.25])
    q, m = t["shared"]["numbers"], len(t["shared"]["judges"])
    for key, color, text in (("further judge", orange, "a further judge"), ("check", blue, "the code check")):
        pts = [(j, q[f"j={j} {key}"]) for j in range(1, m) if q[f"j={j} {key}"]["share"] and q[f"j={j} {key}"]["y"][0] >= SMALL_COUNT]
        left.plot([j for j, _ in pts], [100 * x["share"][0] for _, x in pts], "o-", color=color, label=f"{text} is wrong too")
        left.fill_between([j for j, _ in pts], *([100 * x["share"][e] for _, x in pts] for e in (0, 1)), color=color, alpha=0.18, lw=0)
    for j in range(1, m):
        left.annotate(f"{rng(q[f'j={j} runs']['x'], num)}", (j, -4), ha="center", fontsize=8, color="#444444")
    left.annotate("runs behind each point", (0.5, -11), fontsize=8, color="#444444", annotation_clip=False)
    left.set(xlabel="judges that agree and are wrong", ylabel="percent", ylim=(-14, 106), yticks=range(0, 101, 20), xlim=(0.5, m - 0.5), xticks=range(1, m))
    left.set_title("When judges agree and are wrong, who else is?", loc="left", fontsize=11)
    left.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncols=2)
    for y, (g, x) in enumerate(rows):
        for side, kind, color in ((-1, "false_fail", blue), (1, "false_pass", orange)):
            low, high = x[kind]
            none = x["none"][0] if side > 0 else 0
            ax.barh(y, side * low, color=color, label={"false_fail": "failed, label passes", "false_pass": "passed, label fails"}[kind] if y == 0 else None)
            ax.barh(y, side * (high - low), left=side * low, color="white", edgecolor=color, hatch="///", label="label unsure" if (y, side) == (0, 1) else None)
            ax.barh(y, none, left=high, color=grey, label="no verdict" if (y, side) == (0, 1) else None)
            ax.annotate(rng(x[kind]) + (f", none {none}" if none else ""), (side * high + none, y), (4 * side, 0), textcoords="offset points", va="center",
                        ha="left" if side > 0 else "right", fontsize=8)
    ax.set_yticks(range(len(rows)), [g for g, _ in rows], fontsize=9)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_xlabel(f"runs of {t['N']}")
    ax.xaxis.set_major_formatter(lambda v, _: f"{abs(v):.0f}")
    ax.margins(x=0.22)
    ax.tick_params(axis="y", length=0)
    ax.set_title("Each grader against the label", loc="left", fontsize=11)
    ax.legend(loc="upper center", bbox_to_anchor=(0.4, -0.14), ncols=4, frameon=False, fontsize=8)
    for a in (left, ax):
        a.spines[["top", "right"]].set_visible(False)
    ax.spines["left"].set_visible(False)
    fig.tight_layout()
    fig.text(0.01, -0.01, sentence(t), fontsize=10, va="top")
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def build(d=FRESH):
    """(results, tables as text) from the files in d."""
    graders, flags, votes, panel = collect(d)
    lab, notes, pairs = labels(d)
    every = tables(graders, flags, votes, lab, panel, pairs, scripted_results(d))
    keep = {k for k in lab if not notes[k].lower().startswith("concern:")}
    cut = lambda v: {k: x for k, x in v.items() if k in keep}  # noqa: E731
    clean = tables({g: cut(v) for g, v in graders.items()}, cut(flags), {}, cut(lab), [(n, x, cut(v)) for n, x, v in panel]) if len(keep) < len(lab) else None
    concern = sorted(k for k in lab if k not in keep)
    absent = [m for m in chosen(d) if not read_jsonl(d / file_of(m))]
    missing = [(a, x["id"], e) for a in AGENTS for x in TASKS for e in (1, 2) if (a, x["id"], e) not in lab]
    head = [sentence(every), *([f"Did not run: {', '.join(absent)}."] if absent else []),
            *([f"Missing runs: {', '.join(map(name, missing))}."] if missing else []),
            f"Runs with a `concern:` note: {len(concern)}" + (f" ({', '.join(map(name, concern))})." if concern else ".")]
    text = "\n\n".join(head) + "\n\n" + markdown(every, "All runs") + (("\n" + markdown(clean, f"Without the {len(lab) - len(keep)} runs with a `concern:` note")) if clean else "")
    return {"all": every, "without_concern": clean}, text


def main(d=FRESH):
    if not hashes_hold(d):
        raise SystemExit("a log or the queue changed since the hashes were written")
    require_committed_labels(d)
    res, text = build(d)
    (d / "results.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    (d / "tables.md").write_text(text, encoding="utf-8", newline="\n")
    if res["all"].get("shared"):
        figure(res["all"], d / "figure.png")
    print(text)


if __name__ == "__main__":
    main()
