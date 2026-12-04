"""Unit tests for Task 7 components: session manager, input rules, intent and context."""

import pytest

from src.conversation.context_manager import (ContextManager, build_search_query, current_topic,
                                              prompt_history)
from src.conversation.intent_handler import (COMPARISON, EXPLANATION, FOLLOW_UP, GENERAL_FAQ,
                                             OUT_OF_SCOPE, SMALL_TALK, UNCLEAR, IntentHandler,
                                             detect_topic, process_input)
from src.conversation.session_manager import SessionError, SessionManager


# ---- session manager ------------------------------------------------------

def test_create_session_generates_unique_ids():
    sessions = SessionManager()
    first, second = sessions.create_session(), sessions.create_session()
    assert first != second
    assert sessions.has_session(first) and sessions.has_session(second)


def test_sessions_are_kept_separate():
    sessions = SessionManager()
    sessions.add_turn("s1", "What is solar energy?", "Energy from sunlight.")
    sessions.add_turn("s2", "What is wind energy?", "Energy from moving air.")
    assert [m["content"] for m in sessions.get_history("s1")] == [
        "What is solar energy?", "Energy from sunlight."]
    assert sessions.get_history("s2")[0]["content"] == "What is wind energy?"


def test_history_is_trimmed_to_last_pairs():
    sessions = SessionManager(max_turns=2)
    for n in range(1, 5):
        sessions.add_turn("s1", f"question {n}", f"answer {n}")
    history = sessions.get_history("s1")
    assert len(history) == 4
    assert history[0]["content"] == "question 3"


def test_clear_empties_session_and_missing_session_has_no_history():
    sessions = SessionManager()
    sessions.add_turn("s1", "q", "a", sources=[{"source_file": "x.pdf"}])
    sessions.clear("s1")
    assert sessions.get_history("s1") == []
    assert sessions.get_history("never_used") == []


def test_storage_is_the_dict_passed_in():
    storage = {}
    SessionManager(storage=storage).add_turn("s1", "q", "a")
    assert len(storage["s1"]) == 2


def test_get_history_returns_copies():
    sessions = SessionManager()
    sessions.add_turn("s1", "q", "a")
    sessions.get_history("s1")[0]["content"] = "changed"
    assert sessions.get_history("s1")[0]["content"] == "q"


@pytest.mark.parametrize("bad_id", ["", None, "has space", "x" * 65, "../etc", 42])
def test_invalid_session_ids_are_rejected(bad_id):
    with pytest.raises(SessionError):
        SessionManager().get_history(bad_id)


# ---- input rules I1-I4 ----------------------------------------------------

def test_input_whitespace_and_control_characters_are_cleaned():
    processed = process_input("  How do\tsolar \n panels\x07 work?  ")
    assert processed.is_valid
    assert processed.text == "How do solar panels work?"


@pytest.mark.parametrize("text", ["", "   ", "\n\t", None])
def test_empty_input_is_invalid(text):
    processed = process_input(text)
    assert not processed.is_valid
    assert processed.error_message == "Please type a question."


def test_input_over_500_characters_is_invalid():
    processed = process_input("a" * 501)
    assert not processed.is_valid
    assert "500 characters" in processed.error_message


# ---- intent and scope -----------------------------------------------------

SOLAR_HISTORY = [
    {"role": "user", "content": "How do solar panels generate electricity?", "topic": "solar",
     "standalone": True},
    {"role": "assistant", "content": "Photovoltaic cells convert sunlight [1]."},
]


@pytest.mark.parametrize("question, expected", [
    ("What is solar energy?", GENERAL_FAQ),
    ("Explain photovoltaic cells", EXPLANATION),
    ("How does a wind turbine work?", EXPLANATION),
    ("Solar vs wind energy", COMPARISON),
    ("What is the difference between solar and wind power?", COMPARISON),
    ("Tell me a joke", OUT_OF_SCOPE),
    ("Tell me a joke about solar panels", OUT_OF_SCOPE),
    ("Will the weather be nice tomorrow?", OUT_OF_SCOPE),
    ("Hello", SMALL_TALK),
    ("thanks!", SMALL_TALK),
    ("Is it better?", UNCLEAR),
    ("What about at night?", UNCLEAR),
])
def test_intent_without_history(question, expected):
    assert IntentHandler().classify(question, []).intent == expected


def test_weather_question_about_energy_is_in_scope():
    result = IntentHandler().classify("How does cloudy weather affect solar panel output?", [])
    assert result.intent != OUT_OF_SCOPE


@pytest.mark.parametrize("question", [
    "What about at night?",
    "How long do they last?",
    "What are their disadvantages?",
    "Can you explain the second point?",
    "How does it compare to wind power?",
    "Why?",
])
def test_follow_ups_are_detected_with_history(question):
    result = IntentHandler().classify(question, SOLAR_HISTORY, "solar")
    assert result.intent == FOLLOW_UP and result.is_follow_up


@pytest.mark.parametrize("question", [
    "What is wind energy?",
    "What about wind turbines?",
    "How do home batteries store electricity?",
    "How do I bake sourdough bread?",  # unrelated: searched alone, so the evidence gate rejects it
])
def test_topic_change_is_not_a_follow_up(question):
    result = IntentHandler().classify(question, SOLAR_HISTORY, "solar")
    assert not result.is_follow_up


def test_detect_topic():
    assert detect_topic("How do photovoltaic panels work?") == "solar"
    assert detect_topic("Wind turbine blade noise") == "wind"
    assert detect_topic("lithium battery storage") == "batteries"
    assert detect_topic("Tell me something") is None


# ---- context and follow-up queries ----------------------------------------

def test_standalone_question_is_searched_alone():
    assert build_search_query("What is wind energy?", SOLAR_HISTORY, False) == "What is wind energy?"


def test_follow_up_query_includes_the_topic_question():
    query = build_search_query("How long do they last?", SOLAR_HISTORY, True)
    assert query == "How do solar panels generate electricity? How long do they last?"


def test_follow_up_query_stops_at_last_standalone_question():
    history = [
        {"role": "user", "content": "How do solar panels work?", "standalone": True},
        {"role": "assistant", "content": "..."},
        {"role": "user", "content": "What is wind energy?", "standalone": True},
        {"role": "assistant", "content": "..."},
        {"role": "user", "content": "How big are they?", "standalone": False},
        {"role": "assistant", "content": "..."},
    ]
    query = build_search_query("How long do they last?", history, True)
    assert query == "What is wind energy? How big are they? How long do they last?"
    assert "solar" not in query


def test_follow_up_query_uses_at_most_two_earlier_questions():
    history = []
    for n in range(4):
        history += [{"role": "user", "content": f"q{n}", "standalone": False},
                    {"role": "assistant", "content": "a"}]
    assert build_search_query("now?", history, True) == "q2 q3 now?"


def test_prompt_history_strips_citation_markers():
    history = prompt_history(SOLAR_HISTORY)
    assert history[1] == {"role": "assistant", "content": "Photovoltaic cells convert sunlight."}
    assert set(history[0]) == {"role", "content"}


def test_context_keeps_original_question_and_topic():
    intent = IntentHandler().classify("What about at night?", SOLAR_HISTORY, "solar")
    context = ContextManager().build_context("s1", "What about at night?", SOLAR_HISTORY, intent)
    assert context["question"] == "What about at night?"
    assert context["search_query"].startswith("How do solar panels")
    assert context["current_topic"] == current_topic(SOLAR_HISTORY) == "solar"
    assert context["previous_question"] == "How do solar panels generate electricity?"
