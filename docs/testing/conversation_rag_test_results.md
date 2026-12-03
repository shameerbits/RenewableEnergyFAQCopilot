# Conversation Orchestration and Grounded Responses: Implementation Verification (Tasks 7 and 8)

Owner: Shameer (Member 1) | Branch: `feature/conversation-rag-response` | Run date: 03-Dec-2026

These are the preliminary implementation checks from the Task 7/8 plan (Steps 19 and 20). Formal testing and evidence consolidation remain part of the later testing deliverable.

## 1. What was delivered

| Deliverable | Location |
|---|---|
| Conversation orchestrator (Task 7) | [src/conversation/orchestrator.py](../../src/conversation/orchestrator.py) |
| Session manager (short-term memory, last 5 question–answer pairs) | [src/conversation/session_manager.py](../../src/conversation/session_manager.py) |
| Context manager (follow-up queries, prompt history) | [src/conversation/context_manager.py](../../src/conversation/context_manager.py) |
| Input rules I1–I4, intent and scope detection | [src/conversation/intent_handler.py](../../src/conversation/intent_handler.py) |
| Conversation settings | [src/conversation/config.py](../../src/conversation/config.py) |
| Conversation demo | [src/conversation/conversation_demo.py](../../src/conversation/conversation_demo.py) |
| RAG response generator (Task 8) | [src/response/response_generator.py](../../src/response/response_generator.py) |
| Grounding prompt templates | [src/response/prompt_templates.py](../../src/response/prompt_templates.py) |
| Citation manager | [src/response/citation_manager.py](../../src/response/citation_manager.py) |
| Response validator (V1–V5 and grounding checks) | [src/response/response_validator.py](../../src/response/response_validator.py) |
| Response and LLM settings | [src/response/config.py](../../src/response/config.py) |
| LLM clients (Groq through LangChain `ChatGroq`; offline extractive fallback) | [src/llm/llm_client.py](../../src/llm/llm_client.py) |
| Tests (95 new) | `tests/test_conversation_components.py`, `tests/test_response_generation.py`, `tests/test_orchestrator.py` |
| Raw evidence | [evidence/](evidence/) |

## 2. How to reproduce

```
pip install -r requirements.txt
python -m src.retrieval.index_builder          # build the vector index (Task 5), once
copy .env.example .env                          # then set GROQ_API_KEY in .env
python -m src.conversation.conversation_demo    # interactive multi-turn chat
python -m src.conversation.conversation_demo --script --json out.json   # scripted run
python -m src.conversation.conversation_demo --script --offline         # no API key needed
python -m pytest -v
```

`--offline` replaces the language model with an extractive client that copies the best-matching passage sentences. It is used to run the whole pipeline without an API key. It does not paraphrase or reason, so its answers are not representative of the real model.

## 3. How a message is processed

```
user message
  -> session ID check, input rules I1-I4             invalid -> invalid_input
  -> history (state read)
  -> intent: small talk / out of scope / unclear     -> fixed reply, no retrieval
  -> follow-up? rewrite into a standalone query (LLM), fallback: earlier questions + follow-up
  -> retriever.search(query, top_k=5)  (Task 6)       failure -> error
  -> evidence gate: any chunk with similarity >= 0.45?   no -> no_evidence, LLM skipped
  -> grounding prompt (rules + history + numbered passages + original question) -> Groq
  -> validation V1-V5, sources built from retrieval metadata
  -> memory update when status is ok or no_evidence (state update)
  -> structured response
```

Response statuses: `ok`, `no_evidence`, `invalid_input`, `out_of_scope`, `needs_clarification`, `error`. Only `ok` and `no_evidence` turns are stored in memory, as in [conversation_state.md](../design/conversation_state.md) Section 6.

## 4. Decisions and changes from the Task 2 design

| Item | Task 2 design | Implemented | Reason and evidence |
|---|---|---|---|
| LLM model | Groq `llama-3.1-8b-instant` | Groq `qwen/qwen3.8-27b` (set by `GROQ_MODEL`) | Groq returned `model_not_found` for `llama-3.1-8b-instant`, and no Llama chat model was listed for the project key. `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` were run on the same scripted conversation; Qwen cited a passage after each statement and disclosed missing information, while gpt-oss grouped citations at the end of the answer. |
| Evidence threshold | Cosine ≥ 0.35, to be calibrated | 0.45 | Best-chunk scores on the built index: on-topic questions 0.626–0.688; unrelated questions 0.213–0.335 (FIFA world cup 0.335, nuclear fusion 0.317, smartphones 0.291, bread 0.213). 0.35 left a 0.015 margin; 0.45 is in the middle of the gap. |
| Follow-up retrieval query | Last 2 user questions + current question; LLM rewrite as the planned alternative | LLM rewrite for follow-ups only, falling back to the rule-based query (stopping at the last standalone question) | For "How long do they last?" after a solar question, the rule-based query retrieved battery and general pages; a standalone rewrite retrieved the PV-lifetime documents (NLR, IEA PVPS, similarity up to 0.786). Standalone questions are not rewritten, so there is no extra LLM call for them. |
| Top-k | 4 | 5 | Matches the retriever's default from Task 6 and the Task 7/8 plan. Only chunks at or above the threshold enter the prompt. |
| Rate-limit retry | 1 retry after 2 s | 1 retry, waiting as long as Groq's `retry-after` asks (at most 20 s), otherwise fail at once | On the free tier (7,000 input tokens per minute), Groq asked for waits of 12–17 s; a 2 s retry always failed again. |
| Intent handling | Input Processor does not judge topic | Rule-based intents added; only clearly unrelated requests are rejected before retrieval | The Task 7/8 plan asks for out-of-scope and unclear-query handling. Whether an energy-looking question can be answered is still decided by the evidence gate. |

## 5. Task 7 checks (Step 19)

| Test | Expected behaviour | Result | Evidence |
|---|---|---|---|
| New conversation | Creates a session | Pass | `test_new_conversation_creates_session_and_answers_with_sources`, `test_create_session_generates_unique_ids`; demo sessions `session_…` |
| Multi-turn conversation | Retains previous context | Pass | `test_follow_up_uses_context_for_retrieval_but_keeps_original_question`, `test_multi_turn_history_is_capped_and_reset_clears_it`; Groq demo turns 1–3 |
| Follow-up question | Resolves references correctly | Pass | Groq demo: "What about at night?" → "How do solar panels generate electricity at night?"; "How long do they last?" → "How long do solar batteries last?" (see note in Section 8) |
| Topic change | Recognises the new question | Pass | `test_topic_change_is_searched_on_its_own`, `test_topic_change_is_not_a_follow_up`; demo "How does a small wind turbine work?" searched on its own |
| Empty input | Returns validation message | Pass | `test_empty_input_returns_validation_message_and_is_not_stored`; demo "Please type a question." |
| Out-of-scope question | Redirects appropriately | Pass | `test_out_of_scope_is_redirected_without_retrieval`; demo "Tell me a joke" → redirect, no retrieval. Unrelated questions not caught by the rules ("How do I bake sourdough bread?") are stopped by the evidence gate (best score 0.213, LLM not called). |
| Unclear query | Asks for clarification | Pass | `test_unclear_question_asks_for_clarification`; demo "Is it better?" in a new session |
| Retriever unavailable | Handles failure gracefully | Pass | `test_retriever_unavailable_is_handled_gracefully` → "The knowledge base is unavailable right now. Please try again." |
| Invalid session ID | Handled without an exception | Pass | `test_invalid_session_id_is_handled`, `test_invalid_session_ids_are_rejected` |
| Sessions kept separate | No shared context | Pass | `test_sessions_do_not_share_context`, `test_sessions_are_kept_separate` |

## 6. Task 8 checks (Step 20)

| Test | Expected behaviour | Result | Evidence |
|---|---|---|---|
| Relevant retrieval | Produces a grounded answer | Pass | Groq demo turn 1: PV-effect explanation citing [1][2] |
| Source attribution | Shows actual document and page | Pass | Sources are built from retrieval metadata only, e.g. `doe_consumer_guide_solar_electricity.pdf, page 4 (DOC001_CHUNK_005)`; `test_sources_come_from_metadata_and_are_deduplicated` |
| Multiple sources | Includes relevant references | Pass | Groq comparison answer lists 4 sources from 2 documents |
| No relevant documents | Insufficient-information response | Pass | "How do I bake sourdough bread?" → fixed reply, `llm_called=False`; `test_generator_skips_llm_when_no_chunk_reaches_threshold` |
| Missing specific information | Does not invent values | Pass | "Exact installation cost of a 10 kW solar system in Kerala": retrieval found general cost passages (0.638) and the model declined (`INSUFFICIENT_EVIDENCE` → `no_evidence`) instead of inventing a price |
| Partial information | Clearly identifies missing information | Pass | Groq comparison answer: "The passages do not provide a direct side-by-side comparison of efficiency or cost…" |
| Duplicate sources | Avoids duplicate citations | Pass | Two chunks from the same page merge into one entry (`[1][2] qld_battery_buyers_guide.pdf, page 15 (DOC010_CHUNK_037, DOC010_CHUNK_038)`) |
| Fabricated citations | Removed or flagged | Pass | `test_v3_v4_fabricated_markers_removed_and_sources_from_cited`, `test_fabricated_document_names_and_unsupported_numbers_are_flagged` |
| Invalid LLM response | Handles generation failure | Pass | `test_v1_empty_answer_is_an_error`, `test_generator_returns_error_when_llm_fails`, `test_generator_never_raises`; first Groq run with the retired model returned the service message for every LLM turn and stored nothing |
| Rate limit | Recovers or fails cleanly | Pass | Groq demo log: three 429 responses, each recovered after the requested wait; `test_groq_client_waits_as_long_as_retry_after_asks` |

## 7. Run summary (live Groq run, 03-Dec-2026)

From [evidence/conversation_demo_groq_responses.json](evidence/conversation_demo_groq_responses.json):

| Question | Status | Query used for retrieval | Best score | LLM | Sources |
|---|---|---|---|---|---|
| How do solar panels generate electricity? | ok | as typed | 0.666 | yes | 3 |
| What about at night? | ok | How do solar panels generate electricity at night? | 0.668 | yes | 3 |
| How long do they last? | ok | How long do solar batteries last? | 0.617 | yes | 3 |
| Exact installation cost of a 10 kW solar system in Kerala | no_evidence | as typed | 0.638 | yes (declined) | 0 |
| How does a small wind turbine work? | ok | as typed | 0.653 | yes | 3 |
| Compare solar panels and wind turbines for a home | ok | as typed | 0.644 | yes | 4 |
| How do I bake sourdough bread? | no_evidence | as typed | 0.213 | no | 0 |
| Tell me a joke | out_of_scope | – | – | no | 0 |
| (blank) | invalid_input | – | – | no | 0 |
| Is it better? (new session) | needs_clarification | – | – | no | 0 |

Latency for questions that used the LLM: 1.1–3.4 s, except the three turns on which Groq's free-tier rate limit made the client wait (9.2 s, 18.7 s and 18.1 s). Questions stopped before the LLM took under 40 ms. No validation warnings were raised in this run.

Test suite: 150 passed (55 existing, 95 new): [evidence/full_test_suite_output_tasks7_8.txt](evidence/full_test_suite_output_tasks7_8.txt).

## 8. Known limitations

- "How long do they last?" was resolved as "solar batteries", because the previous answer was about batteries at night. That reading is defensible, but a user who meant the panels would need to say so.
- Intent rules are keyword lists in `src/conversation/config.py`. They are tuned for the five use cases and may misclassify unusual phrasing; the evidence gate is the safety net for unrelated questions.
- The validator's grounding checks (unsupported numbers, unknown document names, shared key terms) are heuristics and produce warnings only. They do not prove that every statement is supported by the passages.
- `grounded: true` means retrieved evidence was supplied and cited; `confidence` stays `null` until a validated confidence measure exists.
- The Groq free tier allows about three answered questions per minute with this prompt size; faster use hits the rate limit and waits.
- Memory is in-process only (no persistence), as designed in Task 2.
