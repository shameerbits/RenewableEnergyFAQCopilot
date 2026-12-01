"""Ingestion pipeline: runs the offline document processing steps in order.

    data/raw/*.pdf  ->  document_loader  ->  text_processor  ->  chunker
                    ->  data/processed/chunks.jsonl

Run it from the project root with:

    python ingestion_pipeline.py

The output has one JSON object per line with the fields chunk_id, source,
title, publisher, page, chunk_index and text.
"""

import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

from chunker import chunk
from document_loader import find_pdfs, load
from text_processor import clean_pages

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
REGISTER_PATH = PROJECT_ROOT / "data" / "source_register.csv"
OUTPUT_PATH = PROJECT_ROOT / "data" / "processed" / "chunks.jsonl"


def write_chunks(chunks, output_path):
    """Write the chunks to a JSON Lines file, one chunk per line."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        for item in chunks:
            f.write(json.dumps(asdict(item), ensure_ascii=False) + "\n")


def run_pipeline(raw_dir=RAW_DIR, register_path=REGISTER_PATH, output_path=OUTPUT_PATH):
    """Load, clean and chunk the registered PDFs, write chunks.jsonl and return the chunks.

    If no chunks are produced, the output file is left untouched.
    """
    pdf_count = len(find_pdfs(raw_dir))

    pages = clean_pages(load(raw_dir, register_path))
    chunks = chunk(pages)

    if not chunks:
        logger.error("No chunks were created. Add PDFs to %s and list them in %s.",
                     raw_dir, register_path)
        return []

    write_chunks(chunks, output_path)

    processed = len({c.source for c in chunks})
    print("Ingestion summary")
    print(f"  PDFs found:       {pdf_count}")
    print(f"  Files processed:  {processed}")
    print(f"  Files skipped:    {pdf_count - processed}")
    print(f"  Pages with text:  {len(pages)}")
    print(f"  Chunks written:   {len(chunks)}")
    print(f"  Output file:      {output_path}")
    return chunks


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        chunks = run_pipeline(RAW_DIR, REGISTER_PATH, OUTPUT_PATH)
    except (FileNotFoundError, ValueError) as error:
        logger.error("%s", error)
        return 1
    return 0 if chunks else 1


if __name__ == "__main__":
    sys.exit(main())
