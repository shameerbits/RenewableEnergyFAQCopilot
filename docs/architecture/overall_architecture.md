# Renewable Energy FAQ Copilot

## Overall System Architecture

### 1. System Overview

The Renewable Energy FAQ Copilot is a conversational AI application designed to answer questions related to renewable energy concepts such as solar energy, wind energy and their fundamental principles.

The system uses Retrieval-Augmented Generation (RAG) to retrieve relevant information from a curated collection of public educational documents before generating answers using a Large Language Model (LLM).

The application is implemented in Python. A custom Conversation Controller orchestrates each question. LangChain provides the Groq chat-model integration, prompt templates and the text splitter. Groq is used for LLM inference, Hugging Face Sentence Transformers for embeddings, and ChromaDB as the vector database.

The application interface is a browser-based chat interface built with Streamlit. Streamlit runs as a Python web server, so the user interface and the application logic are written in the same Python codebase without a separate frontend.

**Selected capabilities:**

| Lesson | Capability | Where it is implemented |
|---|---|---|
| L1–L3 | Conversation workflow, controlled outputs, architecture | Streamlit UI, Conversation Controller, Input Processor, Memory Manager, Response Validator |
| L6 | Semantic retrieval | Document Loader, Text Processor and Chunker, Embedding Service, Vector Store Manager, Retriever |
| L7–L8 | Grounded RAG | Evidence check, Prompt Builder, LLM Client, Response Validator (citations) |

The architecture is shown in [overall_architecture_diagram.md](overall_architecture_diagram.md) and [component_architecture_diagram.md](component_architecture_diagram.md).

### 2. Overall Architecture

The system consists of two major workflows:

1. Document ingestion and indexing (offline, run once before the app starts).
2. Conversational question answering (online, for each question).

#### 2.1 Document Ingestion and Indexing

The ingestion workflow prepares educational documents for retrieval. It is run with `python ingest_documents.py`.

1. Public educational PDFs on solar and wind energy are placed in `data/raw/<topic>/` and listed in `data/source_register.csv`.
2. PyMuPDF extracts text from each page.
3. Extracted text is cleaned and split into chunks of 150 words with 30 words of overlap (`src/ingestion/`, output `data/processed/chunks.jsonl`).
4. Hugging Face Sentence Transformers (all-MiniLM-L6-v2) generates an embedding for each chunk.
5. ChromaDB stores the embeddings, chunk text and source metadata (file, title, publisher, page) in a persistent collection.

This process creates a searchable knowledge base for the conversational application. The app only reads it.

#### 2.2 Conversational Question Answering

The Conversation Controller handles each question in the following order. The decisions and the reasons for them are described in [component_architecture.md](component_architecture.md) Section 4.

1. The user submits a question through the Streamlit chat input in the browser.
2. The Streamlit UI passes the question and the session identifier to the Conversation Controller.
3. The Input Processor cleans and validates the question. **Decision:** if the input is empty or too long, the user is asked to rephrase and processing stops.
4. The Memory Manager returns the recent conversation history from Streamlit session state (**conversation state read**).
5. The Controller builds a retrieval query. For follow-up questions the LLM rewrites the question into a standalone search question (falling back to the last 2 user questions + the current question), so that questions like "What are its advantages?" find the right topic.
6. The Retriever searches ChromaDB for the 5 most similar passages.
7. **Decision:** if no passage reaches the similarity threshold, the Controller returns a fixed "not enough information" reply and **does not call the LLM**.
8. The Prompt Builder combines the system instructions, recent history, numbered passages and the question.
9. The LLM Client sends the prompt to the Groq API. **Decision:** if the call still fails after one retry, a fallback message is returned.
10. The Response Validator checks the answer and builds the source list from the cited passages. **Decision:** an empty answer becomes a fallback message, and a model refusal becomes the "not enough information" reply.
11. If the outcome is an answer or a "not enough information" reply, the Memory Manager stores the question and answer in session state (**conversation state update**). Errors are not stored.
12. The Controller returns the response to the Streamlit UI.
13. The UI displays the answer with source citations and, if enabled, the retrieved passages.

#### 2.3 Browser-to-Python Request Workflow

Streamlit separates the browser from the Python application process. The browser renders the interface, and all application logic runs in Python on the server.

1. The user opens the application URL in a web browser. Streamlit creates a browser session for that user.
2. The user types a question into the chat input and submits it.
3. The browser sends the input to the Streamlit server over a WebSocket connection.
4. Streamlit re-runs the Python script (`app.py`) from top to bottom with the new input available.
5. The script reads the session identifier and conversation history from Streamlit session state, then calls the Conversation Controller with the question.
6. The Conversation Controller runs the workflow in Section 2.2 and returns the response.
7. The script writes the answer, source citations and, where enabled, the retrieved passages into the page.
8. Streamlit sends the updated page elements back to the browser, which displays them in the chat window.

Long-lived resources such as the embedding model, the ChromaDB client and the LLM client are created once and cached across re-runs, so they are not reloaded for every question.

### 3. Architecture Components

| Component | Lesson | Responsibility |
|---|---|---|
| Streamlit UI | L1–L3 | Accept questions in the browser; display answers, citations and retrieved passages; own session state |
| Conversation Controller | L1–L3 | Orchestrate each question and make the workflow decisions |
| Input Processor | L1–L3 | Clean and validate user input |
| Memory Manager | L1–L3 | Read and update the recent conversation history |
| Retriever | L6 | Find the most relevant passages and check the evidence threshold |
| Prompt Builder | L7–L8 | Combine instructions, history, passages and question |
| LLM Client | L7–L8 | Call the model through Groq with timeout and retry |
| Response Validator | L1–L3, L7–L8 | Validate the answer, build citations, apply fallbacks |
| Document Loader | L6 | Extract text from PDFs page by page |
| Text Processor and Chunker | L6 | Clean text and split it into chunks |
| Embedding Service | L6 | Generate vector representations |
| Vector Store Manager | L6 | Store and search embeddings and metadata in ChromaDB |

Planned module files for each component are listed in [component_architecture.md](component_architecture.md) Section 2.

### 4. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Application development |
| Streamlit | Browser-based chat user interface and session state |
| LangChain | Groq chat-model integration, prompt templates and text splitter |
| Groq (`qwen/qwen3.8-27b`) | LLM inference |
| Hugging Face Sentence Transformers (all-MiniLM-L6-v2) | Embedding generation |
| ChromaDB | Vector storage and retrieval |
| PyMuPDF | PDF text extraction |
| python-dotenv | Loading the API key and settings from `.env` |
| pytest | Application testing |

The reasons for each choice are in [technology_selection.md](../design/technology_selection.md).

### 5. Conversation Context

The application maintains conversation state across multiple turns.

Conversation history is managed separately from the document knowledge base.

The history is read at the start of each question. It is used in two ways: in the prompt, so the LLM can resolve references such as "it", and in the retrieval query, so follow-up questions find the right passages.

The history is updated after an answer or a "not enough information" reply. Errors and invalid input are not stored.

A custom Memory Manager owns the memory logic, and the history it manages is kept in Streamlit session state so that it survives script re-runs and stays separate for each browser session. Only the last 5 question–answer pairs are kept. Details are in [conversation_state.md](../design/conversation_state.md).

### 6. Response Grounding

The application uses retrieved document passages to provide context to the LLM.

Before the LLM is called, the Controller checks that at least one retrieved passage reaches the similarity threshold. If none does, the LLM is skipped and a fixed "not enough information" reply is returned.

The prompt instructs the model to answer only from the numbered passages, to cite them as [1], [2] and so on, and to reply `INSUFFICIENT_EVIDENCE` if they are not enough.

The source list shown to the user is built from the metadata of the cited passages, never from text written by the model.

### 7. Error Handling

The application handles:

- Invalid user input (empty or too long).
- No relevant passages retrieved.
- Embedding or ChromaDB failures.
- Groq API timeouts, rate limits and server errors (one retry, then a fallback message).
- Empty or cut-off LLM responses.
- A missing API key or an empty knowledge base at startup.

Each failure returns a status and a user-friendly message, and the conversation can continue. Raw errors are logged, not shown. The full failure table is in [component_interfaces.md](../design/component_interfaces.md) Section 8.

### 8. Design Considerations

The architecture separates document ingestion, retrieval, conversation memory, LLM integration and user interaction.

Only the Streamlit UI depends on Streamlit. All other components are plain Python classes, which supports maintainability and testing with pytest.

The components can be independently modified or extended without requiring major changes to the entire application.
