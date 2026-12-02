import pytest

from src.ingestion.chunker import DEFAULT_CHUNK_SIZE, DEFAULT_OVERLAP, chunk
from tests.helpers import make_page, numbered_words, word


def test_defaults_fit_the_embedding_model():
    assert (DEFAULT_CHUNK_SIZE, DEFAULT_OVERLAP) == (150, 30)


def test_short_document_becomes_one_chunk_with_metadata():
    text = "Solar panels convert sunlight into electricity using photovoltaic cells."

    chunks = chunk([make_page(text, page_number=3)])

    assert len(chunks) == 1
    c = chunks[0]
    assert (c.chunk_id, c.document_id, c.topic, c.source_file, c.title, c.publisher) == (
        "DOC001_CHUNK_001", "DOC001", "solar", "solar.pdf", "Solar Basics", "NREL")
    assert (c.page_number, c.page_end, c.chunk_index, c.word_count, c.text) == (3, 3, 1, 9, text)


def test_chunks_continue_across_pages_and_record_both_pages():
    pages = [make_page(numbered_words(1, 100), page_number=1), make_page(numbered_words(101, 100), page_number=2)]

    chunks = chunk(pages, chunk_size=150, overlap=30)

    assert (chunks[0].page_number, chunks[0].page_end) == (1, 2)
    # the second chunk starts at word 121 (step 150 - 30), which is on page 2
    assert chunks[1].text.split()[0] == word(121)
    assert (chunks[1].page_number, chunks[1].page_end) == (2, 2)


def test_chunks_never_mix_documents_and_ids_are_unique():
    pages = [make_page(numbered_words(1, 400), document_id="DOC001"),
             make_page(numbered_words(1, 400), document_id="DOC002", topic="wind", source_file="wind.pdf")]

    chunks = chunk(pages)

    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert {c.chunk_id for c in chunks if c.document_id == "DOC002"} >= {"DOC002_CHUNK_001"}
    assert all(c.topic == "wind" for c in chunks if c.document_id == "DOC002")


def test_pages_are_chunked_in_page_order_even_if_given_out_of_order():
    pages = [make_page("second page words here", page_number=2), make_page("first page words here", page_number=1)]

    assert chunk(pages)[0].text == "first page words here\n\nsecond page words here"


def test_paragraph_breaks_are_kept_inside_chunks():
    chunks = chunk([make_page("Heading\n\nFirst paragraph here.\n\nSecond one.")])

    assert chunks[0].text == "Heading\n\nFirst paragraph here.\n\nSecond one."


def test_exact_multiple_does_not_create_a_duplicate_tail_chunk():
    chunks = chunk([make_page(numbered_words(1, 150))], chunk_size=150, overlap=30)

    assert len(chunks) == 1


@pytest.mark.parametrize("size, overlap", [(0, 0), (100, 100), (100, 150), (100, -1), (1.5, 0)])
def test_invalid_settings_are_rejected(size, overlap):
    with pytest.raises(ValueError):
        chunk([make_page("some text")], chunk_size=size, overlap=overlap)
