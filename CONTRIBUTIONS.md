# Contributions — Group 73

Renewable Energy FAQ Copilot, Conversational AI Assignment 1, Phase I.

- Repository: https://github.com/shameerbits/RenewableEnergyFAQCopilot (tag `assignment-1`)
- Video: Microsoft Stream link in [STREAM_LINK.txt](STREAM_LINK.txt)
- Group coordinator: Mohamed Shameer P M (2025AA05365)

## Contribution matrix

| # | Member | Registration No. | Technical responsibility | Source files / functions | Commit IDs | Video timestamp | Technical challenge resolved |
|---|---|---|---|---|---|---|---|
| 1 | Mohamed Shameer P M (coordinator) | 2025AA05365 | Scope, architecture and design (Tasks 1–2); conversation orchestration (Task 7); grounded response generation (Task 8) | `src/conversation/` (`ConversationOrchestrator.process_message`, `SessionManager`, `ContextManager.resolve_search_query`, `IntentHandler`); `src/response/` (`ResponseGenerator`, `response_validator.py`, `citation_manager.py`, `prompt_templates.py`); `src/llm/llm_client.py` (`GroqClient`); `docs/architecture/`, `docs/design/` | `6a8c19d`, `3479a8d`, `0b2e571`, `9c7937d`, `7dbe83e` | [00:00–01:30] , [11:14–16:35] , [26:17–28:00] | On the Groq free tier, 429 errors were not fixed by a fixed 2 s retry. The client now waits for the `retry-after` time Groq returns (up to 20 s). The evidence threshold was also raised from 0.35 to 0.45 based on measured retrieval scores. |
| 2 | Pallavi Ajith | 2025AB05170 | Knowledge-base collection (Task 3); document ingestion pipeline (Task 4) | `data/source_register.csv`; `scripts/download_sources.py`; `src/ingestion/document_loader.py` (`extract_pages`, `load_documents`), `text_processor.py` (`clean_pages`), `chunker.py` (`chunk_document`), `ingestion_pipeline.py` (`run_pipeline`); ingestion tests | `e818da7`, `c48eda4`, `a351873`, `6f955c9`, `3617206` | [01:40–07:06] | Chunks of 500 words were longer than the embedding model's 256 word-piece limit. Chunks are now 150 words with a 30-word overlap, run across page breaks and keep their start and end page. |
| 3 | Sreekesh M | 2025AB05085 | Embeddings and vector index (Task 5); semantic retrieval (Task 6) | `src/retrieval/embedding_service.py` (`EmbeddingService`), `vector_store.py` (`VectorStore.upsert`, `VectorStore.query`), `index_builder.py` (`validate_record`, `build_index`), `retriever.py` (`Retriever.search`), `retrieval_demo.py` | `356ebf8`, `1ada105`; merged PRs #1–#7 | [08:20–10:55] | Malformed or duplicate chunk records are reported instead of being indexed without notice. ChromaDB cosine distance is converted to a similarity score that the evidence check can use. |
| 4 | Krishnakumar P V | 2025AA05270 | Streamlit UI and end-to-end integration (Task 9) | `src/ui/app.py` (`load_orchestrator` cached with `st.cache_resource`, session ID in `st.session_state`, chat rendering, sources and retrieved-passages panel, welcome screen, New Conversation control) | `9271767`, `2014fa6`, `5c07f1a` | [16:50–26:00] | Streamlit re-runs the whole script on every interaction. The orchestrator and models are loaded once with `st.cache_resource`, and the session is kept in `st.session_state`, so the conversation and its context survive each re-run. |

Fill in the video timestamps from the final recording before submitting. They must match the report's contribution matrix.

## Cross-module review

| Reviewer | Reviewed |
|---|---|
| Shameer | Retrieval interface (Sreekesh), for orchestrator integration |
| Pallavi | Chunk format used by the index builder (Sreekesh) |
| Sreekesh | Ingestion output (Pallavi), for record validity |
| Krishnakumar | Orchestrator response schema (Shameer), for UI rendering |

## Declaration

We declare that the contributions above are accurate, that the code and evaluation evidence are authentic, that AI assistance is disclosed in the report, and that every member can explain and reproduce their own work.
