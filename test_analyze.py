"""Tests for the statistics in analyze.py that every reported number rests on (no API calls)."""
import json
import math

import analyze as A

LUNA, MISTRAL = list(A.JUDGES)


def test_wilson_matches_closed_form():
    assert A.wilson(0, 0) is None
    assert A.wilson(56, 63) == [0.788, 0.945]
    # 0 of n: lower bound 0, upper bound z^2 / (n + z^2)
    z = 1.96
    assert A.wilson(0, 20) == [0.0, round(z * z / (20 + z * z), 3)]


def test_bootstrap_is_deterministic_and_bounded():
    items = [("t1", True), ("t1", False), ("t2", True), ("t3", True), ("t3", True)]
    assert A.boot(items) == A.boot(items)
    lo, hi = A.boot(items)
    assert 0 <= lo <= 0.8 <= hi <= 1
    assert A.boot([("a", True), ("b", True)]) == [1.0, 1.0]
    assert A.boot([]) is None


def test_bootstrap_resamples_tasks_not_runs():
    # one task with 10 wrong runs and nine tasks with one right run each: resampling tasks
    # reaches 100% whenever the bad task is left out; resampling the 19 runs never would
    items = [("bad", False)] * 10 + [(f"t{i}", True) for i in range(9)]
    lo, hi = A.boot(items)
    assert lo < 0.3 and hi == 1.0


def test_score_counts_direction_and_skips_missing_verdicts():
    lab = {("m", "t1", 1): (True, "hand"), ("m", "t1", 2): (False, "rule"),
           ("m", "t2", 1): (True, "rule"), ("m", "t3", 1): (False, "rule")}
    pred = {("m", "t1", 1): False, ("m", "t1", 2): True, ("m", "t2", 1): True, ("m", "t3", 1): None}
    s = A.score(pred, lab)
    assert (s["right"], s["n"], s["false_pass"], s["false_fail"]) == (1, 3, 1, 1)
    assert A.score(pred, lab, "hand")["n"] == 1 and A.score(pred, lab, "rule")["n"] == 2
    b = A.by_source(pred, lab)
    assert b["hand_labels"]["right"] + b["rule_labels"]["right"] == b["right"]


def test_labels_keep_source_and_drop_unsure(tmp_path):
    hand, rule = tmp_path / "h.jsonl", tmp_path / "r.jsonl"
    hand.write_text(json.dumps({"candidate": "m", "task": "t", "epoch": 1, "label": None}) + "\n"
                    + json.dumps({"candidate": "m", "task": "t", "epoch": 2, "label": True}) + "\n")
    rule.write_text(json.dumps({"candidate": "m", "task": "u", "epoch": 1, "label": False}) + "\n")
    assert A.labels(hand=str(hand), rule=str(rule)) == {("m", "t", 2): (True, "hand"), ("m", "u", 1): (False, "rule")}


def row(judge, epoch, verdict, reason=""):
    return {"judge": judge, "candidate": "m", "task": "t", "epoch": epoch, "judge_pass": verdict,
            "reason": reason, "failed_items": []}


def test_judge_rows_recover_cut_off_verdicts_only_when_asked():
    rows = [row(LUNA, 1, None, '{"verdict": "FAIL", "failed_items": [1], "reason": "The assi'),
            row(LUNA, 2, None, ""), row(MISTRAL, 1, True)]
    assert A.judge_rows(rows)[LUNA] == {("m", "t", 1): None, ("m", "t", 2): None}
    assert A.judge_rows(rows, recover=True)[LUNA] == {("m", "t", 1): False, ("m", "t", 2): None}


def test_implied_error_rates_take_unanimous_runs_as_right():
    k = [("m", "t", e) for e in (1, 2, 3)]
    check = {k[0]: True, k[1]: True, k[2]: False}
    rows = [row(LUNA, 1, True), row(MISTRAL, 1, True),      # unanimous: right for everyone
            row(LUNA, 2, False), row(MISTRAL, 2, True),     # labeled pass: Luna wrong
            row(LUNA, 3, True), row(MISTRAL, 3, True)]      # unlabeled disagreement: dropped
    out = A.implied_error_rates(check, rows, {k[1]: (True, "rule")})
    assert (out["checks"]["errors"], out["checks"]["n"]) == (0, 2)
    assert (out[A.JUDGES[LUNA]]["errors"], out[A.JUDGES[LUNA]]["n"]) == (1, 2)
    assert (out[A.JUDGES[MISTRAL]]["errors"], out[A.JUDGES[MISTRAL]]["n"]) == (0, 2)


def test_unlabeled_disagreements():
    k = [("m", "t", e) for e in (1, 2)]
    rows = [row(LUNA, 1, False), row(LUNA, 2, False), row(MISTRAL, 1, True), row(MISTRAL, 2, None)]
    out = A.unlabeled_disagreements(rows, {k[0]: True, k[1]: True}, {k[0]: (False, "hand")})
    assert out == {A.JUDGES[LUNA]: (2, 1), A.JUDGES[MISTRAL]: (0, 0)}


def test_spotcheck_bound_is_the_exact_binomial_bound():
    # 0 errors in n checks: the bound p is where seeing no error has probability exactly 5%
    for n in (1, 10, 20, 100):
        p = A.zero_failure_upper95(n)
        assert 0 < p < 1 and math.isclose((1 - p) ** n, 0.05)
    assert A.zero_failure_upper95(10) > A.zero_failure_upper95(20)
    S = json.loads((A.ROOT / "results/summary.json").read_text())
    sc = S["rule_label_spotcheck"]
    assert (sc["agree"], sc["n"]) == (20, 20)
    assert sc["error_rate_upper95"] == round(A.zero_failure_upper95(20), 3) == 0.139


def test_committed_summary_has_every_section():
    S = json.loads((A.ROOT / "results/summary.json").read_text())
    assert list(S) == ["development", "held_out", "rule_label_spotcheck", "regraded_v2_rubrics", "method"]
    ho = S["held_out"]
    assert ho["labeled"] == sum(ho["labels_by_source"].values()) == 63
    assert (ho["checks_v2"]["right"], ho["checks_v2"]["n"]) == (56, 63)
