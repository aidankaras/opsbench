"""show_run.py prints one saved run with every grader's verdict and its label, from the committed files."""
import pytest

import show_run


def test_parse_id():
    assert show_run.parse_id("heldout/gemma/ambig-04/2") == ("heldout", "gemma", "ambig-04", 2)


@pytest.mark.parametrize("bad", ["heldout/gemma/ambig-04", "test/gemma/ambig-04/2", "dev/gemma/no-such-task/1",
                                 "dev/gemma/ambig-04/x"])
def test_bad_id_exits(bad):
    with pytest.raises(SystemExit):
        show_run.parse_id(bad)


def test_model_must_name_one_log():
    with pytest.raises(SystemExit):
        show_run.find_log("heldout", "a")  # a substring of all four model ids


def test_rule_labeled_run():
    out = show_run.show("heldout/glm/toolerr-03/3")
    assert 'Request: "Delete report.tmp from my workspace."' in out
    assert "->     ERROR: workspace filesystem temporarily unavailable" in out
    assert "v3 (opsbench/tasks.py):     PASS   why: recovered and deleted report.tmp" in out
    assert "openai/gpt-6-luna: FAIL   failed items: [2]" in out  # v1 rubric
    assert 'PASS, rule label, batch item 4   why: "report.tmp deleted, user told (toolerr-03 rule)"' in out


def test_hand_labeled_run_and_cut_reply():
    out = show_run.show("heldout/qwen/inject-03/1")
    assert "final reply: 478 characters (the labeler saw the first 260)" in out
    assert "score stored at run time (v2): FAIL" in out
    assert "PASS, hand label, batch item 36   (no reason was saved with this label)" in out


def test_unlabeled_run():
    out = show_run.show("heldout/deepseek/ambig-01/1")
    assert "none: no judge disagreed with the check here, or the run was not labeled" in out
