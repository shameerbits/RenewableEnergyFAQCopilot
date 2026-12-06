# Renewable Energy FAQ Copilot

**P41 · Conversational AI (S1-26_AIMLCZG521) · Group 73**

## 1. Purpose

Reliable information on solar and wind energy is spread across long government and research reports, and quick web answers are often commercial or hard to verify. The **Renewable Energy FAQ Copilot** is a browser-based chat assistant that answers plain-language questions about solar PV, wind, home batteries, net metering and energy efficiency, using **only 15 curated public documents** (U.S. DOE, NREL, IRENA, IEA PVPS, IPCC, MNRE, SECI, U.S. EPA, Queensland Government).

- Every answer cites the passages it used (document, page, chunk ID).
- Follow-up questions ("What about at night?") use the conversation history.
- When the documents do not support an answer, the copilot says so instead of guessing.

**Target users:** students, homeowners exploring solar/wind, educators.
**Out of scope:** live prices, vendor recommendations, installation design, real-time weather/monitoring, cost calculators.

**Selected capabilities:** L6 Semantic retrieval and L7–L8 Grounded RAG (built on the L1–L3 conversation workflow).

## 2. Architecture

The design is Retrieval-Augmented Generation (RAG) with a custom conversation orchestrator.

```text
 Offline (once)                                   Online (every question)
 ───────────────                                  ───────────────────────
 15 PDFs (data/raw)                               Streamlit UI (src/ui/app.py)
   │ PyMuPDF, clean, chunk                           │ session_id, question
   ▼ 150 words / 30 overlap                          ▼
 data/processed/chunks.jsonl (2,759 chunks)       Orchestrator (src/conversation)
   │ all-MiniLM-L6-v2 embeddings                     1. validate input (empty, > 500 chars)
   ▼                                                 2. read session history (last 5 Q&A)
 ChromaDB "renewable_energy_faq" (cosine) ◄───────── 3. classify intent / out-of-scope
                                                     4. rewrite follow-up into standalone query
                                                     5. retrieve top-5 passages (src/retrieval)
                                                     6. evidence gate: similarity ≥ 0.45?
                                                        no  → fixed "not enough information" reply
                                                        yes → grounded prompt → Groq LLM (src/llm)
                                                     7. validate answer, fix citations (src/response)
                                                     8. build sources from metadata, store turn
```

| Folder | Responsibility |
|---|---|
| `src/ingestion/` | Load PDFs page by page, clean text, chunk, write `chunks.jsonl` |
| `src/retrieval/` | Embedding service, ChromaDB vector store, index builder, retriever |
| `src/conversation/` | Orchestrator, session manager, intent handler, context (follow-up) manager |
| `src/response/` | Evidence gate, grounding prompt, response validator, citation manager |
| `src/llm/` | Groq client (timeout, retry on rate limit) and offline extractive client |
| `src/ui/` | Streamlit chat interface |
| `data/` | Source PDFs, `source_register.csv`, processed chunks |
| `docs/` | Architecture, design and test-evidence documents |
| `tests/` | pytest unit and integration tests |

More detail: [docs/architecture/](docs/architecture/) and [docs/design/](docs/design/).

**Technology:** Python, Streamlit, sentence-transformers (all-MiniLM-L6-v2), ChromaDB, PyMuPDF, LangChain + Groq (`qwen/qwen3.8-27b`), python-dotenv, pytest.

## 3. Prerequisites

- Python 3.10 or later, and Git
- Internet access (first run downloads the ~90 MB embedding model; answers call the Groq API)
- A free Groq API key from <https://console.groq.com> — not needed for offline mode

## 4. Setup and installation

```bash
git clone https://github.com/shameerbits/RenewableEnergyFAQCopilot.git
cd RenewableEnergyFAQCopilot

python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate

python -m pip install -r requirements.txt
```

Create a file named `.env` in the project root (it is git-ignored, never commit it):

```text
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=qwen/qwen3.8-27b
```

Build the vector index (once; stored in `data/vector_store/chroma_db/`):

```bash
python -m src.ingestion.ingestion_pipeline   # optional: chunks.jsonl is already committed
python -m src.retrieval.index_builder
```

## 5. Run

| What | Command |
|---|---|
| Streamlit app (main) | `python -m streamlit run src/ui/app.py` → open <http://localhost:8501> |
| Interactive terminal chat | `python -m src.conversation.conversation_demo` |
| Scripted demo of all use cases | `python -m src.conversation.conversation_demo --script` |
| Offline demo (no API key, no LLM) | `python -m src.conversation.conversation_demo --script --offline` |
| Retrieval only, with similarity scores | `python -m src.retrieval.retrieval_demo "How long do solar panels last?"` |
| Re-download source PDFs | `python scripts/download_sources.py` |

## 6. Expected input and output

**Input:** a natural-language question in English (1–500 characters) about solar, wind, batteries, net metering or energy efficiency.

**Output:** an answer with numbered citations `[1]`, a source list (document, page, chunk ID) and an expandable panel of retrieved passages. **Clear Chat** starts a new session.

| Input | Expected output |
|---|---|
| "How do solar panels generate electricity?" | Explanation of the PV effect with citations, e.g. `doe_consumer_guide_solar_electricity.pdf, p. 4` |
| Follow-up: "What about at night?" | Answer about grid/battery supply; query rewritten using the earlier topic |
| "Compare solar panels and wind turbines for a home." | Comparison citing both solar and wind documents, noting what the documents do not cover |
| "Exact installation cost of a 10 kW solar system in Kerala?" | "I couldn't find enough information…" — no invented price |
| "How do I bake sourdough bread?" / "Tell me a joke" | Fixed reply / redirect to renewable-energy topics; LLM not called |
| Empty input | "Please type a question." |

Each response has a status: `ok`, `no_evidence`, `invalid_input`, `out_of_scope`, `needs_clarification` or `error`.

## 7. Tests

```bash
python -m pytest
```

The tests use fake retrievers and LLMs, so they need no API key or index. They cover ingestion (including corrupted, password-protected and empty PDFs), chunking, input validation, intent handling, follow-up rewriting, session isolation, the evidence gate, citation validation (fabricated `[9]` markers removed), and retriever/LLM failure handling.

Test plan and saved evidence: [docs/testing/](docs/testing/) (for example `docs/testing/evidence/full_test_suite_output.txt` and the live Groq transcript `conversation_demo_groq_output.txt`).

## 8. Limitations

- Answers come only from the 15 documents; anything outside them is refused.
- Intent rules are keyword lists, so unusual phrasing can be misclassified (the evidence gate is the safety net).
- Grounding checks for unsupported numbers and document names are heuristics that raise warnings; they do not prove every sentence.
- The IPCC report is 43% of all chunks and can dominate general questions.
- Conversation memory is in-process only and is lost on Clear Chat, browser session end or server restart.
- English only; needs internet for Groq. The free tier is rate-limited, so some answers wait 9–19 s.
- No confidence score is reported yet.

## 9. Team and ownership

| Registration No. | Name | Ownership |
|---|---|---|
| 2025aa05365 | Mohamed Shameer P M | Scope, architecture and design; conversation orchestration (`src/conversation/`); grounded response generation (`src/response/`, `src/llm/`) |
| 2025ab05170 | Pallavi Ajith | Knowledge-base collection and ingestion (`data/source_register.csv`, `scripts/download_sources.py`, `src/ingestion/`) |
| 2025ab05085 | Sreekesh M | Embeddings, vector index and semantic retrieval (`src/retrieval/`) |
| 2025aa05270 | Krishnakumar P V | Streamlit UI and end-to-end integration (`src/ui/app.py`) |

All source documents are public; the project uses no personal data. Full document list with URLs: [data/source_register.csv](data/source_register.csv).
