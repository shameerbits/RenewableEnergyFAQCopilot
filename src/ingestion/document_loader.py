"""Document Loader: extracts text from the source PDFs page by page.

Only PDFs listed in the source register (data/source_register.csv) are
loaded, so the knowledge base contains approved documents only. Each register
row says which topic folder under data/raw/ holds the file, and provides the
document ID, topic, title and publisher attached to every page.

A file that is missing, damaged, password protected or has no extractable
text is logged and skipped; it never stops the rest of the run.
"""

import csv
import logging
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ("document_id", "file_name", "folder", "topic", "title", "publisher")


class DocumentLoadError(Exception):
    """A single PDF could not be turned into text."""


@dataclass
class PageText:
    """The text of one PDF page and the metadata needed to cite it."""

    document_id: str  # e.g. "DOC001"
    source_file: str  # PDF file name, e.g. "irena_future_of_wind_2019.pdf"
    topic: str
    title: str
    publisher: str
    page_number: int  # 1-based
    text: str


@dataclass
class LoadReport:
    """What happened to each registered document during loading."""

    loaded: dict = field(default_factory=dict)  # document_id -> pages with text
    skipped: dict = field(default_factory=dict)  # document_id or file name -> reason


def read_register(register_path):
    """Read the source register and return its rows in file order, validated."""
    register_path = Path(register_path)
    if not register_path.is_file():
        raise FileNotFoundError(f"Source register not found: {register_path}")

    with open(register_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"Source register is missing columns: {', '.join(missing)}")

        rows, seen_ids, seen_files = [], set(), set()
        for row in reader:
            if None in row:
                raise ValueError(f"Source register: too many columns in row {reader.line_num} "
                                 "(put text that contains a comma in quotes)")
            row = {key: (value or "").strip() for key, value in row.items()}
            if not any(row.values()):
                continue  # blank line
            empty = [c for c in REQUIRED_COLUMNS if not row[c]]
            if empty:
                raise ValueError(f"Source register row {reader.line_num}: "
                                 f"{', '.join(empty)} must not be empty")
            if row["document_id"] in seen_ids:
                raise ValueError(f"Source register lists {row['document_id']} more than once")
            if row["file_name"] in seen_files:
                raise ValueError(f"Source register lists {row['file_name']} more than once")
            seen_ids.add(row["document_id"])
            seen_files.add(row["file_name"])
            rows.append(row)
    return rows


def extract_pages(pdf_path):
    """Return [(page_number, text), ...] for the pages of one PDF that contain text.

    Text is read block by block in reading order. Lines inside a block are
    separated by a newline and blocks by a blank line, which lets the text
    processor rebuild paragraphs and keep headings separate.

    Raises DocumentLoadError if the file cannot be opened, is password
    protected, or contains no extractable text at all (e.g. a scanned PDF).
    """
    pdf_path = Path(pdf_path)
    try:
        doc = pymupdf.open(pdf_path)
    except Exception as error:
        raise DocumentLoadError(f"cannot open {pdf_path.name}: {error}") from error

    pages = []
    with doc:
        if doc.needs_pass:
            raise DocumentLoadError(f"{pdf_path.name} is password protected")
        if doc.page_count == 0:
            raise DocumentLoadError(f"{pdf_path.name} has no pages")
        for page in doc:
            try:
                blocks = page.get_text("blocks", sort=True)
            except Exception as error:  # one broken page must not lose the others
                logger.warning("%s page %d could not be read: %s", pdf_path.name, page.number + 1, error)
                continue
            texts = [b[4].strip() for b in blocks if b[6] == 0]  # block type 0 = text
            text = "\n\n".join(t for t in texts if t)
            if text:
                pages.append((page.number + 1, text))

    if not pages:
        raise DocumentLoadError(f"{pdf_path.name} has no extractable text (scanned PDF?)")
    return pages


def load_documents(raw_dir, register_path):
    """Load every registered PDF under raw_dir.

    Returns (pages, report): a list of PageText in register order and a
    LoadReport describing which documents were loaded or skipped and why.
    """
    raw_dir = Path(raw_dir)
    if not raw_dir.is_dir():
        raise FileNotFoundError(f"Raw document folder not found: {raw_dir}")
    register = read_register(register_path)

    pages, report = [], LoadReport()
    registered_paths = set()
    for row in register:
        doc_id = row["document_id"]
        pdf_path = raw_dir / row["folder"] / row["file_name"]
        registered_paths.add(pdf_path.resolve())

        if not pdf_path.is_file():
            report.skipped[doc_id] = f"file not found: {pdf_path}"
            logger.warning("%s (%s) is in the register but not on disk, skipped", doc_id, pdf_path)
            continue
        try:
            extracted = extract_pages(pdf_path)
        except DocumentLoadError as error:
            report.skipped[doc_id] = str(error)
            logger.error("%s skipped: %s", doc_id, error)
            continue

        report.loaded[doc_id] = len(extracted)
        for number, text in extracted:
            pages.append(PageText(document_id=doc_id, source_file=row["file_name"],
                                  topic=row["topic"], title=row["title"],
                                  publisher=row["publisher"], page_number=number, text=text))

    for pdf_path in sorted(raw_dir.rglob("*")):
        if pdf_path.suffix.lower() == ".pdf" and pdf_path.resolve() not in registered_paths:
            report.skipped[pdf_path.name] = "not in the source register"
            logger.warning("%s is not in the source register, skipped", pdf_path)

    return pages, report
