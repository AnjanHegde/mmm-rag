"""Streamlit chat app for the Brewbloom MMM assistant.

Run:  streamlit run app.py
"""

from __future__ import annotations

import os

import streamlit as st

from mmm_rag.ui import EXAMPLES, body_text, escape_markdown, latest_run_summary, source_lines, trace_rows

st.set_page_config(page_title="Brewbloom MMM assistant", page_icon="☕", layout="centered")


def create_agent():
    from dotenv import load_dotenv

    load_dotenv()
    if not os.environ.get("GEMINI_API_KEY"):
        return None
    from mmm_rag.agent.gemini import GeminiLLM
    from mmm_rag.agent.graph import MMMAgent
    from mmm_rag.tools.registry import default_registry

    return MMMAgent(GeminiLLM(), default_registry())


def show_answer(answer) -> None:
    if answer.verified:
        st.caption("✓ Every number checked against the data")
    else:
        st.warning(f"Some numbers could not be matched to the data: {', '.join(answer.unsupported)}")
    st.markdown(escape_markdown(body_text(answer)))
    sources = source_lines(answer)
    if sources:
        with st.expander(f"Sources ({len(sources)})"):
            for line in sources:
                st.markdown(f"- {escape_markdown(line)}")
    rows = trace_rows(answer)
    if rows:
        with st.expander(f"Tool trace ({len(rows)} calls)"):
            st.dataframe(rows, hide_index=True, use_container_width=True)


if "agent" not in st.session_state:
    st.session_state.agent = create_agent()
if "history" not in st.session_state:
    st.session_state.history = []
agent = st.session_state.agent

with st.sidebar:
    st.header("☕ Brewbloom MMM")
    st.caption("Ask about ROI, contributions, budget what-ifs, methodology and caveats. "
               "All data is synthetic.")
    if agent is not None:
        st.caption(f"Model: `{agent.model_name}`")
    summary = latest_run_summary()
    if summary:
        st.metric("Evaluation pass rate", f"{summary['pass_rate']:.0%}",
                  help=f"{summary['n']} golden questions, run {summary['timestamp']} with {summary['model']}")
    st.subheader("Try")
    for label, question in EXAMPLES:
        if st.button(question, key=f"ex-{label}", use_container_width=True):
            st.session_state.pending = question
    if st.button("New conversation", type="primary", use_container_width=True):
        st.session_state.history = []
        if agent is not None:
            agent.reset()

st.title("Brewbloom MMM assistant")

if agent is None:
    st.error("No Gemini API key found. Copy `.env.example` to `.env`, add your key from "
             "https://aistudio.google.com, then restart the app.")
    st.stop()

for turn in st.session_state.history:
    with st.chat_message("user"):
        st.markdown(escape_markdown(turn["question"]))
    with st.chat_message("assistant"):
        show_answer(turn["answer"])

question = st.chat_input("Ask about the Brewbloom MMM") or st.session_state.pop("pending", None)
if question:
    with st.chat_message("user"):
        st.markdown(escape_markdown(question))
    with st.chat_message("assistant"):
        try:
            with st.spinner("Checking the data…"):
                answer = agent.ask(question)
        except Exception as e:
            st.error(f"Something went wrong: {type(e).__name__}: {e}")
        else:
            show_answer(answer)
            st.session_state.history.append({"question": question, "answer": answer})
