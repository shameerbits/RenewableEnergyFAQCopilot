"""Vector store: a persistent ChromaDB collection holding chunk embeddings, text and metadata.

Each record is stored under its chunk_id. Records are written with upsert, so
running the index builder again updates existing chunks instead of creating
duplicates. The collection uses the cosine metric, and the index is kept on
disk (config.VECTOR_DB_PATH) so it is reused after the application restarts.
"""

import logging
from pathlib import Path

from . import config

logger = logging.getLogger(__name__)


class VectorStoreError(Exception):
    """Raised when the vector database cannot be opened, written or searched."""


def clean_metadata(metadata):
    """Keep only values ChromaDB accepts (str, int, float, bool); drop None."""
    return {key: value for key, value in metadata.items()
            if isinstance(value, (str, int, float, bool)) and value is not None}


class VectorStore:
    def __init__(self, path=config.VECTOR_DB_PATH, collection_name=config.COLLECTION_NAME,
                 distance_metric=config.DISTANCE_METRIC):
        self.path = Path(path)
        self.collection_name = collection_name
        try:
            import chromadb
            self.path.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self.path))
            self._collection = self._client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": distance_metric},
            )
        except Exception as error:
            raise VectorStoreError(
                f"Could not open vector store at '{self.path}': {error}") from error

    def upsert(self, ids, embeddings, documents, metadatas):
        """Insert or update records. All four lists must have the same length."""
        if not (len(ids) == len(embeddings) == len(documents) == len(metadatas)):
            raise VectorStoreError("ids, embeddings, documents and metadatas must have the same length.")
        if not ids:
            return
        try:
            self._collection.upsert(
                ids=list(ids),
                embeddings=list(embeddings),
                documents=list(documents),
                metadatas=[clean_metadata(m) for m in metadatas],
            )
        except Exception as error:
            raise VectorStoreError(f"Could not store records: {error}") from error

    def query(self, embedding, top_k=config.DEFAULT_TOP_K):
        """Return up to top_k nearest records as dicts: chunk_id, text, metadata, distance."""
        if self.count() == 0:
            return []
        try:
            response = self._collection.query(
                query_embeddings=[embedding],
                n_results=top_k,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as error:
            raise VectorStoreError(f"Similarity search failed: {error}") from error

        return [
            {"chunk_id": chunk_id, "text": text, "metadata": metadata or {}, "distance": distance}
            for chunk_id, text, metadata, distance in zip(
                response["ids"][0], response["documents"][0],
                response["metadatas"][0], response["distances"][0])
        ]

    def count(self):
        """Number of records in the collection."""
        try:
            return self._collection.count()
        except Exception as error:
            raise VectorStoreError(f"Could not count records: {error}") from error
