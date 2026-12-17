"""LangGraph agent: plan with tools, verify numbers, answer with sources.

    agent ──(tool calls)──▶ tools ──▶ agent
      │
      └──(text)──▶ verify ──(unsupported numbers, first time)──▶ agent
                      │
                      └──▶ answer ──▶ END
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TypedDict

from langgraph.graph import END, StateGraph

from mmm_rag.agent.grounding import unsupported_numbers
from mmm_rag.agent.llm import LLM, LLMTurn
from mmm_rag.agent.prompts import (EMPTY_REPLY_RETRY, GROUNDING_RETRY, SYSTEM_PROMPT, TOOL_LIMIT_NOTE,
                                   UNVERIFIED_WARNING)
from mmm_rag.data.generate import load_config
from mmm_rag.tools.base import Citation
from mmm_rag.tools.registry import ToolRegistry

MAX_TOOL_CALLS = 6
MAX_GROUNDING_RETRIES = 1
MAX_EMPTY_RETRIES = 1
MAX_HISTORY_TURNS = 3
CITE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


@dataclass
class Source:
    number: int
    tool: str
    citations: list[Citation]
    ok: bool

    def describe(self) -> str:
        if not self.citations:
            return f"{self.tool} (no result)"
        c = self.citations[0]
        if c.source == "duckdb":
            return f"SQL: {' '.join(c.locator.split())}"
        if c.source == "simulator":
            return f"Simulation: {c.locator}"
        return "; ".join(f"{x.source}, {x.locator}" for x in self.citations)


@dataclass
class AgentAnswer:
    question: str
    text: str
    sources: list[Source]
    tool_calls: list[dict] = field(default_factory=list)
    verified: bool = True
    unsupported: list[str] = field(default_factory=list)
    empty_replies: list[str] = field(default_factory=list)   # stop reason of each empty model reply
    charts: list[dict] = field(default_factory=list)          # charts drawn by plot_data, with their source number

    def shown_sources(self) -> list[Source]:
        """Sources cited in the text; if none are cited, every successful source."""
        cited = {int(n) for group in CITE.findall(self.text) for n in group.split(",")}
        return [s for s in self.sources if s.number in cited] or [s for s in self.sources if s.ok]

    def render(self) -> str:
        shown = self.shown_sources()
        out = self.text
        if shown:
            out += "\n\nSources:\n" + "\n".join(f"[{s.number}] {s.describe()}" for s in shown)
        return out


class AgentState(TypedDict):
    question: str
    messages: list[dict]
    evidence: list[str]
    sources: list[Source]
    tool_log: list[dict]
    tool_calls_made: int
    grounding_retries: int
    empty_replies: list[str]
    charts: list[dict]
    draft: str
    unsupported: list[str]


def system_prompt(cfg: dict) -> str:
    period = f"the {cfg['calendar']['n_weeks']} weeks starting {cfg['calendar']['start_date']}"
    low, high = cfg["trusted_spend_range"]
    spend_range = f"{round((low - 1) * 100):+d}% to {round((high - 1) * 100):+d}%"
    unit_words = cfg["currency_unit"].split()   # "INR lakh": the code, then the scale word if any
    money_example = f"{cfg['currency_symbol']}1,234" + "".join(f" {w}" for w in unit_words[1:])
    return SYSTEM_PROMPT.format(brand=cfg["brand"], model_version=cfg["model_version"], category=cfg["category"],
                                country=cfg["country"], period=period, spend_range=spend_range,
                                currency_unit=cfg["currency_unit"], money_example=money_example)


def build_graph(llm: LLM, registry: ToolRegistry, cfg: dict | None = None):
    cfg = cfg or load_config()
    system = system_prompt(cfg)
    specs = registry.specs()

    def agent(state: AgentState) -> dict:
        budget_left = state["tool_calls_made"] < MAX_TOOL_CALLS
        messages = list(state["messages"])
        if not budget_left and messages[-1]["role"] == "tool":
            messages.append({"role": "user", "text": TOOL_LIMIT_NOTE})
        answer_now = messages[-1]["role"] == "user" and messages[-1]["text"] == EMPTY_REPLY_RETRY
        allow_tools = budget_left and not answer_now
        turn = llm.generate(system, messages, specs, allow_tools=allow_tools)
        if not allow_tools:
            turn = LLMTurn(text=turn.text, tool_calls=[], raw=turn.raw if not turn.tool_calls else None,
                           stop_reason=turn.stop_reason)
        if not turn.text and not turn.tool_calls:
            # An empty reply is not added to the history; the model is asked once more to answer, with tools off
            empty = state["empty_replies"] + [turn.stop_reason or "unknown"]
            if len(empty) <= MAX_EMPTY_RETRIES:
                messages.append({"role": "user", "text": EMPTY_REPLY_RETRY})
            return {"messages": messages, "draft": "", "empty_replies": empty}
        messages.append({"role": "assistant", "turn": turn})
        return {"messages": messages, "draft": turn.text}

    def route_agent(state: AgentState) -> str:
        last = state["messages"][-1]
        if last["role"] == "user":   # the reply was empty and was not added
            retry = last["text"] == EMPTY_REPLY_RETRY and len(state["empty_replies"]) <= MAX_EMPTY_RETRIES
            return "agent" if retry else "verify"
        return "tools" if last["turn"].tool_calls else "verify"

    def tools(state: AgentState) -> dict:
        messages, evidence = list(state["messages"]), list(state["evidence"])
        sources, log, charts = list(state["sources"]), list(state["tool_log"]), list(state["charts"])
        made = state["tool_calls_made"]
        for call in messages[-1]["turn"].tool_calls:
            if made >= MAX_TOOL_CALLS:
                content = f"ERROR: tool-call limit of {MAX_TOOL_CALLS} reached; this call was not run."
                messages.append({"role": "tool", "call": call, "content": content})
                continue
            result = registry.call(call.name, call.args)
            made += 1
            number = len(sources) + 1
            sources.append(Source(number, call.name, result.citations, result.ok))
            content = f"Source [{number}]\n{result.content}"
            messages.append({"role": "tool", "call": call, "content": content})
            evidence.append(result.content)
            log.append({"tool": call.name, "args": call.args, "ok": result.ok, "source": number})
            if result.chart:
                charts.append({**result.chart, "source": number})
        return {"messages": messages, "evidence": evidence, "sources": sources, "tool_log": log,
                "tool_calls_made": made, "charts": charts}

    def verify(state: AgentState) -> dict:
        # The original question counts as evidence; retry instructions must not, as they quote the bad numbers
        missing = unsupported_numbers(state["draft"], state["evidence"] + [state["question"]])
        update: dict = {"unsupported": missing}
        if missing and state["grounding_retries"] < MAX_GROUNDING_RETRIES:
            messages = list(state["messages"])
            messages.append({"role": "user", "text": GROUNDING_RETRY.format(numbers=", ".join(missing))})
            update.update(messages=messages, grounding_retries=state["grounding_retries"] + 1)
        return update

    def route_verify(state: AgentState) -> str:
        retrying = state["unsupported"] and state["messages"][-1]["role"] == "user"
        return "agent" if retrying else END

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent)
    graph.add_node("tools", tools)
    graph.add_node("verify", verify)
    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", route_agent, {"agent": "agent", "tools": "tools", "verify": "verify"})
    graph.add_edge("tools", "agent")
    graph.add_conditional_edges("verify", route_verify, {"agent": "agent", END: END})
    return graph.compile()


class MMMAgent:
    """Conversational wrapper: keeps recent turns so follow-up questions work."""

    def __init__(self, llm: LLM, registry: ToolRegistry, cfg: dict | None = None):
        self.graph = build_graph(llm, registry, cfg)
        self.model_name = getattr(llm, "name", "")
        self.history: list[tuple[str, str]] = []

    def ask(self, question: str) -> AgentAnswer:
        messages = []
        for q, a in self.history[-MAX_HISTORY_TURNS:]:
            messages += [{"role": "user", "text": q}, {"role": "assistant", "turn": LLMTurn(text=a)}]
        messages.append({"role": "user", "text": question})
        state = self.graph.invoke({
            "question": question, "messages": messages, "evidence": [], "sources": [], "tool_log": [], "tool_calls_made": 0,
            "grounding_retries": 0, "empty_replies": [], "charts": [], "draft": "", "unsupported": [],
        }, {"recursion_limit": 4 * MAX_TOOL_CALLS + 10})
        text = state["draft"] or "I could not produce an answer."
        unsupported = state["unsupported"]
        if unsupported:
            text = UNVERIFIED_WARNING.format(numbers=", ".join(unsupported)) + "\n\n" + text
        answer = AgentAnswer(question, text, state["sources"], state["tool_log"], not unsupported, unsupported,
                             state["empty_replies"], state["charts"])
        self.history.append((question, state["draft"]))
        return answer

    def reset(self) -> None:
        self.history.clear()
