"""Semantic retriever: finds the chunks most similar in meaning to a user query.

    query  ->  validate  ->  embed with the same model as the chunks
        ->  similarity search in the vector index  ->  structured results

Usage (the interface for Task 7 / Task 8):

    from src.retrieval import Retriever

    retriever = Retriever()
    results = retriever.search(query="How does a solar panel generate electricity?", top_k=5)

Returns:

    {
      "query": "How does a solar panel generate electricity?",
      "results": [
        {"chunk_id": ..., "document_id": ..., "source_file": ..., "topic": ...,
         "page_number": ..., "text": ..., "score": ..., plus title, publisher,
         page_end, chunk_index and word_count when present}
      ]
    }

Results are ordered from most to least similar. "score" is the cosine
similarity (1 - ChromaDB cosine distance): higher means more similar. If the
index is empty, "results" is an empty list.
"""

import logging

from . import config
from .embedding_service import EmbeddingError, get_embedding_service
from .vector_store import VectorStore, VectorStoreError

logger = logging.getLogger(__name__)


class RetrievalError(Exception):
    """Raised when the query cannot be embedded or the vector index cannot be searched."""


class Retriever:
    def __init__(self, embedding_service=None, vector_store=None):
        self.embedding_service = embedding_service or get_embedding_service()
        self._vector_store = vector_store

    @property
    def vector_store(self):
        """The vector index, opened on first use."""
        if self._vector_store is None:
            try:
                self._vector_store = VectorStore()
            except VectorStoreError as error:
                raise RetrievalError(str(error)) from error
        return self._vector_store

    def search(self, query, top_k=config.DEFAULT_TOP_K):
        """Return the top_k chunks most similar to the query, with their source metadata."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string.")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be a positive integer.")
        query = query.strip()

        try:
            query_vector = self.embedding_service.embed_text(query)
            hits = self.vector_store.query(query_vector, top_k)
        except (EmbeddingError, VectorStoreError) as error:
            logger.error("Retrieval failed: %s", error)
            raise RetrievalError(f"Retrieval failed: {error}") from error

        return {"query": query, "results": [self._to_result(hit) for hit in hits]}

    @staticmethod
    def _to_result(hit):
        metadata = hit["metadata"]
        result = {
            "chunk_id": hit["chunk_id"],
            "document_id": metadata.get("document_id"),
            "source_file": metadata.get("source_file"),
            "topic": metadata.get("topic"),
            "page_number": metadata.get("page_number"),
            "text": hit["text"],
            "score": round(1.0 - hit["distance"], 4),
        }
        # Keep any other metadata supplied by the ingestion step (title, publisher, ...).
        for key, value in metadata.items():
            if key not in result and key != "chunk_id":
                result[key] = value
        return result
