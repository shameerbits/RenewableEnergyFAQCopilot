"""Chunker: splits cleaned pages into overlapping chunks for embedding.

Each page is split on its own, so every chunk belongs to exactly one page and
can be cited with a page number. The size and overlap are the design values
from docs/architecture/component_architecture.md, Section 5.1.
"""

from dataclasses import dataclass
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

CHUNK_SIZE = 800  # characters
CHUNK_OVERLAP = 120  # characters
MIN_CHUNK_LENGTH = 50  # shorter pieces (stray labels, page fragments) are dropped

# Paragraph first, then sentence, then word boundaries. The full stop stays
# at the end of its sentence.
SEPARATORS = ["\n\n", ". ", " ", ""]


@dataclass
class Chunk:
    """A piece of a page, stored with the metadata described in Section 5.2."""

    chunk_id: str  # file name without extension, page and chunk number
    source: str
    title: str
    publisher: str
    page: int  # 1-based
    chunk_index: int  # 1-based position within the page
    text: str


def chunk(pages, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP):
    """Split a list of PageText into a list of Chunk."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=SEPARATORS,
        keep_separator="end",
    )

    chunks = []
    for page in pages:
        pieces = [p for p in splitter.split_text(page.text) if len(p) >= MIN_CHUNK_LENGTH]
        for index, piece in enumerate(pieces, start=1):
            chunks.append(Chunk(
                chunk_id=f"{Path(page.source).stem}-p{page.page}-c{index}",
                source=page.source,
                title=page.title,
                publisher=page.publisher,
                page=page.page,
                chunk_index=index,
                text=piece,
            ))
    return chunks
