from pathlib import Path

from streamlit.testing.v1 import AppTest

from mmm_rag.agent.graph import AgentAnswer, Source
from mmm_rag.tools.base import Citation
from mmm_rag.brand import get_brand, list_brands
from mmm_rag.ui import DEFAULT_EXAMPLES, axis_title, body_text, chart_colors, chart_figure, escape_markdown, \
    example_groups, examples, latest_run_summary, page_css, source_lines, trace_rows, welcome_examples

APP = str(Path(__file__).resolve().parents[1] / "app.py")


CHART = {"type": "bar", "title": "ROI by channel", "x": "channel", "y": "roi", "series": None,
         "columns": ["channel", "roi"], "rows": [["Search", 3.5], ["TV", 1.8]], "y_label": "roi",
         "x_label": "channel", "source": 1}


def make_answer(question, verified=True, charts=()):
    text = "TV ROI is 1.80 [1]." if verified else "⚠ Some numbers in this answer could not be matched to the " \
        "data and may be wrong: 9.99.\n\nTV ROI is 9.99 [1]."
    sources = [Source(1, "query_mmm_data", [Citation("duckdb", "SELECT roi FROM v_channel_roi")], True)]
    log = [{"tool": "query_mmm_data", "args": {"sql": "SELECT roi FROM v_channel_roi"}, "ok": True, "source": 1}]
    return AgentAnswer(question, text, sources, log, verified, [] if verified else ["9.99"], charts=list(charts))


class FakeAgent:
    model_name = "fake-model"

    def __init__(self, verified=True, charts=()):
        self.verified, self.charts, self.asked, self.resets = verified, charts, [], 0

    def ask(self, question):
        self.asked.append(question)
        return make_answer(question, self.verified, self.charts)

    def reset(self):
        self.resets += 1


EXAMPLES = examples(get_brand("brewbloom").config)


def run_app(agent, **others):
    """Runs the app on Brewbloom (MMM_BRAND, from conftest) with fake agents for it and any other brands."""
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["agents"] = {"brewbloom": agent, **others}
    return at.run()


def test_app_answers_a_typed_question():
    agent = FakeAgent()
    at = run_app(agent)
    at.chat_input[0].set_value("What is TV's ROI?").run()
    assert agent.asked == ["What is TV's ROI?"]
    assert any("TV ROI is 1.80" in m.value for m in at.markdown)
    assert any("green-badge" in m.value and "Verified" in m.value for m in at.chat_message[1].markdown)
    assert not at.exception


def test_example_button_asks_its_question():
    agent = FakeAgent()
    at = run_app(agent)
    at.button(key=f"ex-{EXAMPLES[2][0]}").click().run()
    assert agent.asked == [EXAMPLES[2][1]]


def test_unverified_answer_is_flagged():
    at = run_app(FakeAgent(verified=False))
    at.chat_input[0].set_value("q").run()
    answer = at.chat_message[1]
    assert any("orange-badge" in m.value and "Check numbers" in m.value for m in answer.markdown)
    assert any("9.99" in c.value for c in answer.caption)


def test_new_conversation_clears_history():
    agent = FakeAgent()
    at = run_app(agent)
    at.chat_input[0].set_value("q").run()
    assert at.sidebar.button[0].label == "New conversation"
    at.sidebar.button[0].click().run()
    assert at.session_state["history"] == [] and agent.resets == 1


def test_missing_key_shows_setup_message():
    at = run_app(None)
    assert at.error and "GEMINI_API_KEY" not in at.error[0].value and ".env" in at.error[0].value


def test_helpers():
    a = make_answer("q", verified=False)
    assert body_text(a) == "TV ROI is 9.99 [1]."
    assert source_lines(a) == ["[1] SQL: SELECT roi FROM v_channel_roi"]
    assert trace_rows(a)[0]["status"] == "ok"
    assert escape_markdown("$5") == r"\$5"


def test_latest_run_summary(tmp_path):
    assert latest_run_summary(tmp_path) is None
    (tmp_path / "20260101-000000.json").write_text(
        '{"timestamp": "20260101-000000", "model": "m", "summary": {"n": 39, "pass_rate": 0.9}}')
    assert latest_run_summary(tmp_path)["pass_rate"] == 0.9


def test_switching_brand_starts_a_new_conversation_with_that_brands_agent():
    brew, frost = FakeAgent(), FakeAgent()
    at = run_app(brew, frostleaf=frost)
    assert at.title[0].value == "☕ Brewbloom MMM assistant"
    at.chat_input[0].set_value("q1").run()
    at.selectbox(key="brand").set_value("frostleaf").run()
    assert at.title[0].value.endswith("Frostleaf MMM assistant")
    assert at.session_state["history"] == [] and brew.resets == 1
    at.chat_input[0].set_value("q2").run()
    assert brew.asked == ["q1"] and frost.asked == ["q2"]
    assert any("Influencer" in b.label for b in at.button)


def test_examples_come_from_the_brand():
    assert examples({"examples": [{"label": "A", "question": "Why?"}]}) == [("A", "Why?")]
    assert examples({}) == DEFAULT_EXAMPLES


def test_chart_is_drawn_inside_the_answer_and_stays_there():
    at = run_app(FakeAgent(charts=[CHART]))
    assert not at.get("plotly_chart")
    at.chat_input[0].set_value("Plot ROI by channel").run()
    assert not at.exception
    assert len(at.chat_message[1].get("plotly_chart")) == 1
    at.chat_input[0].set_value("Plot it again").run()
    assert not at.exception and len(at.get("plotly_chart")) == 2
    assert len(at.chat_message[1].get("plotly_chart")) == 1 and len(at.chat_message[3].get("plotly_chart")) == 1


def test_every_brand_offers_chart_examples():
    for slug in list_brands():
        assert any(label.startswith("Chart") for label, _ in examples(get_brand(slug).config))
        assert set(example_groups(get_brand(slug).config)) == {"Ask", "Plan", "Charts"}


def test_examples_are_grouped_in_order():
    groups = example_groups({"examples": [{"label": "C", "question": "Plot?", "group": "Charts"},
                                          {"label": "A", "question": "Why?"}]})
    assert list(groups) == ["Ask", "Charts"] and groups["Ask"] == [("A", "Why?")]
    assert list(example_groups({})) == ["Ask", "Plan", "Charts"]
    assert [label for label, _, _ in welcome_examples({})] == ["Lookup", "Explanation", "Budget", "Chart"]


def test_welcome_cards_show_until_the_first_question():
    agent = FakeAgent()
    at = run_app(agent)
    cards = [b for b in at.button if (b.key or "").startswith("welcome-")]
    assert len(cards) == 6
    cards[0].click().run()
    assert agent.asked == [cards[0].label] and not any((b.key or "").startswith("welcome-") for b in at.button)


def test_axis_titles_are_plain_words():
    assert axis_title("channel_label") == "Channel" and axis_title("roi") == "ROI"
    assert axis_title("spend (INR lakh)") == "Spend (INR lakh)" and axis_title("spend_multiplier") == "Spend multiplier"


def test_page_css_uses_brand_accent_and_hides_deploy():
    css = page_css(get_brand("frostleaf").config)
    assert "#3FA7A0" in css and "stAppDeployButton" in css


def test_chart_figure_uses_brand_colours_and_row_order():
    cfg = get_brand("frostleaf").config
    grouped = {**CHART, "type": "grouped_bar", "series": "market", "columns": ["channel", "market", "roi"],
               "rows": [["TV", "West", 1.8], ["TV", "South", 1.4], ["Search", "West", 2.6], ["Search", "South", 2.9]]}
    fig = chart_figure(grouped, cfg)
    assert [d.name for d in fig.data] == ["West", "South"] and fig.layout.barmode == "group"
    assert fig.data[0].marker.color == chart_colors(cfg)[0] == "#3FA7A0"
    assert list(fig.data[0].x) == ["TV", "Search"]
    assert chart_figure({**CHART, "type": "stacked_bar", "series": "market", **{k: grouped[k] for k in ("columns", "rows")}},
                        cfg).layout.barmode == "relative"
    assert chart_figure({**CHART, "type": "line"}, cfg).data[0].mode == "lines+markers"
    assert chart_figure(CHART, cfg).data[0].texttemplate == "%{y:.2f}"
    assert chart_figure(CHART, cfg).layout.yaxis.title.text == "ROI"
