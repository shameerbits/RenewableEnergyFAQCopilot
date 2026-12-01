"""Document Loader: extracts text from the source PDFs page by page.

Only PDFs that are listed in the source register (data/source_register.csv)
are loaded, so the knowledge base contains approved documents only. The
register also provides the title and publisher attached to every page for
citations.
"""

import csv
import logging
from dataclasses import dataclass
from pathlib import Path

import pymupdf

logger = logging.getLogger(__name__)

REGISTER_FILE_NAME = "source_register.csv"
REQUIRED_COLUMNS = ("file_name", "title", "publisher")


@dataclass
class PageText:
    """The text of one PDF page and the metadata needed to cite it."""

    text: str
    source: str  # PDF file name, e.g. "irena-future-of-wind-2019.pdf"
    title: str
    publisher: str
    page: int  # 1-based page number


def read_register(register_path):
    """Read the source register and return {file_name: row}."""
    register_path = Path(register_path)
    if not register_path.is_file():
        raise FileNotFoundError(f"Source register not found: {register_path}")

    with open(register_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"Source register is missing columns: {', '.join(missing)}")

        register = {}
        for row in reader:
            name = (row["file_name"] or "").strip()
            if not name:
                continue  # ignore blank lines
            if None in row:
                raise ValueError(f"Source register: too many columns for {name} "
                                 "(put text that contains a comma in quotes)")
            if name in register:
                raise ValueError(f"Source register lists {name} more than once")
            if not (row["title"] or "").strip() or not (row["publisher"] or "").strip():
                raise ValueError(f"Source register: title and publisher are required for {name}")
            register[name] = {key: (value or "").strip() for key, value in row.items()}
    return register


def find_pdfs(directory):
    """Return the PDF files in a directory, sorted by name."""
    directory = Path(directory)
    if not directory.is_dir():
        raise FileNotFoundError(f"Raw document folder not found: {directory}")
    return sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")


def _extract_pages(pdf_path):
    """Return [(page_number, text), ...] for the pages of one PDF that contain text.

    Text is read block by block in reading order. Lines inside a block are
    separated by a newline and blocks by a blank line, which lets the text
    processor rebuild paragraphs later.
    """
    pages = []
    with pymupdf.open(pdf_path) as doc:
        if doc.needs_pass:
            raise ValueError("file is password protected")
        for page in doc:
            blocks = page.get_text("blocks", sort=True)
            texts = [b[4].strip() for b in blocks if b[6] == 0]  # block type 0 = text
            text = "\n\n".join(t for t in texts if t)
            if text:
                pages.append((page.number + 1, text))
    return pages


def load(directory, register_path=None):
    """Load every registered PDF in `directory` as a list of PageText.

    The register is expected next to the raw folder (data/source_register.csv)
    unless a path is given. Files that are not registered or cannot be read
    are logged and skipped so that one bad file does not stop ingestion.
    """
    directory = Path(directory)
    if register_path is None:
        register_path = directory.parent / REGISTER_FILE_NAME
    register = read_register(register_path)

    pages = []
    found = set()
    for pdf_path in find_pdfs(directory):
        name = pdf_path.name
        found.add(name)

        if name not in register:
            logger.warning("%s is not in the source register, skipped", name)
            continue

        try:
            extracted = _extract_pages(pdf_path)
        except Exception as error:  # a damaged PDF must not stop the other files
            logger.error("Could not read %s, skipped: %s", name, error)
            continue

        if not extracted:
            logger.warning("%s has no extractable text (scanned PDF?), skipped", name)
            continue

        info = register[name]
        for number, text in extracted:
            pages.append(PageText(text=text, source=name, title=info["title"],
                                  publisher=info["publisher"], page=number))

    for name in sorted(set(register) - found):
        logger.warning("%s is in the source register but not in %s", name, directory)

    return pages
