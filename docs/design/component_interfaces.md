# Component Interfaces – Renewable Energy FAQ Copilot

## 1. Purpose

This document defines the inputs, outputs and data contracts of the components in the Renewable Energy FAQ Copilot, and how each component reports failures.

Component names, planned modules, lesson mapping and design parameters are defined in [component_architecture.md](../architecture/component_architecture.md). The Controller's decision flow is in Section 4 of that document.

All method names and data structures below are conceptual. They may be adjusted during implementation, but the information exchanged between components will stay the same.

---

## 2. Component Interface Overview

Query-processing components:

1. Streamlit UI
2. Conversation Controller
3. Input Processor
4. Memory Manager
5. Retriever
6. Prompt Builder
7. LLM Client
8. Response Validator

Document-ingestion components:

9. Document Loader
10. Text Processor and Chunker
11. Embedding Service
12. Vector Store Manager

During a question, the Conversation Controller calls each query-processing component and receives its result. Components do not call each other directly, except that the Retriever uses the Embedding Service and the Vector Store Manager.

---

## 3. Data Contracts

These structures are passed between components. They are planned as Python dataclasses.

| Structure | Fields | Produced by | Used by |
|---|---|---|---|
| `ProcessedInput` | `original: str`, `text: str`, `is_valid: bool`, `error_message: str \| None` | Input Processor | Controller |
| `Turn` | `role: "user" \| "assistant"`, `content: str`, `sources: list[SourceRef]` | Memory Manager | Controller, Prompt Builder, UI |
| `Passage` | `number: int`, `text: str`, `source: str`, `title: str`, `page: int`, `chunk_id: str`, `score: float` | Retriever | Controller, Prompt Builder, Validator, UI |
| `RetrievalResult` | `passages: list[Passage]`, `has_evidence: bool` | Retriever | Controller |
| `Message` | `role: "system" \| "user" \| "assistant"`, `content: str` | Prompt Builder | LLM Client |
| `LLMResult` | `ok: bool`, `text: str`, `finish_reason: str`, `error: str \| None` | LLM Client | Controller, Validator |
| `SourceRef` | `source: str`, `title: str`, `page: int` | Validator | UI, Memory Manager |
| `CopilotResponse` | `answer: str`, `sources: list[SourceRef]`, `passages: list[Passage]`, `status: str` | Controller / Validator | UI |

`status` is one of `ok`, `no_evidence`, `invalid_input` or `error`.

Example `CopilotResponse`:

    CopilotResponse(
        answer="Solar panels use photovoltaic cells that convert sunlight into electricity [1].",
        sources=[SourceRef(source="solar-basics.pdf", title="Solar Energy Basics", page=4)],
        passages=[Passage(number=1, text="...", source="solar-basics.pdf", page=4, score=0.71, ...)],
        status="ok",
    )

---

## 4. Query Processing Interfaces

### 4.1 Streamlit UI

**Responsibility:**

Accepts user queries in the browser and displays the conversation, answers, sources and status messages. Implemented in `app.py`. It contains presentation logic only.

**Input (from the user, through the browser):**

- User text from the chat input widget (limited to 500 characters)
- Clear Chat action
- "Show retrieved passages" toggle

**Input (from Streamlit session state, read on every script re-run):**

- `session_id`
- Conversation history for the current browser session

**Output (to the Conversation Controller):**

- `handle(session_id, text)`

**Output (to the browser):**

- Chat history rendered from the Memory Manager's stored turns, with sources under each answer
- The current answer and its sources
- Retrieved passages with their scores, when the toggle is on
- A warning for `invalid_input` and an error box for `error`; these are shown for the current run only and are not added to the history
- A spinner while the answer is generated

**Interface interactions:**

- On first load, creates `session_id` and an empty conversation store in session state.
- Creates the Memory Manager with the session-state store, and passes it to the Controller.
- On Clear Chat, calls `memory.clear(session_id)` and generates a new `session_id`.
- At startup, shows a setup message instead of the chat if the Groq API key is missing or the knowledge base is empty.
- Never shows raw exceptions or stack traces.

---

### 4.2 Conversation Controller

**Responsibility:**

Orchestrates the question workflow and makes the decisions described in [component_architecture.md](../architecture/component_architecture.md) Section 4.

| Method | Input | Output |
|---|---|---|
| `handle(session_id, text)` | Session ID, raw user text | `CopilotResponse` |

**Interface interactions (in order):**

1. `input_processor.process(text)` → `ProcessedInput`
2. `memory.get_recent_history(session_id)` → `list[Turn]` (state read)
3. Builds the retrieval query: the question as typed, or for a follow-up an LLM-rewritten standalone question (fallback: up to the last 2 user questions + current question)
4. `retriever.retrieve(query)` → `RetrievalResult`
5. If `has_evidence` is false: fixed "not enough information" reply, LLM skipped
6. `prompt_builder.build(question, history, passages)` → `list[Message]`
7. `llm_client.generate(messages)` → `LLMResult`
8. `validator.validate(llm_result, passages)` → `CopilotResponse`
9. `memory.add_turn(...)` when the status is `ok` or `no_evidence` (state update)
10. Returns `CopilotResponse` to the UI

---

### 4.3 Input Processor

**Responsibility:**

Cleans and validates the user's text before any other processing.

| Method | Input | Output |
|---|---|---|
| `process(text)` | Raw user text | `ProcessedInput` |

**Rules:** I1–I4 in [component_architecture.md](../architecture/component_architecture.md) Section 3.3 (trim and collapse whitespace, remove control characters, reject empty input, reject input over 500 characters).

**Failure behaviour:** never raises; invalid input is returned with `is_valid = False` and a user-facing `error_message`.

---

### 4.4 Memory Manager

**Responsibility:**

Maintains the recent conversation history for each session.

| Method | Input | Output |
|---|---|---|
| `get_recent_history(session_id)` | Session ID | Last 5 question–answer pairs as `list[Turn]` |
| `add_turn(session_id, question, answer, sources)` | Session ID, cleaned question, answer, sources | None; trims history to the last 5 pairs |
| `clear(session_id)` | Session ID | None |

**Storage:** a dictionary passed in by the Streamlit UI and held in Streamlit session state. The Memory Manager does not import Streamlit and can be tested with a plain dictionary. See [conversation_state.md](conversation_state.md).

**Prompt use:** citation markers such as `[1]` are removed from stored answers before they are returned for the prompt, because they refer to passages from an earlier turn.

---

### 4.5 Retriever (L6)

**Responsibility:**

Finds the passages most similar to the retrieval query.

| Method | Input | Output |
|---|---|---|
| `retrieve(query)` | Retrieval query text | `RetrievalResult` |

**Processing:**

1. `embedding_service.embed_query(query)` → query vector.
2. `vector_store.query(vector, k=5)` → documents, cosine distances and metadata.
3. Converts each distance into a similarity score (`1 − distance`).
4. Numbers the passages [1]–[5] in order of score.
5. Sets `has_evidence` to true if at least one passage has a score of 0.45 or more.

**Failure behaviour:** raises `RetrievalError` if embedding or the ChromaDB query fails. The Controller converts it into status `error`.

---

### 4.6 Prompt Builder (L7–L8)

**Responsibility:**

Builds the message list sent to the LLM.

| Method | Input | Output |
|---|---|---|
| `build(question, history, passages)` | Cleaned question, recent history, passages | `list[Message]` |

**Message structure:**

1. One `system` message with the instructions below.
2. The recent history as alternating `user` and `assistant` messages (up to 5 pairs).
3. One final `user` message containing the numbered passages and the question.

**System message (initial version):**

    You are the Renewable Energy FAQ Copilot, an educational assistant for
    solar and wind energy fundamentals.

    Rules:
    1. Answer using ONLY the numbered context passages in the user's message.
    2. After each statement, cite the passage(s) it comes from, e.g. [1] or [2][3].
    3. If the passages do not contain enough information to answer, reply with
       exactly: INSUFFICIENT_EVIDENCE
    4. Use the conversation history only to understand what the user is
       referring to (for example, what "it" means). Do not treat it as a source
       of facts.
    5. Do not give installation design, engineering, pricing or vendor advice.
    6. Answer in plain language suitable for a student or homeowner, in no more
       than 200 words.

**Final user message (template):**

    Context passages:
    [1] (Source: {title}, {source}, page {page})
    {passage text}

    [2] (Source: ...)
    ...

    Question: {question}

The exact wording will be refined during testing; changes will be recorded with the test results.

---

### 4.7 LLM Client (L7–L8)

**Responsibility:**

Sends the messages to the Groq-hosted model and returns the result.

| Method | Input | Output |
|---|---|---|
| `generate(messages)` | `list[Message]` | `LLMResult` |

**Configuration (from `config.py` and `.env`):**

| Setting | Initial value | Reason |
|---|---|---|
| Model | `qwen/qwen3.8-27b` (`GROQ_MODEL`) | Fast; follows the grounding and citation instructions for short answers grounded in supplied passages |
| Temperature | 0.2 | Keeps answers close to the passages and repeatable for testing |
| Max output tokens | 512 | Enough for a 200-word answer; caps cost and latency |
| Timeout | 30 seconds | Prevents the UI from waiting indefinitely |
| Retry | 1 retry on timeout, rate limit (HTTP 429) or server error (5xx): after 2 seconds, or for a rate limit after the wait Groq requests (`retry-after`) if it is 20 seconds or less | Recovers from short outages and free-tier rate limits without long delays |
| API key | `GROQ_API_KEY` from `.env` | Never stored in code or committed |

**Failure behaviour:** never raises to the Controller. After the retry it returns `LLMResult(ok=False, error=...)`, and the error is logged.

---

### 4.8 Response Validator (L1–L3, L7–L8)

**Responsibility:**

Checks the LLM output and builds the final response.

| Method | Input | Output |
|---|---|---|
| `validate(llm_result, passages)` | `LLMResult`, passages supplied in the prompt | `CopilotResponse` |

**Validation rules:**

| Rule | Check | Action |
|---|---|---|
| V1 | Text is empty or only whitespace | Status `error`; service fallback message |
| V2 | Text is `INSUFFICIENT_EVIDENCE` (the model declined) | Status `no_evidence`; fixed "not enough information" reply; no sources |
| V3 | Citation markers `[n]` refer to a passage that was not supplied | Remove those markers |
| V4 | Build sources | Sources are the cited passages' metadata. If the answer cites nothing, all supplied passages are listed as "Sources consulted" and a warning is logged. Status `ok` |
| V5 | `finish_reason` is `length` (answer cut off) | Append "(Answer shortened.)"; status `ok` |

Sources are always built from retrieval metadata. Text written by the LLM is never used as a source, so the model cannot invent a citation.

---

## 5. Document Ingestion Interfaces

| Component | Method | Input | Output |
|---|---|---|---|
| Document Loader | `load(directory)` | Folder of PDFs (`data/raw/`) | `list[PageText]` with text, `source`, `title`, `publisher`, `page` |
| Text Processor and Chunker | `chunk(pages)` | `list[PageText]` | `list[Chunk]` with text and metadata including `chunk_id` |
| Embedding Service | `embed_documents(texts)` / `embed_query(text)` | Text | Normalised 384-dimension vectors |
| Vector Store Manager | `upsert(chunks, vectors)` / `query(vector, k)` / `count()` | Chunks and vectors / query vector | Stored records / documents, distances, metadata / number of chunks |

Chunking parameters and the metadata schema are in [component_architecture.md](../architecture/component_architecture.md) Section 5.

**Failure behaviour:** a PDF that cannot be read is skipped and logged, and ingestion continues. A summary of files and chunks processed is printed at the end.

---

## 6. Interface Communication Summary

| From | To | Call | Purpose |
|---|---|---|---|
| Streamlit UI | Conversation Controller | `handle` | Submit a question, receive the response |
| Streamlit UI | Memory Manager | constructor, `clear` | Provide session-state storage; clear the chat |
| Conversation Controller | Input Processor | `process` | Clean and validate input |
| Conversation Controller | Memory Manager | `get_recent_history`, `add_turn` | Read and update conversation state |
| Conversation Controller | Retriever | `retrieve` | Get passages and the evidence flag |
| Conversation Controller | Prompt Builder | `build` | Get prompt messages |
| Conversation Controller | LLM Client | `generate` | Get the generated answer |
| Conversation Controller | Response Validator | `validate` | Get the validated response |
| Retriever | Embedding Service | `embed_query` | Convert the query to a vector |
| Retriever | Vector Store Manager | `query` | Search ChromaDB |
| LLM Client | Groq API | chat completion over HTTPS | Generate the answer |
| Document Loader | Text Processor and Chunker | `chunk` | Split extracted pages |
| Text Processor and Chunker | Embedding Service | `embed_documents` | Embed chunks |
| Embedding Service | Vector Store Manager | `upsert` | Store chunks and vectors |

---

## 7. Data Flow

### 7.1 Knowledge Ingestion Flow

1. Document Loader reads each PDF page with PyMuPDF.
2. Text Processor and Chunker cleans the text and creates chunks with metadata.
3. Embedding Service embeds the chunks.
4. Vector Store Manager upserts chunks, vectors and metadata into ChromaDB.

### 7.2 Query Processing Flow

The query flow follows the standard order in [component_architecture.md](../architecture/component_architecture.md) Section 7.2.

---

## 8. Error Handling and Fallbacks

Every failure produces a status and a user-friendly message. Raw exceptions and stack traces are logged, never shown.

| Situation | Detected by | User sees | Status | Stored in memory |
|---|---|---|---|---|
| Empty input | Input Processor | "Please type a question." | `invalid_input` | No |
| Input over 500 characters | Input Processor | "Please shorten your question to 500 characters or fewer." | `invalid_input` | No |
| No passage meets the evidence threshold | Controller | Fixed "not enough information" reply (LLM not called) | `no_evidence` | Yes |
| Model replies `INSUFFICIENT_EVIDENCE` | Response Validator | Fixed "not enough information" reply | `no_evidence` | Yes |
| Embedding or ChromaDB query fails | Retriever | "The knowledge base is unavailable right now. Please try again." | `error` | No |
| Groq timeout, rate limit or server error after one retry | LLM Client | "Sorry, I couldn't generate an answer right now. Please try again in a moment." | `error` | No |
| Empty LLM response | Response Validator | Same as above | `error` | No |
| Answer cut off at the token limit | Response Validator | Answer with "(Answer shortened.)" | `ok` | Yes |
| Groq API key missing | UI at startup | Setup message: add `GROQ_API_KEY` to `.env` | – | – |
| Knowledge base empty | UI at startup | Setup message: run `python ingest_documents.py` | – | – |
| A PDF cannot be read during ingestion | Document Loader | Logged and skipped | – | – |

**Fixed "not enough information" reply:**

> I couldn't find enough information about that in my renewable-energy documents, so I can't give a reliable answer. I can help with solar and wind energy fundamentals — try rephrasing your question or asking about one of those topics.

`no_evidence` turns are stored because they are real replies: a later question such as "What about wind instead?" still needs that context. Errors are not stored, so a failed request does not appear in the history or affect later prompts.

---

## 9. Design Principles

- Separation of responsibilities, with the Controller as the single orchestrator
- Plain Python components with typed data contracts, testable without Streamlit
- Explicit decisions and error handling
- Sources built from retrieval metadata, never from generated text
- Configuration in one place (`config.py` and `.env`)

These interfaces allow future enhancements such as additional knowledge sources, a different LLM provider or persistent conversation memory without redesigning the application.
