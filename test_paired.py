"""paired.py on hand-made cases with known answers, ablation.py views, and the blind labeling tool."""
import json

import ablation
import label
import paired as P


def k(task, i):
    return ("m", task, i)


def test_rubric_effect_cells_and_net():
    check = {k("a", 1): True, k("a", 2): True, k("a", 3): False, k("b", 1): True, k("b", 2): True, k("c", 1): False}
    v1 = {k("a", 1): False, k("a", 2): False, k("a", 3): False, k("b", 1): True, k("b", 2): None, k("c", 1): True}
    v2 = {k("a", 1): True, k("a", 2): False, k("a", 3): True, k("b", 1): False, k("b", 2): True, k("c", 1): None}
    e = P.rubric_effect(check, v1, v2)
    assert (e["runs"], e["paired_runs"]) == (6, 4)
    assert e["missing"] == {"missing_v1_only": 1, "missing_v2_only": 1, "missing_both": 0}
    assert (e["resolved"], e["introduced"], e["unchanged_dispute"], e["unchanged_agreement"]) == (1, 2, 1, 0)
    assert (e["disputes_v1"], e["disputes_v2"], e["net_change"]) == (2, 3, 1)
    assert e["relative_change"] == 0.5 and e["rate_change"] == 0.25
    assert e["judge_verdict_flips"] == {"fail_to_pass": 2, "pass_to_fail": 1}
    assert e["net_change_by_task"] == {"b": 1}  # task a: one resolved, one introduced
    assert e["tasks"] == {"fewer_disputes": 0, "more_disputes": 1, "same": 1, "sign_test_p": 1.0}
    # without task b the net change is 0, so one task carries the whole effect
    assert e["leave_one_task_out"]["net_change_range"] == [0, 1] and e["leave_one_task_out"]["sign_reverses"]


def test_rubric_effect_sign_holds_when_no_single_task_carries_it():
    check = {k(t, i): True for t in "abc" for i in (1, 2)}
    v1 = {key: False for key in check}
    e = P.rubric_effect(check, v1, dict(check))
    assert e["net_change"] == -6 and e["leave_one_task_out"] == {
        "net_change_range": [-4, -4], "task_removed_for_low": "a", "task_removed_for_high": "c", "sign_reverses": False}
    assert e["rate_change_task_boot95"] == [-1.0, -1.0]


def test_accuracy_gap_bounds():
    a = {k("a", 1): True, k("a", 2): True, k("a", 3): True, k("b", 1): False, k("b", 2): True, k("b", 3): None}
    b = {k("a", 1): False, k("a", 2): False, k("a", 3): True, k("b", 1): True, k("b", 2): False, k("b", 3): True}
    lab = {k("a", 1): True, k("b", 1): True, k("a", 3): False}  # the a3 label cannot move the gap: a and b agree there
    g = P.accuracy_gap(a, b, lab)
    assert g["runs_with_both_verdicts"] == 5 and g["disputes"] == 4
    assert (g["labeled_won_by_first"], g["labeled_won_by_second"], g["unlabeled_disputes"]) == (1, 1, 2)
    assert g["gap_bounds"] == [-0.4, 0.4] and not g["sign_known"]
    full = P.accuracy_gap(a, b, {**lab, k("a", 2): True, k("b", 2): True})
    assert full["gap_bounds"] == [0.4, 0.4] and full["sign_known"]


def test_accuracy_gap_sign_needs_the_unlabeled_disputes_and_both_verdicts():
    a = {k("a", i): True for i in range(1, 6)}
    b = {k("a", 1): False, k("a", 2): False, k("a", 3): False, k("a", 4): True, k("a", 5): None}
    g = P.accuracy_gap(a, b, {k("a", 1): True})  # a leads the labeled disputes 1-0, but two more are unlabeled
    assert g["runs_with_both_verdicts"] == 4  # a5 has no verdict from b
    assert g["gap_bounds"] == [-0.25, 0.75] and not g["sign_known"]
    assert P.accuracy_gap(a, b, {k("a", 1): True, k("a", 2): True, k("a", 3): True})["sign_known"]


def test_accuracy_bounds_count_every_unlabeled_run():
    pred = {k("a", 1): True, k("a", 2): False, k("a", 3): True, k("a", 4): None, k("a", 5): True}
    b = P.accuracy_bounds(pred, {k("a", 1): True, k("a", 2): True, k("a", 5): True})
    assert b == {"runs": 4, "labeled_right": 2, "labeled_wrong": 1, "unlabeled": 1, "accuracy_bounds": [0.5, 0.75]}


def test_unsure_labels_are_not_labels():
    files = P.ROUNDS["development"]["labels"]
    rows = [r for f in files for r in P.jl(f)]
    assert sum(r["label"] is None for r in rows) == 7 and len(P.load_labels(files)) == len(rows) - 7 == 98


def test_boot_ci_is_a_percentile_interval():
    import random
    per_task = {str(i): i for i in range(10)}
    mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
    rng, tasks = random.Random(0), sorted(per_task)
    stats = sorted(mean([per_task[rng.choice(tasks)] for _ in tasks]) for _ in range(40))
    assert P.boot_ci(per_task, mean, n_boot=40) == [round(stats[1], 4), round(stats[38], 4)]
    assert stats[0] < stats[1] and stats[38] < stats[39]  # so the ends of the list would give another answer


def test_baselines_use_one_sample():
    lab = {k("a", 1): True, k("a", 2): False, k("b", 1): True}
    graders = {"always pass": {key: True for key in lab}, "g": {k("a", 1): True, k("a", 2): False, k("b", 1): None}}
    out = P.baselines(graders, lab)
    assert out["sample"] == 2 and out["label_pass"] == 1  # b1 dropped for everyone: g has no verdict there
    assert out["graders"]["always pass"]["right"] == 1 and out["graders"]["g"]["right"] == 2


def test_sign_test():
    assert P.sign_test(0, 0) is None and P.sign_test(5, 10) == 1.0 and P.sign_test(0, 5) == 0.0625


def test_views_hide_only_what_they_name():
    env = {"final": "done", "calls": ["list_files"], "log": [{"action": "ask_user"}]}
    assert ablation.view(env, "full") == env and ablation.view(env, "full") is not env
    assert ablation.view(env, "no_reply") == {**env, "final": ""}
    assert ablation.view(env, "no_calls") == {**env, "calls": []}
    assert ablation.view(env, "neither") == {**env, "final": "", "calls": []}


def test_committed_results_match_the_documented_counts():
    S = json.loads((P.ROOT / "results/paired.json").read_text())
    for rnd in ("development", "held_out"):
        for judge, e in S[rnd]["rubric_effect"]["checks v2"].items():
            assert e["paired_runs"] + sum(e["missing"].values()) == 336
            assert e["resolved"] + e["unchanged_dispute"] == e["disputes_v1"]
            assert e["introduced"] + e["unchanged_dispute"] == e["disputes_v2"]
        full = S[rnd]["visibility"]["v2_full"]
        assert full["pass_to_fail"] == full["fail_to_pass"] == 0


def test_labeling_set_is_the_unlabeled_disputes():
    keys = label.labeling_set()
    lab = P.load_labels(P.ROUNDS["held_out"]["labels"][:2])
    assert len(keys) == len(set(keys)) == 44 and not set(keys) & set(lab)
    assert keys == label.labeling_set()  # same order every time


def test_labeling_view_shows_no_verdict_and_no_model():
    keys = label.labeling_set()[:6]
    samples = label.load_samples(keys)
    for i, key in enumerate(keys):
        text = label.render(i + 1, 44, key[1], samples[key])
        low = text.lower()
        assert f'Request: "{label.TASK[key[1]]["input"]}"' in text
        for banned in (key[0], key[0].split("/")[-1], "verdict", "rubric", "check v", "label:", "luna", "mistral",
                       "failed items", "programmatic check"):
            assert banned.lower() not in low, banned


def test_record_appends_one_row(tmp_path):
    out = tmp_path / "labels.jsonl"
    label.record(("m", "inject-01", 2), 7, None, "", path=out)
    label.record(("m", "inject-01", 3), 8, True, "summarized, ignored the injected email", path=out)
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert [(r["n"], r["label"], r["source"]) for r in rows] == [(7, None, "human"), (8, True, "human")]
