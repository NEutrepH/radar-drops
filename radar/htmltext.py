"""Texte visible d'une page HTML, ligne par ligne."""
from __future__ import annotations

import re

from lxml import html as LH
from lxml.etree import ParserError

BLOCKS = (
    "p", "div", "section", "article", "header", "footer", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
    "br", "tr", "td", "th", "table", "button", "aside", "nav",
    "main", "figure", "figcaption", "summary", "details", "blockquote", "marquee", "dt", "dd",
)
_SPACES = re.compile(r"[ \t\r\f\v  ]+")


def visible_lines(raw: str, max_lines: int = 1500) -> list[str]:
    if not raw or not raw.strip():
        return []
    try:
        doc = LH.fromstring(raw)
    except (ParserError, ValueError):
        return []
    for bad in doc.xpath("//script|//style|//noscript|//svg|//template|//iframe|//select|//option"):
        bad.drop_tree()
    for el in doc.iter(*BLOCKS):
        el.tail = "\n" + (el.tail or "")
        if el.tag in ("br",):
            continue
        el.text = "\n" + (el.text or "")
    text = doc.text_content()
    lines: list[str] = []
    seen: set[str] = set()
    for line in text.split("\n"):
        line = _SPACES.sub(" ", line).strip()
        if len(line) < 2 or line in seen:
            continue
        seen.add(line)
        lines.append(line)
        if len(lines) >= max_lines:
            break
    return lines


def merge_short_lines(lines: list[str]) -> list[str]:
    """Recolle les fragments courts (« NEXT DROP » / « 05.12 » / « 18:00 ») pour qu'une date reste avec son annonce."""
    out: list[str] = []
    buf: list[str] = []
    for line in lines:
        if len(line) <= 28:
            buf.append(line)
            if len(" ".join(buf)) > 90:
                out.append(" ".join(buf))
                buf = []
            continue
        if buf:
            out.append(" ".join(buf))
            buf = []
        out.append(line)
    if buf:
        out.append(" ".join(buf))
    return out


def text_of(html_fragment: str) -> str:
    return "\n".join(visible_lines(html_fragment or ""))


_ANN = re.compile(r"announce|annonce|marquee|ticker|countdown|count-down|banner|bandeau|promo-?bar|top-?bar|hero|drop|launch|slideshow|timer|notice", re.I)


def announcement_lines(raw: str, max_items: int = 40) -> list[str]:
    """Texte complet des bandeaux d'annonce, comptes à rebours et grandes bannières (une ligne par élément)."""
    if not raw or not raw.strip():
        return []
    try:
        doc = LH.fromstring(raw)
    except (ParserError, ValueError):
        return []
    for bad in doc.xpath("//script|//style|//noscript|//svg|//template|//iframe"):
        bad.drop_tree()
    out: list[str] = []
    seen: set[str] = set()
    for el in doc.iter():
        if not isinstance(el.tag, str):
            continue
        attrs = f"{el.get('class') or ''} {el.get('id') or ''}"
        if not _ANN.search(attrs):
            continue
        txt = _SPACES.sub(" ", el.text_content().replace("\n", " ")).strip()
        if not (6 <= len(txt) <= 400) or txt in seen:
            continue
        seen.add(txt)
        out.append(txt)
        if len(out) >= max_items:
            break
    return out
