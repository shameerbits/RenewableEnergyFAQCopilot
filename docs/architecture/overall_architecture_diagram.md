# Renewable Energy FAQ Copilot - Overall Architecture

This diagram shows the path from user input through the Conversation Controller's decision flow and the retrieval/RAG operations to a validated output. Where conversation state is read and updated is marked in **bold** ("READ history" and "UPDATE history").

```mermaid
flowchart TD
    USER(["User in browser"])
    UI["Streamlit UI<br/>app.py"]
    STATE[("Streamlit session state<br/>session_id + conversation history")]
    KB[("ChromaDB<br/>collection: renewable_energy_faq")]

    subgraph ORCH["Conversation Controller - decision flow for each question (copilot.py)"]
        IN["Step 1: Input Processor<br/>trim, clean, length check"]
        D1{"Input valid?"}
        MEMR["Step 2: Memory Manager<br/>get last 5 Q&A pairs"]
        RQ["Step 3: Build retrieval query<br/>follow-up: LLM rewrite to standalone question"]
        RET["Step 4: Retriever - L6<br/>top-k = 5, cosine similarity"]
        D2{"Any passage with<br/>similarity >= 0.45?"}
        PB["Step 5: Prompt Builder - L7-L8<br/>rules + history + numbered passages"]
        LLM["Step 6: LLM Client - L7-L8<br/>Groq API, 30 s timeout, 1 retry"]
        D3{"LLM call<br/>succeeded?"}
        VAL["Step 7: Response Validator - L7-L8<br/>non-empty, citations, sources"]
        D4{"Answer valid?"}
        MEMW["Step 8: Memory Manager<br/>store question + answer"]
    end

    INV["Ask user to rephrase<br/>status: invalid_input<br/>not stored"]
    NOEV["Fixed reply: not enough information<br/>LLM NOT called<br/>status: no_evidence"]
    ERR["Fallback message<br/>status: error<br/>not stored"]
    RESP["CopilotResponse<br/>answer + sources + passages + status"]

    USER -->|"question"| UI
    UI -->|"question + session_id"| IN
    IN --> D1
    D1 -->|"No"| INV
    D1 -->|"Yes"| MEMR
    STATE ==>|"READ history"| MEMR
    MEMR --> RQ --> RET
    RET <-->|"query vector / top-5 chunks + metadata"| KB
    RET --> D2
    RET -->|"Retrieval error"| ERR
    D2 -->|"No"| NOEV
    D2 -->|"Yes"| PB
    PB --> LLM --> D3
    D3 -->|"No"| ERR
    D3 -->|"Yes"| VAL --> D4
    D4 -->|"Empty answer"| ERR
    D4 -->|"Model declined"| NOEV
    D4 -->|"Yes, status: ok"| MEMW
    NOEV --> MEMW
    MEMW ==>|"UPDATE history"| STATE
    MEMW --> RESP
    INV --> RESP
    ERR --> RESP
    RESP --> UI
    UI -->|"answer, citations,<br/>retrieved passages"| USER

    subgraph ING["Offline ingestion - run once: python ingest_documents.py (L6)"]
        PDF["Public solar and wind PDFs<br/>data/raw/"]
        LOAD["Document Loader<br/>PyMuPDF, page by page"]
        CHUNK["Text Processor and Chunker<br/>150 words, 30 overlap"]
        EMB["Embedding Service<br/>all-MiniLM-L6-v2"]
        UPS["Vector Store Manager<br/>upsert chunks + metadata"]
        PDF --> LOAD --> CHUNK --> EMB --> UPS
    end

    UPS -.->|"builds"| KB
```

## Reading the diagram

| Element | Meaning |
|---|---|
| Diamonds | Decisions made by the Conversation Controller |
| Thick arrows | Where conversation state is read from and written to Streamlit session state |
| Dotted arrow | Offline ingestion builds the knowledge base before the app runs |
| L6, L7-L8 | The two selected L4–L8 capabilities |

**Decision points:**

1. **Input valid?** Empty input or input over 500 characters is rejected before any other processing.
2. **Any passage with similarity ≥ 0.45?** If no passage is relevant enough, the fixed "not enough information" reply is returned without calling the LLM (use case UC5).
3. **LLM call succeeded?** Timeouts, rate limits and server errors are retried once, then a fallback message is returned.
4. **Answer valid?** An empty answer becomes a fallback message. If the model replies `INSUFFICIENT_EVIDENCE`, the fixed "not enough information" reply is used.

**Memory:** answers and "not enough information" replies are stored. Invalid input and errors are not stored.

Threshold and size values are initial values from [component_architecture.md](component_architecture.md) Section 5 and will be calibrated during testing.

For the PDF report, export this diagram to PNG or SVG (for example with the Mermaid Live Editor or the mermaid-cli `mmdc` tool).
