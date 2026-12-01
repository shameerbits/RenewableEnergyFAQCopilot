from chunker import CHUNK_OVERLAP, CHUNK_SIZE, MIN_CHUNK_LENGTH, chunk
from document_loader import PageText


def make_page(text, page=4, source="solar-basics.pdf"):
    return PageText(text=text, source=source, title="Solar Energy Basics", publisher="NREL", page=page)


def make_sentences(count):
    return " ".join(f"Sentence number {n} explains one idea about solar panels." for n in range(1, count + 1))


def test_short_page_becomes_one_chunk_with_metadata():
    text = "Solar panels convert sunlight into electricity using photovoltaic cells."

    chunks = chunk([make_page(text)])

    assert len(chunks) == 1
    c = chunks[0]
    assert c.chunk_id == "solar-basics-p4-c1"
    assert (c.source, c.title, c.publisher, c.page, c.chunk_index) == (
        "solar-basics.pdf", "Solar Energy Basics", "NREL", 4, 1)
    assert c.text == text


def test_long_page_is_split_into_chunks_within_the_size_limit():
    chunks = chunk([make_page(make_sentences(40))])

    assert len(chunks) > 1
    assert all(len(c.text) <= CHUNK_SIZE for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(1, len(chunks) + 1))
    assert chunks[1].chunk_id == "solar-basics-p4-c2"


def overlap_length(first, second):
    """Length of the longest ending of `first` that is also the start of `second`."""
    for size in range(min(len(first), len(second)), 0, -1):
        if first.endswith(second[:size]):
            return size
    return 0


def test_chunks_overlap_and_keep_whole_sentences():
    chunks = chunk([make_page(make_sentences(40))])

    for first, second in zip(chunks, chunks[1:]):
        assert 0 < overlap_length(first.text, second.text) <= CHUNK_OVERLAP
    assert all(c.text.startswith("Sentence number") and c.text.endswith(".") for c in chunks)


def test_no_text_is_lost():
    text = make_sentences(40)

    chunks = chunk([make_page(text)])

    for n in range(1, 41):
        assert any(f"Sentence number {n} " in c.text for c in chunks)


def test_chunk_ids_are_unique_across_pages_and_files():
    pages = [make_page(make_sentences(20), page=1), make_page(make_sentences(20), page=2),
             make_page(make_sentences(20), page=1, source="wind-basics.pdf")]

    chunks = chunk(pages)

    ids = [c.chunk_id for c in chunks]
    assert len(ids) == len(set(ids))
    assert "wind-basics-p1-c1" in ids


def test_chunks_never_span_two_pages():
    pages = [make_page(make_sentences(20), page=1), make_page(make_sentences(20), page=2)]

    chunks = chunk(pages)

    assert {c.page for c in chunks} == {1, 2}
    assert all(f"-p{c.page}-" in c.chunk_id for c in chunks)


def test_tiny_pieces_are_dropped():
    assert chunk([make_page("x" * (MIN_CHUNK_LENGTH - 1))]) == []
    assert len(chunk([make_page("x" * MIN_CHUNK_LENGTH)])) == 1


def test_size_and_overlap_can_be_changed():
    chunks = chunk([make_page(make_sentences(10))], chunk_size=200, chunk_overlap=40)

    assert len(chunks) > 3
    assert all(len(c.text) <= 200 for c in chunks)


def test_no_pages_gives_no_chunks():
    assert chunk([]) == []
