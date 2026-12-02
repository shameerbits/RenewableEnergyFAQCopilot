"""Ingestion pipeline: runs the offline document processing steps in order.

    data/raw/<topic>/*.pdf  ->  load (document_loader)  ->  clean (text_processor)
        ->  chunk + metadata (chunker)  ->  data/processed/chunks.jsonl

Run it from the project root with:

    python -m src.ingestion.ingestion_pipeline
    python -m src.ingestion.ingestion_pipeline --chunk-size 200 --overlap 40

Each line of chunks.jsonl is one chunk: chunk_id, document_id, topic,
source_file, title, publisher, page_number, page_end, chunk_index,
word_count and text. A run report (documents loaded/skipped, chunk counts,
settings) is written next to it as ingestion_report.json.
"""

import argparse
import json
import logging
import sys
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .chunker import DEFAULT_CHUNK_SIZE, DEFAULT_OVERLAP, chunk
from .document_loader import load_documents
from .text_processor import clean_pages

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
REGISTER_PATH = PROJECT_ROOT / "data" / "source_register.csv"
OUTPUT_PATH = PROJECT_ROOT / "data" / "processed" / "chunks.jsonl"


def write_chunks(chunks, output_path):
    """Write the chunks to a JSON Lines file, one chunk per line."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8", newline="\n") as f:
        for item in chunks:
            f.write(json.dumps(asdict(item), ensure_ascii=False) + "\n")


def build_report(load_report, pages, chunks, chunk_size, overlap, output_path):
    per_document = Counter(c.document_id for c in chunks)
    return {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "settings": {"chunk_size_words": chunk_size, "overlap_words": overlap},
        "documents_loaded": len(load_report.loaded),
        "documents_skipped": load_report.skipped,
        "pages_with_text": len(pages),
        "chunks_written": len(chunks),
        "chunks_per_document": dict(sorted(per_document.items())),
        "chunks_per_topic": dict(sorted(Counter(c.topic for c in chunks).items())),
        "output_file": _display_path(output_path),
    }


def _display_path(path):
    """Path relative to the project root when possible, so reports read the same on every machine."""
    path = Path(path).resolve()
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def run_pipeline(raw_dir=RAW_DIR, register_path=REGISTER_PATH, output_path=OUTPUT_PATH,
                 chunk_size=DEFAULT_CHUNK_SIZE, overlap=DEFAULT_OVERLAP):
    """Load, clean and chunk the registered PDFs, write chunks.jsonl and return (chunks, report).

    If no chunks are produced, the existing output file is left untouched.
    """
    pages, load_report = load_documents(raw_dir, register_path)
    pages = clean_pages(pages)
    chunks = chunk(pages, chunk_size=chunk_size, overlap=overlap)
    report = build_report(load_report, pages, chunks, chunk_size, overlap, output_path)

    if not chunks:
        logger.error("No chunks were created. Add PDFs under %s and list them in %s.",
                     raw_dir, register_path)
        return [], report

    write_chunks(chunks, output_path)
    report_path = Path(output_path).with_name("ingestion_report.json")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return chunks, report


def print_summary(report):
    print("Ingestion summary")
    print(f"  Chunk size / overlap: {report['settings']['chunk_size_words']} / "
          f"{report['settings']['overlap_words']} words")
    print(f"  Documents loaded:     {report['documents_loaded']}")
    print(f"  Documents skipped:    {len(report['documents_skipped'])}")
    for name, reason in report["documents_skipped"].items():
        print(f"    - {name}: {reason}")
    print(f"  Pages with text:      {report['pages_with_text']}")
    print(f"  Chunks written:       {report['chunks_written']}")
    for topic, count in report["chunks_per_topic"].items():
        print(f"    - {topic}: {count}")
    print(f"  Output file:          {report['output_file']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build data/processed/chunks.jsonl from the registered PDFs.")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--register", type=Path, default=REGISTER_PATH)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE, help="words per chunk")
    parser.add_argument("--overlap", type=int, default=DEFAULT_OVERLAP, help="words shared by adjacent chunks")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        chunks, report = run_pipeline(args.raw_dir, args.register, args.output,
                                      args.chunk_size, args.overlap)
    except (FileNotFoundError, ValueError) as error:
        logger.error("%s", error)
        return 1
    print_summary(report)
    return 0 if chunks else 1


if __name__ == "__main__":
    sys.exit(main())
