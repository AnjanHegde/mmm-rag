"""Offline tests of the Gemini adapter: message conversion and response parsing, no API calls."""

from types import SimpleNamespace

from google.genai import types

from mmm_rag.agent.gemini import GeminiLLM
from mmm_rag.agent.llm import LLMTurn, ToolCall


def adapter(response=None):
    llm = object.__new__(GeminiLLM)
    llm.name, llm.max_retries = "test-model", 0
    llm.sent = {}

    def generate_content(model, contents, config):
        llm.sent = {"model": model, "contents": contents, "config": config}
        return response

    llm.client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    return llm


def test_parallel_tool_results_are_grouped_into_one_turn():
    raw = types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="a", args={}))])
    calls = [ToolCall("1", "a", {}), ToolCall("2", "b", {})]
    messages = [{"role": "user", "text": "q"}, {"role": "assistant", "turn": LLMTurn(tool_calls=calls, raw=raw)},
                {"role": "tool", "call": calls[0], "content": "r1"},
                {"role": "tool", "call": calls[1], "content": "r2"}]
    contents = adapter()._contents(messages)
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert contents[1] is raw
    assert [p.function_response.name for p in contents[2].parts] == ["a", "b"]


def test_history_text_turns_become_model_content():
    contents = adapter()._contents([{"role": "user", "text": "q"},
                                    {"role": "assistant", "turn": LLMTurn(text="a")},
                                    {"role": "user", "text": "q2"}])
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert contents[1].parts[0].text == "a"


def test_response_parsing_and_config():
    parts = [types.Part(text="thinking", thought=True), types.Part(text="Answer "),
             types.Part(function_call=types.FunctionCall(id="x1", name="query_mmm_data", args={"sql": "SELECT 1"}))]
    response = SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role="model", parts=parts))])
    llm = adapter(response)
    spec = {"name": "query_mmm_data", "description": "d",
            "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}
    turn = llm.generate("system", [{"role": "user", "text": "q"}], [spec])
    assert turn.text == "Answer"
    assert turn.tool_calls[0].name == "query_mmm_data" and turn.tool_calls[0].args == {"sql": "SELECT 1"}
    cfg = llm.sent["config"]
    assert cfg.temperature == 0 and cfg.automatic_function_calling.disable
    assert cfg.tools[0].function_declarations[0].parameters_json_schema == spec["parameters"]
    assert cfg.tool_config is None


def test_tools_can_be_disabled_without_removing_them():
    response = SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role="model",
                                                                                 parts=[types.Part(text="ok")]))])
    llm = adapter(response)
    spec = {"name": "t", "description": "d", "parameters": {"type": "object", "properties": {}}}
    llm.generate("s", [{"role": "user", "text": "q"}], [spec], allow_tools=False)
    assert llm.sent["config"].tool_config.function_calling_config.mode == types.FunctionCallingConfigMode.NONE


def test_empty_response_gives_empty_turn():
    llm = adapter(SimpleNamespace(candidates=[]))
    turn = llm.generate("s", [{"role": "user", "text": "q"}], [])
    assert turn.text == "" and turn.tool_calls == []


def test_finish_reason_is_kept_as_stop_reason():
    thought_only = types.Content(role="model", parts=[types.Part(text="thinking", thought=True)])
    response = SimpleNamespace(candidates=[SimpleNamespace(content=thought_only,
                                                           finish_reason=types.FinishReason.MAX_TOKENS)])
    turn = adapter(response).generate("s", [{"role": "user", "text": "q"}], [])
    assert turn.text == "" and turn.stop_reason == "MAX_TOKENS"


def test_blocked_prompt_is_named_in_stop_reason():
    response = SimpleNamespace(candidates=[],
                               prompt_feedback=SimpleNamespace(block_reason=types.BlockedReason.SAFETY))
    turn = adapter(response).generate("s", [{"role": "user", "text": "q"}], [])
    assert turn.stop_reason == "NO_CANDIDATE:SAFETY"
