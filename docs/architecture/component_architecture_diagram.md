# Renewable Energy FAQ Copilot - Component Architecture

This diagram shows each component, its planned module, its lesson mapping and the calls between components. The Conversation Controller is the single orchestrator: the numbered arrows are the calls it makes, in order, for each question. Each call returns its result to the Controller.

```mermaid
flowchart LR
    USER(["User in browser"])

    subgraph PRES["Presentation - L1-L3"]
        UI["Streamlit UI<br/>app.py"]
        STATE[("st.session_state<br/>session_id, conversations")]
    end

    subgraph APP["Application logic - L1-L3"]
        CC{{"Conversation Controller<br/>copilot.py<br/>handle(session_id, text)"}}
        IP["Input Processor<br/>input_processor.py"]
        MM["Memory Manager<br/>memory_manager.py"]
    end

    subgraph RETR["Semantic retrieval - L6"]
        RET["Retriever<br/>retriever.py"]
        EMB["Embedding Service<br/>embeddings.py<br/>all-MiniLM-L6-v2"]
        VSM["Vector Store Manager<br/>vector_store.py"]
        KB[("ChromaDB<br/>data/chroma/")]
    end

    subgraph RAG["Grounded generation - L7-L8"]
        PB["Prompt Builder<br/>prompt_builder.py"]
        LLM["LLM Client<br/>llm_client.py"]
        RV["Response Validator<br/>response_validator.py"]
    end

    GROQ(["Groq API<br/>llama-3.1-8b-instant"])

    subgraph ING["Offline ingestion - ingest_documents.py - L6"]
        PDF["PDFs in data/raw/"]
        DL["Document Loader<br/>document_loader.py"]
        TC["Text Processor and Chunker<br/>chunking.py"]
        PDF --> DL --> TC
    end

    USER -->|"question"| UI
    UI -->|"handle(session_id, text)"| CC
    CC -->|"CopilotResponse"| UI
    UI -->|"answer + sources + passages"| USER
    UI -->|"creates with session-state storage; clear()"| MM
    STATE ==>|"READ history"| MM
    MM ==>|"UPDATE history"| STATE

    CC -->|"Call 1: process(text) -> ProcessedInput"| IP
    CC -->|"Call 2: get_recent_history() -> Turns (STATE READ)"| MM
    CC -->|"Call 3: retrieve(query) -> RetrievalResult"| RET
    CC -->|"Call 4: build(question, history, passages) -> messages"| PB
    CC -->|"Call 5: generate(messages) -> LLMResult"| LLM
    CC -->|"Call 6: validate(result, passages) -> CopilotResponse"| RV
    CC -->|"Call 7: add_turn(question, answer) (STATE UPDATE)"| MM

    RET -->|"embed_query()"| EMB
    RET -->|"query(vector, k=4)"| VSM
    VSM <--> KB
    LLM <-->|"HTTPS chat completion"| GROQ

    TC -->|"ingestion: embed_documents()"| EMB
    EMB -->|"ingestion: upsert()"| VSM
```

## Reading the diagram

| Element | Meaning |
|---|---|
| Hexagon | The Conversation Controller (orchestrator) |
| Numbered arrows | Calls made by the Controller for each question, in order |
| Thick arrow | Conversation state read and update in Streamlit session state |
| Cylinders | Stored state: session state (per browser session) and ChromaDB (persistent) |
| Groups | Lesson mapping: L1–L3 workflow, L6 semantic retrieval, L7–L8 grounded RAG |

**Conditional calls:** calls 4–6 are skipped when retrieval finds no passage above the evidence threshold, and call 7 is skipped for invalid input and errors. The decisions are shown in [overall_architecture_diagram.md](overall_architecture_diagram.md) and described in [component_architecture.md](component_architecture.md) Section 4.

Data structures on the arrows (`ProcessedInput`, `RetrievalResult`, `LLMResult`, `CopilotResponse`) are defined in [component_interfaces.md](../design/component_interfaces.md) Section 3.

For the PDF report, export this diagram to PNG or SVG (for example with the Mermaid Live Editor or the mermaid-cli `mmdc` tool).
