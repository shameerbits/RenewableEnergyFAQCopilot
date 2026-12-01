"""Text Processor: cleans the text extracted from PDF pages.

Cleaning steps (see docs/architecture/component_architecture.md, Section 6.2):
  1. replace ligatures and special spaces, remove control characters
  2. remove page headers, footers and page numbers that repeat across pages
  3. rebuild paragraphs: join hard-wrapped lines, repair words hyphenated at
     the end of a line, collapse repeated whitespace
"""

import math
import re
from collections import Counter
from dataclasses import replace

from document_loader import PageText

LIGATURES = {
    "ﬀ": "ff",
    "ﬁ": "fi",
    "ﬂ": "fl",
    "ﬃ": "ffi",
    "ﬄ": "ffl",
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


def normalise_characters(text):
    """Replace ligatures and non-breaking spaces, drop soft hyphens and unreadable characters."""
    for ligature, letters in LIGATURES.items():
        text = text.replace(ligature, letters)
    text = text.replace(" ", " ").replace("­", "")
    return CONTROL_CHARACTERS.sub("", text)


def fix_hyphenation(text):
    """Join a word that was split with a hyphen at the end of a line.

    Only lower-case letters on both sides are joined, so number ranges and
    names are left alone. A real compound such as "grid-connected" that
    happens to break at its hyphen loses the hyphen; this is accepted.
    """
    return HYPHENATED_LINE_BREAK.sub("", text)


def join_lines(text):
    """Turn blocks of hard-wrapped lines into paragraphs separated by a blank line."""
    paragraphs = []
    for block in re.split(r"\n\s*\n", text):
        paragraph = re.sub(r"\s+", " ", fix_hyphenation(block)).strip()
        if paragraph:
            paragraphs.append(paragraph)
    return "\n\n".join(paragraphs)


def clean_text(text):
    """Clean the text of a single page (no header/footer removal)."""
    return join_lines(normalise_characters(text))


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

    Headers and footers are detected per source document. Pages that have no
    text left after cleaning are dropped.
    """
    by_source = {}
    for page in pages:
        by_source.setdefault(page.source, []).append(page)

    cleaned = []
    for source_pages in by_source.values():
        texts = [normalise_characters(p.text) for p in source_pages]
        repeated = find_repeated_lines(texts)
        for page, text in zip(source_pages, texts):
            text = join_lines(remove_repeated_lines(text, repeated))
            if text:
                cleaned.append(replace(page, text=text))
    return cleaned
