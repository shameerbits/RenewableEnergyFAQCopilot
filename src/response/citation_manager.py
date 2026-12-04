"""Source attribution for grounded answers (Task 8).

Citations are always built by application code from the retrieval metadata
(document ID, file name, page number, chunk ID). Text written by the LLM is
never used as a source, so the model cannot invent a document or a page.

The LLM only writes passage markers such as [1] or [2][3]. This module:

- numbers the retrieved passages [1]..[n] for the prompt,
- finds the markers in the answer,
- removes markers that point to a passage that was not supplied,
- maps the valid markers back to the passages' metadata,
- merges passages from the same document page into one source entry.
"""

import re

_MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")

PASSAGE_FIELDS = ("chunk_id", "document_id", "source_file", "title", "publisher",
                  "topic", "page_number", "page_end", "score", "text")


def normalise_chunks(retrieved_chunks):
    """Accept the retriever's response dict or a plain list; return a list of chunk dicts."""
    if retrieved_chunks is None:
        return []
    if isinstance(retrieved_chunks, dict):
        retrieved_chunks = retrieved_chunks.get("results", [])
    chunks = []
    for chunk in retrieved_chunks:
        if isinstance(chunk, dict) and str(chunk.get("text", "")).strip() and chunk.get("source_file"):
            chunks.append(chunk)
    return chunks


def number_passages(chunks):
    """Give each chunk a passage number, in the given order, keeping only citation fields."""
    passages = []
    for number, chunk in enumerate(chunks, start=1):
        passage = {field: chunk.get(field) for field in PASSAGE_FIELDS}
        passage["number"] = number
        passages.append(passage)
    return passages


def extract_citations(answer):
    """Return the passage numbers cited in the answer, in first-seen order, without duplicates."""
    numbers = []
    for match in _MARKER.finditer(answer or ""):
        for part in match.group(1).split(","):
            number = int(part)
            if number not in numbers:
                numbers.append(number)
    return numbers


def remove_invalid_citations(answer, valid_numbers):
    """Drop markers that refer to passages that were not supplied.

    Returns (cleaned_answer, removed_numbers).
    """
    valid = set(valid_numbers)
    removed = []

    def _replace(match):
        parts = [int(p) for p in match.group(1).split(",")]
        kept = [p for p in parts if p in valid]
        removed.extend(p for p in parts if p not in valid and p not in removed)
        return "".join(f"[{p}]" for p in kept)

    cleaned = _MARKER.sub(_replace, answer or "")
    cleaned = re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned)   # "text [9]." -> "text."
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    return cleaned, removed


def strip_citation_markers(text):
    """Remove all [n] markers (used for history: old numbers refer to an earlier turn's passages)."""
    cleaned = _MARKER.sub("", text or "")
    cleaned = re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def build_sources(passages, cited_numbers=None):
    """Build the source list from passage metadata.

    Only cited passages are included when cited_numbers is given; otherwise
    all passages are. Passages from the same document page are merged into one
    entry that keeps every chunk ID and passage number, so no source is listed
    twice.
    """
    if cited_numbers is None:
        selected = list(passages)
    else:
        by_number = {p["number"]: p for p in passages}
        selected = [by_number[n] for n in sorted(cited_numbers) if n in by_number]

    sources = []
    index = {}
    for passage in selected:
        key = (passage.get("document_id") or passage["source_file"], passage.get("page_number"))
        if key not in index:
            index[key] = len(sources)
            sources.append({
                "document_id": passage.get("document_id"),
                "source_file": passage["source_file"],
                "title": passage.get("title"),
                "publisher": passage.get("publisher"),
                "page_number": passage.get("page_number"),
                "chunk_ids": [],
                "passage_numbers": [],
            })
        source = sources[index[key]]
        if passage.get("chunk_id") and passage["chunk_id"] not in source["chunk_ids"]:
            source["chunk_ids"].append(passage["chunk_id"])
        source["passage_numbers"].append(passage["number"])
    return sources


def format_source(source):
    """One-line human-readable citation, e.g. 'doe_guide.pdf, page 4 (DOC001_CHUNK_004)'."""
    markers = "".join(f"[{n}]" for n in source["passage_numbers"])
    title = f" — {source['title']}" if source.get("title") else ""
    chunks = ", ".join(source["chunk_ids"])
    return f"{markers} {source['source_file']}, page {source['page_number']}{title} ({chunks})"
