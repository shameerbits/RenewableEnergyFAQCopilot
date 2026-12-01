import csv

import pymupdf
import pytest


REGISTER_COLUMNS = ["document_id", "file_name", "folder", "topic", "title", "publisher"]


@pytest.fixture
def make_pdf():
    """Create a small PDF with one text block per page, plus an optional header and footer."""

    def _make_pdf(path, pages, header=None, footer=None):
        path.parent.mkdir(parents=True, exist_ok=True)
        doc = pymupdf.open()
        for number, text in enumerate(pages, start=1):
            page = doc.new_page()
            if header:
                page.insert_text((72, 40), header, fontsize=9)
            if text:
                page.insert_textbox(pymupdf.Rect(72, 72, 523, 760), text, fontsize=10)
            if footer:
                page.insert_text((72, 810), f"{footer} {number}", fontsize=9)
        doc.save(path)
        doc.close()

    return _make_pdf


@pytest.fixture
def make_register():
    """Write a source register CSV. Each entry is (document_id, file_name, folder, topic)."""

    def _make_register(path, entries):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(REGISTER_COLUMNS)
            for doc_id, file_name, folder, topic in entries:
                writer.writerow([doc_id, file_name, folder, topic, f"Title of {file_name}", "NREL"])

    return _make_register
