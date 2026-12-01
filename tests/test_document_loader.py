import logging

import pytest

from document_loader import find_pdfs, load, read_register


@pytest.fixture
def raw_dir(tmp_path):
    folder = tmp_path / "raw"
    folder.mkdir()
    return folder


def test_load_attaches_register_metadata_and_page_numbers(raw_dir, make_pdf, make_register):
    make_pdf(raw_dir / "solar.pdf", ["Solar cells convert sunlight.", "Panels are wired in series."])
    make_register(raw_dir.parent / "source_register.csv", ["solar.pdf"])

    pages = load(raw_dir)

    assert [p.page for p in pages] == [1, 2]
    assert all(p.source == "solar.pdf" for p in pages)
    assert all(p.title == "Title of solar.pdf" and p.publisher == "NREL" for p in pages)
    assert "Solar cells convert sunlight." in pages[0].text
    assert "Panels are wired in series." in pages[1].text


def test_load_reads_register_from_given_path(raw_dir, tmp_path, make_pdf, make_register):
    make_pdf(raw_dir / "wind.pdf", ["Wind turns the rotor."])
    register = tmp_path / "elsewhere" / "register.csv"
    register.parent.mkdir()
    make_register(register, ["wind.pdf"])

    pages = load(raw_dir, register)

    assert len(pages) == 1


def test_load_skips_pdf_that_is_not_registered(raw_dir, make_pdf, make_register, caplog):
    make_pdf(raw_dir / "solar.pdf", ["Registered document."])
    make_pdf(raw_dir / "other.pdf", ["Unregistered document."])
    make_register(raw_dir.parent / "source_register.csv", ["solar.pdf"])

    with caplog.at_level(logging.WARNING):
        pages = load(raw_dir)

    assert {p.source for p in pages} == {"solar.pdf"}
    assert "other.pdf is not in the source register" in caplog.text


def test_load_skips_unreadable_pdf_and_continues(raw_dir, make_pdf, make_register, caplog):
    make_pdf(raw_dir / "good.pdf", ["A readable document."])
    (raw_dir / "broken.pdf").write_bytes(b"this is not a pdf")
    make_register(raw_dir.parent / "source_register.csv", ["broken.pdf", "good.pdf"])

    with caplog.at_level(logging.ERROR):
        pages = load(raw_dir)

    assert {p.source for p in pages} == {"good.pdf"}
    assert "Could not read broken.pdf" in caplog.text


def test_load_skips_pages_without_text(raw_dir, make_pdf, make_register):
    make_pdf(raw_dir / "solar.pdf", ["First page text.", "", "Third page text."])
    make_register(raw_dir.parent / "source_register.csv", ["solar.pdf"])

    pages = load(raw_dir)

    assert [p.page for p in pages] == [1, 3]


def test_load_skips_pdf_with_no_text_at_all(raw_dir, make_pdf, make_register, caplog):
    make_pdf(raw_dir / "scan.pdf", ["", ""])
    make_register(raw_dir.parent / "source_register.csv", ["scan.pdf"])

    with caplog.at_level(logging.WARNING):
        pages = load(raw_dir)

    assert pages == []
    assert "no extractable text" in caplog.text


def test_load_warns_about_registered_file_that_is_missing(raw_dir, make_pdf, make_register, caplog):
    make_pdf(raw_dir / "solar.pdf", ["Some text."])
    make_register(raw_dir.parent / "source_register.csv", ["solar.pdf", "missing.pdf"])

    with caplog.at_level(logging.WARNING):
        load(raw_dir)

    assert "missing.pdf is in the source register but not in" in caplog.text


def test_load_requires_register_and_folder(raw_dir, tmp_path):
    with pytest.raises(FileNotFoundError, match="Source register not found"):
        load(raw_dir)
    with pytest.raises(FileNotFoundError, match="Raw document folder not found"):
        find_pdfs(tmp_path / "does-not-exist")


def test_find_pdfs_is_sorted_and_ignores_other_files(raw_dir):
    for name in ("b.pdf", "a.PDF", "notes.txt"):
        (raw_dir / name).write_bytes(b"")

    assert [p.name for p in find_pdfs(raw_dir)] == ["a.PDF", "b.pdf"]


def test_read_register_returns_rows_by_file_name(tmp_path):
    path = tmp_path / "register.csv"
    path.write_text(
        "file_name,title,publisher,year\n"
        'a.pdf,"Title, with comma",NREL,2020\n',
        encoding="utf-8",
    )

    register = read_register(path)

    assert register["a.pdf"]["title"] == "Title, with comma"
    assert register["a.pdf"]["year"] == "2020"


@pytest.mark.parametrize("content, message", [
    ("file_name,title\na.pdf,A\n", "missing columns: publisher"),
    ("file_name,title,publisher\na.pdf,A,NREL\na.pdf,B,NREL\n", "more than once"),
    ("file_name,title,publisher\na.pdf,,NREL\n", "title and publisher are required"),
    ("file_name,title,publisher\na.pdf,A title, with an unquoted comma,NREL\n", "too many columns"),
])
def test_read_register_rejects_invalid_registers(tmp_path, content, message):
    path = tmp_path / "register.csv"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        read_register(path)
