"""Shared errors of the graders, and what cheaper audits would have reported. The formulas of docs/plan-v1.0.md, section 5.

Graders are the rows of V: row 0 is the check, the others are judges. An entry is 1 (PASS), 0 (FAIL) or -1 (no
verdict). A verdict is wrong when it is PASS or FAIL and the label is the other one. Labels come as every way of
setting the unsure runs, one per row of L, so each number has a low and a high end.
"""
from __future__ import annotations

from math import comb

import numpy as np

MAX_UNSURE, SMALL_COUNT, EXTRA = 16, 10, 20


def readings(labels):
    """(L, exact): L holds one row of 0/1 labels per way of setting the unsure runs; above 16 of them only all-pass and all-fail."""
    base = np.array([y == "pass" for y in labels], dtype=np.int8)
    unsure = [i for i, y in enumerate(labels) if y == "unsure"]
    exact = len(unsure) <= MAX_UNSURE
    ways = ((np.arange(2 ** len(unsure))[:, None] >> np.arange(len(unsure))) & 1) if exact else np.array([[1] * len(unsure), [0] * len(unsure)])
    L = np.repeat(base[None], len(ways), axis=0)
    L[:, unsure] = ways
    return L, exact


def miss_random(p, n, N):
    """Root-mean-square miss of a share p estimated from n of N runs drawn without replacement."""
    return np.sqrt(np.clip(p * (1 - p), 0, None) / n * (N - n) / (N - 1)) if 0 < n < N else np.zeros_like(p) if n >= N else np.full_like(p, np.nan)


def counts(V, L, vendors, tasks, panels=(), light=False):
    """{name: (x, y)}: numerator and denominator arrays, one entry per row of L."""
    G, N = V.shape
    m, out = G - 1, {}
    valid = V >= 0
    w = (valid[None] & (V[None] != L[:, None, :])).astype(np.float32)       # rows of L x graders x runs
    n_wrong, joint = w.sum(-1), w @ w.transpose(0, 2, 1)
    other = np.array([[g != h and vendors[g] != vendors[h] for h in range(1, G)] for g in range(1, G)], dtype=np.float32)
    J, R = n_wrong[:, 1:], n_wrong[:, 0]
    _, t = np.unique(tasks, return_inverse=True)
    one = np.eye(t.max() + 1, dtype=np.float32)[t]
    by_task, size = w @ one, one.sum(0)
    p1, p2 = (joint[:, 1:, 1:] * other).sum((1, 2)), joint[:, 1:, 0].sum(1)
    exp1, exp2 = np.einsum("bg,bh,gh->b", J, J, other) / N, J.sum(1) * R / N
    in1 = np.einsum("bgt,bht,gh,t->b", by_task[:, 1:], by_task[:, 1:], other, 1 / size)
    in2 = np.einsum("bgt,bt,t->b", by_task[:, 1:], by_task[:, 0], 1 / size)
    out["P1"], out["P2"] = (p1, (J * other.sum(1)).sum(1)), (p2, J.sum(1))
    out["P1 against chance"], out["P2 against chance"] = (p1, exp1), (p2, exp2)
    lab1 = lab2 = same1 = same2 = 0
    for y in (0, 1):  # false passes (label fail), then false fails (label pass): only errors in one direction can meet
        on = (L == y).astype(np.float32)
        e, n_y = (w * on[:, None, :]).sum(-1), np.maximum(on.sum(1), 1)
        lab1 = lab1 + np.einsum("bg,bh,gh->b", e[:, 1:], e[:, 1:], other) / n_y
        lab2 = lab2 + e[:, 1:].sum(1) * e[:, 0] / n_y
        if y == 0:
            both = (w * on[:, None, :]) @ w.transpose(0, 2, 1)
            same1, same2 = (both[:, 1:, 1:] * other).sum((1, 2)), both[:, 1:, 0].sum(1)
    out["P1 against chance, same label"], out["P2 against chance, same label"] = (p1, lab1), (p2, lab2)
    out["P1 against chance within tasks"], out["P2 against chance within tasks"] = (p1, in1), (p2, in2)
    if light:
        return out
    out["P1 false passes"], out["P2 false passes"] = (same1, p1), (same2, p2)
    wrong_judges = w[:, 1:].sum(1)
    for p, on in (("P1", wrong_judges >= 2), ("P2", (wrong_judges >= 1) & (w[:, 0] == 1))):  # the runs and tasks behind the repeats
        out[f"{p} runs"], out[f"{p} tasks"] = (on.sum(1).astype(float), np.ones(len(L))), (((on.astype(np.float32) @ one) > 0).sum(1).astype(float), np.ones(len(L)))
    out["judges wrong on a run the check gets wrong"] = (p2, R)
    out["judges wrong on any run"] = (J.sum(1), np.full(len(L), float(N)))
    silent = (~valid).astype(np.float32)
    out["P1 no verdict"] = (np.einsum("bgn,hn,gh->b", w[:, 1:], silent[1:], other), (J * other.sum(1)).sum(1))
    full = np.full(len(L), float(N))
    out["judges' wrong share"], out["the check's wrong share"] = (J.sum(1), m * full), (R, full)
    k, wrong0 = w[:, 1:].sum(1).astype(int), w[:, 0]                         # wrong judges per run
    passes, fails = (V[1:] == 1).sum(0), (V[1:] == 0).sum(0)
    C = lambda a, j: np.array([comb(i, j) for i in range(m + 1)], dtype=float)[a]  # noqa: E731
    for j in range(1, m):
        sets, shared = comb(m, j), C(k, j)
        out[f"j={j} agreed"] = (np.full(len(L), float((C(passes, j) + C(fails, j)).sum())), np.full(len(L), float(sets)))
        out[f"j={j} wrong"] = (shared.sum(1), np.full(len(L), float(sets)))
        out[f"j={j} further judge"] = ((j + 1) * C(k, j + 1).sum(1), (m - j) * shared.sum(1))
        out[f"j={j} check"] = ((shared * wrong0).sum(1), shared.sum(1))
        out[f"j={j} runs"] = ((k >= j).sum(1).astype(float), np.ones(len(L)))
    out[f"j={m} agreed"] = (np.full(len(L), float((passes == m).sum() + (fails == m).sum())), np.ones(len(L)))
    out["all wrong together"] = (((k == m) & (wrong0 == 1)).sum(1).astype(float), (k == m).sum(1).astype(float))
    for name, rows in panels:
        agree = valid[rows].all(0) & (V[rows] == V[rows[0]]).all(0)
        hidden, A = (w[:, rows[0]] * agree).sum(1), int(agree.sum())
        D = N - A
        s = min(EXTRA, A)
        q = hidden / A if A else hidden * np.nan
        for g in rows:
            err = n_wrong[:, g] + (~valid[g]).sum()
            p = err / N
            out[f"{name}|{g}|errors"] = (err, full)
            out[f"{name}|{g}|disputes only"] = (err - hidden, full)
            out[f"{name}|{g}|random D"] = (miss_random(p, D, N), np.ones(len(L)))
            out[f"{name}|{g}|random D+20"] = (miss_random(p, min(N, D + EXTRA), N), np.ones(len(L)))
            out[f"{name}|{g}|disputes + 20"] = (A / N * miss_random(q, s, A) if A > 1 else np.where(A == 1, 0.0, np.nan) * full, np.ones(len(L)))
        out[f"{name}|D"], out[f"{name}|hidden"] = (np.full(len(L), float(D)), full), (hidden, np.full(len(L), float(A)))
    return out


def ends(V, labels, vendors, tasks, panels=(), light=False, chunk=2048):
    """{name: {x: [low, high], y: [low, high], share: [low, high] or None}} over every reading of the unsure labels."""
    L, exact = readings(labels)
    lo, hi = {}, {}
    for i in range(0, len(L), chunk):
        for name, (x, y) in counts(V, L[i:i + chunk], vendors, tasks, panels, light).items():
            with np.errstate(divide="ignore", invalid="ignore"):
                share = np.where(y > 0, x / np.where(y > 0, y, 1), np.nan)
            for part, a in (("x", x), ("y", y), ("share", share)):
                a = np.asarray(a, dtype=float)
                a = a[~np.isnan(a)]
                if len(a):
                    key = name, part
                    lo[key], hi[key] = min(lo.get(key, np.inf), float(a.min())), max(hi.get(key, -np.inf), float(a.max()))
    names = dict.fromkeys(n for n, _ in lo)
    r = lambda v: round(v, 6)  # noqa: E731
    return {n: {p: [r(lo[n, p]), r(hi[n, p])] if (n, p) in lo else None for p in ("x", "y", "share")} for n in names}, exact


def shared_errors(check, judges, lab, panels):
    """All of section 5 for one round. check: {run: verdict}; judges: [(name, vendor, {run: verdict})]; lab: {run: label}."""
    runs = sorted(lab)
    code = {True: 1, False: 0, None: -1}
    V = np.array([[code[v[k]] for k in runs] for v in (check, *(v for _, _, v in judges))], dtype=np.int8)
    vendors, labels, tasks = ["", *(v for _, v, _ in judges)], [lab[k] for k in runs], np.array([k[1] for k in runs])
    out, exact = ends(V, labels, vendors, tasks, panels)
    main = ("P1", "P2", *(f"{p} against chance{x}" for p in ("P1", "P2") for x in ("", ", same label", " within tasks")))

    def part(keep):
        i = np.flatnonzero(keep)
        return ends(V[:, i], [labels[x] for x in i], vendors, tasks[i], light=True)[0] if len(i) else {}
    less = [part(tasks != t) for t in np.unique(tasks)]
    epoch = np.array([k[2] for k in runs])
    halves = [part(epoch == e) for e in (1, 2)]
    for n in main:
        got = [x[n]["share"] for x in less if x.get(n) and x[n]["share"]]
        out[n]["one_task_out"] = [min(a for a, _ in got), max(b for _, b in got)] if got else None
        out[n]["undefined_without_a_task"] = len(less) - len(got)
        out[n]["halves"] = [h.get(n) for h in halves]
    sure = np.array([y != "unsure" for y in labels])
    y = np.array([x == "pass" for x in labels])
    wrong = (V >= 0) & (V != y) & sure
    fooled = sorted((int(wrong[1:, i].sum()) for i in np.flatnonzero(wrong[0])), reverse=True)
    together = [(runs[i], bool(wrong[0, i])) for i in np.flatnonzero(wrong[1:].all(0))]
    return {"numbers": out, "exact": exact, "judges": [n for n, _, _ in judges], "wrong_together": together,
            "judges_wrong_per_check_error": fooled}
