"""Conversation context for follow-up questions (Task 7).

Two separate outputs are produced for each question:

1. The retrieval query. A follow-up such as "How long do they last?" names no
   topic, so searching for it alone finds unrelated passages. Standalone
   questions, including a change of topic, are searched as typed. Follow-ups
   are contextualised in one of two ways (QUERY_REWRITE_MODE in config.py):

   - "llm": the language model rewrites the follow-up into one standalone
     search question, using only the last few turns:
         "How long do they last?"
           -> "What is the typical lifespan of solar panels?"
     If the rewrite fails or looks wrong, the rule-based query is used.
   - "rules": up to CONTEXT_QUESTIONS earlier user questions are placed before
     the follow-up, going back no further than the last standalone question:
         "How do solar panels generate electricity? How long do they last?"

   The whole history is never appended.

2. The conversation context for the prompt: the recent turns with citation
   markers removed (old [n] numbers referred to an earlier turn's passages),
   so the LLM can resolve "it" and "they".

The user's original question is kept unchanged for answer generation.
"""

import logging

from . import config
from src.response.citation_manager import strip_citation_markers

logger = logging.getLogger(__name__)

REWRITE_SYSTEM_PROMPT = (
    "You rewrite follow-up questions into standalone search questions for a search engine "
    "over renewable-energy documents (solar, wind, batteries, energy efficiency).\n"
    "Rules:\n"
    "1. Write ONE standalone question that names the subject explicitly, replacing words "
    "such as it, they, this or that with what they refer to in the conversation.\n"
    "2. Keep the user's intent. Do not answer the question and do not add facts.\n"
    "3. Reply with the question only, on one line, without quotes or explanations."
)


def current_topic(history):
    """Topic of the most recent user question that named one, or None."""
    for message in reversed(history or []):
        if message.get("role") == "user" and message.get("topic"):
            return message["topic"]
    return None


def build_search_query(question, history, is_follow_up, max_questions=config.CONTEXT_QUESTIONS):
    """Rule-based retrieval query: the question alone, or earlier questions + the follow-up."""
    if not is_follow_up:
        return question
    earlier = []
    for message in reversed(history or []):
        if message.get("role") != "user":
            continue
        earlier.append(message["content"])
        if len(earlier) >= max_questions or message.get("standalone", True):
            break
    return " ".join(list(reversed(earlier)) + [question])


def prompt_history(history):
    """History for the prompt: role and content only, citation markers removed."""
    return [
        {"role": m["role"], "content": strip_citation_markers(m["content"])}
        for m in history or []
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]


class LLMQueryRewriter:
    """Rewrites a follow-up into a standalone search question with a language model."""

    def __init__(self, llm_client, max_questions=config.CONTEXT_QUESTIONS):
        self.llm_client = llm_client
        self.max_questions = max_questions

    def build_messages(self, question, history):
        recent = prompt_history(history)[-(self.max_questions * 2):]
        lines = []
        for message in recent:
            if message["role"] == "user":
                lines.append(f"User: {message['content']}")
            else:
                lines.append(f"Assistant: {message['content'][:config.REWRITE_ANSWER_CHARS]}")
        conversation = "\n".join(lines)
        return [
            {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
            {"role": "user", "content": f"Conversation:\n{conversation}\n\n"
                                        f"Follow-up question: {question}\n\nStandalone question:"},
        ]

    def rewrite(self, question, history):
        """Return the standalone question, or None if the rewrite failed or looks invalid."""
        result = self.llm_client.generate(self.build_messages(question, history))
        if not result.ok:
            logger.warning("Query rewrite failed: %s", result.error)
            return None
        lines = [line.strip() for line in (result.text or "").splitlines() if line.strip()]
        if not lines:
            return None
        rewritten = lines[0].strip(" \"'`*")
        if rewritten.lower().startswith("standalone question:"):
            rewritten = rewritten.split(":", 1)[1].strip(" \"'`*")
        if not 3 <= len(rewritten) <= config.MAX_REWRITE_CHARS:
            logger.warning("Query rewrite rejected: %r", rewritten[:100])
            return None
        return rewritten


class ContextManager:
    def __init__(self, query_rewriter=None):
        self.query_rewriter = query_rewriter

    def resolve_search_query(self, question, history, is_follow_up):
        """Return (search_query, method), method being "none", "llm" or "rules"."""
        if not is_follow_up:
            return question, "none"
        if self.query_rewriter is not None:
            try:
                rewritten = self.query_rewriter.rewrite(question, history)
            except Exception as error:  # the rule-based query is always available
                logger.warning("Query rewrite raised %s: %s", type(error).__name__, error)
                rewritten = None
            if rewritten:
                return rewritten, "llm"
        return build_search_query(question, history, True), "rules"

    def build_context(self, session_id, question, history, intent_result):
        """Everything later steps need about the conversation for this question."""
        previous_questions = [m["content"] for m in history if m.get("role") == "user"]
        topic = intent_result.topic or current_topic(history)
        search_query, method = self.resolve_search_query(question, history, intent_result.is_follow_up)
        return {
            "session_id": session_id,
            "question": question,
            "search_query": search_query,
            "query_rewrite": method,
            "is_follow_up": intent_result.is_follow_up,
            "current_topic": topic,
            "previous_question": previous_questions[-1] if previous_questions else None,
            "history": prompt_history(history),
        }
