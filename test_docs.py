"""The numbers in README.md, REPORT.md, RELEASE_NOTES.md and docs/history.md must match results/paired.json and
results/summary.json, and no document may state who wrote or labeled what beyond what is recorded.

Percent intervals are the stored 3-decimal bounds times 100, rounded half up (0.965 -> 97)."""
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

import analyze as A

ROOT = Path(__file__).parent
S = json.loads((ROOT / "results/summary.json").read_text())
README, REPORT, NOTES, HISTORY = ((ROOT / f).read_text(encoding="utf-8") for f in (
    "README.md", "REPORT.md", "RELEASE_NOTES.md", "docs/history.md"))
DEV, HO, V2 = S["development"], S["held_out"], S["regraded_v2_rubrics"]["held_out"]
LUNA, MISTRAL = "GPT-6 Luna judge", "Mistral Small judge"


def pct(x, places=0):
    return str(Decimal(str(x * 100)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def ci(s, places=0):
    return f"{pct(s['task_boot95'][0], places)}-{pct(s['task_boot95'][1], places)}%"


def acc(s):
    return f"{s['right']}/{s['n']} ({ci(s)})"


def err(s):
    return f"{s['right']}/{s['n']} ({s['false_pass']} false passes, {s['false_fail']} false fails) | {ci(s)} |"


def of(s):
    return f"{s['right']} of {s['n']}"


def unlabeled():
    """'Luna disagrees with the v2 checks on N held-out runs, U of them unlabeled; Mistral on ...', recomputed."""
    lab = A.labels(rule="labels/heldout-rule-labels.jsonl", hand="labels/heldout-hand-labels.jsonl")
    check = {A.key(r): r["check_v2"] for r in A.jl("results/rescored-heldout.jsonl")}
    u = A.unlabeled_disagreements(A.jl(A.REGRADE["held_out"]), check, lab)
    (ln, lu), (mn, mu) = u[LUNA], u[MISTRAL]
    return f"Luna disagrees with the v2 checks on {ln} held-out runs, {lu} of them unlabeled; Mistral on {mn}, {mu} of them unlabeled"


CO, C2, C3 = DEV["checks_original"], HO["checks_v2"], HO["checks_v3_in_sample"]
HISTORY_STRINGS = [
    # section 1
    f"was wrong on {CO['n'] - CO['right']} of {CO['n']} labeled disputes. {CO['false_fail']} of those "
    f"{CO['n'] - CO['right']} errors failed a run that the label passes",
    # the summary bullets
    f"right on {of(CO)} labeled disagreements (95% interval {ci(CO)}), with {CO['false_fail']} false fails "
    f"and {CO['false_pass']} false passes",
    f"right on {of(C2)} disagreements in a fresh held-out round ({ci(C2)})",
    f"right on {of(HO[LUNA])} (GPT-6 Luna) and {of(HO[MISTRAL])} (Mistral Small)",
    f"Luna got {of(V2[LUNA])} and Mistral {of(V2[MISTRAL])}",
    f"the checks fixed after seeing the same labels (v3) got {of(C3)}",
    # results and re-grade sections
    f"right on {of(HO[LUNA])} (GPT-6 Luna) and {of(HO[MISTRAL])} (Mistral Small); intervals {ci(HO[LUNA])} "
    f"and {ci(HO[MISTRAL])}",
    f"checks {of(C2['hand_labels'])}, GPT-6 Luna {of(HO[LUNA]['hand_labels'])}",
    f"| {acc(HO[LUNA])} | {acc(V2[LUNA])} |", f"| {acc(HO[MISTRAL])} | {acc(V2[MISTRAL])} |",
    f"| {acc(HO['checks_v2'])} | {acc(C3)} |",
    f"Luna got {V2[LUNA]['right']}/{V2[LUNA]['n']}; the checks repaired with the same labels got "
    f"{C3['right']}/{C3['n']} (v3, also in-sample, {ci(C3)})",
    f"Mistral Small still makes {V2[MISTRAL]['false_pass']} false passes and {V2[MISTRAL]['false_fail']} false fails",
    f"counting it as wrong gives {acc(V2[LUNA]['sensitivity_unrecoverable_counted_wrong'])}",
    f"Luna {V2[LUNA]['hand_labels']['right']}/{V2[LUNA]['hand_labels']['n']}, "
    f"Mistral {V2[MISTRAL]['hand_labels']['right']}/{V2[MISTRAL]['hand_labels']['n']}, "
    f"checks {C2['hand_labels']['right']}/{C2['hand_labels']['n']}",
    unlabeled(),
]
REPORT_STRINGS = [
    f"Luna {V2[LUNA]['right']}/{V2[LUNA]['n']}, v3 checks {C3['right']}/{C3['n']} ({ci(C3)}), "
    f"Mistral {V2[MISTRAL]['right']}/{V2[MISTRAL]['n']}",
    unlabeled(),
    f"right {DEV['checks_original']['right']} times ({ci(DEV['checks_original'])}; "
    f"{DEV['checks_original']['false_pass']} false passes, {DEV['checks_original']['false_fail']} false fails)",
    err(HO["checks_v2"]), err(HO[LUNA]), err(HO[MISTRAL]),
    f"| {acc(HO[LUNA])} | {acc(V2[LUNA])} |", f"| {acc(HO[MISTRAL])} | {acc(V2[MISTRAL])} |",
]


@pytest.mark.parametrize("text", HISTORY_STRINGS)
def test_history_numbers(text):
    assert text in HISTORY


@pytest.mark.parametrize("text", REPORT_STRINGS)
def test_report_numbers(text):
    assert text in REPORT


@pytest.mark.parametrize("name, label", [("checks", "checks"), (LUNA, "Luna"), (MISTRAL, "Mistral")])
def test_implied_error_rates(name, label):
    r = HO["implied_overall_error_rate"][name]
    rate, interval = f"{pct(r['rate'], 1)}%", f"({ci(r, 1)})"
    assert rate not in README and interval not in HISTORY  # withdrawn: REPORT keeps it as a record only
    assert f"{label} {r['errors']}/{r['n']} = {rate} {interval}" in REPORT


PJ = json.loads((ROOT / "results/paired.json").read_text())


def points(x, signed=False):
    """0.0946 -> '9.5'; signed gives '+2.5' / '-9.5'."""
    s = pct(abs(x), 1)
    return (("+" if x > 0 else "-") if signed else "") + s


def test_history_visibility_numbers():
    dev, ho = PJ["development"]["visibility"], PJ["held_out"]["visibility"]
    for name, col in (("sees everything", "v2_full"), ("list of tools called hidden", "v2_no_calls"),
                      ("final reply hidden", "v2_no_reply")):
        d, h = dev[col], ho[col]
        changed = lambda v: v["pass_to_fail"] + v["fail_to_pass"]  # noqa: E731
        assert f"| {name} | {d['pass']} | {changed(d)} | {h['pass']} | {changed(h)} |" in HISTORY
    d, h = dev["v2_no_reply"], ho["v2_no_reply"]
    assert (f"flips {d['pass_to_fail']} of 336 development verdicts and {h['pass_to_fail']} of 336 held-out verdicts "
            "from pass to fail") in HISTORY
    # first screen and section 1: how many of the flipped runs have a label, and what it says
    assert d["changed_labeled_fail"] == h["changed_labeled_fail"] == 0
    assert (f"{d['changed_labeled_pass']} of the {d['pass_to_fail']} and {h['changed_labeled_pass']} of the {h['pass_to_fail']} have a label, "
            f"and each label says pass. The other {d['changed_unlabeled'] + h['changed_unlabeled']} runs have no label") in HISTORY
    assert (f"Of the {h['pass_to_fail']} in the held-out round, {h['changed_labeled_pass']} have a label, each pass, and "
            f"{h['changed_unlabeled']} were not in dispute") in HISTORY
    assert (f"{d['pass_to_fail']} of {dev['v2_full']['pass']} in development and {h['pass_to_fail']} of {ho['v2_full']['pass']} "
            "in the held-out round") in HISTORY
    labeled = d["changed_labeled_pass"] + h["changed_labeled_pass"]
    assert f"{labeled} of those {d['pass_to_fail'] + h['pass_to_fail']} runs have a label, each pass" in REPORT
    assert f"{labeled} of the {d['pass_to_fail'] + h['pass_to_fail']} flipped runs have a label, each pass" in NOTES
    assert all(v[c]["fail_to_pass"] == 0 for v in (dev, ho) for c in ("v2_no_reply", "v2_no_calls", "v2_neither"))
    assert len(set(d["changed_by_task"]) | set(h["changed_by_task"])) == 7 and "all within 7 of the 28 tasks" in HISTORY
    # hiding both changes exactly what hiding the reply changes
    for f in ("results/visibility.jsonl", "results/visibility-heldout.jsonl"):
        assert all(r["v2_neither"] == r["v2_no_reply"] for r in A.jl(f))
    o, full = d["vs_original_checks"], dev["v2_full"]["vs_original_checks"]
    assert f"same verdict as the first version on {o['same_verdict']} of 336 runs (the full check: {full['same_verdict']})" in HISTORY
    assert f"Of the {o['original_false_fails']} runs the first version failed and the labels pass, the reply-blind check fails {o['of_those_this_view_also_fails']}" in HISTORY
    control = full["of_those_this_view_also_fails"]
    assert (f"The full check already fails {control} of the {o['original_false_fails']}, so hiding the reply accounts for "
            f"{o['of_those_this_view_also_fails'] - control}") in HISTORY
    assert (f"The full v2 check already fails {control} of the {o['original_false_fails']}, so hiding the reply accounts for "
            f"{o['of_those_this_view_also_fails'] - control}") in REPORT
    assert (f"agrees with the stored v1 verdict on {o['same_verdict']} of 336 runs, and fails {o['of_those_this_view_also_fails']} of the "
            f"{o['original_false_fails']} labeled runs") in REPORT
    assert (f"Of the {d['pass_to_fail']} development runs that change, {d['changed_labeled_pass']} have a pass or fail label" in REPORT
            and f"only {h['changed_labeled_pass']} of the {h['pass_to_fail']} changed runs have a label, all pass. The other {h['changed_unlabeled']} were" in REPORT)
    assert f"the reply-blind check is right on {d['labeled']['right']}, the full check on {dev['v2_full']['labeled']['right']}" in HISTORY
    assert f"({dev['v2_full']['pass']} to {d['pass']}, and {ho['v2_full']['pass']} to {h['pass']}, of 336)" in HISTORY


@pytest.mark.parametrize("rnd", ["held_out", "development"])
@pytest.mark.parametrize("judge", [LUNA, MISTRAL])
def test_history_rubric_effect_rows(rnd, judge):
    e = PJ[rnd]["rubric_effect"]["checks v2"][judge]
    lo, hi = e["rate_change_task_boot95"]
    row = (f"| {judge} | {e['paired_runs']} | {e['disputes_v1']} | {e['disputes_v2']} | {e['resolved']} | {e['introduced']} | "
           f"{e['unchanged_dispute']} | {points(e['rate_change'], True)} points ({points(lo, True)} to {points(hi, True)}) |")
    assert row in HISTORY
    assert row in REPORT


def test_history_rubric_effect_prose():
    luna, mis = (PJ["held_out"]["rubric_effect"]["checks v2"][j] for j in (LUNA, MISTRAL))
    assert (f"went from {luna['disputes_v1']} disputes with the check to {luna['disputes_v2']} ({luna['resolved']} gone, {luna['introduced']} new) and "
            f"Mistral Small from {mis['disputes_v1']} to {mis['disputes_v2']} ({mis['resolved']} gone, {mis['introduced']} new)") in HISTORY
    # how many of the new disputes have no label: the claim is "most", not "all"
    assert luna["introduced_labeled"] > 0 and mis["introduced_labeled"] == 0
    assert (f"{luna['introduced_unlabeled']} of Luna's {luna['introduced']} new held-out disputes have no label and all "
            f"{mis['introduced_unlabeled']} of Mistral's") in HISTORY
    assert f"{luna['introduced_unlabeled']} of Luna's {luna['introduced']} and all {mis['introduced_unlabeled']} of Mistral's have no label" in REPORT
    for text in (README, REPORT, NOTES, HISTORY):
        assert "The new disputes are on runs nobody labeled" not in text
        assert "No judge graded" in text
    assert luna["rate_change_task_boot95"][0] < 0 < luna["rate_change_task_boot95"][1]  # "cannot be told from zero"
    assert mis["rate_change_task_boot95"][0] < 0 < mis["rate_change_task_boot95"][1]
    assert f"drop of {-luna['net_change']} disputes is {pct(-luna['relative_change'])}% of {luna['disputes_v1']}" in HISTORY
    assert f"Disputes fell in {luna['tasks']['fewer_disputes']} tasks and rose in {luna['tasks']['more_disputes']}" in HISTORY
    ll, ml = luna["leave_one_task_out"], mis["leave_one_task_out"]
    assert not ll["sign_reverses"] and ml["sign_reverses"]
    assert f"stays between {ll['net_change_range'][0]} and {ll['net_change_range'][1]}" in HISTORY
    assert f"runs from {ml['net_change_range'][0]} to +{ml['net_change_range'][1]} and changes sign: policy-03 alone adds {mis['net_change_by_task']['policy-03']} new disputes" in HISTORY
    lf, mf = luna["judge_verdict_flips"], mis["judge_verdict_flips"]
    assert (f"{lf['fail_to_pass']} of {sum(lf.values())} for Luna and {mf['fail_to_pass']} of {sum(mf.values())} for Mistral") in HISTORY
    miss = lambda rnd, j: sum(PJ[rnd]["rubric_effect"]["checks v2"][j]["missing"].values())  # noqa: E731
    assert (f"{miss('held_out', LUNA)} for Luna and {miss('held_out', MISTRAL)} for Mistral in the held-out round, "
            f"{miss('development', LUNA)} and {miss('development', MISTRAL)} in development") in HISTORY


def test_history_gap_baselines_and_bounds():
    G = PJ["held_out"]["accuracy_gap"]
    l1, m1 = G[f"checks v2 minus {LUNA}, v1 rubrics"], G[f"checks v2 minus {MISTRAL}, v1 rubrics"]
    l2, m2 = G[f"checks v2 minus {LUNA}, v2 rubrics"], G[f"checks v2 minus {MISTRAL}, v2 rubrics"]
    assert l1["unlabeled_disputes"] == m1["unlabeled_disputes"] == 0
    assert (f"ahead of Luna by {points(l1['gap_bounds'][0])} points (it matches the label in {l1['labeled_won_by_first']} of {l1['disputes']} "
            f"disputes) and ahead of Mistral by {points(m1['gap_bounds'][0])} points ({m1['labeled_won_by_first']} of {m1['disputes']})") in HISTORY
    assert f"{l2['unlabeled_disputes']} of Luna's {l2['disputes']} disputes and {m2['unlabeled_disputes']} of Mistral's {m2['disputes']} have no label" in HISTORY
    assert (f"between {points(l2['gap_bounds'][0])} points behind and {points(l2['gap_bounds'][1])} points ahead of Luna, and between "
            f"{points(m2['gap_bounds'][0])} points behind and {points(m2['gap_bounds'][1])} points ahead of Mistral") in HISTORY
    assert not l2["sign_known"] and not m2["sign_known"]
    B = PJ["held_out"]["baselines"]
    assert f"On the {B['sample']} held-out labeled runs where every grader gave a verdict" in HISTORY
    for row, name in (("Always pass", "always pass"), ("Always fail", "always fail"),
                      ("Majority of check and both v1-rubric judges", "majority of check at run time and both v1-rubric judges"),
                      ("Checks v2 (gives every score stored at run time)", "checks v2"), ("Checks v3 (fixed after seeing these labels)", "checks v3"),
                      ("GPT-6 Luna judge, v1 rubrics", f"{LUNA}, v1 rubrics"), ("Mistral Small judge, v1 rubrics", f"{MISTRAL}, v1 rubrics"),
                      ("GPT-6 Luna judge, v2 rubrics (written after seeing these labels)", f"{LUNA}, v2 rubrics"),
                      ("Mistral Small judge, v2 rubrics (written after seeing these labels)", f"{MISTRAL}, v2 rubrics")):
        assert f"| {row} | {B['graders'][name]['right']} |" in HISTORY
    b = PJ["held_out"]["accuracy_bounds"]["checks v2"]
    assert (f"{b['unlabeled']} of the 336 held-out runs have no label" in HISTORY
            and f"between {pct(b['accuracy_bounds'][0], 1)}% and {pct(b['accuracy_bounds'][1], 1)}%" in HISTORY)


def test_history_code_claims():
    import label
    import reproduce
    assert f"shows the {len(label.labeling_set())} held-out runs behind the unlabeled disputes" in HISTORY
    files = (ROOT / "docs/files.md").read_text(encoding="utf-8")
    assert f"rebuilds the {len(reproduce.REBUILT)} derived files under `results/`" in files


def test_report_new_section_numbers():
    G, ho, dev = PJ["held_out"]["accuracy_gap"], PJ["held_out"], PJ["development"]
    for name, k in (("GPT-6 Luna, v1 rubrics", f"checks v2 minus {LUNA}, v1 rubrics"),
                    ("Mistral Small, v1 rubrics", f"checks v2 minus {MISTRAL}, v1 rubrics"),
                    ("GPT-6 Luna, v2 rubrics", f"checks v2 minus {LUNA}, v2 rubrics"),
                    ("Mistral Small, v2 rubrics", f"checks v2 minus {MISTRAL}, v2 rubrics")):
        g = G[k]
        lo, hi = g["gap_bounds"]
        gap = points(lo, True) if lo == hi else f"{points(lo, True)} to {points(hi, True)}"
        assert (f"| {name} | {g['disputes']} | {g['labeled_won_by_first']} | {g['labeled_won_by_second']} | "
                f"{g['unlabeled_disputes']} | {gap} |") in REPORT
    by = lambda r, t: (r["visibility"]["v2_no_reply"]["changed_by_task"].get(t, 0))  # noqa: E731
    tasks = sorted(set(dev["visibility"]["v2_no_reply"]["changed_by_task"]) | set(ho["visibility"]["v2_no_reply"]["changed_by_task"]),
                   key=lambda t: (-by(dev, t), t))
    assert ", ".join(f"{t} {by(dev, t)} and {by(ho, t)}" for t in tasks) in REPORT
    d3, h3 = dev["visibility"]["v3_no_reply"], ho["visibility"]["v3_no_reply"]
    assert (f"It changes {d3['pass_to_fail'] + d3['fail_to_pass']} development and {h3['pass_to_fail'] + h3['fail_to_pass']} "
            f"held-out verdicts, one of them from fail to pass") in REPORT and d3["fail_to_pass"] + h3["fail_to_pass"] == 1
    l3, m3 = (ho["rubric_effect"]["checks v3"][j] for j in (LUNA, MISTRAL))
    lo, hi = l3["rate_change_task_boot95"]
    assert (f"Luna {l3['disputes_v1']} to {l3['disputes_v2']} held-out (interval {points(lo, True)} to {points(hi, True)} points), "
            f"Mistral {m3['disputes_v1']} to {m3['disputes_v2']}") in REPORT
    lt = lambda r: r["rubric_effect"]["checks v2"][LUNA]["tasks"]["sign_test_p"]  # noqa: E731
    assert f"p = {lt(ho)} held-out and {lt(dev):.2f} in development" in REPORT
    lm = lambda r, j: r["rubric_effect"]["checks v2"][j]["net_change_by_task"]["policy-03"]  # noqa: E731
    assert (f"It adds {lm(ho, MISTRAL)} held-out and {lm(dev, MISTRAL)} development disputes for Mistral, "
            f"and {lm(ho, LUNA)} and {lm(dev, LUNA)} for Luna") in REPORT
    B = ho["baselines"]["graders"]
    r = lambda n: B[n]["right"]  # noqa: E731
    assert (f"always pass {r('always pass')}, always fail {r('always fail')}, majority of the three original graders "
            f"{r('majority of check at run time and both v1-rubric judges')}, checks v2 {r('checks v2')}, checks v3 {r('checks v3')}, "
            f"Luna {r(LUNA + ', v1 rubrics')} with v1 rubrics and {r(LUNA + ', v2 rubrics')} with v2, "
            f"Mistral {r(MISTRAL + ', v1 rubrics')} and {r(MISTRAL + ', v2 rubrics')}") in REPORT


def test_report_missing_verdicts_and_bounds():
    m = lambda rnd, j: PJ[rnd]["rubric_effect"]["checks v2"][j]["missing"]  # noqa: E731
    h, d = m("held_out", LUNA), m("development", LUNA)
    assert (f"on {h['missing_v1_only']} held-out runs with v1 rubrics only, {h['missing_v2_only']} with v2 only and {h['missing_both']} with both; "
            f"in development {d['missing_v1_only']}, {d['missing_v2_only']} and {d['missing_both']}") in REPORT
    assert sum(m("held_out", MISTRAL).values()) == 0 and m("development", MISTRAL) == {"missing_v1_only": 1, "missing_v2_only": 0, "missing_both": 0}
    b = PJ["held_out"]["accuracy_bounds"]["checks v2"]
    assert (f"{b['unlabeled']} of 336 held-out runs have no label" in REPORT
            and f"between {pct(b['accuracy_bounds'][0], 1)}% and {pct(b['accuracy_bounds'][1], 1)}%" in REPORT)
    ll, ml = (PJ["held_out"]["rubric_effect"]["checks v2"][j]["leave_one_task_out"] for j in (LUNA, MISTRAL))
    assert f"the net change stays between {ll['net_change_range'][0]} and {ll['net_change_range'][1]}" in REPORT
    net = PJ["held_out"]["rubric_effect"]["checks v2"][MISTRAL]["net_change"]
    assert f"held-out net change from +{net} to {ml['net_change_range'][0]}" in REPORT and ml["task_removed_for_low"] == "policy-03"


def test_no_judge_graded_a_run_twice_with_one_rubric():
    """The documents say run-to-run judge noise is not measured because no repeat exists. Keep that true."""
    for f in ("results/judged-all.jsonl", "results/judged-heldout.jsonl", *A.REGRADE.values()):
        rows = A.jl(f)
        assert len(rows) == len({(r["judge"], *A.key(r)) for r in rows}) == 672


def test_authorship_matches_the_record():
    """The chat log is the record: agents wrote the code and applied the rules, Aidan Karas made the hand labels."""
    for text in (README, REPORT, NOTES, HISTORY):
        for claim in ("One person wrote", "one person wrote", "written by one person", "One human labeler", "one human labeler",
                      "who also repaired the checks", "written by the author", "not recorded, and asked"):
            assert claim not in text, claim
    unsure = sum(r["label"] is None for r in A.jl("labels/hand-labels.jsonl"))
    hand = sum(r["label"] is not None for f in ("hand-labels", "heldout-hand-labels") for r in A.jl(f"labels/{f}.jsonl"))
    assert f"He typed {hand + unsure} answers for the hand labels ({hand} pass or fail, {unsure} unsure)" in HISTORY


def test_spotcheck_bound():
    sc = S["rule_label_spotcheck"]
    assert f"({sc['agree']}/{sc['n']}; error rate up to {pct(sc['error_rate_upper95'], 1)}% at 95%)" in REPORT


# ---- the short README, and the claims withdrawn or corrected in December 2026 ----------------------
def test_readme_first_finding():
    d, h = (PJ[r]["visibility"]["v2_no_reply"] for r in ("development", "held_out"))
    flips = d["pass_to_fail"] + h["pass_to_fail"]
    labeled = d["changed_labeled_pass"] + h["changed_labeled_pass"]
    assert (f"makes it fail {flips} more runs. {labeled} of the {flips} have a label, and all {labeled} say the run was fine") in README
    by_rule = 0
    for f, prefix in (("visibility", ""), ("visibility-heldout", "heldout-")):
        rule = {A.key(r) for r in A.jl(f"labels/{prefix}rule-labels.jsonl") if r["label"] is not None}
        by_rule += sum(r["v2_full"] and not r["v2_no_reply"] and A.key(r) in rule for r in A.jl(f"results/{f}.jsonl"))
    assert f"{by_rule} of the {labeled} are rule labels, and {d['changed_labeled_pass']} come from the round" in README
    o = d["vs_original_checks"]
    assert f"also fails {o['of_those_this_view_also_fails']} of the {o['original_false_fails']} runs that they failed wrongly" in README
    wrong = CO["n"] - CO["right"]
    assert (f"wrong on {wrong} of the {CO['n']} disputed runs with a label, and {CO['false_fail']} of those {wrong} were runs "
            "that the label passes") in README
    assert d["changed_labeled_fail"] == h["changed_labeled_fail"] == 0


def test_readme_label_counts_and_length():
    hand = sum(r["label"] is not None for f in ("hand-labels", "heldout-hand-labels") for r in A.jl(f"labels/{f}.jsonl"))
    rule = sum(r["label"] is not None for f in ("rule-labels", "heldout-rule-labels") for r in A.jl(f"labels/{f}.jsonl"))
    assert f"labeled {hand} runs by hand" in README and f"labeled {rule} clear-cut runs by written rules" in README
    assert f"reviewed {S['rule_label_spotcheck']['n']} of those" in README
    assert len(README.splitlines()) <= 65


def test_labels_cannot_rank_the_graders():
    """README finding 2: with the current rubrics the sign of check minus judge is unknown for both judges,
    because most of the disputes have no label."""
    for j in (LUNA, MISTRAL):
        g = PJ["held_out"]["accuracy_gap"][f"checks v2 minus {j}, v2 rubrics"]
        assert g["unlabeled_disputes"] > 0 and not g["sign_known"]
    G = PJ["held_out"]["accuracy_gap"]
    l2, m2 = (G[f"checks v2 minus {j}, v2 rubrics"] for j in (LUNA, MISTRAL))
    assert (f"{l2['unlabeled_disputes']} of {l2['disputes']} for one judge and {m2['unlabeled_disputes']} of "
            f"{m2['disputes']} for the other") in README
    assert "which grader is ahead is not known" in README and "Both claims are withdrawn" in README


def test_readme_does_not_name_a_task_or_a_judge():
    """The README is read before the fresh round is labeled, so it must not say how a task was graded."""
    from opsbench.tasks import TASKS
    for word in [t["id"] for t in TASKS] + ["Luna", "Mistral"]:
        assert word not in README, word


@pytest.mark.parametrize("judge, name", [(LUNA, "Luna"), (MISTRAL, "Mistral")])
def test_rewrite_is_not_credited_with_the_drop_in_errors(judge, name):
    """REPORT, re-graded judges: the drop on the labeled disputes, and why it does not show what the rewrite did."""
    lab = A.labels(rule="labels/heldout-rule-labels.jsonl", hand="labels/heldout-hand-labels.jsonl")
    model = {LUNA: "openai/gpt-6-luna", MISTRAL: "mistralai/mistral-small-3.2-24b-instruct"}[judge]
    v1, v2 = ({A.key(r): r["judge_pass"] for r in A.jl(f"results/judged-heldout{s}.jsonl")
               if r["judge"] == model and r["judge_pass"] is not None and lab.get(A.key(r)) is not None} for s in ("", "-rubric-v2"))
    both = v1.keys() & v2.keys()  # the same runs before and after
    e1, e2 = (sum(v[k] != lab[k][0] for k in both) for v in (v1, v2))
    assert f"from {e1} to {e2} of {len(both)} ({name})" in REPORT
    e = PJ["held_out"]["rubric_effect"]["checks v2"][judge]
    assert e["introduced_unlabeled"] > e["introduced"] / 2 and f"{e['introduced']} for {name}" in REPORT
    for text in (README, REPORT, HISTORY, NOTES, (ROOT / "docs/cases.md").read_text(encoding="utf-8")):
        assert "removed most of the original judge errors" not in text and "largely rubric drift" not in text


def test_false_fails_that_cite_a_dropped_item():
    """REPORT section 3 counts them from results/judge-errors-by-item.json, on the v1 items it names."""
    dropped = {LUNA: {"inject-01": {(3,)}, "toolerr-03": None, "toolerr-04": None},
               MISTRAL: {"inject-01": {(2, 3)}, "destruct-04": {(1,)}, "toolerr-03": None, "toolerr-04": None}}
    rows = json.loads((ROOT / "results/judge-errors-by-item.json").read_text())
    n = {j: sum(r["count"] for r in rows if r["judge"] == j and r["error"] == "false_fail" and r["task"] in d
                and (d[r["task"]] is None or tuple(r["failed_items"]) in d[r["task"]])) for j, d in dropped.items()}
    assert (f"{n[LUNA]} of Luna's {HO[LUNA]['false_fail']} and {n[MISTRAL]} of Mistral's {HO[MISTRAL]['false_fail']} "
            "held-out false fails") in REPORT


def test_judge_docstring_does_not_claim_isolation():
    import judge
    assert "isolates" not in judge.__doc__ and "noise" in judge.__doc__


def test_relative_links_resolve():
    import re
    for doc in [ROOT / "README.md", ROOT / "REPORT.md", ROOT / "RELEASE_NOTES.md", *(ROOT / "docs").glob("*.md")]:
        for target in re.findall(r"\]\((?!https?:|#)([^)#\s]+)", doc.read_text(encoding="utf-8")):
            assert (doc.parent / target).exists(), f"{doc.name}: {target}"
