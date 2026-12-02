"""Index builder: reads the processed chunks, embeds them and stores them in the vector index.

    data/processed/chunks.jsonl  ->  read JSONL records  ->  validate chunks
        ->  extract text  ->  generate embeddings  ->  store vectors, chunk IDs,
        text and metadata in ChromaDB  ->  persistent vector index

Run it from the project root with:

    python -m src.retrieval.index_builder

Malformed or incomplete records are not indexed. They are listed in the
summary with their line number and the reason, so no record is lost silently.
Running the builder again updates existing records (upsert by chunk_id).
"""

import argparse
import json
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .embedding_service import EmbeddingError, get_embedding_service
from .vector_store import VectorStore, VectorStoreError

logger = logging.getLogger(__name__)


@dataclass
class LoadResult:
    records: list = field(default_factory=list)      # valid chunk records
    lines_read: int = 0                              # non-blank lines in the file
    rejected: list = field(default_factory=list)     # (line_number, reason)


@dataclass
class IndexReport:
    input_path: Path
    chunks_loaded: int = 0
    chunks_validated: int = 0
    embeddings_generated: int = 0
    chunks_indexed: int = 0
    collection_count: int = 0
    rejected: list = field(default_factory=list)
    failed: list = field(default_factory=list)       # (chunk_id, reason) for embed/store failures


def validate_record(record, seen_ids):
    """Return a reason string if the record cannot be indexed, else None."""
    if not isinstance(record, dict):
        return "record is not a JSON object"
    missing = [name for name in config.REQUIRED_FIELDS if name not in record]
    if missing:
        return f"missing field(s): {', '.join(missing)}"
    if not isinstance(record["text"], str) or not record["text"].strip():
        return "empty text"
    chunk_id = record["chunk_id"]
    if not isinstance(chunk_id, str) or not chunk_id.strip():
        return "empty chunk_id"
    if chunk_id in seen_ids:
        return f"duplicate chunk_id {chunk_id}"
    for name in ("document_id", "topic", "source_file"):
        if not isinstance(record[name], str) or not record[name].strip():
            return f"empty {name}"
    return None


def load_chunks(path=config.PROCESSED_DATASET_PATH):
    """Read and validate chunks.jsonl. Raises FileNotFoundError if the file does not exist."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(
            f"Processed dataset not found: {path}. Run python -m src.ingestion.ingestion_pipeline first.")

    result = LoadResult()
    seen_ids = set()
    with open(path, encoding="utf-8") as f:
        for line_number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            result.lines_read += 1
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                result.rejected.append((line_number, f"invalid JSON ({error.msg})"))
                continue
            reason = validate_record(record, seen_ids)
            if reason:
                result.rejected.append((line_number, reason))
                continue
            seen_ids.add(record["chunk_id"])
            result.records.append(record)
    return result


def record_metadata(record):
    """All chunk fields except the text itself (the text is stored as the document)."""
    return {key: value for key, value in record.items() if key != "text"}


def build_index(input_path=config.PROCESSED_DATASET_PATH, db_path=config.VECTOR_DB_PATH,
                collection_name=config.COLLECTION_NAME, batch_size=config.BATCH_SIZE,
                embedding_service=None, vector_store=None):
    """Load, validate, embed and store all chunks. Returns an IndexReport."""
    report = IndexReport(input_path=Path(input_path))
    loaded = load_chunks(input_path)
    report.chunks_loaded = loaded.lines_read
    report.chunks_validated = len(loaded.records)
    report.rejected = loaded.rejected

    embedding_service = embedding_service or get_embedding_service()
    vector_store = vector_store or VectorStore(db_path, collection_name)

    records = loaded.records
    for start in range(0, len(records), batch_size):
        batch = records[start:start + batch_size]
        try:
            vectors = embedding_service.embed_documents([r["text"] for r in batch], batch_size)
        except EmbeddingError as error:
            report.failed.extend((r["chunk_id"], f"embedding failed: {error}") for r in batch)
            continue
        report.embeddings_generated += len(vectors)
        try:
            vector_store.upsert(
                ids=[r["chunk_id"] for r in batch],
                embeddings=vectors,
                documents=[r["text"] for r in batch],
                metadatas=[record_metadata(r) for r in batch],
            )
        except VectorStoreError as error:
            report.failed.extend((r["chunk_id"], f"storing failed: {error}") for r in batch)
            continue
        report.chunks_indexed += len(batch)
        logger.info("Indexed %d / %d chunks", report.chunks_indexed, len(records))

    report.collection_count = vector_store.count()
    return report


def _display_path(path):
    path = Path(path).resolve()
    try:
        return path.relative_to(config.PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def print_summary(report, db_path):
    print("Renewable Energy FAQ Copilot - Index Builder")
    print()
    print(f"Input dataset: {_display_path(report.input_path)}")
    print(f"Vector index:  {_display_path(db_path)} (collection '{config.COLLECTION_NAME}')")
    print(f"Embedding model: {config.EMBEDDING_MODEL_NAME}")
    print()
    print(f"Chunks loaded: {report.chunks_loaded}")
    print(f"Chunks validated: {report.chunks_validated}")
    print(f"Embeddings generated: {report.embeddings_generated}")
    print(f"Chunks indexed: {report.chunks_indexed}")
    print(f"Records in collection: {report.collection_count}")

    if report.rejected:
        print()
        print(f"Rejected records: {len(report.rejected)}")
        for line_number, reason in report.rejected:
            print(f"  - line {line_number}: {reason}")
    if report.failed:
        print()
        print(f"Failed records: {len(report.failed)}")
        for chunk_id, reason in report.failed:
            print(f"  - {chunk_id}: {reason}")

    print()
    if report.chunks_indexed and not report.failed:
        print("Vector index created successfully.")
    elif report.chunks_indexed:
        print("Vector index created with failures (see above).")
    else:
        print("Vector index was not created: no chunks were indexed.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the vector index from data/processed/chunks.jsonl.")
    parser.add_argument("--input", type=Path, default=config.PROCESSED_DATASET_PATH)
    parser.add_argument("--db-path", type=Path, default=config.VECTOR_DB_PATH)
    parser.add_argument("--batch-size", type=int, default=config.BATCH_SIZE)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    for noisy in ("httpx", "huggingface_hub", "sentence_transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    try:
        report = build_index(args.input, args.db_path, batch_size=args.batch_size)
    except (FileNotFoundError, EmbeddingError, VectorStoreError) as error:
        logger.error("%s", error)
        return 1
    print_summary(report, args.db_path)
    return 0 if report.chunks_indexed and not report.failed else 1


if __name__ == "__main__":
    sys.exit(main())
