"""Streamlit chat app for the MMM assistant, one brand at a time.

Run:  streamlit run app.py
The sidebar lists every folder under brands/; MMM_BRAND picks the one shown first.
"""

from __future__ import annotations

import os

import streamlit as st

from mmm_rag.brand import BRAND_ENV, get_brand, list_brands
from mmm_rag.ui import body_text, chart_figure, escape_markdown, examples, latest_run_summary, source_lines, \
    trace_rows

BRANDS = list_brands()
if "brand" not in st.session_state:
    st.session_state.brand = os.environ.get(BRAND_ENV) if os.environ.get(BRAND_ENV) in BRANDS else BRANDS[0]
brand = get_brand(st.session_state.brand)
cfg = brand.config
icon = cfg.get("icon", "📊")

st.set_page_config(page_title=f"{cfg['brand']} MMM assistant", page_icon=icon, layout="wide")


def create_agent(brand):
    from dotenv import load_dotenv

    load_dotenv()
    if not os.environ.get("GEMINI_API_KEY"):
        return None
    from mmm_rag.agent.gemini import GeminiLLM
    from mmm_rag.agent.graph import MMMAgent
    from mmm_rag.tools.registry import default_registry

    return MMMAgent(GeminiLLM(), default_registry(brand), brand.config)


def show_answer(answer) -> None:
    if answer.verified:
        st.caption("✓ Every number checked against the data")
    else:
        st.warning(f"Some numbers could not be matched to the data: {', '.join(answer.unsupported)}")
    st.markdown(escape_markdown(body_text(answer)))
    for chart in answer.charts:
        st.caption(f"📊 {chart['title']}: shown in the chart panel")
    sources = source_lines(answer)
    if sources:
        with st.expander(f"Sources ({len(sources)})"):
            for line in sources:
                st.markdown(f"- {escape_markdown(line)}")
    rows = trace_rows(answer)
    if rows:
        with st.expander(f"Tool trace ({len(rows)} calls)"):
            st.dataframe(rows, hide_index=True, use_container_width=True)


def start_new_conversation() -> None:
    """Clears the chat; also runs when the brand changes, since a conversation is about one brand."""
    st.session_state.history = []
    st.session_state.pop("pending", None)
    for agent in st.session_state.get("agents", {}).values():
        if agent is not None:
            agent.reset()


# One agent per brand, created the first time the brand is opened and kept for the session
st.session_state.setdefault("agents", {})
st.session_state.setdefault("history", [])
if brand.slug not in st.session_state.agents:
    st.session_state.agents[brand.slug] = create_agent(brand)
agent = st.session_state.agents[brand.slug]

with st.sidebar:
    if len(BRANDS) > 1:
        st.selectbox("Brand", BRANDS, key="brand", on_change=start_new_conversation,
                     format_func=lambda s: f"{get_brand(s).config.get('icon', '📊')} {get_brand(s).config['brand']}")
    st.header(f"{icon} {cfg['brand']} MMM")
    st.caption(f"{cfg['category']}, {cfg['country']}. Ask about ROI, contributions, budget what-ifs, methodology "
               "and caveats. All data is synthetic.")
    if agent is not None:
        st.caption(f"Model: `{agent.model_name}`")
    summary = latest_run_summary(brand.runs_dir)
    if summary:
        st.metric("Evaluation pass rate", f"{summary['pass_rate']:.0%}",
                  help=f"{summary['n']} golden questions, run {summary['timestamp']} with {summary['model']}")
    st.subheader("Try")
    for label, question in examples(cfg):
        if st.button(question, key=f"ex-{label}", use_container_width=True):
            st.session_state.pending = question
    if st.button("New conversation", type="primary", use_container_width=True):
        start_new_conversation()

st.title(f"{cfg['brand']} MMM assistant")

if agent is None:
    st.error("No Gemini API key found. Copy `.env.example` to `.env`, add your key from "
             "https://aistudio.google.com, then restart the app.")
    st.stop()

chat, panel = st.columns([3, 2], gap="large")
question = st.chat_input(f"Ask about the {cfg['brand']} MMM") or st.session_state.pop("pending", None)

with chat:
    for turn in st.session_state.history:
        with st.chat_message("user"):
            st.markdown(escape_markdown(turn["question"]))
        with st.chat_message("assistant"):
            show_answer(turn["answer"])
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

# Charts from this conversation, newest first
with panel:
    st.subheader("Charts")
    drawn = [(turn["question"], chart) for turn in st.session_state.history for chart in turn["answer"].charts]
    if not drawn:
        st.caption("Ask for a chart and it appears here, e.g. “Plot ROI by channel” or "
                   "“Show TV's response curve”.")
    for i, (asked, chart) in enumerate(reversed(drawn)):
        st.plotly_chart(chart_figure(chart, cfg), use_container_width=True, key=f"chart-{len(drawn) - i}")
        st.caption(f"Source [{chart['source']}] · for “{asked}”")
