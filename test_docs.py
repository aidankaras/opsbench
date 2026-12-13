"""The headline numbers in README.md and REPORT.md must match results/summary.json.

Percent intervals are the stored 3-decimal bounds times 100, rounded half up (0.965 -> 97)."""
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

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


README_STRINGS = [
    f"{DEV['checks_original']['right']} of {DEV['checks_original']['n']} labeled disagreements ({ci(DEV['checks_original'])})",
    f"| {acc(HO[LUNA])} | {acc(V2[LUNA])} |", f"| {acc(HO[MISTRAL])} | {acc(V2[MISTRAL])} |",
    f"| {acc(HO['checks_v2'])} | n/a |",
]
REPORT_STRINGS = [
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
