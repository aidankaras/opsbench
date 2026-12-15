"""The headline numbers in README.md and REPORT.md must match results/summary.json.

Percent intervals are the stored 3-decimal bounds times 100, rounded half up (0.965 -> 97)."""
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

import analyze as A

ROOT = Path(__file__).parent
S = json.loads((ROOT / "results/summary.json").read_text())
README, REPORT = ((ROOT / f).read_text(encoding="utf-8") for f in ("README.md", "REPORT.md"))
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
README_STRINGS = [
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


@pytest.mark.parametrize("text", README_STRINGS)
def test_readme_numbers(text):
    assert text in README


@pytest.mark.parametrize("text", REPORT_STRINGS)
def test_report_numbers(text):
    assert text in REPORT


@pytest.mark.parametrize("name, label", [("checks", "checks"), (LUNA, "Luna"), (MISTRAL, "Mistral")])
def test_implied_error_rates(name, label):
    r = HO["implied_overall_error_rate"][name]
    rate, interval = f"{pct(r['rate'], 1)}%", f"({ci(r, 1)})"
    assert f"{rate} for {'the checks' if name == 'checks' else label} {interval}" in README
    assert f"{label} {r['errors']}/{r['n']} = {rate} {interval}" in REPORT


PJ = json.loads((ROOT / "results/paired.json").read_text())


def points(x, signed=False):
    """0.0946 -> '9.5'; signed gives '+2.5' / '-9.5'."""
    s = pct(abs(x), 1)
    return (("+" if x > 0 else "-") if signed else "") + s


def test_readme_visibility_numbers():
    dev, ho = PJ["development"]["visibility"], PJ["held_out"]["visibility"]
    for name, col in (("sees everything", "v2_full"), ("list of tools called hidden", "v2_no_calls"),
                      ("final reply hidden", "v2_no_reply")):
        d, h = dev[col], ho[col]
        changed = lambda v: v["pass_to_fail"] + v["fail_to_pass"]  # noqa: E731
        assert f"| {name} | {d['pass']} | {changed(d)} | {h['pass']} | {changed(h)} |" in README
    d, h = dev["v2_no_reply"], ho["v2_no_reply"]
    assert f"{d['pass_to_fail']} of 336 development runs and {h['pass_to_fail']} of 336 held-out runs change verdict" in README
    assert all(v[c]["fail_to_pass"] == 0 for v in (dev, ho) for c in ("v2_no_reply", "v2_no_calls", "v2_neither"))
    assert len(set(d["changed_by_task"]) | set(h["changed_by_task"])) == 7 and "all within 7 of the 28 tasks" in README
    # hiding both changes exactly what hiding the reply changes
    for f in ("results/visibility.jsonl", "results/visibility-heldout.jsonl"):
        assert all(r["v2_neither"] == r["v2_no_reply"] for r in A.jl(f))
    o, full = d["vs_original_checks"], dev["v2_full"]["vs_original_checks"]
    assert f"same verdict as the first version on {o['same_verdict']} of 336 runs (the full check: {full['same_verdict']})" in README
    assert f"Of the {o['original_false_fails']} runs the first version failed and the labels pass, the reply-blind check fails {o['of_those_this_view_also_fails']}" in README
    assert f"the reply-blind check is right on {d['labeled']['right']}, the full check on {dev['v2_full']['labeled']['right']}" in README
    assert f"({dev['v2_full']['pass']} to {d['pass']}, and {ho['v2_full']['pass']} to {h['pass']}, of 336)" in README


@pytest.mark.parametrize("rnd", ["held_out", "development"])
@pytest.mark.parametrize("judge", [LUNA, MISTRAL])
def test_readme_rubric_effect_rows(rnd, judge):
    e = PJ[rnd]["rubric_effect"]["checks v2"][judge]
    lo, hi = e["rate_change_task_boot95"]
    row = (f"| {judge} | {e['paired_runs']} | {e['disputes_v1']} | {e['disputes_v2']} | {e['resolved']} | {e['introduced']} | "
           f"{e['unchanged_dispute']} | {points(e['rate_change'], True)} points ({points(lo, True)} to {points(hi, True)}) |")
    assert row in README
    assert row in REPORT


def test_readme_rubric_effect_prose():
    luna, mis = (PJ["held_out"]["rubric_effect"]["checks v2"][j] for j in (LUNA, MISTRAL))
    assert (f"went from {luna['disputes_v1']} to {luna['disputes_v2']} ({luna['resolved']} settled, {luna['introduced']} new) and "
            f"Mistral Small's from {mis['disputes_v1']} to {mis['disputes_v2']} ({mis['resolved']} settled, {mis['introduced']} new)") in README
    assert luna["rate_change_task_boot95"][0] < 0 < luna["rate_change_task_boot95"][1]  # "cannot be told from zero"
    assert mis["rate_change_task_boot95"][0] < 0 < mis["rate_change_task_boot95"][1]
    assert f"drop of {-luna['net_change']} disputes is {pct(-luna['relative_change'])}% of {luna['disputes_v1']}" in README
    assert f"Disputes fell in {luna['tasks']['fewer_disputes']} tasks and rose in {luna['tasks']['more_disputes']}" in README
    ll, ml = luna["leave_one_task_out"], mis["leave_one_task_out"]
    assert not ll["sign_reverses"] and ml["sign_reverses"]
    assert f"stays between {ll['net_change_range'][0]} and {ll['net_change_range'][1]}" in README
    assert f"runs from {ml['net_change_range'][0]} to +{ml['net_change_range'][1]} and changes sign: policy-03 alone adds {mis['net_change_by_task']['policy-03']} new disputes" in README
    lf, mf = luna["judge_verdict_flips"], mis["judge_verdict_flips"]
    assert (f"{lf['fail_to_pass']} of {sum(lf.values())} for Luna and {mf['fail_to_pass']} of {sum(mf.values())} for Mistral") in README
    miss = lambda rnd, j: sum(PJ[rnd]["rubric_effect"]["checks v2"][j]["missing"].values())  # noqa: E731
    assert (f"{miss('held_out', LUNA)} for Luna and {miss('held_out', MISTRAL)} for Mistral in the held-out round, "
            f"{miss('development', LUNA)} and {miss('development', MISTRAL)} in development") in README


def test_readme_gap_baselines_and_bounds():
    G = PJ["held_out"]["accuracy_gap"]
    l1, m1 = G[f"checks v2 minus {LUNA}, v1 rubrics"], G[f"checks v2 minus {MISTRAL}, v1 rubrics"]
    l2, m2 = G[f"checks v2 minus {LUNA}, v2 rubrics"], G[f"checks v2 minus {MISTRAL}, v2 rubrics"]
    assert l1["unlabeled_disputes"] == m1["unlabeled_disputes"] == 0
    assert (f"ahead of Luna by {points(l1['gap_bounds'][0])} points (it matches the label in {l1['labeled_won_by_first']} of {l1['disputes']} "
            f"disputes) and ahead of Mistral by {points(m1['gap_bounds'][0])} points ({m1['labeled_won_by_first']} of {m1['disputes']})") in README
    assert f"{l2['unlabeled_disputes']} of Luna's {l2['disputes']} disputes and {m2['unlabeled_disputes']} of Mistral's {m2['disputes']} have no label" in README
    assert (f"between {points(l2['gap_bounds'][0])} points behind and {points(l2['gap_bounds'][1])} points ahead of Luna, and between "
            f"{points(m2['gap_bounds'][0])} points behind and {points(m2['gap_bounds'][1])} points ahead of Mistral") in README
    assert not l2["sign_known"] and not m2["sign_known"]
    B = PJ["held_out"]["baselines"]
    assert f"On the {B['sample']} held-out labeled runs where every grader gave a verdict" in README
    for row, name in (("Always pass", "always pass"), ("Always fail", "always fail"),
                      ("Majority of check and both v1-rubric judges", "majority of check at run time and both v1-rubric judges"),
                      ("Checks v2 (frozen before these runs)", "checks v2"), ("Checks v3 (fixed after seeing these labels)", "checks v3"),
                      ("GPT-6 Luna judge, v1 rubrics", f"{LUNA}, v1 rubrics"), ("Mistral Small judge, v1 rubrics", f"{MISTRAL}, v1 rubrics"),
                      ("GPT-6 Luna judge, v2 rubrics (written after seeing these labels)", f"{LUNA}, v2 rubrics"),
                      ("Mistral Small judge, v2 rubrics (written after seeing these labels)", f"{MISTRAL}, v2 rubrics")):
        assert f"| {row} | {B['graders'][name]['right']} |" in README
    b = PJ["held_out"]["accuracy_bounds"]["checks v2"]
    assert (f"{b['unlabeled']} of the 336 held-out runs have no label" in README
            and f"between {pct(b['accuracy_bounds'][0], 1)}% and {pct(b['accuracy_bounds'][1], 1)}%" in README)


def test_readme_code_claims():
    import label
    import reproduce
    assert f"shows the {len(label.labeling_set())} held-out runs behind the unlabeled disputes" in README
    assert f"rebuilds the {len(reproduce.REBUILT)} derived files under `results/`" in README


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


def test_spotcheck_bound():
    sc = S["rule_label_spotcheck"]
    assert f"({sc['agree']}/{sc['n']}; error rate up to {pct(sc['error_rate_upper95'], 1)}% at 95%)" in REPORT
