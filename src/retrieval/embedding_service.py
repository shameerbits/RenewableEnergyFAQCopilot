"""Embedding service: converts text into vectors with a Sentence Transformer model.

The same service (and therefore the same model) is used for document chunks
during indexing and for user queries during retrieval, so the vectors are
comparable. The model is loaded once, on first use, and then reused.

    service = get_embedding_service()
    query_vector = service.embed_text("How does solar energy work?")
    chunk_vectors = service.embed_documents(["Document chunk 1", "Document chunk 2"])

Vectors are returned as plain Python lists of floats and are L2-normalised,
so cosine similarity can be used to compare them.
"""

import logging

from . import config

logger = logging.getLogger(__name__)


class EmbeddingError(Exception):
    """Raised when the model cannot be loaded or text cannot be embedded."""


class EmbeddingService:
    def __init__(self, model_name=config.EMBEDDING_MODEL_NAME, batch_size=config.BATCH_SIZE):
        self.model_name = model_name
        self.batch_size = batch_size
        self._model = None

    @property
    def model(self):
        """The loaded model. Loaded on first access only."""
        if self._model is None:
            logger.info("Loading embedding model %s", self.model_name)
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self.model_name)
            except Exception as error:
                raise EmbeddingError(
                    f"Could not load embedding model '{self.model_name}': {error}") from error
        return self._model

    def embed_text(self, text):
        """Embed one text (for example a user query) and return one vector."""
        if not isinstance(text, str) or not text.strip():
            raise EmbeddingError("Text to embed must be a non-empty string.")
        return self.embed_documents([text])[0]

    def embed_documents(self, texts, batch_size=None):
        """Embed a list of texts and return one vector per text, in the same order."""
        texts = list(texts)
        if not texts:
            return []
        for position, text in enumerate(texts):
            if not isinstance(text, str) or not text.strip():
                raise EmbeddingError(f"Text at position {position} is empty or not a string.")
        try:
            vectors = self.model.encode(
                texts,
                batch_size=batch_size or self.batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except EmbeddingError:
            raise
        except Exception as error:
            raise EmbeddingError(f"Embedding failed: {error}") from error
        return [vector.tolist() for vector in vectors]


_shared_services = {}


def get_embedding_service(model_name=config.EMBEDDING_MODEL_NAME):
    """Return a shared EmbeddingService so the model is not loaded repeatedly."""
    if model_name not in _shared_services:
        _shared_services[model_name] = EmbeddingService(model_name)
    return _shared_services[model_name]
