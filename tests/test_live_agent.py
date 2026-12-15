"""Live smoke test against Gemini. Runs only when GEMINI_API_KEY is set."""

import os

import pytest
from dotenv import load_dotenv

load_dotenv()
pytestmark = pytest.mark.skipif(not os.environ.get("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set")


def test_live_agent_answers_tv_roi_with_a_source():
    from mmm_rag.agent.gemini import GeminiLLM
    from mmm_rag.agent.graph import MMMAgent
    from mmm_rag.tools.registry import default_registry

    answer = MMMAgent(GeminiLLM(), default_registry()).ask("What is TV's ROI over the full period?")
    assert "1.8" in answer.text
    assert answer.verified
    assert any(t["tool"] == "query_mmm_data" for t in answer.tool_calls)
