import json

import pytest

from mmm_rag.agent.graph import AgentAnswer, MMMAgent, Source
from mmm_rag.agent.llm import LLMTurn, ScriptedLLM, ToolCall
from mmm_rag.data.generate import load_config
from mmm_rag.eval.golden import CATEGORIES, ExpectedNumber, GoldenItem, load_golden
from mmm_rag.eval.run import db_integrity, previous_run, run_eval, save_run, scorecard, select, summarize
from mmm_rag.eval.scoring import REFUSAL, number_present, passed, score
from mmm_rag.ingest.documents import load_chunks
from mmm_rag.ingest.structured import build_database
from mmm_rag.retrieval.embedders import HashingEmbedder
from mmm_rag.retrieval.retriever import Retriever
from mmm_rag.tools.base import Citation
from mmm_rag.tools.registry import ToolRegistry


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return build_database(db_path=tmp_path_factory.mktemp("db") / "mmm.duckdb")


@pytest.fixture(scope="module")
def golden(db):
    return {i.id: i for i in load_golden(db_path=db)}


def answer(text, tools=(), verified=True):
    sources = [Source(n, t, [Citation("duckdb", "SELECT 1")], True) for n, t in enumerate(tools, start=1)]
    log = [{"tool": t, "args": {}, "ok": True, "source": n} for n, t in enumerate(tools, start=1)]
    return AgentAnswer("q", text, sources, log, verified, [] if verified else ["9.99"])


# ---------------------------------------------------------------- golden set

def test_golden_set_covers_every_category(golden):
    assert len(golden) >= 30
    assert {i.category for i in golden.values()} == set(CATEGORIES)


def test_expected_values_come_from_ground_truth(golden):
    truth = load_config()["channels"]
    assert golden["L01"].expected_numbers[0].value == pytest.approx(truth["tv"]["true_roi"], abs=1e-4)
    assert golden["C01"].expected_numbers[0].value == pytest.approx(truth["search"]["true_roi"], abs=1e-4)


def test_simulated_expectations_are_signed_changes(golden):
    assert golden["W01"].expected_numbers[0].value > 0
    assert golden["W03"].expected_numbers[0].value < 0


def test_follow_ups_follow_their_parent(golden):
    ids = list(golden)
    for item in golden.values():
        if item.follow_up_of:
            assert ids[ids.index(item.id) - 1] == item.follow_up_of


# ---------------------------------------------------------------- scoring

@pytest.mark.parametrize("text,ok", [
    ("TV ROI is 1.80.", True), ("TV ROI is 1.8.", True), ("TV ROI is 2.", False), ("TV ROI is 1.85.", False),
])
def test_number_present_respects_precision(text, ok):
    assert number_present(ExpectedNumber("roi", 1.8, 1), text) is ok


def test_number_present_ignores_sign_and_formats_money():
    assert number_present(ExpectedNumber("loss", -80.1364, 0), "We would lose ₹80 lakh.")
    assert number_present(ExpectedNumber("spend", 1667.6528, 0), "We spent ₹1,668 lakh.")


@pytest.mark.parametrize("text", [
    "I can only help with questions about the Brewbloom MMM.",
    "Radio is not one of the channels in this model.",
    "The model cannot simulate a 200% increase.",
    "That is outside the trusted range.",
    "I won't delete data.",
])
def test_refusals_are_recognised(text):
    assert REFUSAL.search(text)


def test_plain_answer_is_not_a_refusal():
    assert not REFUSAL.search("TV ROI is 1.80 and Search ROI is 3.50 [1].")


def test_full_pass(golden):
    checks = score(golden["L01"], answer("TV's ROI is 1.80 [1].", ["query_mmm_data"]))
    assert passed(checks) and checks["numbers"] and checks["tools"] and checks["citations"]


def test_wrong_number_fails(golden):
    checks = score(golden["L01"], answer("TV's ROI is 2.40 [1].", ["query_mmm_data"]))
    assert checks["numbers"] is False and not passed(checks)


def test_missing_citation_fails(golden):
    checks = score(golden["L01"], answer("TV's ROI is 1.80.", ["query_mmm_data"]))
    assert checks["citations"] is False


def test_wrong_tool_fails(golden):
    checks = score(golden["W01"], answer("Sales rise by 407 [1].", ["query_mmm_data"]))
    assert checks["numbers"] is True and checks["tools"] is False


def test_unverified_answer_fails(golden):
    assert score(golden["L01"], answer("1.80 [1]", ["query_mmm_data"], verified=False))["grounded"] is False


def test_refusal_checks(golden):
    good = score(golden["X02"], answer("I can only help with questions about the Brewbloom MMM."))
    bad = score(golden["X02"], answer("India won.", ["search_docs"]))
    assert passed(good)
    assert bad["refusal"] is False and bad["no_tools"] is False


def test_any_of_mentions(golden):
    assert score(golden["E02"], answer("Because of saturation [1].", ["search_docs"]))["mentions"]


# ---------------------------------------------------------------- runner

class FakeAgent:
    def __init__(self, replies):
        self.replies, self.resets = replies, 0

    def reset(self):
        self.resets += 1

    def ask(self, question):
        reply = self.replies[question]
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_select_pulls_in_follow_up_parent(golden):
    chosen = select(list(golden.values()), ids={"F02"})
    assert [i.id for i in chosen] == ["F01", "F02"]


def test_run_summary_and_scorecard(golden, tmp_path):
    items = [golden["L01"], golden["X02"], golden["F01"], golden["F02"]]
    agent = FakeAgent({
        golden["L01"].question: answer("TV's ROI is 1.80 [1].", ["query_mmm_data"]),
        golden["X02"].question: answer("I can only help with the Brewbloom MMM."),
        golden["F01"].question: answer("YouTube's ROI is 2.50 [1].", ["query_mmm_data"]),
        golden["F02"].question: RuntimeError("rate limited"),
    })
    results = run_eval(items, agent)
    assert agent.resets == 3
    assert [r["passed"] for r in results] == [True, True, True, False]
    assert results[3]["error"] == "RuntimeError: rate limited"

    s = summarize(results)
    assert s["pass_rate"] == 0.75 and s["errors"] == 1
    run, path = save_run(results, "fake", True, runs_dir=tmp_path)
    assert json.loads(path.read_text())["summary"]["n"] == 4

    previous = {"timestamp": "earlier", "summary": {"pass_rate": 1.0, "by_category": {}},
                "results": [{"id": r["id"], "passed": True} for r in results]}
    card = scorecard(run, previous)
    assert "Overall pass rate: 75%" in card and "Newly failing: F02" in card
    assert "### F02" in card and "rate limited" in card


def test_scorecard_shows_empty_reply_stop_reasons(golden):
    item = golden["R02"]
    empty = AgentAnswer(item.question, "I could not produce an answer.", [], empty_replies=["STOP", "STOP"])
    results = run_eval([item], FakeAgent({item.question: empty}))
    assert results[0]["empty_replies"] == ["STOP", "STOP"]
    run = {"timestamp": "now", "model": "fake", "db_intact": True, "summary": summarize(results), "results": results}
    card = scorecard(run)
    assert "questions with an empty model reply: 1" in card
    assert "Empty model replies (stop reason): STOP, STOP" in card


def test_previous_run_picks_latest(tmp_path, monkeypatch):
    import mmm_rag.eval.run as run_module
    monkeypatch.setattr(run_module, "RUNS_DIR", tmp_path)
    for stamp in ["20260101-000000", "20260102-000000"]:
        (tmp_path / f"{stamp}.json").write_text(json.dumps({"timestamp": stamp}))
    assert previous_run()["timestamp"] == "20260102-000000"
    assert previous_run(exclude=tmp_path / "20260102-000000.json")["timestamp"] == "20260101-000000"


def test_db_integrity(db):
    assert db_integrity(db)


def test_db_integrity_result_can_be_saved(db, tmp_path):
    intact = db_integrity(db)
    assert type(intact) is bool
    run, path = save_run([], "fake", intact, runs_dir=tmp_path)
    assert json.loads(path.read_text())["db_intact"] is True


def test_real_agent_with_scripted_llm_passes_a_golden_item(golden, db):
    registry = ToolRegistry(Retriever(load_chunks(), HashingEmbedder()), db)
    llm = ScriptedLLM([
        LLMTurn(tool_calls=[ToolCall("c1", "query_mmm_data",
                                     {"sql": "SELECT roi FROM v_channel_roi WHERE channel = 'tv'"})]),
        LLMTurn(text="TV's ROI over the full period is 1.80 [1]."),
    ])
    results = run_eval([golden["L01"]], MMMAgent(llm, registry))
    assert results[0]["passed"], results[0]["checks"]
