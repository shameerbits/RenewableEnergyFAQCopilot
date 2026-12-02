"""Configuration for embedding generation, the vector index and retrieval (Tasks 5-6).

All settings used by the retrieval package live here so that no module
hardcodes a model name, path or size. Change a value here (for example the
embedding model) and rebuild the index with:

    python -m src.retrieval.index_builder

Note: the same embedding model must be used for indexing and for queries.
Changing EMBEDDING_MODEL_NAME requires rebuilding the index.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Embedding model (runs locally, no paid API).
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# Input: processed chunks produced by Task 4 (src/ingestion).
PROCESSED_DATASET_PATH = PROJECT_ROOT / "data" / "processed" / "chunks.jsonl"

# Persistent ChromaDB storage location.
VECTOR_DB_PATH = PROJECT_ROOT / "data" / "vector_store" / "chroma_db"

# ChromaDB collection name and similarity metric.
COLLECTION_NAME = "renewable_energy_faq"
DISTANCE_METRIC = "cosine"

# Number of chunks embedded and stored per batch.
BATCH_SIZE = 64

# Number of chunks returned by a search (initial value, not tuned).
DEFAULT_TOP_K = 5

# Fields every chunk record must contain to be indexed.
REQUIRED_FIELDS = ("chunk_id", "document_id", "topic", "source_file", "page_number", "text")
