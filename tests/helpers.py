"""Plain helper functions shared by the tests."""

from src.ingestion.document_loader import PageText


def make_page(text, page_number=1, document_id="DOC001", topic="solar", source_file="solar.pdf"):
    return PageText(document_id=document_id, source_file=source_file, topic=topic,
                    title="Solar Basics", publisher="NREL", page_number=page_number, text=text)


def word(n):
    """A unique letters-only word for number n (1 -> "waaab").

    Letters, not digits, are used because the header/footer detector treats
    lines that differ only in their digits as the same repeated line.
    """
    letters = ""
    for _ in range(4):
        n, rest = divmod(n, 26)
        letters = chr(97 + rest) + letters
    return "w" + letters


def numbered_words(start, count):
    """Distinct words for start, start+1, ... so that overlaps can be checked exactly."""
    return " ".join(word(n) for n in range(start, start + count))
