"""Grounded response generator (Task 8).

Turns retrieved passages into an evidence-supported answer with source
references:

    retrieved chunks -> evidence gate (similarity threshold)
        -> numbered passages -> grounding prompt -> LLM
        -> validation (V1-V5) -> structured response with sources

Usage (called by the conversation orchestrator, Task 7):

    from src.response import ResponseGenerator

    generator = ResponseGenerator()
    response = generator.generate(
        question="How long do solar panels last?",
        context={"history": [...]},            # from the context manager
        retrieved_chunks=retriever.search(query, top_k=5),
    )

Returns:

    {
      "answer": "...",
      "status": "ok" | "no_evidence" | "error",
      "grounded": True,            # retrieved evidence was supplied and used
      "sources": [{"document_id", "source_file", "title", "publisher",
                   "page_number", "chunk_ids", "passage_numbers"}],
      "passages": [...],           # the numbered passages placed in the prompt
      "confidence": None,
      "llm_called": True,
      "model": "qwen/qwen3.8-27b",
      "validation": {"passed", "checks", "warnings"}
    }

"grounded" says that retrieved evidence was used; it does not guarantee that
the answer is factually correct. The generator never raises: failures come
back as status "error" with a user-friendly message.
"""

import logging

from src.llm import ExtractiveClient, GroqClient

from . import citation_manager, config, prompt_templates, response_validator

logger = logging.getLogger(__name__)


def create_llm_client(provider=None):
    """Create the LLM client named in the configuration (groq or extractive)."""
    provider = (provider or config.LLM_PROVIDER).lower()
    if provider == "extractive":
        return ExtractiveClient()
    if provider == "groq":
        return GroqClient(
            api_key=config.GROQ_API_KEY,
            model=config.GROQ_MODEL,
            temperature=config.LLM_TEMPERATURE,
            max_tokens=config.LLM_MAX_TOKENS,
            timeout=config.LLM_TIMEOUT_SECONDS,
            retries=config.LLM_RETRIES,
            retry_delay=config.LLM_RETRY_DELAY_SECONDS,
            max_retry_wait=config.LLM_MAX_RETRY_WAIT_SECONDS,
        )
    raise ValueError(f"Unknown LLM provider: {provider!r} (expected 'groq' or 'extractive').")


class ResponseGenerator:
    def __init__(self, llm_client=None, evidence_threshold=config.EVIDENCE_THRESHOLD,
                 max_passages=config.MAX_PROMPT_PASSAGES):
        self.llm_client = llm_client or create_llm_client()
        self.evidence_threshold = evidence_threshold
        self.max_passages = max_passages

    def select_evidence(self, retrieved_chunks):
        """Chunks at or above the evidence threshold, best first, capped at max_passages."""
        chunks = citation_manager.normalise_chunks(retrieved_chunks)
        chunks.sort(key=lambda c: c.get("score") or 0.0, reverse=True)
        evidence = [c for c in chunks if (c.get("score") or 0.0) >= self.evidence_threshold]
        return evidence[: self.max_passages]

    def generate(self, question, context=None, retrieved_chunks=None):
        """Generate a grounded answer to the question from the retrieved chunks."""
        try:
            return self._generate(question, context or {}, retrieved_chunks)
        except Exception:  # never expose a stack trace to the user
            logger.exception("Response generation failed.")
            return response_validator.error_response("generator_exception")

    def _generate(self, question, context, retrieved_chunks):
        evidence = self.select_evidence(retrieved_chunks)
        if not evidence:
            # No passage is similar enough: skip the LLM so it cannot answer from
            # its own general knowledge (Task 2, controller step 5).
            return response_validator.no_evidence_response(reason="below_threshold")

        passages = citation_manager.number_passages(evidence)
        messages = prompt_templates.build_messages(question, context.get("history", []), passages)

        llm_result = self.llm_client.generate(messages)
        if not llm_result.ok:
            logger.error("LLM call failed: %s", llm_result.error)
            return response_validator.error_response(
                "llm_failure", passages, llm_called=True, model=llm_result.model)

        response = response_validator.validate(llm_result, question, passages,
                                               search_query=context.get("search_query"))
        missing = response_validator.check_schema(response)
        if missing:  # pragma: no cover - guards future changes to build_response
            logger.error("Response is missing keys: %s", missing)
            return response_validator.error_response("invalid_structure", passages)
        return response
