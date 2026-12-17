"""Gemini adapter for the provider-neutral LLM interface."""

from __future__ import annotations

import os
import time

from mmm_rag.agent.llm import LLMTurn, ToolCall

DEFAULT_MODEL = "gemini-3.8-flash"


class GeminiLLM:
    def __init__(self, model: str | None = None, api_key: str | None = None, max_retries: int = 3):
        from google import genai

        api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set; add it to the .env file")
        self.name = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
        self.client = genai.Client(api_key=api_key)
        self.max_retries = max_retries

    def _contents(self, messages: list[dict]):
        from google.genai import types

        contents, pending = [], []

        def flush():
            if pending:
                contents.append(types.Content(role="user", parts=list(pending)))
                pending.clear()

        for m in messages:
            if m["role"] == "tool":
                pending.append(types.Part.from_function_response(
                    name=m["call"].name, response={"result": m["content"]}, id=m["call"].id or None))
                continue
            flush()
            if m["role"] == "user":
                contents.append(types.Content(role="user", parts=[types.Part(text=m["text"])]))
            elif m["turn"].raw is not None:
                contents.append(m["turn"].raw)
            else:
                contents.append(types.Content(role="model", parts=[types.Part(text=m["turn"].text)]))
        flush()
        return contents

    def generate(self, system: str, messages: list[dict], tools: list[dict], allow_tools: bool = True) -> LLMTurn:
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            tools=[types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t["name"], description=t["description"],
                                          parameters_json_schema=t["parameters"])
                for t in tools
            ])] if tools else None,
            tool_config=None if allow_tools or not tools else types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="NONE")),
        )
        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.models.generate_content(
                    model=self.name, contents=self._contents(messages), config=config)
                break
            except errors.APIError as e:
                if e.code in (429, 500, 503) and attempt < self.max_retries:
                    time.sleep(5 * 2 ** attempt)
                    continue
                raise

        candidate = response.candidates[0] if response.candidates else None
        content = candidate.content if candidate else None
        parts = content.parts if content and content.parts else []
        text = "".join(p.text for p in parts if p.text and not p.thought)
        calls = [ToolCall(id=p.function_call.id or f"call_{i}", name=p.function_call.name,
                          args=dict(p.function_call.args or {}))
                 for i, p in enumerate(parts) if p.function_call]
        return LLMTurn(text=text.strip(), tool_calls=calls, raw=content, stop_reason=stop_reason(response, candidate))


def stop_reason(response, candidate) -> str:
    """The candidate's finish reason, or the prompt block reason when there is no candidate."""
    if candidate is None:
        feedback = getattr(response, "prompt_feedback", None)
        block = getattr(feedback, "block_reason", None)
        return f"NO_CANDIDATE:{getattr(block, 'name', block)}" if block else "NO_CANDIDATE"
    reason = getattr(candidate, "finish_reason", None)
    return getattr(reason, "name", None) or (str(reason) if reason else "")
