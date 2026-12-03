"""LLM clients used by the grounded response generator (Task 8).

Every client exposes the same method:

    result = client.generate(messages)   # messages: [{"role": ..., "content": ...}]

and returns an LLMResult. A client never raises to its caller: failures are
returned as LLMResult(ok=False, error=...), so the conversation can continue
with a fallback message.

Clients:

- GroqClient       the provider chosen in Task 2 (Groq), called through
                   LangChain's ChatGroq. Timeout and one retry on timeouts,
                   rate limits and server errors.
- ExtractiveClient an offline client with no language model. It copies the
                   passage sentences that best match the question, with their
                   [n] markers. It lets the full pipeline run without an API
                   key (tests, offline demos); it does not paraphrase or
                   reason, so it is not a substitute for the real model.

The business logic depends only on generate(messages) -> LLMResult, so the
provider can be changed in src/response/config.py without code changes.
"""

import logging
import re
import time
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class LLMResult:
    ok: bool
    text: str = ""
    finish_reason: str = ""
    error: str | None = None
    model: str | None = None


class GroqClient:
    """Calls a Groq-hosted chat model through LangChain's ChatGroq."""

    is_language_model = True

    def __init__(self, api_key, model, temperature=0.2, max_tokens=512,
                 timeout=30, retries=1, retry_delay=2.0, max_retry_wait=20.0, chat_model=None):
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.retries = retries
        self.retry_delay = retry_delay
        self.max_retry_wait = max_retry_wait
        self._chat_model = chat_model  # injected in tests

    @property
    def is_configured(self):
        return bool(self.api_key) or self._chat_model is not None

    def _get_chat_model(self):
        if self._chat_model is None:
            from langchain_groq import ChatGroq

            self._chat_model = ChatGroq(
                api_key=self.api_key,
                model=self.model,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                timeout=self.timeout,
                max_retries=0,  # retries are handled below, so the policy is explicit
            )
        return self._chat_model

    @staticmethod
    def _to_langchain(messages):
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

        classes = {"system": SystemMessage, "user": HumanMessage, "assistant": AIMessage}
        return [classes[m["role"]](content=m["content"]) for m in messages]

    def _retry_wait(self, error):
        """Seconds to wait before retrying, or None if the error should not be retried.

        Timeouts, connection errors and 5xx errors are retried after retry_delay.
        Rate limits (429) are retried after the wait Groq asks for in its
        retry-after header, but only if that wait is at most max_retry_wait.
        """
        try:
            import groq
        except ImportError:  # pragma: no cover - groq is installed with langchain-groq
            return None
        if isinstance(error, (groq.APITimeoutError, groq.APIConnectionError)):
            return self.retry_delay
        if isinstance(error, groq.APIStatusError):
            if error.status_code >= 500:
                return self.retry_delay
            if error.status_code == 429:
                try:
                    wait = float(error.response.headers.get("retry-after", self.retry_delay))
                except (TypeError, ValueError, AttributeError):
                    wait = self.retry_delay
                return wait if wait <= self.max_retry_wait else None
        return None

    def generate(self, messages):
        if not self.is_configured:
            return LLMResult(ok=False, error="GROQ_API_KEY is not set.", model=self.model)

        attempts = 1 + max(0, self.retries)
        for attempt in range(1, attempts + 1):
            try:
                reply = self._get_chat_model().invoke(self._to_langchain(messages))
                metadata = getattr(reply, "response_metadata", {}) or {}
                return LLMResult(
                    ok=True,
                    text=reply.content if isinstance(reply.content, str) else str(reply.content),
                    finish_reason=metadata.get("finish_reason", "") or "",
                    model=metadata.get("model_name", self.model),
                )
            except Exception as error:  # never raise to the caller
                wait = self._retry_wait(error) if attempt < attempts else None
                logger.warning("LLM call failed (attempt %d/%d): %s: %s",
                               attempt, attempts, type(error).__name__, str(error)[:300])
                if wait is None:
                    return LLMResult(ok=False, error=f"{type(error).__name__}: {error}",
                                     model=self.model)
                time.sleep(wait)
        return LLMResult(ok=False, error="LLM call failed.", model=self.model)  # pragma: no cover


# Matches one passage block in the prompt built by src/response/prompt_templates.py.
_PASSAGE_BLOCK = re.compile(r"^\[(\d+)\] \(Source:[^\n]*\)\n(.*?)(?=\n\n\[\d+\] \(Source:|\n\nQuestion:)",
                            re.S | re.M)
_QUESTION = re.compile(r"\n\nQuestion: (.*?)\n", re.S)
_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "do", "does", "did", "of", "to", "in",
    "on", "for", "and", "or", "what", "how", "why", "which", "who", "can", "it", "its", "they",
    "their", "them", "this", "that", "these", "those", "with", "about", "i", "you", "my", "me",
    "your", "at", "by", "from", "as", "into", "there", "will", "would", "should", "much", "many",
}


class ExtractiveClient:
    """Offline fallback: answers with the passage sentences that best match the question."""

    model = "extractive-offline"
    is_configured = True
    is_language_model = False  # cannot rewrite queries or paraphrase

    def __init__(self, sentences_per_answer=3):
        self.sentences_per_answer = sentences_per_answer

    @staticmethod
    def _terms(text):
        return {w for w in _WORD.findall(text.lower()) if w not in _STOPWORDS and len(w) > 2}

    def generate(self, messages):
        prompt = messages[-1]["content"] if messages else ""
        question_match = _QUESTION.search(prompt)
        question_terms = self._terms(question_match.group(1)) if question_match else set()
        # Use earlier user turns too, so a follow-up such as "What about at night?" keeps its topic.
        for message in messages[1:-1]:
            if message["role"] == "user":
                question_terms |= self._terms(message["content"])

        candidates = []
        for number, text in _PASSAGE_BLOCK.findall(prompt):
            for position, sentence in enumerate(re.split(r"(?<=[.!?])\s+", " ".join(text.split()))):
                words = sentence.split()
                if len(words) < 6 or len(words) > 60:
                    continue
                overlap = len(question_terms & self._terms(sentence))
                if overlap:
                    candidates.append((-overlap, int(number), position, sentence.strip(), number))
        if not candidates:
            return LLMResult(ok=True, text="INSUFFICIENT_EVIDENCE", finish_reason="stop",
                             model=self.model)

        chosen = sorted(candidates)[: self.sentences_per_answer]
        chosen.sort(key=lambda c: (c[1], c[2]))  # keep passage order
        text = " ".join(f"{sentence} [{number}]" for *_, sentence, number in chosen)
        return LLMResult(ok=True, text=text, finish_reason="stop", model=self.model)
