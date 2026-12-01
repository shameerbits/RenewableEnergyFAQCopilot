"""Chunker: splits the cleaned pages of each document into overlapping word windows.

Chunking is sequential over a whole document, so a chunk may continue from
the end of one page onto the next. Each chunk records the page it starts on
(page_number) and the page it ends on (page_end) for citations. Chunks never
mix two documents.

Default size: 150 words with 30 words of overlap. The embedding model chosen
in the design (all-MiniLM-L6-v2) reads at most 256 word pieces, which is
roughly 180-200 English words, so longer chunks would be silently truncated
at embedding time. Both values are configurable for experiments.
"""

from dataclasses import dataclass

DEFAULT_CHUNK_SIZE = 150  # words
DEFAULT_OVERLAP = 30  # words


@dataclass
class Chunk:
    """One chunk of text with the metadata needed for retrieval and citation."""

    chunk_id: str  # e.g. "DOC001_CHUNK_003"
    document_id: str
    topic: str
    source_file: str
    title: str
    publisher: str
    page_number: int  # page where the chunk starts (1-based)
    page_end: int  # page where the chunk ends
    chunk_index: int  # 1-based position within the document
    word_count: int
    text: str


def _validate(chunk_size, overlap):
    if not isinstance(chunk_size, int) or chunk_size <= 0:
        raise ValueError(f"chunk_size must be a positive whole number, got {chunk_size!r}")
    if not isinstance(overlap, int) or overlap < 0:
        raise ValueError(f"overlap must be zero or a positive whole number, got {overlap!r}")
    if overlap >= chunk_size:
        raise ValueError(f"overlap ({overlap}) must be smaller than chunk_size ({chunk_size})")


def _words(pages):
    """Flatten pages into (word, page_number, starts_paragraph) tuples."""
    words = []
    for page in pages:
        for paragraph in page.text.split("\n\n"):
            for position, word in enumerate(paragraph.split()):
                words.append((word, page.page_number, position == 0))
    return words


def _join(words):
    """Rebuild text from word tuples, keeping paragraph breaks inside the chunk."""
    parts = []
    for i, (word, _, starts_paragraph) in enumerate(words):
        if i:
            parts.append("\n\n" if starts_paragraph else " ")
        parts.append(word)
    return "".join(parts)


def chunk_document(pages, chunk_size=DEFAULT_CHUNK_SIZE, overlap=DEFAULT_OVERLAP):
    """Split the pages of ONE document into overlapping chunks.

    Consecutive chunks share exactly `overlap` words: each chunk starts
    `chunk_size - overlap` words after the previous one. The last chunk may be
    shorter than chunk_size.
    """
    _validate(chunk_size, overlap)
    words = _words(pages)
    if not words:
        return []

    first = pages[0]
    step = chunk_size - overlap
    chunks, start = [], 0
    while True:
        window = words[start:start + chunk_size]
        index = len(chunks) + 1
        chunks.append(Chunk(
            chunk_id=f"{first.document_id}_CHUNK_{index:03d}",
            document_id=first.document_id,
            topic=first.topic,
            source_file=first.source_file,
            title=first.title,
            publisher=first.publisher,
            page_number=window[0][1],
            page_end=window[-1][1],
            chunk_index=index,
            word_count=len(window),
            text=_join(window),
        ))
        if start + chunk_size >= len(words):
            break
        start += step
    return chunks


def chunk(pages, chunk_size=DEFAULT_CHUNK_SIZE, overlap=DEFAULT_OVERLAP):
    """Split a list of PageText (possibly from many documents) into chunks, document by document."""
    _validate(chunk_size, overlap)
    by_document = {}
    for page in pages:
        by_document.setdefault(page.document_id, []).append(page)

    chunks = []
    for doc_pages in by_document.values():
        doc_pages.sort(key=lambda p: p.page_number)
        chunks.extend(chunk_document(doc_pages, chunk_size, overlap))
    return chunks
