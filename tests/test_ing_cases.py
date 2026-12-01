"""The documented ingestion test cases ING-01 .. ING-07 (see docs/testing/ingestion_test_results.md)."""

import logging

import pymupdf
import pytest

from src.ingestion.chunker import chunk
from src.ingestion.document_loader import DocumentLoadError, extract_pages, load_documents
from src.ingestion.ingestion_pipeline import run_pipeline
from src.ingestion.text_processor import clean_pages, clean_text
from tests.helpers import make_page, numbered_words


def test_ING01_valid_pdf_text_is_extracted(tmp_path, make_pdf):
    pdf = tmp_path / "solar.pdf"
    make_pdf(pdf, ["Solar photovoltaic systems convert sunlight directly into electricity."])

    pages = extract_pages(pdf)

    assert pages == [(1, "Solar photovoltaic systems convert sunlight directly into electricity.")]


def test_ING02_multi_page_pdf_keeps_page_numbers(tmp_path, make_pdf, make_register):
    raw = tmp_path / "raw"
    make_pdf(raw / "solar" / "guide.pdf", ["Page one: panels.", "Page two: inverters.", "Page three: batteries."])
    make_register(tmp_path / "register.csv", [("DOC001", "guide.pdf", "solar", "solar")])

    pages, report = load_documents(raw, tmp_path / "register.csv")

    assert [(p.page_number, p.text) for p in pages] == [
        (1, "Page one: panels."), (2, "Page two: inverters."), (3, "Page three: batteries.")]
    assert all(p.document_id == "DOC001" and p.topic == "solar" for p in pages)
    assert report.loaded == {"DOC001": 3}


def test_ING03_excessive_whitespace_is_cleaned():
    raw = ("Wind   turbines\thave  three\n\n\n\n   blades.\n\n\n"
           "The nacelle holds the gear-\nbox   and   generator.   \n\n \t \n")

    assert clean_text(raw) == "Wind turbines have three\n\nblades.\n\nThe nacelle holds the gearbox and generator."


def test_ING03_whitespace_in_a_real_pdf_is_cleaned(tmp_path, make_pdf, make_register):
    raw = tmp_path / "raw"
    text = "Rooftop    solar   systems\n\n\n\nneed     a    shadow-free\t\tarea."
    make_pdf(raw / "solar" / "rooftop.pdf", [text])
    make_register(tmp_path / "register.csv", [("DOC001", "rooftop.pdf", "solar", "solar_installation")])

    pages, _ = load_documents(raw, tmp_path / "register.csv")
    cleaned = clean_pages(pages)

    assert "  " not in cleaned[0].text and "\t" not in cleaned[0].text
    assert " ".join(cleaned[0].text.split()) == "Rooftop solar systems need a shadow-free area."


def test_ING04_long_document_gives_multiple_chunks(tmp_path, make_pdf, make_register):
    raw = tmp_path / "raw"
    pages = [numbered_words(1 + 300 * n, 300) for n in range(4)]  # 1,200 words on 4 pages
    make_pdf(raw / "wind" / "long.pdf", pages)
    make_register(tmp_path / "register.csv", [("DOC007", "long.pdf", "wind", "wind")])

    chunks, report = run_pipeline(raw, tmp_path / "register.csv", tmp_path / "chunks.jsonl",
                                  chunk_size=150, overlap=30)

    # 1,200 words, step 120 -> chunks start at 0,120,...,1080 -> 10 chunks
    assert len(chunks) == 10 == report["chunks_written"]
    assert [c.chunk_id for c in chunks[:2]] == ["DOC007_CHUNK_001", "DOC007_CHUNK_002"]
    assert chunks[0].page_number == 1 and chunks[-1].page_end == 4
    assert all(c.word_count <= 150 for c in chunks)


@pytest.mark.parametrize("size, overlap", [(150, 30), (500, 100), (50, 0)])
def test_ING05_adjacent_chunks_share_exactly_the_overlap(size, overlap):
    pages = [make_page(numbered_words(1, 700), page_number=1), make_page(numbered_words(701, 700), page_number=2)]

    chunks = chunk(pages, chunk_size=size, overlap=overlap)

    assert len(chunks) > 1
    for first, second in zip(chunks, chunks[1:]):
        a, b = first.text.split(), second.text.split()
        assert len(a) == size
        if overlap:
            assert a[-overlap:] == b[:overlap]
        assert a[-overlap - 1] not in b  # no more than the intended overlap
    # every word survives
    assert {w for c in chunks for w in c.text.split()} == set(numbered_words(1, 1400).split())


def test_ING06_unreadable_pdf_is_skipped_and_others_continue(tmp_path, make_pdf, make_register, caplog):
    raw = tmp_path / "raw"
    (raw / "solar").mkdir(parents=True)
    (raw / "solar" / "broken.pdf").write_bytes(b"%PDF-1.4 this file is corrupted \x00\x01")
    make_pdf(raw / "solar" / "good.pdf", ["A readable document about solar panels and their components."])
    locked = pymupdf.open()
    locked.new_page().insert_text((72, 72), "secret")
    locked.save(raw / "solar" / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256,
                owner_pw="owner", user_pw="user")
    make_register(tmp_path / "register.csv", [("DOC001", "broken.pdf", "solar", "solar"),
                                              ("DOC002", "good.pdf", "solar", "solar"),
                                              ("DOC003", "locked.pdf", "solar", "solar")])

    with caplog.at_level(logging.ERROR):
        chunks, report = run_pipeline(raw, tmp_path / "register.csv", tmp_path / "chunks.jsonl")

    assert {c.document_id for c in chunks} == {"DOC002"}
    assert set(report["documents_skipped"]) == {"DOC001", "DOC003"}
    assert "password protected" in report["documents_skipped"]["DOC003"]
    assert "DOC001 skipped" in caplog.text
    with pytest.raises(DocumentLoadError):
        extract_pages(raw / "solar" / "broken.pdf")


def test_ING07_empty_pdf_and_empty_text_are_rejected(tmp_path, make_pdf, make_register, caplog):
    raw = tmp_path / "raw"
    make_pdf(raw / "solar" / "blank.pdf", ["", ""])  # pages but no text (like a scanned PDF)
    (raw / "solar" / "zero.pdf").write_bytes(b"")  # 0-byte file
    make_register(tmp_path / "register.csv", [("DOC001", "blank.pdf", "solar", "solar"),
                                              ("DOC002", "zero.pdf", "solar", "solar")])
    output = tmp_path / "chunks.jsonl"
    output.write_text("previous run\n", encoding="utf-8")

    with caplog.at_level(logging.ERROR):
        chunks, report = run_pipeline(raw, tmp_path / "register.csv", output)

    assert chunks == []
    assert "no extractable text" in report["documents_skipped"]["DOC001"]
    assert "DOC002" in report["documents_skipped"]
    assert output.read_text(encoding="utf-8") == "previous run\n"  # not overwritten with nothing
    assert "No chunks were created" in caplog.text
    # empty / whitespace-only text at the cleaning and chunking stages
    assert clean_text(" \n\n \t ") == ""
    assert chunk([]) == []
    assert clean_pages([make_page("   \n\n  ")]) == []
