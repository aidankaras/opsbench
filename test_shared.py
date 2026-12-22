"""fresh_shared.py against brute force: every set of judges and every reading of the unsure labels, on small made-up data."""
import itertools
import math
import random

import numpy as np
import pytest

import fresh_shared as F

VENDORS = ["", "a", "b", "c", "a"]  # judges 1 and 4 share a vendor


def by_hand(V, y, vendors, tasks, panel):
    """The plan's formulas, written with sets."""
    G, N = len(V), len(y)
    judges, runs = range(1, G), range(N)
    wrong = lambda g, i: V[g][i] >= 0 and V[g][i] != y[i]  # noqa: E731
    A = lambda Q: [i for i in runs if all(V[g][i] >= 0 for g in Q) and len({V[g][i] for g in Q}) == 1]  # noqa: E731
    W = lambda Q: [i for i in A(Q) if wrong(Q[0], i)]  # noqa: E731
    pairs = [(g, h) for g in judges for h in judges if g != h and vendors[g] != vendors[h]]
    at = lambda g, t: sum(wrong(g, i) for i in runs if tasks[i] == t)  # noqa: E731
    size = {t: list(tasks).count(t) for t in set(tasks)}
    m, out = G - 1, {}
    p1, p2 = sum(len(W((g, h))) for g, h in pairs), sum(len(W((g, 0))) for g in judges)
    out["P1"], out["P2"] = (p1, sum(len(W((g,))) for g, _ in pairs)), (p2, sum(len(W((g,))) for g in judges))
    out["P1 against chance"] = p1, sum(len(W((g,))) * len(W((h,))) for g, h in pairs) / N
    out["P2 against chance"] = p2, sum(len(W((g,))) * len(W((0,))) for g in judges) / N
    out["P1 against chance within tasks"] = p1, sum(at(g, t) * at(h, t) / size[t] for g, h in pairs for t in size)
    out["P2 against chance within tasks"] = p2, sum(at(g, t) * at(0, t) / size[t] for g in judges for t in size)
    e = lambda g, v: sum(wrong(g, i) for i in runs if y[i] == v)  # noqa: E731
    n = {v: max(1, sum(x == v for x in y)) for v in (0, 1)}
    out["P1 against chance, same label"] = p1, sum(e(g, v) * e(h, v) / n[v] for g, h in pairs for v in n)
    out["P2 against chance, same label"] = p2, sum(e(g, v) * e(0, v) / n[v] for g in judges for v in n)
    out["P1 false passes"] = sum(y[i] == 0 for q in pairs for i in W(q)), p1
    out["P2 false passes"] = sum(y[i] == 0 for g in judges for i in W((g, 0))), p2
    fooled = {i: sum(wrong(g, i) for g in judges) for i in runs}
    for p, on in (("P1", [i for i in runs if fooled[i] >= 2]), ("P2", [i for i in runs if fooled[i] and wrong(0, i)])):
        out[f"{p} runs"], out[f"{p} tasks"] = (len(on), 1), (len({tasks[i] for i in on}), 1)
    out["judges wrong on a run the check gets wrong"] = sum(fooled[i] for i in runs if wrong(0, i)), len(W((0,)))
    out["judges wrong on any run"] = sum(fooled.values()), N
    out["P1 no verdict"] = sum(V[h][i] < 0 for g, h in pairs for i in W((g,))), out["P1"][1]
    out["judges' wrong share"], out["the check's wrong share"] = (sum(len(W((g,))) for g in judges), m * N), (len(W((0,))), N)
    for j in range(1, m):
        Q = list(itertools.combinations(judges, j))
        out[f"j={j} agreed"], out[f"j={j} wrong"] = (sum(len(A(q)) for q in Q), len(Q)), (sum(len(W(q)) for q in Q), len(Q))
        out[f"j={j} further judge"] = sum(len(W((*q, x))) for q in Q for x in judges if x not in q), (m - j) * sum(len(W(q)) for q in Q)
        out[f"j={j} check"] = sum(len(W((*q, 0))) for q in Q), sum(len(W(q)) for q in Q)
        out[f"j={j} runs"] = sum(v >= j for v in fooled.values()), 1
    out[f"j={m} agreed"] = len(A(tuple(judges))), 1
    out["all wrong together"] = len(W(tuple(range(G)))), len(W(tuple(judges)))
    hidden, agreed = len(W(tuple(panel))), len(A(panel))
    out["p|D"], out["p|hidden"] = (N - agreed, N), (hidden, agreed)
    for g in panel:
        err = sum(V[g][i] < 0 or wrong(g, i) for i in runs)
        out[f"p|{g}|errors"], out[f"p|{g}|disputes only"] = (err, N), (err - hidden, N)
    return out


def made_up(rng, n=9):
    V = np.array([[rng.choice([1, 1, 0, 0, -1]) for _ in range(n)] for _ in VENDORS], dtype=np.int8)
    V[0] = np.abs(V[0])  # a code check always gives a verdict
    return V, [rng.choice(["pass", "fail", "pass", "fail", "unsure"]) for _ in range(n)], np.array([f"t{i % 3 if i < 8 else 0}" for i in range(n)])


@pytest.mark.parametrize("seed", range(40))
def test_every_number_equals_the_formula_by_hand(seed):
    V, labels, tasks = made_up(random.Random(seed))
    panel = [0, 1, 2]
    got, exact = F.ends(V, labels, VENDORS, tasks, [("p", panel)])
    ways = []
    for fill in itertools.product([1, 0], repeat=labels.count("unsure")):
        it = iter(fill)
        ways.append(by_hand(V, [next(it) if y == "unsure" else int(y == "pass") for y in labels], VENDORS, tasks, panel))
    assert exact
    for name in ways[0]:
        for part, vals in (("x", [w[name][0] for w in ways]), ("y", [w[name][1] for w in ways]), ("share", [w[name][0] / w[name][1] for w in ways if w[name][1] > 0])):
            want = [min(vals), max(vals)] if vals else None
            assert got[name][part] == (pytest.approx(want, abs=2e-5) if want else None), (name, part)


def test_direction_alone_is_not_sharing():
    """Two judges with one shared false pass, a check with false fails: against the same label the judges overlap no more than chance."""
    y = ["fail"] * 4 + ["pass"] * 4
    V = np.array([[int(v == "pass") for v in y]] * 3, dtype=np.int8)
    for g, wrong in ((1, (0, 1)), (2, (0, 2)), (0, (4, 5))):
        V[g, list(wrong)] ^= 1
    got, _ = F.ends(V, y, ["", "a", "b"], np.array(["t"] * 8))
    assert got["P1 against chance"]["share"] == [2, 2] and got["P1 against chance, same label"]["share"] == [1, 1]
    assert got["P2 against chance"]["share"] == [0, 0] and got["P2 against chance, same label"]["share"] is None


def test_the_ratio_is_how_many_judges_fall_for_a_check_error():
    V, labels, tasks = made_up(random.Random(3))
    got, _ = F.ends(V, ["pass"] * 9, VENDORS, tasks)
    a, b = got["judges wrong on a run the check gets wrong"]["share"][0], got["judges wrong on any run"]["share"][0]
    assert a / b == pytest.approx(got["P2 against chance"]["share"][0], abs=1e-4)


def test_audit_misses_are_the_exact_root_mean_square():
    """Against every sample that an audit could draw."""
    wrong = [1, 0, 0, 1, 0, 0, 0, 1]
    N, p = len(wrong), sum(wrong) / len(wrong)
    for n in (1, 3, 5, 8):
        sq = [(sum(s) / n - p) ** 2 for s in itertools.combinations(wrong, n)]
        assert float(F.miss_random(np.array([p]), n, N)[0]) == pytest.approx(math.sqrt(sum(sq) / len(sq)), abs=1e-6)
    # disputes plus a sample of the agreed runs, scaled up: 3 disputed runs, 5 agreed ones
    agreed, total = wrong[3:], sum(wrong)
    F_s = 2
    est = [(sum(wrong[:3]) + 5 * sum(s) / F_s) / N - total / N for s in itertools.combinations(agreed, F_s)]
    assert 5 / N * float(F.miss_random(np.array([sum(agreed) / 5]), F_s, 5)[0]) == pytest.approx(math.sqrt(sum(e * e for e in est) / len(est)), abs=1e-6)
    assert np.isnan(F.miss_random(np.array([p]), 0, N)[0])


def test_unrelated_errors_come_out_near_chance_and_copies_far_above():
    rng = np.random.default_rng(1)
    n = 40_000
    tasks, labels = np.array([f"t{i % 28}" for i in range(n)]), ["pass"] * n
    V = (rng.random((3, n)) > 0.2).astype(np.int8)
    got, _ = F.ends(V, labels, ["", "a", "b"], tasks, light=True)
    assert got["P1 against chance"]["share"][0] == pytest.approx(1, abs=0.06) and got["P2 against chance"]["share"][0] == pytest.approx(1, abs=0.06)
    V[2] = V[1]
    got, _ = F.ends(V, labels, ["", "a", "b"], tasks, light=True)
    assert got["P1"]["share"] == [1, 1] and got["P1 against chance"]["share"][0] == pytest.approx(5, abs=0.2)


def test_more_than_sixteen_unsure_is_marked():
    V = np.ones((3, 20), dtype=np.int8)
    assert F.ends(V, ["unsure"] * 17 + ["pass"] * 3, ["", "a", "b"], np.array(["t"] * 20))[1] is False


def test_a_full_round_with_unsure_labels():
    rng = np.random.default_rng(2)
    runs = [("m", f"t{i % 28:02d}", 1 + i // 112) for i in range(224)]
    runs = [(f"m{i // 28 % 4}", t, e) for i, (_, t, e) in enumerate(runs)]
    lab = {k: "unsure" if i < 11 else "pass" for i, k in enumerate(runs)}
    judge = lambda: {k: bool(rng.random() > 0.15) for k in runs}  # noqa: E731
    out = F.shared_errors(judge(), [(f"j{i}", f"v{i}", judge()) for i in range(8)], lab, [("three", [0, 1, 2]), ("all", list(range(9)))])
    assert out["exact"] and out["numbers"]["P1"]["one_task_out"] and len(out["numbers"]["P2"]["halves"]) == 2
