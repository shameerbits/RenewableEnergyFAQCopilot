"""Tests for the Task 7 orchestrator integrated with the Task 8 generator (fake retriever and LLM)."""

from src.conversation import ConversationOrchestrator, SessionManager
from src.response import ResponseGenerator
from src.retrieval import RetrievalError

from tests.conversation_fakes import FakeLLM, FakeRetriever, make_chunk, ok

CONTRACT_KEYS = {"session_id", "user_query", "search_query", "query_rewrite", "intent", "is_follow_up",
                 "current_topic", "status", "answer", "grounded", "sources", "passages",
                 "confidence", "retrieval_used", "llm_called", "model", "validation",
                 "retrieved_count", "best_score", "latency_ms"}


def make_orchestrator(retriever=None, llm=None, storage=None):
    retriever = retriever or FakeRetriever()
    llm = llm or FakeLLM(ok("Photovoltaic cells convert sunlight into electricity [1]."))
    orchestrator = ConversationOrchestrator(
        retriever=retriever,
        response_generator=ResponseGenerator(llm_client=llm),
        session_manager=SessionManager(storage=storage if storage is not None else {}),
    )
    return orchestrator, retriever, llm


def test_new_conversation_creates_session_and_answers_with_sources():
    orchestrator, retriever, _ = make_orchestrator()
    session_id = orchestrator.start_session()
    reply = orchestrator.process_message(session_id, "How do solar panels generate electricity?")

    assert set(reply) == CONTRACT_KEYS
    assert reply["status"] == "ok" and reply["grounded"] and reply["retrieval_used"]
    assert reply["sources"][0]["source_file"] == "solar_guide.pdf"
    assert reply["sources"][0]["page_number"] == 4
    assert retriever.queries == ["How do solar panels generate electricity?"]
    assert len(orchestrator.get_history(session_id)) == 2


def test_unknown_but_valid_session_is_created_on_first_message():
    orchestrator, _, _ = make_orchestrator()
    reply = orchestrator.process_message("session_001", "What is solar energy?")
    assert reply["status"] == "ok"
    assert orchestrator.sessions.has_session("session_001")


def test_follow_up_uses_context_for_retrieval_but_keeps_original_question():
    orchestrator, retriever, llm = make_orchestrator()
    orchestrator.process_message("s1", "How do solar panels generate electricity?")
    reply = orchestrator.process_message("s1", "What about at night?")

    assert reply["intent"] == "follow_up" and reply["is_follow_up"]
    assert retriever.queries[-1] == "How do solar panels generate electricity? What about at night?"
    assert reply["user_query"] == "What about at night?"
    second_prompt = llm.calls[-1]
    assert second_prompt[1] == {"role": "user", "content": "How do solar panels generate electricity?"}
    assert "[1]" not in second_prompt[2]["content"]  # citation markers stripped from history
    assert "Question: What about at night?" in second_prompt[-1]["content"]


def test_topic_change_is_searched_on_its_own():
    orchestrator, retriever, _ = make_orchestrator()
    orchestrator.process_message("s1", "How do solar panels generate electricity?")
    reply = orchestrator.process_message("s1", "What is wind energy?")
    assert not reply["is_follow_up"]
    assert retriever.queries[-1] == "What is wind energy?"
    assert reply["current_topic"] == "wind"


def test_empty_input_returns_validation_message_and_is_not_stored():
    orchestrator, retriever, _ = make_orchestrator()
    reply = orchestrator.process_message("s1", "   ")
    assert reply["status"] == "invalid_input"
    assert reply["answer"] == "Please type a question."
    assert retriever.queries == [] and orchestrator.get_history("s1") == []


def test_invalid_session_id_is_handled():
    orchestrator, _, _ = make_orchestrator()
    reply = orchestrator.process_message("bad id!", "What is solar energy?")
    assert reply["status"] == "invalid_input"
    assert "session" in reply["answer"].lower()


def test_out_of_scope_is_redirected_without_retrieval():
    orchestrator, retriever, llm = make_orchestrator()
    reply = orchestrator.process_message("s1", "Tell me a joke")
    assert reply["status"] == "out_of_scope" and reply["intent"] == "out_of_scope"
    assert "solar" in reply["answer"].lower()
    assert retriever.queries == [] and llm.calls == []
    assert orchestrator.get_history("s1") == []


def test_unclear_question_asks_for_clarification():
    orchestrator, retriever, _ = make_orchestrator()
    reply = orchestrator.process_message("s1", "Is it better?")
    assert reply["status"] == "needs_clarification"
    assert retriever.queries == []


def test_retriever_unavailable_is_handled_gracefully():
    orchestrator, _, llm = make_orchestrator(retriever=FakeRetriever(error=RetrievalError("db down")))
    reply = orchestrator.process_message("s1", "What is solar energy?")
    assert reply["status"] == "error"
    assert reply["answer"] == "The knowledge base is unavailable right now. Please try again."
    assert llm.calls == [] and orchestrator.get_history("s1") == []


def test_no_relevant_documents_gives_insufficient_information_reply_and_is_stored():
    retriever = FakeRetriever(results=[make_chunk(1, score=0.1)])
    orchestrator, _, llm = make_orchestrator(retriever=retriever)
    reply = orchestrator.process_message("s1", "What is the exact installation cost of a 10 kW system in Kerala?")
    assert reply["status"] == "no_evidence" and not reply["grounded"]
    assert reply["sources"] == [] and not reply["llm_called"] and llm.calls == []
    assert len(orchestrator.get_history("s1")) == 2


def test_generator_failure_is_not_stored():
    from src.llm import LLMResult

    orchestrator, _, _ = make_orchestrator(llm=FakeLLM(LLMResult(ok=False, error="429")))
    reply = orchestrator.process_message("s1", "What is solar energy?")
    assert reply["status"] == "error"
    assert orchestrator.get_history("s1") == []


def test_unexpected_exception_never_reaches_the_user():
    class ExplodingGenerator:
        def generate(self, **kwargs):
            raise RuntimeError("boom")

    orchestrator = ConversationOrchestrator(retriever=FakeRetriever(),
                                            response_generator=ExplodingGenerator())
    reply = orchestrator.process_message("s1", "What is solar energy?")
    assert reply["status"] == "error"
    assert "boom" not in reply["answer"]


def test_multi_turn_history_is_capped_and_reset_clears_it():
    orchestrator, _, _ = make_orchestrator()
    for n in range(7):
        orchestrator.process_message("s1", f"What is solar energy fact {n}?")
    assert len(orchestrator.get_history("s1")) == 10  # last 5 pairs
    orchestrator.reset_session("s1")
    assert orchestrator.get_history("s1") == []


def test_sessions_do_not_share_context():
    orchestrator, retriever, _ = make_orchestrator()
    orchestrator.process_message("a", "How do solar panels generate electricity?")
    reply = orchestrator.process_message("b", "What about at night?")
    assert reply["status"] == "needs_clarification"


# ---- LLM query rewrite for follow-ups ----------------------------------------

class RewritingLLM(FakeLLM):
    """A fake language model: rewrite prompts get `rewrite`, answer prompts get a cited answer."""

    is_language_model = True

    def __init__(self, rewrite):
        super().__init__()
        self.rewrite = rewrite

    def generate(self, messages):
        self.calls.append(messages)
        if "standalone search questions" in messages[0]["content"]:
            return self.rewrite
        return ok("Photovoltaic cells convert sunlight into electricity [1].")


def test_follow_up_is_rewritten_by_the_language_model():
    llm = RewritingLLM(ok("What is the typical lifespan of solar panels?"))
    orchestrator, retriever, _ = make_orchestrator(llm=llm)
    orchestrator.process_message("s1", "How do solar panels generate electricity?")
    reply = orchestrator.process_message("s1", "How long do they last?")

    assert reply["query_rewrite"] == "llm"
    assert retriever.queries[-1] == "What is the typical lifespan of solar panels?"
    assert reply["user_query"] == "How long do they last?"
    rewrite_prompt = llm.calls[-2][-1]["content"]
    assert "User: How do solar panels generate electricity?" in rewrite_prompt
    assert "Follow-up question: How long do they last?" in rewrite_prompt


def test_standalone_question_is_not_rewritten():
    llm = RewritingLLM(ok("should not be used"))
    orchestrator, retriever, _ = make_orchestrator(llm=llm)
    reply = orchestrator.process_message("s1", "How do solar panels generate electricity?")
    assert reply["query_rewrite"] == "none"
    assert len(llm.calls) == 1


def test_failed_rewrite_falls_back_to_rule_based_query():
    from src.llm import LLMResult

    llm = RewritingLLM(LLMResult(ok=False, error="429"))
    orchestrator, retriever, _ = make_orchestrator(llm=llm)
    orchestrator.process_message("s1", "How do solar panels generate electricity?")
    reply = orchestrator.process_message("s1", "How long do they last?")
    assert reply["query_rewrite"] == "rules"
    assert retriever.queries[-1] == "How do solar panels generate electricity? How long do they last?"
    assert reply["status"] == "ok"


def test_overlong_rewrite_is_rejected():
    llm = RewritingLLM(ok("x" * 400))
    orchestrator, retriever, _ = make_orchestrator(llm=llm)
    orchestrator.process_message("s1", "How do solar panels generate electricity?")
    assert orchestrator.process_message("s1", "What about at night?")["query_rewrite"] == "rules"


def test_offline_extractive_mode_does_not_rewrite():
    from src.llm import ExtractiveClient

    orchestrator = ConversationOrchestrator(retriever=FakeRetriever(),
                                            response_generator=ResponseGenerator(llm_client=ExtractiveClient()))
    orchestrator.process_message("s1", "How do photovoltaic cells convert sunlight?")
    assert orchestrator.process_message("s1", "What about at night?")["query_rewrite"] == "rules"
