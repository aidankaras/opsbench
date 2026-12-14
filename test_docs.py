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
    # the first screen
    f"the original checks were right on {of(CO)} labeled runs (95% interval {ci(CO)})",
    # the summary bullets
    f"right on {of(CO)} labeled disagreements (95% interval {ci(CO)}), with {CO['false_fail']} false fails "
    f"and {CO['false_pass']} false passes",
    f"right on {of(C2)} disagreements in a fresh held-out round ({ci(C2)})",
    f"on the {C2['hand_labels']['n']} hand labels the checks got {C2['hand_labels']['right']}",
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


def test_spotcheck_bound():
    sc = S["rule_label_spotcheck"]
    assert f"({sc['agree']}/{sc['n']}; error rate up to {pct(sc['error_rate_upper95'], 1)}% at 95%)" in REPORT
