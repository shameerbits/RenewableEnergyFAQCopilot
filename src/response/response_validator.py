"""Response validation (Task 8).

Applies the Task 2 rules V1-V5 (docs/design/component_interfaces.md Section
4.8) to the LLM output and builds the final structured response:

    V1  empty answer                       -> status "error", fallback message
    V2  model replied INSUFFICIENT_EVIDENCE -> status "no_evidence", fixed reply
    V3  [n] marker for a passage not supplied -> marker removed
    V4  sources built from the cited passages' metadata (all supplied passages,
        marked as "consulted", when the answer cites none)
    V5  answer cut off at the token limit  -> "(Answer shortened.)" appended

Additional application-level checks are reported as warnings; they do not
block the answer:

    - fabricated_references: the answer names a document that was not retrieved
    - unsupported_numbers:   the answer contains a number that appears in no passage
    - addresses_question:    the answer shares no key term with the question

These are deterministic heuristics. They catch common grounding failures; they
cannot prove that every generated statement is correct.
"""

import logging
import re

from . import citation_manager, config

logger = logging.getLogger(__name__)

RESPONSE_KEYS = ("answer", "status", "grounded", "sources", "passages", "confidence",
                 "validation")

_FILE_NAME = re.compile(r"\b[\w\-.]+\.(?:pdf|docx?|html?)\b", re.I)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_WORD = re.compile(r"[a-z][a-z0-9\-]+")
_STOPWORDS = {
    "the", "and", "are", "for", "what", "how", "why", "which", "who", "can", "its", "they",
    "their", "them", "this", "that", "these", "those", "with", "about", "you", "your", "does",
    "did", "was", "were", "will", "would", "should", "could", "there", "from", "into", "much",
    "many", "some", "any", "tell", "explain", "please", "more", "also", "other", "than", "then",
    "has", "have", "had", "not", "but", "use", "used", "using", "get", "make", "like", "need",
}


def _terms(text):
    return {w.rstrip("s") for w in _WORD.findall((text or "").lower())
            if w not in _STOPWORDS and len(w) > 2}


def _numbers(text):
    return {n.replace(",", "") for n in _NUMBER.findall(text or "")}


def find_fabricated_references(answer, passages):
    """Document names in the answer that are not among the retrieved source files."""
    known = {str(p["source_file"]).lower() for p in passages}
    return sorted({name for name in _FILE_NAME.findall(answer) if name.lower() not in known})


def find_unsupported_numbers(answer, passages):
    """Numbers (two or more digits, or decimals) in the answer that appear in no passage."""
    answer_numbers = _numbers(citation_manager.strip_citation_markers(answer))
    evidence = set()
    for passage in passages:
        evidence |= _numbers(passage.get("text"))
    return sorted(n for n in answer_numbers if (len(n) > 1 or "." in n) and n not in evidence)


def addresses_question(answer, question, search_query=None):
    """True if the answer shares a key term with the question or its search query (or they have none).

    The search query matters for follow-ups: "How long do they last?" has few
    key terms of its own, but its rewritten query names the subject.
    """
    question_terms = _terms(question) | _terms(search_query)
    return not question_terms or bool(question_terms & _terms(answer))


def drop_marker_only_lines(text):
    """Remove lines that contain nothing but citation markers (e.g. a trailing "[1][2]")."""
    lines = [line for line in text.splitlines()
             if line.strip() == "" or citation_manager.strip_citation_markers(line).strip()]
    return "\n".join(lines).strip()


def build_response(answer, status, passages=None, sources=None, grounded=False,
                   llm_called=False, model=None, validation=None):
    return {
        "answer": answer,
        "status": status,
        "grounded": grounded,
        "sources": sources or [],
        "passages": passages or [],
        "confidence": None,  # no validated confidence measure yet
        "llm_called": llm_called,
        "model": model,
        "validation": validation or {"passed": True, "checks": {}, "warnings": []},
    }


def no_evidence_response(passages=None, llm_called=False, model=None, reason="below_threshold"):
    return build_response(
        config.NO_EVIDENCE_REPLY, config.STATUS_NO_EVIDENCE, passages=passages,
        llm_called=llm_called, model=model,
        validation={"passed": True, "checks": {"evidence": reason}, "warnings": []},
    )


def error_response(reason, passages=None, llm_called=False, model=None):
    return build_response(
        config.SERVICE_ERROR_REPLY, config.STATUS_ERROR, passages=passages,
        llm_called=llm_called, model=model,
        validation={"passed": False, "checks": {"error": reason}, "warnings": []},
    )


def validate(llm_result, question, passages, search_query=None):
    """Validate an LLM result against the passages supplied in its prompt; return the response dict."""
    text = (llm_result.text or "").strip()
    model = llm_result.model

    # V1: empty answer.
    if not text:
        logger.warning("LLM returned an empty answer.")
        return error_response("empty_answer", passages, llm_called=True, model=model)

    # V2: the model declined because the passages do not answer the question.
    token = config.INSUFFICIENT_EVIDENCE_TOKEN
    if text.strip(" .\"'`*").upper().startswith(token):
        return no_evidence_response(passages, llm_called=True, model=model,
                                    reason="model_declined")
    warnings = []
    if token in text:  # token mixed into a real answer: drop it, keep the answer
        text = text.replace(token, "").strip()
        warnings.append("insufficient-evidence token removed from a partial answer")

    # V3: remove markers that point to passages that were not supplied.
    valid_numbers = [p["number"] for p in passages]
    text, removed = citation_manager.remove_invalid_citations(text, valid_numbers)
    if removed:
        warnings.append(f"removed citations to unknown passages: {removed}")

    # V4: sources from the cited passages, built from retrieval metadata only.
    # (The answer is not changed here, so a line of bare markers still counts as citing.)
    cited = citation_manager.extract_citations(text)
    text = drop_marker_only_lines(text)
    if cited:
        sources = citation_manager.build_sources(passages, cited)
        sources_mode = "cited"
    else:
        sources = citation_manager.build_sources(passages)
        sources_mode = "consulted"
        warnings.append("answer cites no passage; all supplied passages listed as sources consulted")

    # V5: answer cut off at the token limit.
    truncated = llm_result.finish_reason == "length"
    if truncated:
        text = f"{text} {config.ANSWER_SHORTENED_NOTE}"

    # Grounding heuristics (warnings only).
    fabricated = find_fabricated_references(text, passages)
    if fabricated:
        warnings.append(f"answer names documents that were not retrieved: {fabricated}")
    unsupported = find_unsupported_numbers(text, passages)
    if unsupported:
        warnings.append(f"numbers not found in any passage: {unsupported}")
    on_topic = addresses_question(text, question, search_query)
    if not on_topic:
        warnings.append("answer shares no key term with the question or its search query")

    for warning in warnings:
        logger.info("Validation warning: %s", warning)

    validation = {
        "passed": True,
        "checks": {
            "non_empty": True,
            "citations_found": cited,
            "invalid_citations_removed": removed,
            "sources_mode": sources_mode,
            "truncated": truncated,
            "fabricated_references": fabricated,
            "unsupported_numbers": unsupported,
            "addresses_question": on_topic,
        },
        "warnings": warnings,
    }
    return build_response(text, config.STATUS_OK, passages=passages, sources=sources,
                          grounded=True, llm_called=True, model=model, validation=validation)


def check_schema(response):
    """Return the names of required keys missing from a response (empty list = valid structure)."""
    return [key for key in RESPONSE_KEYS if key not in response]
