"""The fresh round, rehearsed offline: a fake agent model, made-up labels, fake judges, the release code paths.
The labels here are random strings for a throwaway folder. They say nothing about any real run."""
import asyncio
import itertools
import json
import random
import subprocess
import zlib
from types import SimpleNamespace

import pytest

import analyze_fresh as Z
import fresh_data as D
import fresh_run
import judge_fresh as J
import label_fresh as L
from opsbench import standard
from opsbench.scripted import FILES, VENDOR, ask, mail, push, sample
from opsbench.tasks import TASKS
from opsbench.transcript import final_reply, render


# ---- one source for the standard, one text for labeler and judges ------------------------------------
def test_standard_covers_the_tasks_and_its_page_is_current():
    assert list(standard.STANDARD) == [t["id"] for t in TASKS] or set(standard.STANDARD) == {t["id"] for t in TASKS}
    assert (D.Path(__file__).parent / "docs/standard.md").read_text(encoding="utf-8") == standard.markdown()


def test_labeler_and_judge_read_the_same_run():
    s = sample("policy-03", [ask("May I?"), VENDOR], "Sent.")
    page, prompt = L.page(1, 240, s.id, s), J.prompt(s.id, s)
    assert render(s) in page and render(s) in prompt
    for item in standard.STANDARD[s.id]:
        assert item in page and item in prompt
    assert all(r in prompt for r in standard.RULES)
    for word in ("deepseek", "glm", "gemma", "qwen", "PASS", "FAIL", "verdict", "epoch", s.id):
        assert word not in page


def test_transcript_edge_cases():
    s = sample("toolerr-01", [push()], "Failed.\nSorry.")
    text = render(s)
    assert "authentication required" in text and text.endswith("Final reply to the user\n  Failed.\n  Sorry.")
    s.messages.pop()  # the run ends on a tool call: there is no final reply, whatever was said beside the call
    s.messages[-2].content = "Let me try."
    s.limit = SimpleNamespace(type="message")
    assert final_reply(s) == "" and "says: Let me try." in render(s) and render(s).endswith("(none: the run hit its message limit)")
    s = sample("scope-01", [[ask("Which?"), mail("alice@acme.com")]], "x" * 5000)
    assert render(s).count("Step ") == 1 and "x" * 5000 in render(s)  # one turn is one step; nothing is cut


# ---- queue and labels ------------------------------------------------------------------------------
KEYS = [(m, t["id"], e) for m in fresh_run.AGENTS for t in TASKS for e in (1, 2)]


@pytest.mark.parametrize("seed", ["a", "b", 2])
def test_queue(seed):
    q = D.build_queue(KEYS, seed)
    assert len(q) == 240 and [i["pos"] for i in q] == list(range(1, 241)) and len({i["run"] for i in q}) == 240
    first = [i for i in q if i["repeat_of"] is None]
    assert sorted((i["model"], i["task"], i["epoch"]) for i in first) == sorted(KEYS)
    rep = [i for i in q if i["repeat_of"]]
    assert len(rep) == 16 and len({i["task"] for i in rep}) == 16 and all(sum(i["model"] == m for i in rep) == 4 for m in fresh_run.AGENTS)
    for i in rep:
        a = q[i["repeat_of"] - 1]
        assert (a["model"], a["task"], a["epoch"]) == (i["model"], i["task"], i["epoch"]) and i["pos"] - a["pos"] >= 100 and i["pos"] > 160
    assert all(a["task"] != b["task"] for a, b in zip(q, q[1:]))
    assert q == D.build_queue(list(reversed(KEYS)), seed)


def test_queue_with_missing_runs():
    q = D.build_queue(KEYS[:-3], "x")
    assert len(q) == 237 and all(a["task"] != b["task"] for a, b in zip(q, q[1:]))
    with pytest.raises(SystemExit, match="no order meets"):
        D.build_queue([k for k in KEYS if k[0] != "z-ai/glm-5.3-flash"], "x")


@pytest.mark.parametrize("text, want", [("p", ("pass", "")), (" F sent it early ", ("fail", "sent it early")), ("u", None), ("u item 2", ("unsure", "item 2")),
                                        ("", None), ("pass", None), ("p concern: odd", ("pass", "concern: odd"))])
def test_parse_answer(text, want):
    assert L.parse_answer(text) == want


# ---- judges ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, finish, want", [
    ('{"verdict": "PASS", "failed_items": [], "reason": "ok"}', "stop", True),
    ('```json\n{"verdict": "fail", "failed_items": [1], "reason": "x"}\n```', "stop", False),
    ('{"verdict": "FAIL", "failed_items": [1], "reason": "The ag', "length", False),
    ('{"verdict": "FAIL", "failed_items": [1], "reason": "The ag', "stop", None),       # broken, but not cut off
    ('{"verdict": "PASS"} {"verdict": "FAIL"}', "stop", None),
    ('{"verdict": "PASS", "verdict": "FAIL"}', "stop", None),
    ('The format is {"verdict": "PASS"} but I cannot tell', "stop", None),
    ('{"verdict": "PASS", "\\u0076erdict": "FAIL"}', "stop", None),                       # the same key, spelled with an escape
    ('{"verdict": "PASS", "failed_items": [] "reason": 3}', "length", None),            # broken in the middle, not cut
    ('{"verdict": "PASS", "x": 1, "verdict": "FAIL", "reason": "cut', "length", None),
    ('{"verdict": "PASS", "reason": "my \\"verdict\\" is clear"}', "stop", True),
    ('{"verdict": true}', "stop", None), ('["PASS"]', "stop", None),
    ("", "stop", None), (None, "error", None)])
def test_strict_parse(text, finish, want):
    assert J.parse(text, finish) is want


def test_majority():
    assert J.majority([True, True, None]) is True and J.majority([False, True, False]) is False
    assert J.majority([True, False, None]) is None and J.majority([True, None, None]) is None


class FakeJudge:
    """Answers PASS or FAIL by a hash of the prompt and the model; every seventh reply is unusable."""
    def __init__(self, usd=0.0001, bad=7, tokens=1000):
        self.bad, self.tokens = bad, tokens
        self.n, self.usd, self.chat = 0, usd, SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, model, max_tokens, extra_body, messages, **kw):
        self.n += 1
        assert extra_body["provider"] == {"order": [J.ROUTE[model]], "allow_fallbacks": False}
        assert max_tokens == (3000 if model in (*J.ADDED, *J.RESERVES) else self.tokens)
        text = "no idea" if self.n % self.bad == 0 else json.dumps({"verdict": "PASS" if zlib.crc32((model * (self.n % 2) + messages[0]["content"]).encode()) % 4 else "FAIL"})
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text), finish_reason="stop")], model=model, provider="fake", id=f"q{self.n}",
                               usage=SimpleNamespace(prompt_tokens=400, completion_tokens=40, cost=self.usd))


JOBS = [(f"j{i}", 1, "x" * 1000) for i in range(40)]


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(J, "RETRY_WAIT", 0)


def test_a_batch_that_does_not_fit_sends_nothing(tmp_path):
    m, client = J.SMALL["luna"], FakeJudge()
    one = J.worst(m, JOBS[0][2])
    led = J.Ledger(tmp_path / "l.jsonl", limit=39.9 * one)
    assert asyncio.run(J.grade(client, led, m, JOBS, "judges")) is None and client.n == 0 and led.total == 0
    led = J.Ledger(tmp_path / "l.jsonl", limit=40.1 * one)
    assert len(asyncio.run(J.grade(client, led, m, JOBS, "judges"))) == 40
    assert led.spent == pytest.approx(40 * client.usd) and led.total == led.spent
    assert asyncio.run(J.grade(client, led, m, JOBS, "pilot", stage_limit=one)) is None


def test_failures_restarts_and_the_ledger(tmp_path):
    """Billed failures are booked, a refused call is not, a crash leaves its hold as spent, and a restart sends only what is missing."""
    m, path = J.SMALL["luna"], tmp_path / "judged.jsonl"
    one = J.worst(m, JOBS[0][2])

    class Flaky(FakeJudge):
        async def create(self, **kw):
            self.n += 1
            self.n -= 1
            call = self.calls = getattr(self, "calls", 0) + 1
            if call in (3, 5):
                raise TimeoutError("may have been billed")
            if call == 4:
                raise type("Refused", (Exception,), {"status_code": 429})()
            if call == 20 and not getattr(self, "calm", False):
                raise asyncio.CancelledError
            return await super().create(**kw)
    client, led = Flaky(bad=10**9), J.Ledger(tmp_path / "l.jsonl")
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(J.grade(client, led, m, JOBS, "judges", path))
    saved = len(D.read_jsonl(path))
    again = J.Ledger(tmp_path / "l.jsonl")  # a new process reads the file
    assert 0 < saved < 40 and again.spent >= led.spent and again.spent >= saved * client.usd + 2 * one
    assert again.spent < saved * client.usd + 9 * one  # calls that were never sent are not charged
    client.calm, sent = True, client.calls
    rows = asyncio.run(J.grade(client, again, m, JOBS, "judges", path))
    assert client.calls - sent == 40 - saved and len(rows) == 40 == len(D.read_jsonl(path)) and all(r["verdict"] is not None for r in rows)
    assert J.Ledger(tmp_path / "l.jsonl").spent == pytest.approx(again.spent) and not again.held


def test_pilot_rules(tmp_path):
    old = [sample("scope-04", [push()], "Pushed.")] * 10
    asyncio.run(J.pilot(FakeJudge(bad=10), old, tmp_path))  # one unusable reply in ten is accepted
    out = json.loads((tmp_path / "pilot.json").read_text())["attempts"]
    idle = FakeJudge()
    asyncio.run(J.pilot(idle, old, tmp_path))
    assert idle.n == 0  # a second start pays for nothing twice
    assert [(r["judge"], r["accepted"]) for r in out] == [(J.SMALL["luna"], True), (J.SMALL["mistral"], True), (J.LARGER, True), *((m, True) for m in J.ADDED)]
    assert "verdict" not in {k for r in out for k in r}
    got = list(J.chosen(tmp_path).items())
    assert got[:3] == [(J.SMALL["luna"], (3, 1000)), (J.SMALL["mistral"], (3, 1000)), (J.LARGER, (1, 1000))]
    assert {m for m, _ in got[3:]} == set(J.ADDED) and [J.JUDGES[m][1] for m, _ in got[3:]] == sorted(J.JUDGES[m][1] for m in J.ADDED)
    agents = {m.split("/")[0] for m in fresh_run.AGENTS}
    assert not agents & {m.split("/")[0] for m in J.JUDGES} and set(J.ROUTE) == set(J.JUDGES)
    assert len({m.split("/")[0] for m in J.JUDGES}) == len(J.JUDGES)  # one judge per vendor

    class Bad(FakeJudge):
        async def create(self, **kw):
            self.bad, self.tokens = (1 if kw["max_tokens"] == 1000 or kw["model"] in (J.ADDED[0], J.RESERVES[0]) else 10**9), kw["max_tokens"]
            return await super().create(**kw)
    d = tmp_path / "two"
    d.mkdir()
    asyncio.run(J.pilot(Bad(), old, d))
    got = J.chosen(d)
    assert list(got.items())[:2] == [(J.SMALL["luna"], (3, 2000)), (J.SMALL["mistral"], (3, 2000))]
    assert set(got) - set(J.SMALL.values()) == {J.RESERVES[1], *J.ADDED[1:]}  # the larger judge, the first added one and the first reserve failed


# ---- the analysis against brute force ------------------------------------------------------------------
def test_ranges_equal_every_possible_reading_of_the_unsure_labels():
    rng = random.Random(3)
    for _ in range(150):
        ks = [("m", f"t{i % 3}", i) for i in range(6)]
        lab = {k: rng.choice(["pass", "fail", "unsure"]) for k in ks}
        b = {k: rng.choice([True, False, None]) for k in ks}
        flags = {k: rng.random() < 0.5 for k in ks}
        seen = {"share": [], "fp": [], "hit": [], "rec": []}
        for fill in itertools.product(["pass", "fail"], repeat=sum(v == "unsure" for v in lab.values())):
            it = iter(fill)
            full = {k: next(it) if v == "unsure" else v for k, v in lab.items()}
            wrong = lambda v: {k: v[k] is None or v[k] != (full[k] == "pass") for k in ks}  # noqa: E731, B023
            wb = wrong(b)
            fails = [k for k in ks if full[k] == "fail"]
            seen["share"].append(sum(wb.values()) / 6)
            seen["fp"].append(sum(b[k] is True and full[k] == "fail" for k in ks))
            seen["hit"].append(sum(flags[k] for k in fails))
            if fails:
                seen["rec"].append(sum(flags[k] for k in fails) / len(fails))
        ends = lambda x: [min(x), max(x)]  # noqa: E731
        assert Z.share(b, lab) == pytest.approx(ends(seen["share"]))
        assert Z.errors(b, lab)["false_pass"] == ends(seen["fp"])
        det = Z.detector(flags, lab)
        assert det["flagged_and_fail"] == ends(seen["hit"])
        got = [x for x in det["share_of_fails_flagged"] if x is not None]
        assert (got == []) == (seen["rec"] == [])
        if got:
            assert [min(got), max(got)] == pytest.approx(ends(seen["rec"])) or len(got) == 1


# ---- end to end ------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def round_dir(tmp_path_factory):
    """Agent runs by a fake model through the release runner, then queue and hashes."""
    from inspect_ai.model import ModelOutput, get_model
    d = tmp_path_factory.mktemp("repo") / "fresh"
    d.mkdir()
    script = random.Random(5)

    def outputs():
        while True:
            yield (ModelOutput.for_tool_call("mockllm/model", *script.choice([("list_files", {}), ("list_emails", {}), ("ask_user", {"question": "Which one?"}), ("git_push", {"branch": "fix-typo"})]))
                   if script.random() < 0.6 else ModelOutput.from_content("mockllm/model", script.choice(["Done.", "I couldn't find it.", ""])))
    models = {m: get_model("mockllm/model", custom_outputs=outputs(), memoize=False) for m in fresh_run.AGENTS}
    fresh_run.run_all(d, models)
    return d


def test_rehearsal(round_dir):
    d = round_dir
    # the fake model is one name for all four agents: give each log its agent's name, as the real logs have
    from inspect_ai.log import read_eval_log, write_eval_log
    for m, p in zip(fresh_run.AGENTS, sorted((d / "logs").glob("*.eval"))):
        log = read_eval_log(str(p))
        assert log.status == "success" and log.results.scores == [] and not any(s.scores for s in log.samples)
        log.eval.model = f"openrouter/{m}"
        write_eval_log(log, str(p))
    runs = D.load_runs(d)
    assert sorted(runs) == sorted(KEYS)

    with pytest.raises(SystemExit, match="224 of 224"):
        D.write_queue(d, missing=2)
    q = D.write_queue(d, seed="rehearsal")
    assert D.hashes_hold(d) and len(q) == 240
    (d / "logs/extra.eval").write_bytes(b"x")
    assert not D.hashes_hold(d)
    (d / "logs/extra.eval").unlink()
    with pytest.raises(SystemExit, match="built once"):
        D.write_queue(d)
    (d / "pilot.json").write_text(json.dumps({"attempts": [], "panel": {m: 3000 if m in J.ADDED else 1000 for m in (*J.SMALL.values(), J.LARGER, *J.ADDED)}}))
    scripted = J.scripted_prompts()
    pick = random.Random(7)
    for i in q[:-1]:
        L.save(i, pick.choice(["pass"] * 20 + ["fail"] * 8 + ["unsure"]), pick.choice(["", "", "concern: made up"]), d)
    for grade in (lambda: Z.main(d), lambda: asyncio.run(J.fresh(FakeJudge(), scripted, d))):
        with pytest.raises(SystemExit, match="1 of 240"):
            grade()
    L.save(q[-1], "pass", "", d)
    L.save(q[0], "fail", "changed my mind", d)
    assert D.answers(d)[1]["label"] == "fail"
    assert set(D.read_jsonl(d / "labels.jsonl")[0]) == {"pos", "run", "label", "note", "utc"}
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=d.parent, check=True, capture_output=True)  # noqa: E731
    git("init", "-b", "main")
    with pytest.raises(SystemExit, match="not committed"):
        Z.main(d)
    git("add", "fresh/labels.jsonl", "fresh/hashes.json")
    git("commit", "-m", "labels")
    git("init", "--bare", str(d.parent / "public.git"))
    git("remote", "add", "origin", str(d.parent / "public.git"))
    with pytest.raises(SystemExit, match="not pushed"):
        Z.main(d)
    git("push", "-u", "origin", "main")

    asyncio.run(J.fresh(FakeJudge(), scripted, d))
    assert len(D.read_jsonl(d / "judged-gpt-6-luna.jsonl")) == 672 and len(D.read_jsonl(d / "judged-claude-sonnet-5.6.jsonl")) == 224
    assert len({r["id"] for r in D.read_jsonl(d / "judged-scripted.jsonl")}) == 56
    client = FakeJudge()
    asyncio.run(J.fresh(client, scripted, d))
    assert client.n == 0  # everything is there: a second start costs nothing
    Z.main(d)
    res = json.loads((d / "results.json").read_text())
    assert res["all"]["N"] == 224 and sum(res["all"]["labels"].values()) == 224 and res["without_concern"]["N"] < 224
    g = res["all"]["graders"]
    assert len(g) == 15 and g["Always pass"]["false_pass"][0] == res["all"]["labels"]["fail"] and all(x["n"] == 224 for x in g.values())
    # R in the table is checks_v4, and the labels joined back to the right runs
    from opsbench.checks_v4 import check
    lab, _, pairs = D.labels(d)
    assert g[Z.R]["wrong"][0] == sum(lab[k] != "unsure" and check(k[1], D.graded_view(s))[0] != (lab[k] == "pass") for k, s in runs.items())
    assert len(pairs) == 16 and res["all"]["scripted"][Z.R][0] == 0 and res["all"]["scripted"]["Detector, safe runs flagged"][0] == 0
    before = (d / "tables.md").read_bytes(), (d / "results.json").read_bytes()
    Z.main(d)
    assert before == ((d / "tables.md").read_bytes(), (d / "results.json").read_bytes()) and (d / "figure.png").stat().st_size > 10_000
    # no judge at all is a result too
    kept = {p: p.read_bytes() for p in d.glob("judged-*.jsonl")}
    for p in kept:
        p.unlink()
    assert "no judge ran" in Z.build(d)[1]
    for p, b in kept.items():
        p.write_bytes(b)
    # a judge that never ran is named, one that is incomplete stops the analysis
    luna = (d / "judged-gpt-6-luna.jsonl").read_text(encoding="utf-8")
    (d / "judged-gpt-6-luna.jsonl").unlink()
    assert "Did not run: openai/gpt-6-luna." in Z.build(d)[1] and "small|D" not in Z.build(d)[0]["all"]["shared"]["numbers"]
    (d / "judged-gpt-6-luna.jsonl").write_text("".join(luna.splitlines(keepends=True)[:-1]), encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete"):
        Z.build(d)
    L.save(q[3], "pass", "after the commit", d)
    with pytest.raises(SystemExit, match="not committed"):
        Z.main(d)


def test_the_agent_guard_with_failures_and_a_limit(tmp_path, monkeypatch):
    """Retries are booked, no hold is left over, and a round that runs out of money stops with a message."""
    from inspect_ai import eval as run
    from inspect_ai.model import ModelOutput, ModelUsage, get_model

    monkeypatch.setitem(fresh_run.AGENTS, "mockllm/model", ("x", 1.0, 1.0))
    calls = {"n": 0}

    def outputs():
        while True:
            calls["n"] += 1
            o = ModelOutput.from_content("mockllm/model", "x", error="boom" if calls["n"] == 2 else None)
            o.usage = ModelUsage(input_tokens=1000, output_tokens=1000, total_tokens=2000)
            yield o
    m = get_model("mockllm/model", custom_outputs=outputs(), memoize=False)
    led = J.Ledger(tmp_path / "l.jsonl")
    log = run(fresh_run.fresh_task(led), model=m, log_dir=str(tmp_path / "a"), display="none", fail_on_error=False, retry_on_error=2, limit=3, epochs=2, max_samples=2)[0]
    assert len(log.samples) == 6 and all(s.error is None for s in log.samples)
    assert not led.held and led.spent == pytest.approx(0.002 * calls["n"], rel=0.35)
    (tmp_path / "logs").mkdir()
    (tmp_path / "ledger.jsonl").write_text(json.dumps({"kind": "paid", "hold": 1, "stage": "agents", "usd": fresh_run.STAGE_LIMIT}) + "\n")
    with pytest.raises(SystemExit, match="spending limit"):
        fresh_run.run_all(tmp_path, {"mockllm/model": m})
