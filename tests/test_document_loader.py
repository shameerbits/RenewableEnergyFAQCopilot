import logging

import pytest

from src.ingestion.document_loader import load_documents, read_register


def test_load_attaches_register_metadata(tmp_path, make_pdf, make_register):
    raw = tmp_path / "raw"
    make_pdf(raw / "wind" / "wind.pdf", ["Wind turns the rotor."])
    make_register(tmp_path / "register.csv", [("DOC003", "wind.pdf", "wind", "wind")])

    pages, _ = load_documents(raw, tmp_path / "register.csv")

    p = pages[0]
    assert (p.document_id, p.source_file, p.topic, p.title, p.publisher, p.page_number) == (
        "DOC003", "wind.pdf", "wind", "Title of wind.pdf", "NREL", 1)


def test_load_skips_pdf_that_is_not_registered(tmp_path, make_pdf, make_register, caplog):
    raw = tmp_path / "raw"
    make_pdf(raw / "solar" / "approved.pdf", ["Registered document."])
    make_pdf(raw / "solar" / "other.pdf", ["Unregistered document."])
    make_register(tmp_path / "register.csv", [("DOC001", "approved.pdf", "solar", "solar")])

    with caplog.at_level(logging.WARNING):
        pages, report = load_documents(raw, tmp_path / "register.csv")

    assert {p.source_file for p in pages} == {"approved.pdf"}
    assert report.skipped == {"other.pdf": "not in the source register"}
    assert "other.pdf is not in the source register" in caplog.text


def test_load_reports_registered_file_that_is_missing(tmp_path, make_pdf, make_register):
    raw = tmp_path / "raw"
    make_pdf(raw / "solar" / "a.pdf", ["Some text."])
    make_register(tmp_path / "register.csv", [("DOC001", "a.pdf", "solar", "solar"),
                                              ("DOC002", "missing.pdf", "solar", "solar")])

    _, report = load_documents(raw, tmp_path / "register.csv")

    assert report.loaded == {"DOC001": 1}
    assert report.skipped["DOC002"].startswith("file not found")


def test_load_skips_pages_without_text(tmp_path, make_pdf, make_register):
    raw = tmp_path / "raw"
    make_pdf(raw / "solar" / "a.pdf", ["First page text.", "", "Third page text."])
    make_register(tmp_path / "register.csv", [("DOC001", "a.pdf", "solar", "solar")])

    pages, _ = load_documents(raw, tmp_path / "register.csv")

    assert [p.page_number for p in pages] == [1, 3]


def test_load_requires_register_and_folder(tmp_path):
    (tmp_path / "raw").mkdir()
    with pytest.raises(FileNotFoundError, match="Source register not found"):
        load_documents(tmp_path / "raw", tmp_path / "missing.csv")
    with pytest.raises(FileNotFoundError, match="Raw document folder not found"):
        load_documents(tmp_path / "nope", tmp_path / "missing.csv")


def test_read_register_handles_quoted_commas_and_extra_columns(tmp_path):
    path = tmp_path / "register.csv"
    path.write_text("document_id,file_name,folder,topic,title,publisher,url\n"
                    'DOC001,a.pdf,solar,solar,"Title, with comma",NREL,https://example.org/a.pdf\n\n',
                    encoding="utf-8")

    rows = read_register(path)

    assert len(rows) == 1
    assert rows[0]["title"] == "Title, with comma" and rows[0]["url"] == "https://example.org/a.pdf"


HEADER = "document_id,file_name,folder,topic,title,publisher\n"


@pytest.mark.parametrize("content, message", [
    ("document_id,file_name,title\nDOC001,a.pdf,A\n", "missing columns: folder, topic, publisher"),
    (HEADER + "DOC001,a.pdf,solar,solar,A,NREL\nDOC001,b.pdf,solar,solar,B,NREL\n", "DOC001 more than once"),
    (HEADER + "DOC001,a.pdf,solar,solar,A,NREL\nDOC002,a.pdf,solar,solar,B,NREL\n", "a.pdf more than once"),
    (HEADER + "DOC001,a.pdf,solar,,A,NREL\n", "topic must not be empty"),
    (HEADER + "DOC001,a.pdf,solar,solar,A title, unquoted,NREL\n", "too many columns"),
])
def test_read_register_rejects_invalid_registers(tmp_path, content, message):
    path = tmp_path / "register.csv"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        read_register(path)


def test_the_real_source_register_is_valid():
    from src.ingestion.ingestion_pipeline import REGISTER_PATH

    rows = read_register(REGISTER_PATH)

    assert 10 <= len(rows) <= 20
    assert all(r["url"].startswith("https://") for r in rows)
    assert {r["folder"] for r in rows} <= {"solar", "wind", "batteries", "renewable_energy_basics", "energy_efficiency"}
