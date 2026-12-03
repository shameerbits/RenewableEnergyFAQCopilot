"""Conversation orchestrator (Task 7).

The single controller for each user message. It connects the session memory,
the semantic retriever (Task 6) and the grounded response generator (Task 8),
and decides what happens at each step:

     1  validate the session ID                 invalid -> status invalid_input
     2  clean and validate the input (I1-I4)    invalid -> status invalid_input
     3  load or create the session, read history (state read)
     4  identify the intent and scope           small talk / out of scope /
                                                unclear -> fixed reply, no retrieval
     5  resolve follow-ups into a standalone retrieval query
        (LLM rewrite, falling back to earlier questions + the follow-up)
     6  retrieve passages (retriever.search)    failure -> status error
     7  generate the grounded answer (Task 8)   no evidence -> status no_evidence
     8  update memory when status is ok or no_evidence (state update)
     9  return the structured response

It does not access ChromaDB or the embedding model directly: it only uses
retriever.search() and response_generator.generate(). No exception reaches
the user; every failure becomes a status and a readable message.

Usage:

    orchestrator = ConversationOrchestrator()
    session_id = orchestrator.start_session()
    reply = orchestrator.process_message(session_id, "How do solar panels work?")
    print(reply["answer"], reply["sources"])
"""

import logging
import time

from src.response import config as response_config

from . import config
from .context_manager import ContextManager, LLMQueryRewriter, current_topic
from .intent_handler import (OUT_OF_SCOPE, SMALL_TALK, UNCLEAR, IntentHandler,
                             process_input)
from .session_manager import SessionManager

logger = logging.getLogger(__name__)

STATUS_OK = response_config.STATUS_OK
STATUS_NO_EVIDENCE = response_config.STATUS_NO_EVIDENCE
STATUS_ERROR = response_config.STATUS_ERROR
STATUS_INVALID_INPUT = "invalid_input"
STATUS_OUT_OF_SCOPE = "out_of_scope"
STATUS_NEEDS_CLARIFICATION = "needs_clarification"

# Statuses whose question and answer are written to memory (conversation_state.md Section 6).
STORED_STATUSES = (STATUS_OK, STATUS_NO_EVIDENCE)

_FIXED_REPLIES = {
    SMALL_TALK: (STATUS_OK, config.SMALL_TALK_REPLY),
    OUT_OF_SCOPE: (STATUS_OUT_OF_SCOPE, config.OUT_OF_SCOPE_REPLY),
    UNCLEAR: (STATUS_NEEDS_CLARIFICATION, config.CLARIFICATION_REPLY),
}


class ConversationOrchestrator:
    def __init__(self, retriever=None, response_generator=None, session_manager=None,
                 intent_handler=None, context_manager=None, top_k=config.RETRIEVAL_TOP_K):
        self._retriever = retriever
        self._response_generator = response_generator
        self.sessions = session_manager or SessionManager()
        self.intent_handler = intent_handler or IntentHandler()
        self._context_manager = context_manager
        self.top_k = top_k

    # Created on first use, so a missing index or model only affects the questions that need them.
    @property
    def retriever(self):
        if self._retriever is None:
            from src.retrieval import Retriever

            self._retriever = Retriever()
        return self._retriever

    @property
    def response_generator(self):
        if self._response_generator is None:
            from src.response import ResponseGenerator

            self._response_generator = ResponseGenerator()
        return self._response_generator

    @property
    def context_manager(self):
        """Uses the generator's language model to rewrite follow-ups, when configured and available."""
        if self._context_manager is None:
            rewriter = None
            llm_client = getattr(self.response_generator, "llm_client", None)
            if config.QUERY_REWRITE_MODE == "llm" and getattr(llm_client, "is_language_model", False):
                rewriter = LLMQueryRewriter(llm_client)
            self._context_manager = ContextManager(query_rewriter=rewriter)
        return self._context_manager

    # ---- sessions --------------------------------------------------------

    def start_session(self, session_id=None):
        return self.sessions.create_session(session_id)

    def reset_session(self, session_id):
        self.sessions.clear(session_id)

    def get_history(self, session_id):
        return self.sessions.get_history(session_id)

    # ---- main workflow ---------------------------------------------------

    def process_message(self, session_id, user_message):
        """Answer one user message in a session and return the structured response."""
        started = time.perf_counter()
        try:
            response = self._process(session_id, user_message)
        except Exception:  # last line of defence: never show a stack trace
            logger.exception("Unexpected error while processing a message.")
            response = self._reply(session_id, user_message, STATUS_ERROR, config.UNEXPECTED_ERROR)
        response["latency_ms"] = round((time.perf_counter() - started) * 1000)
        return response

    handle = process_message  # name used in the Task 2 design documents

    def _process(self, session_id, user_message):
        # 1. Session ID.
        if not self.sessions.is_valid_session_id(session_id):
            return self._reply(session_id, user_message, STATUS_INVALID_INPUT,
                               config.INVALID_SESSION_MESSAGE)

        # 2. Input rules I1-I4.
        processed = process_input(user_message)
        if not processed.is_valid:
            return self._reply(session_id, processed.text, STATUS_INVALID_INPUT,
                               processed.error_message)
        question = processed.text

        # 3. Session and history (state read).
        self.sessions.get_or_create(session_id)
        history = self.sessions.get_recent_history(session_id)

        # 4. Intent and scope.
        intent = self.intent_handler.classify(question, history, current_topic(history))
        if not intent.needs_retrieval:
            status, answer = _FIXED_REPLIES[intent.intent]
            return self._reply(session_id, question, status, answer, intent=intent)

        # 5. Follow-up resolution.
        context = self.context_manager.build_context(session_id, question, history, intent)

        # 6. Retrieval (Task 6).
        try:
            retrieved = self.retriever.search(query=context["search_query"], top_k=self.top_k)
        except Exception as error:
            logger.error("Retriever unavailable: %s: %s", type(error).__name__, error)
            return self._reply(session_id, question, STATUS_ERROR, config.KNOWLEDGE_BASE_ERROR,
                               intent=intent, context=context, retrieval_used=True)

        # 7. Grounded answer (Task 8). The original question is used, not the search query.
        generated = self.response_generator.generate(
            question=question, context=context, retrieved_chunks=retrieved)

        # 8. Memory update (state update).
        if generated["status"] in STORED_STATUSES:
            self.sessions.add_turn(
                session_id, question, generated["answer"], generated["sources"],
                question_metadata={"standalone": not intent.is_follow_up,
                                   "topic": context["current_topic"]},
            )

        # 9. Response.
        results = retrieved.get("results", []) if isinstance(retrieved, dict) else list(retrieved)
        response = self._reply(session_id, question, generated["status"], generated["answer"],
                               intent=intent, context=context, retrieval_used=True)
        response.update({
            "grounded": generated["grounded"],
            "sources": generated["sources"],
            "passages": generated["passages"],
            "confidence": generated["confidence"],
            "llm_called": generated["llm_called"],
            "model": generated["model"],
            "validation": generated["validation"],
            "retrieved_count": len(results),
            "best_score": max((r.get("score") or 0.0 for r in results), default=None),
        })
        return response

    @staticmethod
    def _reply(session_id, question, status, answer, intent=None, context=None,
               retrieval_used=False):
        """The response contract shared by every outcome."""
        return {
            "session_id": session_id,
            "user_query": question,
            "search_query": context["search_query"] if context else None,
            "query_rewrite": context["query_rewrite"] if context else None,
            "intent": intent.intent if intent else None,
            "is_follow_up": intent.is_follow_up if intent else False,
            "current_topic": context["current_topic"] if context else (intent.topic if intent else None),
            "status": status,
            "answer": answer,
            "grounded": False,
            "sources": [],
            "passages": [],
            "confidence": None,
            "retrieval_used": retrieval_used,
            "llm_called": False,
            "model": None,
            "validation": None,
            "retrieved_count": 0,
            "best_score": None,
        }
