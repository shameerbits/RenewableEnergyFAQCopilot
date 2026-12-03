"""Unit tests for Task 8: prompt, citations, validation, generation and the LLM client."""

from src.llm import ExtractiveClient, GroqClient, LLMResult
from src.response import ResponseGenerator, citation_manager, config, prompt_templates
from src.response import response_validator

from tests.conversation_fakes import FakeLLM, make_chunk, ok


def passages(*chunks):
    return citation_manager.number_passages(list(chunks))


# ---- prompt -----------------------------------------------------------------

def test_prompt_contains_rules_history_passages_and_question():
    numbered = passages(make_chunk(1, page=4), make_chunk(2, page=7))
    history = [{"role": "user", "content": "What is solar?"},
               {"role": "assistant", "content": "Energy from sunlight."}]
    messages = prompt_templates.build_messages("How long do they last?", history, numbered)

    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert "ONLY the numbered context passages" in messages[0]["content"]
    assert config.INSUFFICIENT_EVIDENCE_TOKEN in messages[0]["content"]
    final = messages[-1]["content"]
    assert "[1] (Source: Solar Guide, solar_guide.pdf, page 4)" in final
    assert "[2] (Source: Solar Guide, solar_guide.pdf, page 7)" in final
    assert "Question: How long do they last?" in final


# ---- citations --------------------------------------------------------------

def test_extract_citations_handles_groups_and_duplicates():
    assert citation_manager.extract_citations("A [2]. B [1][2]. C [3, 1].") == [2, 1, 3]


def test_invalid_citations_are_removed():
    cleaned, removed = citation_manager.remove_invalid_citations("Fact [1][7]. Other [9].", [1, 2])
    assert cleaned == "Fact [1]. Other."
    assert removed == [7, 9]


def test_sources_come_from_metadata_and_are_deduplicated():
    numbered = passages(make_chunk(1, page=4), make_chunk(2, page=4),
                        make_chunk(3, page=9, source_file="wind.pdf", document_id="DOC002"))
    sources = citation_manager.build_sources(numbered, [1, 2, 3])
    assert len(sources) == 2
    assert sources[0]["source_file"] == "solar_guide.pdf"
    assert sources[0]["page_number"] == 4
    assert sources[0]["chunk_ids"] == ["DOC001_CHUNK_001", "DOC001_CHUNK_002"]
    assert sources[0]["passage_numbers"] == [1, 2]
    assert sources[1]["document_id"] == "DOC002"


def test_only_cited_passages_become_sources():
    numbered = passages(make_chunk(1, page=4), make_chunk(2, page=5))
    sources = citation_manager.build_sources(numbered, [2])
    assert [s["page_number"] for s in sources] == [5]


def test_normalise_accepts_retriever_dict_and_drops_bad_chunks():
    raw = {"query": "q", "results": [make_chunk(1), {"text": "", "source_file": "x.pdf"}, "junk"]}
    assert len(citation_manager.normalise_chunks(raw)) == 1
    assert citation_manager.normalise_chunks(None) == []


# ---- validator (V1-V5 and grounding checks) --------------------------------

def test_v1_empty_answer_is_an_error():
    response = response_validator.validate(ok("   "), "q", passages(make_chunk(1)))
    assert response["status"] == "error"
    assert response["answer"] == config.SERVICE_ERROR_REPLY


def test_v2_insufficient_evidence_reply():
    response = response_validator.validate(ok("INSUFFICIENT_EVIDENCE."), "q", passages(make_chunk(1)))
    assert response["status"] == "no_evidence"
    assert response["answer"] == config.NO_EVIDENCE_REPLY
    assert response["sources"] == [] and not response["grounded"]


def test_v3_v4_fabricated_markers_removed_and_sources_from_cited():
    numbered = passages(make_chunk(1, page=4), make_chunk(2, page=5))
    response = response_validator.validate(
        ok("Photovoltaic cells convert sunlight into electricity [1][5]."), "How do photovoltaic cells work?", numbered)
    assert response["status"] == "ok" and response["grounded"]
    assert "[5]" not in response["answer"]
    assert response["validation"]["checks"]["invalid_citations_removed"] == [5]
    assert [s["page_number"] for s in response["sources"]] == [4]


def test_v4_uncited_answer_lists_sources_consulted():
    numbered = passages(make_chunk(1, page=4), make_chunk(2, page=5))
    response = response_validator.validate(ok("Photovoltaic cells make electricity."), "photovoltaic?", numbered)
    assert response["validation"]["checks"]["sources_mode"] == "consulted"
    assert len(response["sources"]) == 2


def test_v5_truncated_answer_is_marked():
    response = response_validator.validate(ok("Solar panels convert sunlight [1]", "length"), "solar",
                                           passages(make_chunk(1)))
    assert response["answer"].endswith(config.ANSWER_SHORTENED_NOTE)
    assert response["validation"]["checks"]["truncated"]


def test_fabricated_document_names_and_unsupported_numbers_are_flagged():
    numbered = passages(make_chunk(1, text="Panels last about 25 years on average."))
    response = response_validator.validate(
        ok("Panels last 25 to 40 years [1], see nasa_report.pdf."), "How long do panels last?", numbered)
    checks = response["validation"]["checks"]
    assert checks["fabricated_references"] == ["nasa_report.pdf"]
    assert checks["unsupported_numbers"] == ["40"]
    assert checks["addresses_question"]


def test_answer_not_addressing_question_is_flagged():
    response = response_validator.validate(ok("Turbine blades rotate [1]."), "How do batteries store power?",
                                           passages(make_chunk(1)))
    assert not response["validation"]["checks"]["addresses_question"]


def test_response_structure_is_complete():
    response = response_validator.validate(ok("Sunlight [1]."), "sunlight", passages(make_chunk(1)))
    assert response_validator.check_schema(response) == []
    assert response["confidence"] is None


# ---- generator --------------------------------------------------------------

def test_generator_produces_grounded_answer_with_sources():
    llm = FakeLLM(ok("Photovoltaic cells convert sunlight into electricity [1]."))
    generator = ResponseGenerator(llm_client=llm)
    response = generator.generate("How do photovoltaic cells work?", {"history": []},
                                  {"results": [make_chunk(1, score=0.7), make_chunk(2, score=0.5, page=8)]})
    assert response["status"] == "ok" and response["grounded"] and response["llm_called"]
    assert response["sources"][0]["chunk_ids"] == ["DOC001_CHUNK_001"]
    assert len(llm.calls) == 1


def test_generator_skips_llm_when_no_chunk_reaches_threshold():
    llm = FakeLLM()
    response = ResponseGenerator(llm_client=llm).generate(
        "Exact cost in Kerala?", {}, [make_chunk(1, score=0.2), make_chunk(2, score=0.1)])
    assert response["status"] == "no_evidence"
    assert not response["llm_called"] and llm.calls == []


def test_generator_handles_empty_retrieval():
    response = ResponseGenerator(llm_client=FakeLLM()).generate("q", {}, {"query": "q", "results": []})
    assert response["status"] == "no_evidence"


def test_generator_only_prompts_with_evidence_passages_best_first():
    llm = FakeLLM(ok("Answer [1]."))
    ResponseGenerator(llm_client=llm, max_passages=2).generate(
        "q", {}, [make_chunk(1, score=0.4), make_chunk(2, score=0.9), make_chunk(3, score=0.1),
                  make_chunk(4, score=0.5)])
    prompt = llm.calls[0][-1]["content"]
    assert "Passage 2." in prompt.split("[2]")[0]  # best passage numbered [1]
    assert "Passage 3." not in prompt and "Passage 1." not in prompt


def test_generator_returns_error_when_llm_fails():
    llm = FakeLLM(LLMResult(ok=False, error="timeout"))
    response = ResponseGenerator(llm_client=llm).generate("q", {}, [make_chunk(1)])
    assert response["status"] == "error"
    assert response["answer"] == config.SERVICE_ERROR_REPLY


def test_generator_never_raises():
    class BrokenLLM:
        def generate(self, messages):
            raise RuntimeError("boom")

    response = ResponseGenerator(llm_client=BrokenLLM()).generate("q", {}, [make_chunk(1)])
    assert response["status"] == "error"


# ---- LLM clients ------------------------------------------------------------

def test_groq_client_without_key_returns_failure_instead_of_raising():
    result = GroqClient(api_key="", model="m").generate([{"role": "user", "content": "hi"}])
    assert not result.ok and "GROQ_API_KEY" in result.error


def test_groq_client_reads_text_and_finish_reason():
    class Reply:
        content = "Answer [1]."
        response_metadata = {"finish_reason": "stop", "model_name": "llama-3.1-8b-instant"}

    class ChatModel:
        def __init__(self):
            self.received = None

        def invoke(self, messages):
            self.received = messages
            return Reply()

    chat = ChatModel()
    result = GroqClient(api_key="", model="m", chat_model=chat).generate(
        [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}])
    assert result.ok and result.text == "Answer [1]." and result.finish_reason == "stop"
    assert [type(m).__name__ for m in chat.received] == ["SystemMessage", "HumanMessage"]


def test_groq_client_retries_once_on_rate_limit():
    import groq
    import httpx

    request = httpx.Request("POST", "https://api.groq.com")
    rate_limited = groq.RateLimitError("rate limited", response=httpx.Response(429, request=request),
                                       body=None)

    class ChatModel:
        calls = 0

        def invoke(self, messages):
            ChatModel.calls += 1
            raise rate_limited

    result = GroqClient(api_key="k", model="m", retry_delay=0, max_retry_wait=0,
                        chat_model=ChatModel()).generate(
        [{"role": "user", "content": "u"}])
    assert not result.ok and ChatModel.calls == 2


def test_extractive_client_quotes_matching_passage_sentences_with_markers():
    numbered = passages(make_chunk(1, text="Photovoltaic cells convert sunlight directly into electricity "
                                            "using semiconductor materials. Unrelated text about cars here."))
    messages = prompt_templates.build_messages("How do photovoltaic cells make electricity?", [], numbered)
    result = ExtractiveClient().generate(messages)
    assert result.ok
    assert result.text.endswith("[1]") and "semiconductor" in result.text
    assert "cars" not in result.text


def _rate_limit_error(retry_after):
    import groq
    import httpx

    request = httpx.Request("POST", "https://api.groq.com")
    response = httpx.Response(429, request=request, headers={"retry-after": str(retry_after)})
    return groq.RateLimitError("rate limited", response=response, body=None)


def test_groq_client_waits_as_long_as_retry_after_asks(monkeypatch):
    waits = []
    monkeypatch.setattr("src.llm.llm_client.time.sleep", waits.append)

    class ChatModel:
        def invoke(self, messages):
            raise _rate_limit_error(7)

    GroqClient(api_key="k", model="m", chat_model=ChatModel()).generate([{"role": "user", "content": "u"}])
    assert waits == [7.0]


def test_groq_client_does_not_retry_when_retry_after_is_too_long(monkeypatch):
    waits = []
    monkeypatch.setattr("src.llm.llm_client.time.sleep", waits.append)

    class ChatModel:
        calls = 0

        def invoke(self, messages):
            ChatModel.calls += 1
            raise _rate_limit_error(60)

    result = GroqClient(api_key="k", model="m", max_retry_wait=20,
                        chat_model=ChatModel()).generate([{"role": "user", "content": "u"}])
    assert not result.ok and ChatModel.calls == 1 and waits == []


def test_trailing_marker_only_line_is_removed_but_still_counts_as_citation():
    response = response_validator.validate(ok("Sunlight becomes electricity.\n\n[1]"), "sunlight electricity",
                                           passages(make_chunk(1)))
    assert response["answer"] == "Sunlight becomes electricity."
    assert response["validation"]["checks"]["citations_found"] == [1]


def test_follow_up_relevance_check_uses_search_query():
    answer = ok("Solar batteries typically last 10 to 16 years [1].")
    chunk = make_chunk(1, text="Batteries last 10 to 16 years.")
    without = response_validator.validate(answer, "How long do they?", passages(chunk))
    with_query = response_validator.validate(answer, "How long do they?", passages(chunk),
                                             search_query="How long do solar batteries last?")
    assert not without["validation"]["checks"]["addresses_question"]
    assert with_query["validation"]["checks"]["addresses_question"]
