"""Input validation, intent and scope detection (Task 7).

Input rules (component_architecture.md Section 3.3):

    I1  trim and collapse whitespace
    I2  remove non-printable control characters
    I3  empty after I1-I2       -> "Please type a question."
    I4  longer than 500 chars   -> "Please shorten your question ..."

Intents (rule-based, no LLM call):

    small_talk    "hello", "thanks"           -> short help reply, no retrieval
    out_of_scope  "tell me a joke"            -> polite redirect, no retrieval
    unclear       "Is it better?" (no history) -> ask for clarification
    follow_up     "What about at night?"      -> resolve with history, then retrieve
    comparison    "solar vs wind"             -> retrieve
    explanation   "Explain photovoltaic cells" -> retrieve
    general_faq   everything else              -> retrieve

Only clearly unrelated requests are rejected here. Whether an on-topic-looking
question can actually be answered is decided by the retrieval evidence check
(Task 8), because the knowledge base is the authority on what can be answered.
"""

import re
from dataclasses import dataclass

from . import config

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_WORD = re.compile(r"[a-z0-9']+")

SMALL_TALK = "small_talk"
OUT_OF_SCOPE = "out_of_scope"
UNCLEAR = "unclear"
FOLLOW_UP = "follow_up"
COMPARISON = "comparison"
EXPLANATION = "explanation"
GENERAL_FAQ = "general_faq"

RETRIEVAL_INTENTS = (FOLLOW_UP, COMPARISON, EXPLANATION, GENERAL_FAQ)


@dataclass
class ProcessedInput:
    original: str
    text: str
    is_valid: bool
    error_message: str | None = None


@dataclass
class IntentResult:
    intent: str
    is_follow_up: bool
    topic: str | None          # topic named in this question, if any
    reason: str

    @property
    def needs_retrieval(self):
        return self.intent in RETRIEVAL_INTENTS


def process_input(text):
    """Apply input rules I1-I4 and return a ProcessedInput."""
    original = text if isinstance(text, str) else ""
    cleaned = _CONTROL_CHARS.sub("", original)          # I2
    cleaned = " ".join(cleaned.split())                 # I1
    if not cleaned:                                      # I3
        return ProcessedInput(original, cleaned, False, config.EMPTY_INPUT_MESSAGE)
    if len(cleaned) > config.MAX_INPUT_CHARS:           # I4
        return ProcessedInput(original, cleaned, False, config.TOO_LONG_MESSAGE)
    return ProcessedInput(original, cleaned, True)


def _contains(text, phrase):
    """Whole-word match for single words, substring match for phrases."""
    if " " in phrase.strip() or not phrase.strip().isalnum():
        return phrase in text
    return re.search(rf"\b{re.escape(phrase)}\b", text) is not None


def detect_topic(text):
    """The topic whose keywords appear most often in the text, or None."""
    lowered = f" {text.lower()} "
    counts = {topic: sum(_contains(lowered, k) for k in keywords)
              for topic, keywords in config.TOPIC_KEYWORDS.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] else None


def has_domain_terms(text):
    lowered = f" {text.lower()} "
    return detect_topic(text) is not None or any(_contains(lowered, k) for k in config.DOMAIN_KEYWORDS)


class IntentHandler:
    def classify(self, text, history=None, current_topic=None):
        """Classify a cleaned question, using the session history to spot follow-ups."""
        lowered = text.lower().strip()
        padded = f" {lowered} "
        words = _WORD.findall(lowered)
        topic = detect_topic(text)
        in_domain = has_domain_terms(text)
        has_history = any(m.get("role") == "user" for m in history or [])

        if any(re.match(p, lowered) for p in config.SMALL_TALK_PATTERNS):
            return IntentResult(SMALL_TALK, False, topic, "greeting or thanks")
        if any(re.search(p, lowered) for p in config.CREATIVE_REQUEST_PATTERNS):
            return IntentResult(OUT_OF_SCOPE, False, topic, "creative or unrelated task request")
        if not in_domain and any(re.search(p, lowered) for p in config.OFF_TOPIC_PATTERNS):
            return IntentResult(OUT_OF_SCOPE, False, topic, "unrelated subject")

        refers_back = (any(w in config.REFERENCE_WORDS for w in words)
                       or any(p in padded for p in config.FOLLOW_UP_PHRASES))
        is_comparison = any(p in padded for p in config.COMPARISON_PHRASES)
        is_explanation = any(padded.strip().startswith(p) or f" {p} " in padded
                             for p in config.EXPLANATION_PHRASES)
        # Very short fragments such as "Why?" or "And the cost?" only make sense in context.
        fragment = topic is None and not in_domain and len(words) <= 3

        if has_history:
            # A question that names a new topic and does not compare it with the
            # earlier one is a topic change, not a follow-up.
            same_or_no_topic = topic is None or topic == current_topic
            if (refers_back and (same_or_no_topic or is_comparison)) or fragment:
                return IntentResult(FOLLOW_UP, True, topic, "refers to the earlier conversation")
        elif (refers_back and topic is None and not in_domain) or fragment:
            return IntentResult(UNCLEAR, False, topic, "refers to something not yet discussed")

        if is_comparison:
            return IntentResult(COMPARISON, False, topic, "comparison wording")
        if is_explanation:
            return IntentResult(EXPLANATION, False, topic, "explanation wording")
        return IntentResult(GENERAL_FAQ, False, topic, "standalone question")
