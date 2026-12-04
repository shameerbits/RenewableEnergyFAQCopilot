# Renewable Energy FAQ Copilot

## Technology Selection and Justification

### 1. Introduction

This document describes the technologies selected for the Renewable Energy FAQ Copilot and the rationale behind their selection.

The technology stack is selected based on implementation simplicity, modularity, availability, cost considerations, performance, reliability and suitability for a conversational Retrieval-Augmented Generation (RAG) application.

### 2. Technology Choice Justification

| Area | Choice | Why it was chosen | Alternatives considered | Trade-offs and risks |
|---|---|---|---|---|
| Language | Python | Mature AI ecosystem; every other choice has a Python library; required by the course | JavaScript/TypeScript, Java | None significant for this project |
| User interface | Streamlit | Chat widgets and session state in pure Python; easy to show citations and retrieved passages | CLI, Gradio, FastAPI + web frontend | Re-runs the script on every interaction, so resources must be cached; state is lost on reload |
| Orchestration | Custom Conversation Controller | Decisions (input check, evidence threshold, fallbacks, memory writes) are explicit, owned by the team and unit-testable | LangChain chains or agents, LangGraph | More code to write than a ready-made chain |
| LLM integration | LangChain components: `ChatGroq`, `ChatPromptTemplate`, text splitter | Tested integrations without handing control flow to a framework | Groq Python SDK directly; full LangChain chains | Extra dependency; LangChain versions change often, so versions are pinned |
| LLM | Groq, `qwen/qwen3.8-27b` | Fast hosted inference; free tier; follows the grounding and citation instructions and cites a passage after each statement | `openai/gpt-oss-20b` and `openai/gpt-oss-120b` on Groq; OpenAI; local model via Ollama | Needs internet; free-tier rate limits; Groq may retire models, so the model name is configurable |
| Embeddings | Sentence Transformers `all-MiniLM-L6-v2` | Runs locally on CPU; free; small (about 90 MB); fast; widely used baseline | `all-mpnet-base-v2` (more accurate, slower); hosted embedding APIs | Reads at most 256 word pieces per text, so chunks are kept to 150 words; English only |
| Vector database | ChromaDB (persistent, cosine) | Stores text, vectors and metadata together; returns distance scores for the evidence threshold; Python-native | FAISS (no metadata store); pgvector (needs a database server) | Not designed for very large collections; adequate for a few thousand chunks |
| PDF extraction | PyMuPDF | Fast, accurate page-by-page extraction, so page numbers can be cited | pypdf | AGPL licence; acceptable for an academic, non-distributed project |
| Conversation memory | Custom Memory Manager + Streamlit session state | Transparent and testable; no database needed for one session | LangChain memory classes; SQLite | Memory lost when the session ends |
| Configuration | `.env` + python-dotenv | Keeps the API key out of the code and repository | Hard-coded settings | `.env` must never be committed (`.env.example` is provided) |
| Testing | pytest | Standard Python test runner; supports unit and integration tests | unittest | None significant |
| Version control | Git + GitHub | Required by the assignment; commit history supports individual ownership evidence | – | – |

### 3. Technology Justification

#### 3.1 Python

**Selection:**

Python is selected as the primary programming language.

**Justification:**

- Supports a wide ecosystem of AI and machine learning libraries.
- Integrates with document processing, embedding generation, vector databases and LLM APIs.
- Allows modular application development.
- Supports rapid prototyping and testing.
- Suitable for implementing the ingestion and conversational workflows.

**Alternatives:**

- JavaScript/TypeScript.
- Java.

**Reason for selection:**

Python provides a mature ecosystem for AI application development and simplifies integration of the selected technologies.

#### 3.2 LangChain

**Selection:**

LangChain is used as a component library, not as the orchestrator. The workflow and its decisions are implemented in the team's own Conversation Controller.

**LangChain components used:**

- `ChatGroq` (`langchain-groq`) to call the Groq model.
- `ChatPromptTemplate` to build the system and user messages.
- Documents are chunked with a small word-window chunker in `src/ingestion/chunker.py` (no library needed).

**Not used:**

- Chains, agents and retrieval QA classes, because they would hide the decision flow the assignment asks us to design and demonstrate.
- LangChain memory classes, because the custom Memory Manager is used instead.
- The LangChain Chroma wrapper. ChromaDB is accessed through its own client so that distance scores for the evidence threshold are handled explicitly.

**Alternatives:**

- Groq Python SDK and custom prompt formatting, without LangChain.
- Full LangChain chains or LangGraph.

**Reason for selection:**

LangChain removes boilerplate for model calls, prompt templates and text splitting, while the team keeps full control of orchestration, memory, validation and error handling.

**Trade-off:**

LangChain adds a dependency whose interfaces change between versions. Package versions will be pinned in `requirements.txt`.

#### 3.3 Groq

**Selection:**

Groq is selected as the LLM inference provider.

**Model:** `qwen/qwen3.8-27b`, set through `GROQ_MODEL` in `.env`. Temperature 0.2, maximum 512 output tokens, 30-second timeout and one retry (see [component_interfaces.md](component_interfaces.md) Section 4.7).

**Why this model:** the model needs to rephrase and combine short passages that are supplied in the prompt, cite each statement and say clearly when the passages do not answer the question. A mid-sized model does this reliably while keeping latency low. Another Groq model, such as `openai/gpt-oss-20b`, can be selected by changing `GROQ_MODEL`, without code changes.

**Justification:**

- Provides API-based access to supported language models.
- Avoids the need to host large language models locally.
- Reduces local hardware requirements.
- Supports rapid response generation through hosted inference.
- Simplifies the initial implementation and demonstration.

**Alternatives:**

- Locally hosted models using Transformers.
- Other hosted LLM API providers.

**Reason for selection:**

Hosted inference reduces deployment and hardware complexity during the initial implementation. The LLM integration is designed as a separate component to facilitate future changes to the inference provider.

**Considerations:**

- Internet connectivity is required.
- API availability and service limits may affect reliability.
- API usage may incur costs depending on the provider's applicable pricing and usage terms.
- API credentials must be securely managed.

#### 3.4 Hugging Face Sentence Transformers

**Selection:**

Hugging Face Sentence Transformers is selected for embedding generation.

**Initial model selection:**

sentence-transformers/all-MiniLM-L6-v2

**Justification:**

- Generates vector representations of text.
- Supports semantic similarity-based retrieval.
- Can run locally without requiring an embedding API.
- Reduces dependency on external embedding services.
- Provides a practical embedding model for an initial educational RAG application.

**Alternatives:**

- Other Sentence Transformer models.
- Hosted embedding APIs.
- Other embedding model implementations.

**Reason for selection:**

The selected model provides a practical starting point for semantic search while keeping embedding generation separate from LLM inference.

The embedding model may be evaluated and adjusted based on retrieval quality and performance.

**Constraint:** all-MiniLM-L6-v2 reads at most 256 word pieces per text and ignores the rest. Chunks are therefore limited to about 800 characters (about 150 words). Embeddings are normalised and compared with cosine similarity. The same model must be used for ingestion and queries; changing it requires re-running ingestion.

#### 3.5 ChromaDB

**Selection:**

ChromaDB is selected as the vector database.

**Justification:**

- Supports vector storage and similarity search.
- Integrates with Python-based applications.
- Supports document metadata.
- Supports persistence.
- Suitable for a small-to-medium educational knowledge base.
- Simplifies the initial RAG implementation.

**Alternatives:**

- FAISS.
- Other vector databases.

**Reason for selection:**

ChromaDB provides a straightforward solution for storing and retrieving document embeddings and associated metadata within the initial application.

**Configuration:** a persistent collection named `renewable_energy_faq` in `data/chroma/`, created with the cosine metric (`hnsw:space = "cosine"`). Queries return the top 5 chunks with distances, which the Retriever converts to similarity scores for the evidence threshold.

#### 3.6 PyMuPDF

**Selection:**

PyMuPDF is selected for PDF text extraction.

**Justification:**

- Supports PDF text extraction.
- Integrates directly with Python.
- Supports processing PDF documents page by page.
- Allows source document information to be retained.
- Suitable for preparing educational documents for ingestion.

**Alternatives:**

- PyPDF.
- Other PDF extraction libraries.

**Reason for selection:**

PyMuPDF provides a practical document extraction capability for the PDF-based knowledge sources used by the application.

#### 3.7 Streamlit

**Selection:**

The user interface will be a browser-based chat application built with Streamlit.

**Justification:**

- Written entirely in Python, so the team does not need to build or maintain a separate HTML/JavaScript frontend.
- Provides ready-made chat components (chat input and chat message display) suited to a conversational assistant.
- Provides session state, which keeps conversation history across script re-runs and separately for each browser session.
- Supports caching of long-lived resources such as the embedding model, the ChromaDB client and the LLM client.
- Makes it easy to show source citations and the retrieved passages beneath each answer, which demonstrates that the answers are grounded in the knowledge base.
- Gives a clearer demonstration for evaluators and target users than a terminal interface.

**Alternatives:**

- Command-line interface (CLI).
- Gradio.
- Custom web frontend with a FastAPI or Flask backend.

**Reason for selection:**

Streamlit gives the project a usable web chat interface with little more effort than a CLI. A CLI is simpler but is harder for non-technical users to use and cannot display citations and retrieved passages as clearly. A custom web frontend with a separate API backend adds work that Phase I does not require. Gradio is a comparable option; Streamlit was chosen for its chat components and its session state model.

**Considerations:**

- Streamlit re-runs the whole script on every interaction, so expensive resources must be cached and conversation data must be kept in session state.
- Session state is held in server memory and is lost when the browser session ends or the server restarts.
- The UI layer must contain presentation logic only, so that the conversational components can be tested without Streamlit.

#### 3.8 Custom Python Conversation Memory

**Selection:**

Conversation memory will initially be implemented using application-managed Python data structures.

**Justification:**

- Allows explicit control over conversation state.
- Simplifies the initial implementation.
- Supports multi-turn conversations.
- Allows the team to demonstrate memory handling.
- Keeps conversational state separate from the vector knowledge base.

**Alternatives:**

- Framework-managed memory abstractions.
- Persistent database-based conversation storage.

**Reason for selection:**

A custom memory implementation provides transparency into how conversational context is retained, read and updated.

The Memory Manager implements the memory logic (adding turns, retrieving recent history and clearing a conversation). Its data is stored in Streamlit session state, which provides in-memory, per-browser-session storage that survives Streamlit script re-runs. Streamlit's own message display is not used as the memory itself.

Conversation state will not persist after the browser session ends or the server restarts unless persistence is introduced later.

#### 3.9 pytest

**Selection:**

pytest is selected for testing.

**Justification:**

- Supports unit testing.
- Supports integration testing.
- Supports automated test execution.
- Simplifies validation of individual application components.
- Supports testing of retrieval, memory, processing and application workflows.

**Reason for selection:**

pytest allows components and application workflows to be tested independently and supports repeatable validation.

#### 3.10 Git

**Selection:**

Git is selected for source code version control, with the repository hosted on GitHub as required by the assignment.

**Justification:**

- Supports collaborative development.
- Tracks source code changes.
- Supports version history.
- Enables team members to work on shared code.
- Supports integration of contributions from multiple team members.

**Reason for selection:**

Git supports collaboration, change tracking and reproducibility throughout the group assignment.

### 4. Architectural Considerations

#### 4.1 Performance and Latency

Expected time per question. These are design estimates and will be replaced with measured values during testing (D4).

| Step | Expected time | Notes |
|---|---|---|
| Input processing and memory read | Under 10 ms | In-memory operations |
| Query embedding (all-MiniLM-L6-v2 on CPU) | About 10–50 ms | Model loaded once and cached |
| ChromaDB top-5 search | Under 50 ms | Small local collection (a few thousand chunks) |
| Groq generation | About 1–3 s | Dominant cost; depends on prompt size and service load |
| **Total, answered question** | **About 1–3 s** | |
| **Total, "not enough information"** | **Under about 0.1 s** | LLM is not called |

The prompt is kept small: the system instructions, at most 5 previous question–answer pairs and 5 passages of about 800 characters each, which is expected to stay under about 2,500 tokens.

Start-up costs are paid once. The first run downloads the embedding model (about 90 MB), and each server start loads it in a few seconds. Both are cached with `st.cache_resource`. Ingestion runs offline, so it never slows down a question.

#### 4.2 Reliability

| Risk | Mitigation |
|---|---|
| Groq timeout, rate limit or server error | 30-second timeout and one retry (after 2 seconds; for a rate limit, after the wait Groq requests, up to 20 seconds), then a fallback message; the conversation continues |
| Embedding or ChromaDB failure | Caught by the Retriever; the user sees a "knowledge base unavailable" message |
| Missing API key or empty knowledge base | Detected at startup; the UI shows setup instructions instead of failing on the first question |
| LLM answers without support | Evidence threshold before the LLM call, grounding instructions, and sources built from retrieval metadata only |
| Unreadable PDF during ingestion | Skipped and logged; ingestion continues |
| Groq retires the model | Model name is a setting (`GROQ_MODEL`) |

The full failure table is in [component_interfaces.md](component_interfaces.md) Section 8. The modular architecture allows individual components to be tested and replaced independently.

#### 4.3 Cost

| Item | Cost |
|---|---|
| Embedding generation | Free; runs locally |
| ChromaDB | Free; runs locally |
| Groq LLM calls | Free tier, subject to request and token rate limits; current limits to be checked in the Groq console |
| Hosting | Local machine for development and the demonstration |

Cost controls:

- At most one LLM call per standalone question, and two per follow-up question (query rewrite and answer).
- No LLM call when there is no evidence.
- History capped at 5 question–answer pairs, top-k capped at 5 and output capped at 512 tokens.

The expected usage for development, testing and the demonstration (tens to a few hundred questions) is expected to stay within the free tier.

#### 4.4 Maintainability

The application separates ingestion, retrieval, conversation memory, LLM integration, orchestration and user interaction.

This modular design supports maintenance, testing and future enhancements.

### 5. Summary

The selected technology stack provides a practical foundation for implementing a modular conversational RAG application.

The combination of Python, Streamlit, LangChain, Groq, Hugging Face Sentence Transformers, ChromaDB and PyMuPDF supports the initial implementation while allowing individual components to be evaluated and extended in future iterations.
