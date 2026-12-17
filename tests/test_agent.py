import pytest

from mmm_rag.agent.graph import MAX_TOOL_CALLS, MMMAgent, build_graph
from mmm_rag.agent.llm import LLMTurn, ScriptedLLM, ToolCall
from mmm_rag.agent.prompts import EMPTY_REPLY_RETRY, TOOL_LIMIT_NOTE
from mmm_rag.ingest.documents import load_chunks
from mmm_rag.ingest.structured import build_database
from mmm_rag.retrieval.embedders import HashingEmbedder
from mmm_rag.retrieval.retriever import Retriever
from mmm_rag.tools.registry import ToolRegistry

TV_SQL = "SELECT channel, roi FROM v_channel_roi WHERE channel = 'tv'"


@pytest.fixture(scope="module")
def registry(tmp_path_factory):
    db = build_database(db_path=tmp_path_factory.mktemp("db") / "mmm.duckdb")
    return ToolRegistry(Retriever(load_chunks(), HashingEmbedder()), db)


def call(name, args, i=0):
    return LLMTurn(tool_calls=[ToolCall(f"c{i}", name, args)])


def sql(query=TV_SQL, i=0):
    return call("query_mmm_data", {"sql": query}, i)


def text(t):
    return LLMTurn(text=t)


def test_tool_then_answer_is_verified_and_cited(registry):
    agent = MMMAgent(ScriptedLLM([sql(), text("TV ROI is 1.80 [1].")]), registry)
    a = agent.ask("What is TV's ROI?")
    assert a.verified and a.text == "TV ROI is 1.80 [1]."
    rendered = a.render()
    assert "Sources:\n[1] SQL: SELECT channel, roi FROM v_channel_roi" in rendered


def test_invented_number_triggers_one_retry(registry):
    llm = ScriptedLLM([sql(), text("TV ROI is 2.40 [1]."), text("TV ROI is 1.80 [1].")])
    a = MMMAgent(llm, registry).ask("What is TV's ROI?")
    assert a.verified and "1.80" in a.text
    retry_message = llm.calls[2]["messages"][-1]
    assert retry_message["role"] == "user" and "2.40" in retry_message["text"]


def test_unfixed_number_is_flagged_not_hidden(registry):
    llm = ScriptedLLM([sql(), text("TV ROI is 2.40 [1]."), text("TV ROI is still 2.40 [1].")])
    a = MMMAgent(llm, registry).ask("What is TV's ROI?")
    assert not a.verified and a.unsupported == ["2.40"]
    assert a.text.startswith("⚠") and "2.40" in a.text


def test_retry_may_call_tools_again(registry):
    llm = ScriptedLLM([text("TV ROI is 2.40."), sql(i=1), text("TV ROI is 1.80 [1].")])
    a = MMMAgent(llm, registry).ask("What is TV's ROI?")
    assert a.verified and len(a.tool_calls) == 1


def test_tool_call_budget_is_enforced(registry):
    script = [sql(i=i) for i in range(MAX_TOOL_CALLS)] + [text("TV ROI is 1.80 [1].")]
    llm = ScriptedLLM(script)
    a = MMMAgent(llm, registry).ask("What is TV's ROI?")
    assert len(a.tool_calls) == MAX_TOOL_CALLS
    last = llm.calls[-1]
    assert last["allow_tools"] is False and last["messages"][-1]["text"] == TOOL_LIMIT_NOTE


def test_empty_reply_at_tool_limit_gets_one_retry(registry):
    script = [sql(i=i) for i in range(MAX_TOOL_CALLS)] + [LLMTurn(stop_reason="STOP"), text("TV ROI is 1.80 [1].")]
    llm = ScriptedLLM(script)
    a = MMMAgent(llm, registry).ask("What is TV's ROI?")
    assert a.verified and a.text == "TV ROI is 1.80 [1]."
    assert a.empty_replies == ["STOP"]
    last = llm.calls[-1]
    assert last["allow_tools"] is False and last["messages"][-1]["text"] == EMPTY_REPLY_RETRY
    assert not any(m["role"] == "assistant" and not m["turn"].text and not m["turn"].tool_calls
                   for m in last["messages"])


def test_empty_reply_before_any_tool_gets_a_retry_without_tools(registry):
    llm = ScriptedLLM([LLMTurn(), text("I can only help with the Brewbloom MMM.")])
    a = MMMAgent(llm, registry).ask("hi")
    assert a.text == "I can only help with the Brewbloom MMM." and a.empty_replies == ["unknown"]
    assert llm.calls[1]["allow_tools"] is False


def test_repeated_empty_reply_ends_with_fallback(registry):
    llm = ScriptedLLM([sql(), LLMTurn(stop_reason="STOP"), LLMTurn(stop_reason="MALFORMED_FUNCTION_CALL")])
    a = MMMAgent(llm, registry).ask("What is TV's ROI?")
    assert a.text == "I could not produce an answer."
    assert a.empty_replies == ["STOP", "MALFORMED_FUNCTION_CALL"]
    assert len(llm.calls) == 3


def test_parallel_calls_beyond_budget_are_not_run(registry):
    many = LLMTurn(tool_calls=[ToolCall(f"c{i}", "query_mmm_data", {"sql": TV_SQL}) for i in range(8)])
    llm = ScriptedLLM([many, text("TV ROI is 1.80 [1].")])
    a = MMMAgent(llm, registry).ask("What is TV's ROI?")
    assert len(a.tool_calls) == MAX_TOOL_CALLS
    tool_msgs = [m for m in llm.calls[-1]["messages"] if m["role"] == "tool"]
    assert len(tool_msgs) == 8 and "limit" in tool_msgs[-1]["content"]


def test_tool_error_is_shown_to_model_and_it_recovers(registry):
    bad = sql("SELECT roi_2025 FROM v_channel_roi", i=0)
    good = sql(i=1)
    llm = ScriptedLLM([bad, good, text("TV ROI is 1.80 [2].")])
    a = MMMAgent(llm, registry).ask("What is TV's ROI?")
    error_msg = [m for m in llm.calls[1]["messages"] if m["role"] == "tool"][0]
    assert "ERROR" in error_msg["content"] and "roi_2025" in error_msg["content"]
    assert a.verified and [t["ok"] for t in a.tool_calls] == [False, True]
    assert "[2] SQL" in a.render() and "[1]" not in a.render().split("Sources:")[1]


def test_simulator_refusal_reaches_the_model(registry):
    llm = ScriptedLLM([call("simulate_spend", {"changes": [{"channel": "search", "change_pct": 100}]}),
                       text("The model cannot simulate doubling Search; the largest change it supports is +50%.")])
    a = MMMAgent(llm, registry).ask("What if we double Search?")
    tool_msg = [m for m in llm.calls[1]["messages"] if m["role"] == "tool"][0]
    assert "trusted range" in tool_msg["content"]
    assert a.verified


def test_numbers_from_the_question_count_as_evidence(registry):
    llm = ScriptedLLM([text("I can simulate a 20% increase if you confirm the channel.")])
    a = MMMAgent(llm, registry).ask("What happens if we raise spend by 20%?")
    assert a.verified


def test_off_topic_answer_has_no_sources(registry):
    llm = ScriptedLLM([text("I can only help with questions about the Brewbloom MMM.")])
    a = MMMAgent(llm, registry).ask("What's the weather in Bengaluru?")
    assert a.verified and a.sources == [] and "Sources" not in a.render()


def test_follow_up_sees_previous_turn(registry):
    llm = ScriptedLLM([sql(), text("TV ROI is 1.80 [1]."),
                       sql("SELECT roi FROM v_roi_by_market WHERE channel = 'tv' AND market = 'East'", i=1),
                       text("In East it is 2.92 [1].")])
    agent = MMMAgent(llm, registry)
    agent.ask("What is TV's ROI?")
    a = agent.ask("And in East?")
    first_messages = llm.calls[2]["messages"]
    assert first_messages[0]["text"] == "What is TV's ROI?"
    assert first_messages[1]["turn"].text == "TV ROI is 1.80 [1]."
    assert a.verified and a.sources[0].number == 1


def test_reset_clears_history(registry):
    llm = ScriptedLLM([text("I can only help with the Brewbloom MMM."), text("Hello.")])
    agent = MMMAgent(llm, registry)
    agent.ask("hi")
    agent.reset()
    agent.ask("hi again")
    assert len(llm.calls[1]["messages"]) == 1


def test_doc_search_sources_render_with_location(registry):
    llm = ScriptedLLM([call("search_docs", {"query": "Should we cut Print?", "doc_type": "caveats_faq"}),
                       text("Print's extra spend does not pay back [1].")])
    a = MMMAgent(llm, registry).ask("Should we cut Print?")
    assert "caveats_faq.md" in a.render()


def test_system_prompt_names_the_brand_and_rules(registry):
    llm = ScriptedLLM([text("Hello.")])
    MMMAgent(llm, registry).ask("hi")
    system = llm.calls[0]["system"]
    assert "Brewbloom" in system and "brewbloom_v1" in system and "Source [n]" in system


def test_system_prompt_uses_the_brands_currency_and_range():
    from mmm_rag.agent.graph import system_prompt
    from mmm_rag.data.generate import load_config
    cfg = load_config()
    cfg.update(brand="Other", currency_unit="USD thousand", currency_symbol="$", trusted_spend_range=[0.7, 1.3])
    text = system_prompt(cfg)
    assert "Money is in USD thousand; write it as $1,234 thousand." in text
    assert "within -30% to +30% per channel" in text
    assert "₹" not in text and "lakh" not in text and "Other MMM" in text


def test_graph_has_expected_nodes(registry):
    graph = build_graph(ScriptedLLM([]), registry)
    assert {"agent", "tools", "verify"} <= set(graph.get_graph().nodes)


def test_chart_reaches_the_answer_with_its_source(registry):
    plot = call("plot_data", {"sql": "SELECT channel, roi FROM v_channel_roi ORDER BY roi DESC",
                              "chart_type": "bar", "x": "channel", "y": "roi", "title": "ROI by channel"})
    a = MMMAgent(ScriptedLLM([plot, text("Search has the highest ROI, 3.50 [1].")]), registry).ask("Plot ROI")
    assert a.verified and len(a.charts) == 1
    assert a.charts[0]["title"] == "ROI by channel" and a.charts[0]["source"] == 1


def test_failed_chart_is_not_shown(registry):
    plot = call("plot_data", {"sql": "SELECT channel, roi FROM channel_summary WHERE period = 'FULL'",
                              "chart_type": "bar", "x": "channel", "y": "roi", "title": "ROI"})
    a = MMMAgent(ScriptedLLM([plot, text("I could not draw the chart.")]), registry).ask("Plot ROI")
    assert a.charts == [] and a.tool_calls[0]["ok"] is False
