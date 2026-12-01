"""Text Processor: cleans the text extracted from PDF pages.

Cleaning steps:
  1. normalise characters: ligatures, special spaces, soft hyphens, control
     characters and unreadable glyphs
  2. remove page headers, footers and page numbers that repeat across the
     pages of one document
  3. remove extraction artifacts such as table-of-contents dot leaders
  4. rebuild paragraphs: join hard-wrapped lines, repair words hyphenated at
     the end of a line, collapse repeated whitespace

Headings and paragraphs stay separate (blank line between blocks) and list
items keep their own line, so no meaningful structure is lost.
"""

import math
import re
import unicodedata
from collections import Counter
from dataclasses import replace

LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}

# A line is a header/footer candidate if it is one of the first or last
# EDGE_LINES lines of a page. It is removed if the same line (ignoring digits)
# is a candidate on at least MIN_REPEAT_SHARE of the pages and on at least
# MIN_REPEAT_PAGES pages. Digits are ignored so "Wind Energy 12" and
# "Wind Energy 13" count as the same line.
EDGE_LINES = 2
MIN_REPEAT_PAGES = 3
MIN_REPEAT_SHARE = 0.3
MAX_HEADER_LENGTH = 100

# control characters, the replacement character and private-use symbols (chart legend glyphs)
CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\ufffd\ue000-\uf8ff]")
HYPHENATED_LINE_BREAK = re.compile(r"(?<=[a-z])-\n(?=[a-z])")
DOT_LEADER = re.compile(r"(?:\s*\.){4,}\s*")  # "Introduction ........ 3"
RULE_LINE = re.compile(r"([^\w\s]|_)\1{4,}")  # runs of 5+ identical symbols drawn as a line: "-----", "_____"
# bullets, dashes and numbered/lettered items: "• x", "- x", "1. x", "2) x", "a) x"
LIST_ITEM = re.compile(r"^\s*(?:[\u2022\u25aa\u25cf\u25e6\u2013\u2014*\-]|\d{1,2}[.)]|[a-z][)])\s+")


def normalise_characters(text):
    """Normalise characters: ligatures, maths-style letters, special spaces, soft hyphens, unreadable glyphs.

    NFKC turns compatibility characters into their plain form, e.g. the maths
    italic letters used in formulas (U+1D434 -> "A"), ligatures ("ﬁ" ->
    "fi") and sub/superscript digits ("CO₂" -> "CO2").
    """
    text = unicodedata.normalize("NFKC", text)
    for ligature, letters in LIGATURES.items():  # already handled by NFKC; kept as a safety net
        text = text.replace(ligature, letters)
    text = text.replace("\u00a0", " ").replace("\u00ad", "")
    return CONTROL_CHARACTERS.sub("", text)


def remove_artifacts(text):
    """Remove extraction artifacts that carry no meaning: contents-page dot leaders and text rules."""
    return RULE_LINE.sub(" ", DOT_LEADER.sub(" ", text))


def fix_hyphenation(text):
    """Join a word that was split with a hyphen at the end of a line.

    Only lower-case letters on both sides are joined, so number ranges and
    names are left alone. A real compound such as "grid-connected" that
    happens to break at its hyphen loses the hyphen; this is accepted.
    """
    return HYPHENATED_LINE_BREAK.sub("", text)


def _join_block(block):
    """Join the hard-wrapped lines of one block, keeping each list item on its own line."""
    items = []
    for line in fix_hyphenation(block).split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue
        if items and not LIST_ITEM.match(line):
            items[-1] += " " + line  # continuation of the previous line
        else:
            items.append(line)
    return "\n".join(items)


def join_lines(text):
    """Turn blocks of hard-wrapped lines into paragraphs separated by a blank line."""
    paragraphs = [_join_block(block) for block in re.split(r"\n\s*\n", text)]
    return "\n\n".join(p for p in paragraphs if p)


def clean_text(text):
    """Clean the text of a single page (no header/footer removal)."""
    return join_lines(remove_artifacts(normalise_characters(text)))


def _edge_positions(lines):
    """Indexes of the first and last EDGE_LINES non-empty lines.

    On a very short page at most half of the lines count as edge lines, so
    body text is never mistaken for a header or footer.
    """
    filled = [i for i, line in enumerate(lines) if line.strip()]
    edge = min(EDGE_LINES, len(filled) // 2)
    return set(filled[:edge]) | set(filled[len(filled) - edge:])


def _line_key(line):
    return re.sub(r"\d+", "#", line.strip().lower())


def find_repeated_lines(page_texts):
    """Return the keys of header/footer lines that repeat across the pages of a document."""
    if len(page_texts) < MIN_REPEAT_PAGES:
        return set()

    counts = Counter()
    for text in page_texts:
        lines = text.split("\n")
        keys = {_line_key(lines[i]) for i in _edge_positions(lines)
                if len(lines[i].strip()) <= MAX_HEADER_LENGTH}
        counts.update(keys)

    needed = max(MIN_REPEAT_PAGES, math.ceil(MIN_REPEAT_SHARE * len(page_texts)))
    return {key for key, count in counts.items() if count >= needed}


def remove_repeated_lines(text, repeated):
    """Remove lines from the top and bottom of a page if they are repeated headers/footers."""
    lines = text.split("\n")
    edges = _edge_positions(lines)
    kept = [line for i, line in enumerate(lines)
            if not (i in edges and _line_key(line) in repeated)]
    return "\n".join(kept)


def clean_pages(pages):
    """Clean a list of PageText and return new PageText objects.

    Headers and footers are detected per document. Pages that have no text
    left after cleaning are dropped. The input pages are not modified.
    """
    by_document = {}
    for page in pages:
        by_document.setdefault(page.document_id, []).append(page)

    cleaned = []
    for doc_pages in by_document.values():
        texts = [normalise_characters(p.text) for p in doc_pages]
        repeated = find_repeated_lines(texts)
        for page, text in zip(doc_pages, texts):
            text = join_lines(remove_artifacts(remove_repeated_lines(text, repeated)))
            if text:
                cleaned.append(replace(page, text=text))
    return cleaned
