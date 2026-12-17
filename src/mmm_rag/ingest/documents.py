"""Turns the readout deck and Markdown documents into retrievable chunks.

Deck: one chunk per slide with title, body text, tables, chart data and speaker notes.
Markdown: one chunk per heading section; bold questions under a heading become one chunk each.
Every chunk text starts with its location (e.g. "Model card > Fit") so it reads correctly on its own.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

from mmm_rag.brand import Brand, get_brand

FOOTER_ZONE = Inches(0.8)
QUESTION = re.compile(r"^\*\*(.+\?)\*\*\s*$")
HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*$")


@dataclass
class Chunk:
    chunk_id: str
    source_file: str
    doc_type: str
    title: str
    locator: str
    text: str
    slide_no: int | None = None
    section_path: list[str] = field(default_factory=list)
    brand: str = ""
    model_version: str = ""


def _chunk_id(source_file: str, locator: str) -> str:
    return hashlib.sha1(f"{source_file}|{locator}".encode()).hexdigest()[:12]


# ---------------------------------------------------------------- deck

def _md_table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def _fmt(v) -> str:
    return "" if v is None else f"{v:g}"


def _chart_markdown(chart) -> str:
    plot = chart.plots[0]
    cats = [str(c) for c in plot.categories]
    series = list(plot.series)
    header = ["Category"] + [s.name for s in series]
    rows = [[cat] + [_fmt(s.values[i]) for s in series] for i, cat in enumerate(cats)]
    return _md_table(header, rows)


def _table_markdown(table) -> str:
    rows = [[c.text for c in r.cells] for r in table.rows]
    return _md_table(rows[0], rows[1:])


def parse_deck(path: Path) -> list[dict]:
    """Returns one dict per slide: title, body, tables, charts, notes."""
    prs = Presentation(path)
    footer_top = prs.slide_height - FOOTER_ZONE
    slides = []
    for no, slide in enumerate(prs.slides, start=1):
        texts, tables, charts = [], [], []
        for shape in sorted(slide.shapes, key=lambda s: (s.top, s.left)):
            if shape.top >= footer_top:
                continue
            if shape.has_chart:
                charts.append(_chart_markdown(shape.chart))
            elif shape.has_table:
                tables.append(_table_markdown(shape.table))
            elif shape.has_text_frame and shape.text_frame.text.strip():
                texts.append(shape.text_frame.text.strip())
        title = texts.pop(0) if texts else f"Slide {no}"
        notes = slide.notes_slide.notes_text_frame.text.strip() if slide.has_notes_slide else ""
        slides.append({"slide_no": no, "title": title, "body": texts, "tables": tables,
                       "charts": charts, "notes": notes})
    return slides


def deck_chunks(path: Path, brand: str, version: str) -> list[Chunk]:
    deck_title = Presentation(path).core_properties.title or path.stem
    chunks = []
    for s in parse_deck(path):
        parts = [f"{deck_title} > Slide {s['slide_no']}: {s['title']}"]
        if s["body"]:
            parts.append("\n".join(s["body"]))
        parts += [f"Table:\n{t}" for t in s["tables"]]
        parts += [f"Chart data:\n{c}" for c in s["charts"]]
        if s["notes"]:
            parts.append(f"Speaker notes:\n{s['notes']}")
        locator = f"slide-{s['slide_no']}"
        chunks.append(Chunk(
            chunk_id=_chunk_id(path.name, locator), source_file=path.name, doc_type="deck",
            title=s["title"], locator=locator, text="\n\n".join(parts), slide_no=s["slide_no"],
            section_path=[deck_title, f"Slide {s['slide_no']}"], brand=brand, model_version=version,
        ))
    return chunks


# ---------------------------------------------------------------- markdown

def _sections(md: str) -> list[tuple[list[str], list[str]]]:
    """Splits Markdown into (heading path, body lines) for every heading."""
    path: list[str] = []
    out: list[tuple[list[str], list[str]]] = []
    for line in md.splitlines():
        m = HEADING.match(line)
        if m:
            level = len(m.group(1))
            path = path[: level - 1] + [m.group(2)]
            out.append((list(path), []))
        elif out:
            out[-1][1].append(line)
    return out


def _split_questions(lines: list[str]) -> list[tuple[str, list[str]]]:
    items: list[tuple[str, list[str]]] = []
    for line in lines:
        m = QUESTION.match(line)
        if m:
            items.append((m.group(1), []))
        elif items:
            items[-1][1].append(line)
    return items


def markdown_chunks(path: Path, brand: str, version: str) -> list[Chunk]:
    doc_type = path.stem
    chunks = []

    def add(section_path: list[str], title: str, body: str):
        locator = " > ".join(section_path)
        text = f"{' > '.join(section_path)}\n\n{body.strip()}"
        chunks.append(Chunk(
            chunk_id=_chunk_id(path.name, locator), source_file=path.name, doc_type=doc_type,
            title=title, locator=locator, text=text, section_path=section_path,
            brand=brand, model_version=version,
        ))

    for section_path, lines in _sections(path.read_text(encoding="utf-8")):
        questions = _split_questions(lines)
        if questions:
            for q, answer in questions:
                add(section_path + [q], q, f"Q: {q}\nA: {' '.join(l.strip() for l in answer if l.strip())}")
        elif "\n".join(lines).strip():
            add(section_path, section_path[-1], "\n".join(lines))
    return chunks


# ---------------------------------------------------------------- build

def build_chunks(source_dir: Path | None = None, out_path: Path | None = None,
                 brand: Brand | None = None) -> list[Chunk]:
    b = brand or get_brand()
    source_dir, out_path, cfg = source_dir or b.docs_dir, out_path or b.chunks_path, b.config
    brand, version = cfg["brand"], cfg["model_version"]
    chunks: list[Chunk] = []
    for deck in sorted(source_dir.glob("*.pptx")):
        chunks += deck_chunks(deck, brand, version)
    for md in sorted(source_dir.glob("*.md")):
        chunks += markdown_chunks(md, brand, version)
    ids = [c.chunk_id for c in chunks]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate chunk ids")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        for c in chunks:
            f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
    return chunks


def load_chunks(path: Path | None = None) -> list[Chunk]:
    with open(path or get_brand().chunks_path, encoding="utf-8") as f:
        return [Chunk(**json.loads(line)) for line in f if line.strip()]
