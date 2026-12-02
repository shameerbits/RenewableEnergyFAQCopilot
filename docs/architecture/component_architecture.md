# Renewable Energy FAQ Copilot

## Component-Level Architecture

### 1. Purpose

This document describes the internal components of the Renewable Energy FAQ Copilot, their responsibilities, their interactions and the decision flow that connects them.

It is the reference for component names, planned module files, lesson mapping and design parameters. The other design documents use the same names and values.

The application implements the L1–L3 conversation workflow and two selected L4–L8 capabilities:

- **L6 – Semantic retrieval:** documents are chunked, embedded and searched by meaning in ChromaDB.
- **L7–L8 – Grounded RAG:** retrieved passages are placed in the prompt, the LLM answers only from them with citations, and the answer is validated before it is shown.

Conversation memory is used as part of the L1–L3 multi-turn workflow. L5 is not one of the two selected capabilities.

### 2. Component Overview

| Component | Planned module | Lesson | Responsibility |
|---|---|---|---|
| Streamlit UI | `app.py` | L1–L3 | Browser chat interface; owns Streamlit session state |
| Conversation Controller | `copilot.py` | L1–L3 | Orchestrates each question and makes the workflow decisions |
| Input Processor | `input_processor.py` | L1–L3 | Cleans and validates user input |
| Memory Manager | `memory_manager.py` | L1–L3 | Reads and updates conversation history |
| Retriever | `retriever.py` | L6 | Finds the most relevant passages for a query |
| Embedding Service | `embeddings.py` | L6 | Converts text into vectors |
| Vector Store Manager | `vector_store.py` | L6 | Manages the ChromaDB collection |
| Prompt Builder | `prompt_builder.py` | L7–L8 | Builds the grounded prompt |
| LLM Client | `llm_client.py` | L7–L8 | Calls the Groq-hosted model |
| Response Validator | `response_validator.py` | L1–L3, L7–L8 | Checks the answer, builds citations, applies fallbacks |
| Document Loader | `document_loader.py` | L6 | Extracts text from PDFs page by page |
| Text Processor and Chunker | `chunking.py` | L6 | Cleans text and splits it into chunks |
| Ingestion script | `ingest_documents.py` | L6 | Runs the offline ingestion pipeline |
| Configuration | `config.py` | – | Loads the parameters in Section 5 and the API key from `.env` |

Module names are planned names and may be adjusted during implementation. Each module is a unit of ownership for the contribution matrix.

### 3. Conversational Components

#### 3.1 Streamlit UI

**Responsibility:**

- Accept questions from users through the browser chat input.
- Display the conversation as a sequence of chat messages.
- Display generated answers with supporting source citations.
- Optionally display the retrieved passages used for an answer.
- Provide a Clear Chat control that starts a new conversation.
- Display user-friendly error and status messages.
- Initialise the session identifier and conversation history in Streamlit session state on first load.

**Implementation:**

- Implemented in `app.py`.
- The script re-runs on each user interaction. Conversation data is read from Streamlit session state on every re-run.
- Shared resources (embedding model, ChromaDB client, LLM client) are cached with `st.cache_resource` so they load once per server process.
- Contains presentation logic only. Validation, retrieval, prompting, LLM calls and decisions remain in the components below.

**Interface:**

- Calls `ConversationController.handle(session_id, text)` and renders the returned `CopilotResponse`.

#### 3.2 Conversation Controller

**Responsibility:**

- Act as the orchestrator for each question.
- Call the other components in a fixed order.
- Make the decisions in Section 4 (input valid, enough evidence, LLM succeeded, response valid).
- Decide what is written to memory.
- Convert component failures into a status and a user-friendly message.

**Interface:**

- `handle(session_id, text) -> CopilotResponse`.
- It is the only component that calls the Memory Manager, Retriever, Prompt Builder, LLM Client and Response Validator during a question.

#### 3.3 Input Processor

**Responsibility:**

Prepare the user's text before any other processing and reject input that cannot be processed.

**Rules:**

| Rule | Check | Result |
|---|---|---|
| I1 | Trim leading and trailing whitespace; collapse repeated spaces, tabs and newlines into one space | Cleaned text |
| I2 | Remove non-printable control characters | Cleaned text |
| I3 | Text is empty after I1–I2 | Invalid: "Please type a question." |
| I4 | Text is longer than 500 characters | Invalid: "Please shorten your question to 500 characters or fewer." |

The Input Processor does not decide whether a question is on-topic. Off-topic or unanswerable questions are handled by the evidence check in Section 4, because the knowledge base is the authority on what can be answered.

The Streamlit chat input is also limited to 500 characters, but the Input Processor still applies rule I4 so the rule is enforced and testable without the UI.

The cleaned text is used for retrieval, the prompt and memory.

**Interface:**

- `process(text) -> ProcessedInput`.

#### 3.4 Memory Manager

**Responsibility:**

- Return the recent conversation history for a session.
- Add a question and answer after a successful turn.
- Keep only the last 5 question–answer pairs.
- Clear a conversation when requested.

**Implementation:**

- The history is stored in Streamlit session state, which keeps it across script re-runs and separate for each browser session.
- The Memory Manager does not import Streamlit. It receives its storage from the UI, so it can be tested with a plain Python dictionary.
- Full details are in [conversation_state.md](../design/conversation_state.md).

**Interface:**

- `get_recent_history(session_id) -> list[Turn]` (state read).
- `add_turn(session_id, question, answer, sources)` (state update).
- `clear(session_id)`.

#### 3.5 Retriever

**Responsibility:**

- Convert the retrieval query into an embedding.
- Search the ChromaDB collection for the top-k most similar chunks.
- Convert distances into similarity scores.
- Return passages with source metadata and a flag that says whether any passage meets the evidence threshold.

**Interface:**

- `retrieve(query) -> RetrievalResult`.

#### 3.6 Prompt Builder

**Responsibility:**

- Combine the system instructions, recent history, numbered passages and current question.
- Apply the grounding, citation and insufficient-evidence instructions.

The prompt template is defined in [component_interfaces.md](../design/component_interfaces.md) Section 4.6.

**Interface:**

- `build(question, history, passages) -> list[Message]`.

#### 3.7 LLM Client

**Responsibility:**

- Send the prompt messages to the configured Groq model.
- Apply the timeout and retry policy.
- Return the generated text or a failure status. It never raises an exception to the UI.

**Interface:**

- `generate(messages) -> LLMResult`.

#### 3.8 Response Validator

**Responsibility:**

- Apply the validation rules V1–V5 in [component_interfaces.md](../design/component_interfaces.md) Section 4.8.
- Build the source list from retrieval metadata, never from text written by the LLM.
- Replace invalid or insufficient-evidence output with the fixed messages.

**Interface:**

- `validate(llm_result, passages) -> CopilotResponse`.

### 4. Controller Decision Flow (Goal/Action Loop)

**Goal for each question:** return an answer that is grounded in the knowledge base and cites its sources, or say clearly that the knowledge base cannot answer it.

The Controller works towards that goal through a fixed sequence of actions. After each action it checks a condition and either continues or stops with a safe response.

| Step | Action | Component | Decision | If the check fails |
|---|---|---|---|---|
| 1 | Clean and validate input | Input Processor | Is the input valid? | Return the input message. Status `invalid_input`. Nothing stored. |
| 2 | Read recent history (**state read**) | Memory Manager | – | – |
| 3 | Build the retrieval query | Controller | – | – |
| 4 | Retrieve top-k passages | Retriever | Did retrieval succeed? | Return the knowledge-base error message. Status `error`. Nothing stored. |
| 5 | Check the evidence | Controller | Is at least one passage at or above the similarity threshold? | **Skip the LLM.** Return the fixed "not enough information" reply. Status `no_evidence`. Turn stored. |
| 6 | Build the prompt | Prompt Builder | – | – |
| 7 | Generate the answer | LLM Client | Did the call succeed (after one retry)? | Return the service fallback message. Status `error`. Nothing stored. |
| 8 | Validate the answer | Response Validator | Does it pass V1–V5? | Return the fallback message (V1) or the "not enough information" reply (V2). |
| 9 | Update memory (**state update**) | Memory Manager | Is the status `ok` or `no_evidence`? | Skip the update. |
| 10 | Return `CopilotResponse` to the UI | Controller | – | – |

Conceptual implementation:

    def handle(self, session_id, text):
        processed = self.input_processor.process(text)
        if not processed.is_valid:
            return CopilotResponse.invalid(processed.error_message)

        history = self.memory.get_recent_history(session_id)          # state read
        query = build_retrieval_query(processed.text, history)

        try:
            retrieval = self.retriever.retrieve(query)
        except RetrievalError:
            return CopilotResponse.error(KNOWLEDGE_BASE_ERROR)

        if not retrieval.has_evidence:                                 # LLM skipped
            response = CopilotResponse.no_evidence(NO_EVIDENCE_REPLY, retrieval.passages)
        else:
            messages = self.prompt_builder.build(processed.text, history, retrieval.passages)
            llm_result = self.llm_client.generate(messages)
            if not llm_result.ok:
                return CopilotResponse.error(SERVICE_ERROR)
            response = self.validator.validate(llm_result, retrieval.passages)

        if response.status in ("ok", "no_evidence"):
            self.memory.add_turn(session_id, processed.text,
                                 response.answer, response.sources)  # state update
        return response

This is a conceptual design. Names may change during implementation, but the order of steps and the decisions are fixed.

**Why the LLM is skipped when there is no evidence:** the knowledge base cannot support an answer, so calling the LLM would only add cost, latency and the risk that it answers from its own general knowledge. A fixed reply is cheaper and behaves the same way every time, which makes use case UC5 reliable and easy to test.

### 5. Retrieval and RAG Design (L6, L7–L8)

#### 5.1 Design Parameters

All values are initial values held in `config.py`. Values marked "calibrate" will be tuned during testing (D4) using the five use cases, and the final values will be recorded.

| Parameter | Initial value | Reason |
|---|---|---|
| Splitter | Sequential word windows over each whole document (may continue across a page break; never mixes documents) | Simple, predictable, and the overlap can be verified exactly |
| Chunk size | 150 words (`--chunk-size`) | all-MiniLM-L6-v2 only reads the first 256 word pieces (about 180-200 words); longer chunks would be silently cut off. The task brief's 500 words was not used for this reason |
| Chunk overlap | 30 words (`--overlap`) | A sentence split across two chunks can still be found |
| Embedding model | `sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions, normalised | See [technology_selection.md](../design/technology_selection.md) |
| Distance metric | Cosine (`hnsw:space = "cosine"`) | Standard metric for Sentence Transformer embeddings |
| Top-k | 4 passages | Enough evidence for comparison questions while keeping the prompt small |
| Evidence threshold | Cosine similarity ≥ 0.35 (Chroma distance ≤ 0.65) — calibrate | Below this, passages are treated as unrelated |
| Retrieval query | Up to the last 2 user questions + current question, when history exists | Lets follow-ups such as "What are its advantages?" find the right topic |
| Collection | `renewable_energy_faq`, persisted in `data/chroma/` | Built once; the app only reads it |
| Source documents | Public educational PDFs (e.g. NREL, U.S. DOE, IRENA) in `data/raw/<topic>/`, listed in `data/source_register.csv` | Approved knowledge collection from the project scope |

#### 5.2 Chunk Metadata

Each chunk is stored with:

| Field | Example | Use |
|---|---|---|
| `chunk_id` | `DOC001_CHUNK_003` | Unique ID: document ID from the source register and chunk number |
| `document_id` | `DOC001` | Links back to the source register row |
| `topic` | `solar_maintenance` | Topic from the source register (filtering, evaluation) |
| `source_file` | `doe_consumer_guide_solar_electricity.pdf` | Citation |
| `title` | Own Your Power! A Consumer Guide to Solar Electricity for the Home | Citation display |
| `publisher` | U.S. DOE | Citation display |
| `page_number` | 4 | Citation: page where the chunk starts (1-based) |
| `page_end` | 5 | Page where the chunk ends (same as `page_number` unless it crosses a page break) |
| `chunk_index` | 3 | Ordering within the document |
| `word_count` | 150 | Diagnostics |

The ingestion output is `data/processed/chunks.jsonl` (one chunk per line with exactly these fields), which the Embedding Service reads. Because `chunk_id` is built from the document ID and position, the ingestion script uses upsert. Running it again updates existing chunks instead of creating duplicates.

#### 5.3 Retrieval Query for Follow-up Questions

A follow-up such as "What are its advantages?" does not mention its topic, so searching for it alone would return unrelated passages.

When the session has history, the Controller builds the retrieval query from up to the last 2 user questions followed by the current question. For example, the third question "How does it generate electricity?" is searched as "What is solar energy? What are its advantages? How does it generate electricity?". With no history, the current question is used alone.

Two earlier questions are used rather than one, because a chain of follow-ups ("What are its advantages?" then "How does it generate electricity?") can otherwise lose the original topic. More than two would make the query drift towards older topics.

This needs no extra LLM call and is easy to test. If testing shows that it pulls in the wrong topic after a topic change, an LLM-based rewrite of the follow-up into a standalone question is the planned alternative.

The prompt still contains the original question and the full recent history, so the LLM resolves references such as "its" from the conversation.

#### 5.4 Retrieval-to-Answer Path

1. The Retriever embeds the retrieval query with all-MiniLM-L6-v2.
2. ChromaDB returns the 4 nearest chunks with their cosine distances and metadata.
3. The Retriever converts each distance to a similarity (1 − distance) and numbers the passages [1]–[4].
4. The Controller checks the evidence threshold. If no passage reaches it, the fixed "not enough information" reply is returned and the LLM is not called.
5. Otherwise, the Prompt Builder puts the numbered passages, each with its source and page, into the prompt.
6. The LLM answers using only those passages and cites them as [1], [2] and so on.
7. The Response Validator keeps only citations that match a supplied passage and builds the source list from those passages' metadata.
8. The UI shows the answer, the source list (for example "solar-basics.pdf, page 4") and, if enabled, the passage text.

### 6. Document Ingestion Components

Ingestion runs offline before the app is started: `python -m src.ingestion.ingestion_pipeline` (load, clean, chunk) writes `data/processed/chunks.jsonl`; embedding and upsert then read that file. Code is in `src/ingestion/`. The app never writes to the collection.

#### 6.1 Document Loader

**Responsibility:**

- Load the PDFs listed in `data/source_register.csv` from `data/raw/<topic>/`.
- Extract text page by page using PyMuPDF.
- Attach `document_id`, `source_file`, `topic`, `title`, `publisher` and `page_number` metadata.
- Skip and log files that cannot be read, so one bad file does not stop ingestion.

**Interface:**

- `load_documents(raw_dir, register_path) -> (list[PageText], LoadReport)`.

#### 6.2 Text Processor and Chunker

**Responsibility:**

- Clean extracted text (repeated whitespace, hyphenation at line ends, page headers and footers where detectable).
- Split each document into chunks using the parameters in Section 5.1.
- Assign `chunk_id` and `chunk_index`.

**Interface:**

- `clean_pages(pages) -> list[PageText]` and `chunk(pages, chunk_size, overlap) -> list[Chunk]`.

#### 6.3 Embedding Service

**Responsibility:**

- Generate normalised embeddings for chunks during ingestion.
- Generate the query embedding during retrieval.
- Use the same model for both, so query and document vectors are comparable.

**Interface:**

- `embed_documents(texts) -> list[vector]` and `embed_query(text) -> vector`.

#### 6.4 Vector Store Manager

**Responsibility:**

- Create or open the persistent ChromaDB collection with the cosine metric.
- Upsert chunks, embeddings and metadata.
- Run similarity searches and return documents, distances and metadata.
- Report the number of stored chunks, so the app can detect an empty knowledge base at startup.

**Interface:**

- `upsert(chunks, vectors)`, `query(vector, k) -> list[record]` and `count() -> int`.

### 7. Component Interaction

#### 7.1 Ingestion Workflow

1. Document Loader extracts text from each page of the source PDFs.
2. Text Processor and Chunker cleans the text and splits it into chunks with metadata.
3. Embedding Service generates embeddings for the chunks.
4. Vector Store Manager upserts chunks, embeddings and metadata into ChromaDB.

#### 7.2 Query Workflow

This is the standard order used in all design documents.

1. Streamlit UI receives the question and reads the session identifier from session state.
2. Streamlit UI calls the Conversation Controller.
3. Input Processor cleans and validates the question.
4. Memory Manager returns the recent history (**state read**).
5. Controller builds the retrieval query.
6. Retriever returns the top-k passages.
7. Controller checks the evidence threshold; if there is no evidence it uses the fixed reply and skips steps 8–10.
8. Prompt Builder builds the prompt.
9. LLM Client calls the Groq model.
10. Response Validator checks the answer and builds the sources.
11. Memory Manager stores the question and answer if the status is `ok` or `no_evidence` (**state update**).
12. Controller returns the `CopilotResponse` to the Streamlit UI.
13. Streamlit UI displays the answer, sources and, if enabled, the retrieved passages.

### 8. Component Separation

The application separates document processing from conversational processing.

Document ingestion prepares and indexes the knowledge base offline. Conversational components process questions, retrieve information, generate and validate answers, and manage conversational context.

Only the Streamlit UI depends on Streamlit. All other components are plain Python classes that can be tested with pytest.
