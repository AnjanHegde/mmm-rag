"""Builds a brand's MMM readout deck with native, data-bearing charts.

Run:  python -m mmm_rag.docs.build_deck
"""

from __future__ import annotations

import math
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

from mmm_rag.brand import Brand, get_brand
from mmm_rag.docs.facts import build_facts, pct, ratio, story_problems


def deck_path(brand: Brand) -> Path:
    return brand.docs_dir / f"{brand.slug}_mmm_readout.pptx"

# Brand colours, set from brand.yaml's deck_colors by _use_colors before each build
DARK = ACCENT = LIGHT = DARK_CARD = ON_DARK = ON_DARK_MUTED = RGBColor(0, 0, 0)
SLATE = RGBColor(0x6B, 0x7A, 0x86)
SAGE = RGBColor(0x4E, 0x7D, 0x5B)
INK = RGBColor(0x2B, 0x2B, 0x2B)
MUTED = RGBColor(0x75, 0x75, 0x75)
GRID = RGBColor(0xDD, 0xDD, 0xDD)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

HEAD_FONT, BODY_FONT = "Cambria", "Calibri"
W, H = Inches(13.333), Inches(7.5)
MARGIN = Inches(0.6)


NUMBER_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}
FRACTIONS = {"a fifth": 1 / 5, "a quarter": 1 / 4, "a third": 1 / 3, "two fifths": 2 / 5, "half": 1 / 2}


def _use_colors(cfg: dict) -> None:
    global DARK, ACCENT, LIGHT, DARK_CARD, ON_DARK, ON_DARK_MUTED
    c = {k: RGBColor.from_string(str(v)) for k, v in cfg["deck_colors"].items() if k != "accent_name"}
    DARK, ACCENT, LIGHT = c["dark"], c["accent"], c["light"]
    DARK_CARD, ON_DARK, ON_DARK_MUTED = c["dark_card"], c["on_dark"], c["on_dark_muted"]


def _market_colors() -> list[RGBColor]:
    return [DARK, ACCENT, SLATE, SAGE]


def _fraction(x: float) -> str:
    """Nearest simple fraction in words: 0.26 -> 'a quarter'."""
    return min(FRACTIONS, key=lambda k: abs(FRACTIONS[k] - x))


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# ---------------------------------------------------------------- primitives

def _text(slide, x, y, w, h, paragraphs, size=16, color=INK, bold=False, font=BODY_FONT,
          align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, space_after=6):
    """Adds a text box; `paragraphs` is a string or a list of strings / (text, opts) tuples."""
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    items = [paragraphs] if isinstance(paragraphs, str) else paragraphs
    for i, item in enumerate(items):
        text, opts = (item, {}) if isinstance(item, str) else item
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = opts.get("align", align)
        p.space_after = Pt(opts.get("space_after", space_after))
        run = p.add_run()
        run.text = text
        f = run.font
        f.name = opts.get("font", font)
        f.size = Pt(opts.get("size", size))
        f.bold = opts.get("bold", bold)
        f.color.rgb = opts.get("color", color)
    return box


def _bullets(slide, x, y, w, h, items, size=16, color=INK):
    box = _text(slide, x, y, w, h, [("•  " + i, {}) for i in items], size=size, color=color, space_after=10)
    return box


def _card(slide, x, y, w, h, fill=LIGHT):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    shape.adjustments[0] = 0.06
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def _background(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _notes(slide, text: str):
    slide.notes_slide.notes_text_frame.text = text


def _content_slide(prs, title: str, facts: dict, number: int):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _text(slide, MARGIN, Inches(0.45), W - 2 * MARGIN, Inches(0.9), title,
          size=30, bold=True, color=DARK, font=HEAD_FONT, anchor=MSO_ANCHOR.MIDDLE)
    footer = f"{facts['brand']} MMM readout  ·  {facts['model_version']}  ·  Synthetic data"
    _text(slide, MARGIN, H - Inches(0.5), Inches(8), Inches(0.3), footer, size=10, color=MUTED)
    _text(slide, W - MARGIN - Inches(1), H - Inches(0.5), Inches(1), Inches(0.3), str(number),
          size=10, color=MUTED, align=PP_ALIGN.RIGHT)
    return slide


def _style_chart(chart, number_format="#,##0", legend=False, label_size=12):
    chart.font.name = BODY_FONT
    chart.font.size = Pt(12)
    chart.font.color.rgb = INK
    chart.has_legend = legend
    if legend:
        chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(12)
    va = chart.value_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = GRID
    va.format.line.fill.background()
    va.tick_labels.font.size = Pt(11)
    va.tick_labels.font.color.rgb = MUTED
    va.tick_labels.number_format = number_format
    va.tick_labels.number_format_is_linked = False
    ca = chart.category_axis
    ca.tick_labels.font.size = Pt(12)
    ca.format.line.color.rgb = GRID
    ca.has_major_gridlines = False
    ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW
    plot = chart.plots[0]
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format = number_format
    dl.number_format_is_linked = False
    dl.font.size = Pt(label_size)
    dl.font.color.rgb = INK
    return chart


def _color_series(chart, colors):
    for series, color in zip(chart.plots[0].series, colors):
        series.format.fill.solid()
        series.format.fill.fore_color.rgb = color
        if hasattr(series, "invert_if_negative"):
            series.invert_if_negative = False


def _chart(slide, kind, data, x, y, w, h):
    return slide.shapes.add_chart(kind, x, y, w, h, data).chart


def _table(slide, x, y, w, rows, col_widths, font_size=13, row_h=Inches(0.42)):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), x, y, w, row_h * len(rows))
    table = shape.table
    for j, cw in enumerate(col_widths):
        table.columns[j].width = cw
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = table.cell(i, j)
            cell.text = str(val)
            cell.fill.solid()
            cell.fill.fore_color.rgb = DARK if i == 0 else (LIGHT if i % 2 == 0 else WHITE)
            cell.margin_left = cell.margin_right = Inches(0.08)
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT
            f = p.runs[0].font
            f.size = Pt(font_size)
            f.name = BODY_FONT
            f.bold = i == 0
            f.color.rgb = WHITE if i == 0 else INK
    return table


# ---------------------------------------------------------------- slides

def slide_title(prs, f):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _background(slide, DARK)
    _text(slide, MARGIN, Inches(2.3), Inches(11), Inches(1.4),
          f"{f['brand']} Marketing Mix Model", size=48, bold=True, color=WHITE, font=HEAD_FONT)
    _text(slide, MARGIN, Inches(3.6), Inches(11), Inches(0.6),
          f"Results readout  ·  {f['category']}, {f['country']}  ·  {f['years'][0]}–{f['years'][-1]}",
          size=22, color=ACCENT)
    _text(slide, MARGIN, Inches(6.3), Inches(11), Inches(0.4),
          f"Model version {f['model_version']}  ·  Synthetic data for demonstration", size=12,
          color=ON_DARK_MUTED)
    _notes(slide, (
        f"This readout covers the {f['brand']} {f['category'].lower()} marketing mix model for "
        f"{f['n_weeks']} weeks from {f['start_week']} to {f['end_week']}, across {NUMBER_WORDS[len(f['markets'])]} markets: "
        f"{', '.join(f['markets'])}. All money figures are in {f['unit']}. The data is synthetic: it was "
        f"generated from a known process so that every result can be checked against ground truth."
    ))


def slide_exec_summary(prs, f, n):
    ch, money, word, sym = f["channels"], f["money"], f["word"], f["config"]["currency_symbol"]
    top_roi, top_contrib = f["by_roi"][0], f["by_contrib"][0]
    slide = _content_slide(
        prs, f"Media drives {_fraction(f['media_share_of_sales'])} of sales; reallocation adds more at no extra cost", f, n)
    stats = [
        (pct(f["media_share_of_sales"]), "of sales driven by paid media"),
        (ratio(ch[top_roi]["roi"]), f"{ch[top_roi]['label']} ROI — the highest of all channels"),
        (pct(ch[top_contrib]["share"]), f"of media contribution from {ch[top_contrib]['label']}"),
        (pct(f["budget_uplift_pct"], signed=True), "media contribution from reallocating the same budget"),
    ]
    card_w, gap = Inches(2.85), Inches(0.33)
    for i, (big, small) in enumerate(stats):
        x = MARGIN + i * (card_w + gap)
        _card(slide, x, Inches(1.6), card_w, Inches(2.0))
        _text(slide, x + Inches(0.25), Inches(1.8), card_w - Inches(0.5), Inches(0.9), big,
              size=40, bold=True, color=ACCENT if i == 3 else DARK, font=HEAD_FONT)
        _text(slide, x + Inches(0.25), Inches(2.7), card_w - Inches(0.5), Inches(0.8), small, size=14, color=INK)
    low = [c for c in f["media"] if ch[c]["mroi"] < 1]
    _bullets(slide, MARGIN, Inches(4.1), W - 2 * MARGIN, Inches(2.6), [
        f"{ch[top_contrib]['label']} is the largest contributor ({money(ch[top_contrib]['contribution'])}) "
        f"with an ROI of {ratio(ch[top_contrib]['roi'])}; {ch[top_roi]['label']} returns the most per {word}.",
        f"{_join([ch[c]['label'] for c in low])} return less than {sym}1 for the next {sym}1 spent "
        f"(mROI below 1) and are candidates for reduction.",
        f"Average weekly sales fell {pct(-f['avg_weekly_sales_change_pct'])} in {f['years'][-1]}, "
        f"mainly from the {pct(f['price_hike_pct'])} price increase on {f['price_hike_date']}; "
        f"distribution gains offset part of it.",
    ])
    _notes(slide, (
        "Three messages. First, media matters but is not most of the business: base sales account for "
        f"{pct(f['driver_share']['base'])} and paid media for {pct(f['media_share_of_sales'])}. "
        f"Second, size and efficiency differ: {ch[top_contrib]['label']} contributes the most in total but "
        f"its ROI of {ratio(ch[top_contrib]['roi'])} is mid-table, while {ch[top_roi]['label']} has the best "
        f"ROI at {ratio(ch[top_roi]['roi'])} on a much smaller budget. Third, moving money between channels "
        f"within the trusted spend range lifts media contribution by {pct(f['budget_uplift_pct'], signed=True)} "
        "without increasing total spend."
    ))


def slide_decomposition(prs, f, n):
    money, labels = f["money"], f["driver_labels"]
    slide = _content_slide(prs, "Base sales carry the brand; media is the largest controllable driver", f, n)
    drivers = sorted([d for d in f["driver_contribution"] if d != "seasonality"],
                     key=lambda d: f["driver_contribution"][d])
    data = CategoryChartData()
    data.categories = [labels[d] for d in drivers]
    data.add_series(f"Contribution ({f['unit']})", [round(f["driver_contribution"][d], 1) for d in drivers])
    chart = _chart(slide, XL_CHART_TYPE.BAR_CLUSTERED, data, MARGIN, Inches(1.5), Inches(7.9), Inches(5.3))
    _style_chart(chart, "#,##0", label_size=11)
    chart.plots[0].gap_width = 60
    _color_series(chart, [DARK])
    for i, d in enumerate(drivers):
        point = chart.plots[0].series[0].points[i]
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = (ACCENT if d in f["media"] else
                                            SLATE if f["driver_contribution"][d] < 0 else DARK)
    ds = f["driver_share"]
    _card(slide, Inches(8.9), Inches(1.6), Inches(3.83), Inches(5.0))
    _bullets(slide, Inches(9.15), Inches(1.85), Inches(3.35), Inches(4.6), [
        f"Total sales {money(f['total_sales'])} over {f['n_weeks']} weeks.",
        f"Base: {pct(ds['base'])}. Paid media: {pct(f['media_share_of_sales'])}.",
        f"Distribution adds {pct(ds['distribution'])}; price costs {pct(-ds['price'])}; "
        f"competitor promotions cost {pct(-ds['competitor_promo'])}.",
        "Seasonality nets to zero across full years and is not shown.",
    ], size=14)
    _notes(slide, (
        "This is the total contribution of every driver over the full period, all markets combined. "
        f"{f['config']['deck_colors']['accent_name'].capitalize()} bars are paid media, grey bars are drivers "
        "that reduce sales. Base sales are what the brand "
        "would sell with no media and with price and distribution at their reference levels. "
        f"Seasonality has a {f['config']['seasonality']['peak_season']} peak around week {f['config']['seasonality']['peak_week_of_year']} "
        "and nets to roughly zero over whole years, so it is left off the chart. "
        f"The unexplained residual is {money(f['driver_contribution']['residual'])}, which is small."
    ))


def slide_media_contribution(prs, f, n):
    ch, money, media = f["channels"], f["money"], f["media"]
    top = f["by_contrib"][0]
    smallest = [c for c in media if c in f["by_contrib"][-2:]]
    slide = _content_slide(prs, f"{ch[top]['label']} delivers the most media-driven sales", f, n)
    data = CategoryChartData()
    data.categories = [ch[c]["label"] for c in media]
    data.add_series(f"Contribution ({f['unit']})", [round(ch[c]["contribution"], 1) for c in media])
    chart = _chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED, data, MARGIN, Inches(1.5), Inches(7.9), Inches(5.3))
    _style_chart(chart, "#,##0")
    chart.plots[0].gap_width = 70
    _color_series(chart, [ACCENT])
    chart.plots[0].data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    _card(slide, Inches(8.9), Inches(1.6), Inches(3.83), Inches(5.0))
    rows = [("Channel", "Share")] + [(ch[c]["label"], pct(ch[c]["share"])) for c in f["by_contrib"]]
    _text(slide, Inches(9.15), Inches(1.85), Inches(3.35), Inches(0.4), "Share of media contribution",
          size=14, bold=True, color=DARK)
    _table(slide, Inches(9.15), Inches(2.35), Inches(3.35), rows, [Inches(2.0), Inches(1.35)])
    _notes(slide, (
        f"Total media contribution is {money(f['total_media_contribution'])} from "
        f"{money(f['total_media_spend'])} of spend. {ch[top]['label']} alone contributes "
        f"{pct(ch[top]['share'])} of it, because it carries the largest budget. "
        f"{_join([ch[c]['label'] for c in smallest])} together are "
        f"under {pct(sum(ch[c]['share'] for c in smallest) + 0.005)} of media contribution. "
        "Contribution answers 'how much did this channel drive'; ROI on the next slide answers "
        "'how efficiently'."
    ))


def slide_roi(prs, f, n):
    ch, media, r = f["channels"], f["media"], f["by_roi"]
    ci = int(f["credible_interval"] * 100)
    top = f["by_contrib"][0]
    below = [c for c in r if ch[c]["roi"] < 1]
    wide = sorted(sorted(media, key=lambda c: ch[c]["roi_upper"] / ch[c]["roi_lower"])[-2:], key=media.index)
    slide = _content_slide(
        prs, f"{ch[r[0]]['label']} and {ch[r[1]]['label']} return the most per {f['word']}", f, n)
    data = CategoryChartData()
    data.categories = [ch[c]["label"] for c in f["by_roi"]]
    data.add_series("ROI", [round(ch[c]["roi"], 2) for c in f["by_roi"]])
    chart = _chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED, data, MARGIN, Inches(1.5), Inches(6.6), Inches(5.3))
    _style_chart(chart, "0.00")
    chart.plots[0].gap_width = 70
    _color_series(chart, [DARK])
    chart.plots[0].data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    rows = [("Channel", "ROI", f"{ci}% interval")] + [
        (ch[c]["label"], ratio(ch[c]["roi"]), f"{ratio(ch[c]['roi_lower'])} – {ratio(ch[c]['roi_upper'])}")
        for c in f["by_roi"]
    ]
    _text(slide, Inches(7.6), Inches(1.6), Inches(5.1), Inches(0.4),
          f"ROI with {ci}% credible interval", size=14, bold=True, color=DARK)
    _table(slide, Inches(7.6), Inches(2.1), Inches(5.13), rows, [Inches(1.6), Inches(1.2), Inches(2.33)])
    _text(slide, Inches(7.6), Inches(5.3), Inches(5.1), Inches(1.2),
          "ROI = media-driven sales ÷ media spend over the full period. Intervals are wider where "
          "spend is low and irregular.", size=12, color=MUTED)
    _notes(slide, (
        f"ROI is revenue attributed to the channel divided by what was spent on it. {ch[r[0]]['label']} "
        f"leads at {ratio(ch[r[0]]['roi'])}, then {ch[r[1]]['label']} at {ratio(ch[r[1]]['roi'])} and "
        f"{ch[r[2]]['label']} at {ratio(ch[r[2]]['roi'])}. {ch[top]['label']} sits at {ratio(ch[top]['roi'])}. "
        + (f"{ch[below[0]]['label']} at {ratio(ch[below[0]]['roi'])} is the only channel below 1, meaning it "
           "returns less than it costs on average. " if len(below) == 1 else
           f"{_join([ch[c]['label'] for c in below])} are below 1, meaning they return less than they cost on "
           "average. " if below else "Every channel returns more than it costs on average. ")
        + f"Uncertainty matters here: {ch[wide[0]]['label']}'s {ci}% interval runs from "
        f"{ratio(ch[wide[0]]['roi_lower'])} to {ratio(ch[wide[0]]['roi_upper'])} and {ch[wide[1]]['label']}'s "
        f"from {ratio(ch[wide[1]]['roi_lower'])} to {ratio(ch[wide[1]]['roi_upper'])}, so their ranking is less "
        f"certain than {ch[r[0]]['label']}'s."
    ))


def slide_mroi(prs, f, n):
    ch, word, media = f["channels"], f["word"], f["media"]
    top = f["by_contrib"][0]
    slide = _content_slide(prs, f"The next {word} earns less than the average {word} in every channel", f, n)
    data = CategoryChartData()
    data.categories = [ch[c]["label"] for c in f["by_roi"]]
    data.add_series("ROI (average)", [round(ch[c]["roi"], 2) for c in f["by_roi"]])
    data.add_series(f"mROI (next {word})", [round(ch[c]["mroi"], 2) for c in f["by_roi"]])
    chart = _chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED, data, MARGIN, Inches(1.5), Inches(7.9), Inches(5.3))
    _style_chart(chart, "0.00", legend=True, label_size=11)
    chart.plots[0].gap_width = 60
    chart.plots[0].overlap = -10
    _color_series(chart, [DARK, ACCENT])
    chart.plots[0].data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    low = [ch[c]["label"] for c in media if ch[c]["mroi"] < 1]
    best = max(media, key=lambda c: ch[c]["mroi"])
    _card(slide, Inches(8.9), Inches(1.6), Inches(3.83), Inches(5.0))
    _bullets(slide, Inches(9.15), Inches(1.85), Inches(3.35), Inches(4.6), [
        "mROI is the return on a 1% spend increase, including carryover.",
        f"{ch[best]['label']} has the highest mROI ({ratio(ch[best]['mroi'])}): room to grow.",
        f"{_join(low)} {'has' if len(low) == 1 else 'have'} mROI below 1: extra spend does not pay back.",
        "Budget decisions should follow mROI, not ROI.",
    ], size=14)
    _notes(slide, (
        f"Average ROI tells us how a channel performed; marginal ROI tells us what the next {word} will do. "
        "Because of diminishing returns, mROI is always below ROI. The gap is largest for channels near "
        f"saturation. {ch[top]['label']}'s ROI is {ratio(ch[top]['roi'])} but its mROI is "
        f"{ratio(ch[top]['mroi'])}, so {ch[top]['label']} "
        + ("still pays back at the margin but is approaching saturation. " if ch[top]["mroi"] >= 1 else
           "no longer pays back at the margin. ")
        + _join([f"{ch[c]['label']} ({ratio(ch[c]['mroi'])})" for c in media if ch[c]["mroi"] < 1])
        + " lose money on additional spend."
    ))


def slide_markets(prs, f, n):
    ch, rm, media = f["channels"], f["roi_by_market"], f["media"]
    top = f["by_contrib"][0]
    spread = (rm.max(axis=1) - rm.min(axis=1)).idxmax()
    avg = rm.mean()
    best_market = avg.idxmax()
    slide = _content_slide(prs, f"Media works hardest in {best_market}", f, n)
    data = CategoryChartData()
    data.categories = [ch[c]["label"] for c in media]
    for m in f["markets"]:
        data.add_series(m, [round(rm.loc[c, m], 2) for c in media])
    chart = _chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED, data, MARGIN, Inches(1.5), Inches(8.4), Inches(5.3))
    _style_chart(chart, "0.00", legend=True, label_size=9)
    chart.plots[0].gap_width = 60
    _color_series(chart, _market_colors())
    tv, sp = rm.loc[top], rm.loc[spread]
    _card(slide, Inches(9.3), Inches(1.6), Inches(3.43), Inches(5.0))
    _bullets(slide, Inches(9.55), Inches(1.85), Inches(2.95), Inches(4.6), [
        f"{best_market} has the highest ROI in {int((rm.idxmax(axis=1) == best_market).sum())} of {len(media)} channels.",
        f"{ch[top]['label']} ROI ranges from {ratio(tv.min())} ({tv.idxmin()}) to {ratio(tv.max())} ({tv.idxmax()}).",
        "Market ROIs share a national mean, as in a hierarchical model.",
    ], size=14)
    _notes(slide, (
        "Each market's response is estimated around a national average, so markets with less data borrow "
        f"strength from the others. {best_market} stands out: its average channel ROI is "
        f"{ratio(avg[best_market])} against {ratio(avg.drop(best_market).mean())} for the other markets. "
        f"The biggest spread is {ch[spread]['label']}, from {ratio(sp.min())} in {sp.idxmin()} to "
        f"{ratio(sp.max())} in {sp.idxmax()}. A market-level reallocation of {ch[spread]['label']} would be the "
        "next analysis to run."
    ))


def slide_yoy(prs, f, n):
    y0, y1 = f["years"][0], f["years"][-1]
    avg, money = f["avg_weekly_driver_by_year"], f["money"]
    slide = _content_slide(prs, f"{y1} sales dipped on price; distribution and media held up", f, n)
    groups = {"Price": ["price"], "Distribution": ["distribution"], "Competitor promo": ["competitor_promo"],
              "Paid media": f["media"]}
    data = CategoryChartData()
    data.categories = list(groups)
    for y in (y0, y1):
        data.add_series(y, [round(sum(avg[y][d] for d in ds), 1) for ds in groups.values()])
    chart = _chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED, data, MARGIN, Inches(1.5), Inches(7.9), Inches(5.3))
    _style_chart(chart, "#,##0", legend=True)
    chart.plots[0].gap_width = 70
    _color_series(chart, [SLATE, ACCENT])
    ws = f["avg_weekly_sales_by_year"]
    _card(slide, Inches(8.9), Inches(1.6), Inches(3.83), Inches(5.0))
    _bullets(slide, Inches(9.15), Inches(1.85), Inches(3.35), Inches(4.6), [
        f"Average weekly sales: {money(ws[y0])} in {y0}, {money(ws[y1])} in {y1} "
        f"({pct(f['avg_weekly_sales_change_pct'], signed=True)}).",
        f"Price rose {pct(f['price_hike_pct'])} on {f['price_hike_date']}.",
        "Distribution gains offset part of the price effect.",
        f"Chart shows average weekly contribution ({f['unit']}).",
    ], size=14)
    _notes(slide, (
        f"We compare average weekly figures because {y0} has {f['weeks_by_year'][y0]} model weeks and {y1} has "
        f"{f['weeks_by_year'][y1]}; comparing annual totals would overstate the decline. "
        f"The {pct(f['price_hike_pct'])} price increase from {f['price_hike_date']} cost about "
        f"{money(-avg[y1]['price'])} a week in {y1}. Distribution rose and added about "
        f"{money(avg[y1]['distribution'] - avg[y0]['distribution'])} a week versus {y0}. "
        "Channel ROIs were stable year on year, so the dip is not a media problem. "
        f"The price effect is estimated from a single price change, so treat the elasticity "
        f"({f['price_elasticity']}) with caution."
    ))


def slide_curves(prs, f, n):
    ch = f["channels"]
    lo, hi = f["trusted_range"]
    curves = f["curves"]
    mults = sorted(curves.spend_multiplier.unique())
    top = f["by_contrib"][0]
    shown = [c for c in f["by_roi"] if c != top][:2] + [top]
    s_curve = f["config"]["channels"][top]["shape"] > 1
    index = {}
    for c in shown:
        sub = curves[(curves.channel == c) & (curves.market == "ALL")].set_index("spend_multiplier")
        index[c] = sub["contribution"] / sub.loc[1.0, "contribution"] * 100
    gains = [index[c].loc[hi] - 100 for c in shown]
    slide = _content_slide(
        prs, f"Diminishing returns: {hi}× spend adds only {min(gains):.0f}–{max(gains):.0f}% more contribution", f, n)
    data = CategoryChartData()
    data.categories = [f"{m:.1f}×" for m in mults]
    for c in shown:
        data.add_series(ch[c]["label"], [round(index[c].loc[m], 1) for m in mults])
    chart = _chart(slide, XL_CHART_TYPE.LINE, data, MARGIN, Inches(1.5), Inches(7.9), Inches(5.3))
    _style_chart(chart, "0", legend=True)
    chart.plots[0].has_data_labels = False
    for series, color in zip(chart.plots[0].series, [ACCENT, SLATE, DARK]):
        series.format.line.color.rgb = color
        series.format.line.width = Pt(3)
        series.smooth = False
    tv_cut = 100 - index[top].loc[lo]
    _card(slide, Inches(8.9), Inches(1.6), Inches(3.83), Inches(5.0))
    _bullets(slide, Inches(9.15), Inches(1.85), Inches(3.35), Inches(4.6), [
        "Contribution indexed to current spend = 100.",
        f"Curves are trusted between {lo}× and {hi}× of current spend.",
        f"{ch[top]['label']}'s curve is {'S-shaped' if s_curve else 'concave'}: halving "
        f"{ch[top]['label']} spend loses {tv_cut:.0f}% of its contribution.",
        "Beyond the trusted range, results are extrapolation.",
    ], size=14)
    _notes(slide, (
        "Each line shows what happens to a channel's contribution if its whole spend plan is scaled up or down, "
        "indexed so today's contribution is 100. "
        + "; ".join(f"{ch[c]['label']} reaches {index[c].loc[hi]:.0f} at {hi}× spend" for c in shown)
        + f". So a {round((hi - 1) * 100)}% increase in spend returns well under {round((hi - 1) * 100)}% more "
        f"contribution in every channel. "
        + (f"{ch[top]['label']} behaves differently on the way down: because its curve is S-shaped, "
           f"halving {ch[top]['label']} loses {tv_cut:.0f}% of its contribution, more than "
           f"{_join([ch[c]['label'] for c in shown[:2]])} lose. " if s_curve else
           f"Halving {ch[top]['label']} loses {tv_cut:.0f}% of its contribution. ")
        + f"We only trust these curves between {lo}× and {hi}× of current spend, because the model has not seen "
        "spend levels far outside what actually ran. Anything outside that range is extrapolation and should "
        "not be used for planning."
    ))


def slide_budget(prs, f, n):
    ch, b, money, media = f["channels"], f["budget"], f["money"], f["media"]
    lo, hi = f["trusted_range"]
    gain = b.optimal_contribution.sum() - b.current_contribution.sum()
    up = [ch[c]["label"] for c in media if abs(b.loc[c, "change_pct"] - (hi - 1) * 100) < 0.5]
    down = [ch[c]["label"] for c in media if abs(b.loc[c, "change_pct"] - (lo - 1) * 100) < 0.5]
    slide = _content_slide(prs, f"Same budget, {pct(f['budget_uplift_pct'], signed=True)} media contribution", f, n)
    data = CategoryChartData()
    data.categories = [ch[c]["label"] for c in media]
    data.add_series("Current spend", [round(b.loc[c, "current_spend"], 1) for c in media])
    data.add_series("Optimal spend", [round(b.loc[c, "optimal_spend"], 1) for c in media])
    chart = _chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED, data, MARGIN, Inches(1.5), Inches(7.9), Inches(5.3))
    _style_chart(chart, "#,##0", legend=True, label_size=10)
    chart.plots[0].gap_width = 60
    chart.plots[0].overlap = -10
    _color_series(chart, [SLATE, SAGE])
    chart.plots[0].data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    rows = [("Channel", "Change")] + [(ch[c]["label"], f"{b.loc[c, 'change_pct']:+.0f}%") for c in media]
    _card(slide, Inches(8.9), Inches(1.6), Inches(3.83), Inches(5.0))
    _text(slide, Inches(9.15), Inches(1.8), Inches(3.35), Inches(0.5),
          f"+{money(gain)}", size=26, bold=True, color=SAGE, font=HEAD_FONT)
    _text(slide, Inches(9.15), Inches(2.35), Inches(3.35), Inches(0.4),
          "extra media contribution, same total spend", size=12, color=MUTED)
    _table(slide, Inches(9.15), Inches(2.85), Inches(3.35), rows, [Inches(2.0), Inches(1.35)], font_size=12,
           row_h=Inches(0.37))
    _notes(slide, (
        f"The optimiser keeps total spend fixed at {money(b.current_spend.sum())} and moves money between channels "
        f"to maximise media contribution. Each channel is limited to {lo}× to {hi}× of its current spend, the "
        "range where the response curves are trusted. "
        + (f"{_join([ch[c]['label'] for c in media if ch[c]['label'] in up + down])} hit those limits: "
           + " and ".join(([f"{_join(up)} would take even more"] if up else [])
                          + ([f"{_join(down)} would be cut further"] if down else []))
           + " if the model were trusted outside that range. " if up or down else
           "No channel reaches those limits. ")
        + f"The result is {money(gain)} more contribution, a {pct(f['budget_uplift_pct'], signed=True)} lift. "
        "This is a directional plan; it should be tested in market before being rolled out in full."
    ))


def slide_recommendations(prs, f, n):
    ch, b, media = f["channels"], f["budget"], f["media"]
    grow, top = b.change_pct.idxmax(), f["by_contrib"][0]
    lo = f["trusted_range"][0]
    cut = [c for c in media if abs(b.loc[c, "change_pct"] - (lo - 1) * 100) < 0.5 and ch[c]["mroi"] < 1]
    names = _join([ch[c]["label"] for c in cut])
    all_wide = all(ch[c]["roi_upper"] / ch[c]["roi_lower"] > 2.5 for c in cut)
    halve = all(round(b.loc[c, "change_pct"]) == -50 for c in cut)
    ceiling = round(math.floor(round(max(ch[c]["mroi"] for c in cut), 2) * 10) / 10 + 0.1, 1)  # 0.30 -> 0.4
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _background(slide, DARK)
    _text(slide, MARGIN, Inches(0.45), W - 2 * MARGIN, Inches(0.9), "Recommendations",
          size=34, bold=True, color=WHITE, font=HEAD_FONT, anchor=MSO_ANCHOR.MIDDLE)
    recs = [
        (f"Grow {ch[grow]['label']}", f"Raise {ch[grow]['label']} spend by up to {b.loc[grow, 'change_pct']:.0f}%. "
                                      f"Its mROI of {ratio(ch[grow]['mroi'])} is the highest."),
        (f"Cut {names}", ("Halve both. " if halve and len(cut) == 2 else "Halve it. " if halve else "")
         + f"{'Their' if len(cut) > 1 else 'Its'} mROI is below {ceiling}, so extra spend loses money."),
        (f"Hold {ch[top]['label']}, plan by market",
         f"{ch[top]['label']} is the biggest driver. "
         f"{'Trim' if b.loc[top, 'change_pct'] < 0 else 'Raise'} it {abs(b.loc[top, 'change_pct']):.0f}% "
         "and shift weight to markets where its ROI is highest."),
        ("Test before scaling", f"Run a geo test on the {ch[grow]['label']} increase before rolling out nationally."),
    ]
    card_w, card_h, gap = Inches(5.9), Inches(2.4), Inches(0.33)
    for i, (head, body) in enumerate(recs):
        x = MARGIN + (i % 2) * (card_w + gap)
        y = Inches(1.65) + (i // 2) * (card_h + gap)
        _card(slide, x, y, card_w, card_h, fill=DARK_CARD)
        _text(slide, x + Inches(0.35), y + Inches(0.3), Inches(0.8), Inches(0.8), f"{i + 1}",
              size=36, bold=True, color=ACCENT, font=HEAD_FONT)
        _text(slide, x + Inches(1.1), y + Inches(0.35), card_w - Inches(1.4), Inches(0.5), head,
              size=20, bold=True, color=WHITE)
        _text(slide, x + Inches(1.1), y + Inches(0.95), card_w - Inches(1.4), Inches(1.3), body,
              size=15, color=ON_DARK)
    _text(slide, W - MARGIN - Inches(1), H - Inches(0.5), Inches(1), Inches(0.3), str(n),
          size=10, color=ON_DARK_MUTED, align=PP_ALIGN.RIGHT)
    _notes(slide, (
        f"Four actions. Grow {ch[grow]['label']} within the trusted range. Cut {names}, whose marginal returns "
        + ("are well below 1, although their wide intervals mean a test is sensible before cutting to zero. "
           if all_wide else "are well below 1; a test is sensible before cutting to zero. ")
        + "Keep "
        f"{ch[top]['label']} as the reach backbone but plan it market by market, because its ROI varies widely "
        "across markets. Finally, validate the biggest move with a geo experiment: models estimate, experiments "
        "confirm."
    ))


def slide_appendix(prs, f, n):
    cfg = f["config"]
    slide = _content_slide(prs, "Appendix: method and model fit", f, n)
    _bullets(slide, MARGIN, Inches(1.6), Inches(6.4), Inches(5), [
        f"Weekly data, {f['n_weeks']} weeks, {len(f['markets'])} markets.",
        "Additive model: sales = base + seasonality + controls + media + error.",
        "Media: geometric adstock (carryover) then Hill saturation (diminishing returns).",
        "Market coefficients vary around a national mean (hierarchical structure).",
        "Controls: price index, numeric distribution, competitor promotions.",
        f"Credible intervals at {int(f['credible_interval'] * 100)}%.",
    ], size=15)
    fit = f["fit"]
    rows = [("Market", "R²", "MAPE")] + [(m, ratio(fit.loc[m, "r2"]), f"{fit.loc[m, 'mape_pct']:.1f}%")
                                         for m in f["markets"] + ["ALL"]]
    _text(slide, Inches(7.6), Inches(1.6), Inches(5.1), Inches(0.4), "Model fit by market",
          size=14, bold=True, color=DARK)
    _table(slide, Inches(7.6), Inches(2.1), Inches(5.13), rows, [Inches(2.0), Inches(1.5), Inches(1.63)])
    adstock = ", ".join(f"{c['label']} {c['theta']}" for c in cfg["channels"].values())
    _text(slide, Inches(7.6), Inches(5.0), Inches(5.1), Inches(1.4), f"Adstock decay: {adstock}.",
          size=12, color=MUTED)
    _notes(slide, (
        f"The model fits well: R² is between {ratio(fit.loc[f['markets'], 'r2'].min())} and "
        f"{ratio(fit.loc[f['markets'], 'r2'].max())} by market and {ratio(fit.loc['ALL', 'r2'])} nationally, "
        f"with national MAPE of {fit.loc['ALL', 'mape_pct']:.1f}%. Adstock decay is the share of a week's media "
        f"effect that carries into the next week; {max(cfg['channels'].values(), key=lambda c: c['theta'])['label']} "
        "has the longest carryover. See the model card for full "
        "methodology and the caveats document for limitations."
    ))


def build_deck(facts: dict | None = None, path: Path | None = None, brand: Brand | None = None) -> Path:
    from mmm_rag.docs.facts import load_tables
    brand = brand or get_brand()
    path = path or deck_path(brand)
    f = facts or build_facts(brand=brand)
    if problems := story_problems(f):
        raise ValueError(f"{brand.slug}: the deck's storyline does not hold: {'; '.join(problems)}")
    _use_colors(f["config"])
    if "curves" not in f:
        f["curves"] = load_tables(brand.outputs_dir)["response_curves"]
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    prs.core_properties.title = f"{f['brand']} MMM readout"
    prs.core_properties.author = "MMM-RAG"
    slide_title(prs, f)
    builders = [slide_exec_summary, slide_decomposition, slide_media_contribution, slide_roi, slide_mroi,
                slide_markets, slide_yoy, slide_curves, slide_budget, slide_recommendations, slide_appendix]
    for i, build in enumerate(builders, start=2):
        build(prs, f, i)
    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(path)
    return path


if __name__ == "__main__":
    print(f"Wrote {build_deck()}")
