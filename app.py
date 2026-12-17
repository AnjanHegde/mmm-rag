"""Streamlit chat app for the MMM assistant, one brand at a time.

Run:  streamlit run app.py
The sidebar lists every folder under brands/; MMM_BRAND picks the one shown first.
"""

from __future__ import annotations

import os

import streamlit as st

from mmm_rag.brand import BRAND_ENV, get_brand, list_brands
from mmm_rag.ui import body_text, chart_figure, escape_markdown, example_groups, latest_run_summary, \
    page_css, source_lines, trace_rows, welcome_examples

# Plotly's toolbar only while the pointer is over a chart
CHART_CONFIG = {"displayModeBar": "hover", "displaylogo": False}

BRANDS = list_brands()
if "brand" not in st.session_state:
    st.session_state.brand = os.environ.get(BRAND_ENV) if os.environ.get(BRAND_ENV) in BRANDS else BRANDS[0]
brand = get_brand(st.session_state.brand)
cfg = brand.config
icon = cfg.get("icon", "📊")

st.set_page_config(page_title=f"{cfg['brand']} MMM assistant", page_icon=icon, layout="centered")


def create_agent(brand):
    from dotenv import load_dotenv

    load_dotenv()
    if not os.environ.get("GEMINI_API_KEY"):
        return None
    from mmm_rag.agent.gemini import GeminiLLM
    from mmm_rag.agent.graph import MMMAgent
    from mmm_rag.tools.registry import default_registry

    return MMMAgent(GeminiLLM(), default_registry(brand), brand.config)


def show_answer(answer, turn: int) -> None:
    if answer.verified:
        st.badge("Verified", icon=":material/check:", color="green", help="Every number checked against the data")
    else:
        st.badge("Check numbers", icon=":material/warning:", color="orange")
        st.caption(f"Could not be matched to the data: {', '.join(answer.unsupported)}")
    st.markdown(escape_markdown(body_text(answer)))
    for i, chart in enumerate(answer.charts):
        st.plotly_chart(chart_figure(chart, cfg), width="stretch", key=f"chart-{turn}-{i}",
                        config=CHART_CONFIG)
    sources = source_lines(answer)
    if sources:
        with st.expander(f"Sources ({len(sources)})"):
            for line in sources:
                st.markdown(f"- {escape_markdown(line)}")
    rows = trace_rows(answer)
    if rows:
        with st.expander(f"Tool trace ({len(rows)} calls)"):
            st.dataframe(rows, hide_index=True, width="stretch")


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

st.html(page_css(cfg))

with st.sidebar:
    st.button("New conversation", icon=":material/add:", width="stretch", on_click=start_new_conversation)
    if len(BRANDS) > 1:
        st.selectbox("Brand", BRANDS, key="brand", on_change=start_new_conversation,
                     format_func=lambda s: f"{get_brand(s).config.get('icon', '📊')} {get_brand(s).config['brand']}")
    with st.container(key="try"):
        for group, items in example_groups(cfg).items():
            st.markdown(f"#### {group}")
            for label, suggestion in items:
                if st.button(suggestion, key=f"ex-{label}", type="tertiary", width="stretch", wrap=True):
                    st.session_state.pending = suggestion
    st.divider()
    with st.expander("About this assistant", icon=":material/info:"):
        st.caption(f"{cfg['category']}, {cfg['country']}. Answers come from the brand's MMM results and "
                   "documents; every number is checked against the data. All data is synthetic.")
        if agent is not None:
            st.caption(f"Model: `{agent.model_name}`")
        summary = latest_run_summary(brand.runs_dir)
        if summary:
            st.metric("Evaluation pass rate", f"{summary['pass_rate']:.0%}",
                      help=f"{summary['n']} golden questions, run {summary['timestamp']} with {summary['model']}")

st.title(f"{icon} {cfg['brand']} MMM assistant")
st.caption(f"{cfg['category']} · {cfg['country']} · synthetic data")

if agent is None:
    st.error("No Gemini API key found. Copy `.env.example` to `.env`, add your key from "
             "https://aistudio.google.com, then restart the app.")
    st.stop()

question = st.chat_input("Ask a question, e.g. Which channel has the best ROI?") or st.session_state.pop("pending", None)

if not st.session_state.history and not question:
    # One container, so the first question replaces the whole welcome block at once
    with st.container(key="welcome"):
        st.markdown("#### What would you like to know?")
        st.markdown("Ask about ROI, budget what-ifs, the methodology, or ask for a chart. "
                    "Every number in an answer is checked against the model's data.")
        cards = welcome_examples(cfg)
        cols = st.columns(2)
        for i, (label, suggestion, card_icon) in enumerate(cards):
            if cols[i % 2].button(suggestion, key=f"welcome-{label}", icon=card_icon, width="stretch",
                                 wrap=True):
                st.session_state.pending = suggestion
                st.rerun()

for n, turn in enumerate(st.session_state.history):
    with st.chat_message("user"):
        st.markdown(escape_markdown(turn["question"]))
    with st.chat_message("assistant"):
        show_answer(turn["answer"], n)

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
            show_answer(answer, len(st.session_state.history))
            st.session_state.history.append({"question": question, "answer": answer})

