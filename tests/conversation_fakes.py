"""Test doubles for the conversation and response tests (no index, model or network needed)."""

from src.llm import LLMResult


def make_chunk(number, score=0.6, text=None, source_file="solar_guide.pdf", page=4,
               document_id="DOC001", topic="solar"):
    return {
        "chunk_id": f"{document_id}_CHUNK_{number:03d}",
        "document_id": document_id,
        "source_file": source_file,
        "title": "Solar Guide",
        "publisher": "U.S. DOE",
        "topic": topic,
        "page_number": page,
        "text": text or f"Photovoltaic cells convert sunlight into electricity. Passage {number}.",
        "score": score,
    }


class FakeRetriever:
    """Returns canned results and records every query it receives."""

    def __init__(self, results=None, error=None):
        self.results = results if results is not None else [make_chunk(1), make_chunk(2, page=5)]
        self.error = error
        self.queries = []

    def search(self, query, top_k=5):
        self.queries.append(query)
        if self.error:
            raise self.error
        return {"query": query, "results": list(self.results)[:top_k]}


class FakeLLM:
    """Returns fixed LLM results in turn and records the messages it was sent."""

    model = "fake-llm"
    is_configured = True

    def __init__(self, *results):
        self.results = list(results) or [LLMResult(ok=True, text="Panels convert sunlight [1].",
                                                   finish_reason="stop", model="fake-llm")]
        self.calls = []

    def generate(self, messages):
        self.calls.append(messages)
        return self.results[min(len(self.calls), len(self.results)) - 1]


def ok(text, finish_reason="stop"):
    return LLMResult(ok=True, text=text, finish_reason=finish_reason, model="fake-llm")
