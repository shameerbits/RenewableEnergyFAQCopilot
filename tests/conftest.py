import csv

import pymupdf
import pytest


@pytest.fixture
def make_pdf():
    """Create a small PDF with one text block per page, plus an optional header and footer."""

    def _make_pdf(path, pages, header=None, footer=None):
        doc = pymupdf.open()
        for number, text in enumerate(pages, start=1):
            page = doc.new_page()
            if header:
                page.insert_text((72, 40), header, fontsize=9)
            if text:
                page.insert_textbox(pymupdf.Rect(72, 72, 523, 760), text, fontsize=11)
            if footer:
                page.insert_text((72, 810), f"{footer} {number}", fontsize=9)
        doc.save(path)
        doc.close()

    return _make_pdf


@pytest.fixture
def make_register():
    """Write a source register CSV with the given file names (title and publisher are generated)."""

    def _make_register(path, file_names):
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["file_name", "title", "publisher"])
            for name in file_names:
                writer.writerow([name, f"Title of {name}", "NREL"])

    return _make_register
