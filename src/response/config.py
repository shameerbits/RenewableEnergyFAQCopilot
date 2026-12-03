"""Settings for grounded response generation (Task 8).

Values come from the Task 2 design (docs/design/component_interfaces.md,
Sections 4.6-4.8 and 8). The LLM provider, model and API key are read from
the environment or a .env file in the project root, so they can be changed
without code changes:

    LLM_PROVIDER=groq            # groq (default) or extractive (offline, no LLM)
    GROQ_API_KEY=...             # required for groq; never commit it
    GROQ_MODEL=qwen/qwen3.8-27b

Model note: Task 2 selected llama-3.1-8b-instant. On 03-Dec-2026 Groq returned
"model_not_found" for it, and no Llama chat model was listed for the project's
key. Of the available models, openai/gpt-oss-20b and qwen/qwen3.8-27b were run on
the same scripted conversation; qwen/qwen3.8-27b cited a passage after each
statement and disclosed missing information, so it is the default.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

# LLM provider and model.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq").strip().lower()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b").strip()
LLM_TEMPERATURE = 0.2
LLM_MAX_TOKENS = 512
LLM_TIMEOUT_SECONDS = 30
LLM_RETRIES = 1
LLM_RETRY_DELAY_SECONDS = 2.0
# On a rate limit (HTTP 429) the retry waits as long as Groq asks (retry-after),
# but only if that is at most this many seconds; otherwise it fails at once.
LLM_MAX_RETRY_WAIT_SECONDS = 20.0

# Evidence gate: a retrieved chunk is evidence only if its cosine similarity
# reaches this value. If no chunk reaches it, the LLM is not called.
# Task 2 proposed 0.35 for calibration. Against the built index, on-topic
# questions scored 0.626-0.688 for their best chunk and unrelated questions
# 0.213-0.335 (FIFA world cup: 0.335), so 0.35 left almost no margin; 0.45 sits
# in the middle of the gap. See docs/testing/conversation_rag_test_results.md.
EVIDENCE_THRESHOLD = 0.45

# Most passages placed in the prompt (each chunk is about 150 words).
MAX_PROMPT_PASSAGES = 5

# Reply the model must give when the passages cannot answer the question.
INSUFFICIENT_EVIDENCE_TOKEN = "INSUFFICIENT_EVIDENCE"

# Fixed user-facing messages (component_interfaces.md Section 8).
NO_EVIDENCE_REPLY = (
    "I couldn't find enough information about that in my renewable-energy documents, "
    "so I can't give a reliable answer. I can help with solar and wind energy "
    "fundamentals — try rephrasing your question or asking about one of those topics."
)
SERVICE_ERROR_REPLY = (
    "Sorry, I couldn't generate an answer right now. Please try again in a moment."
)
ANSWER_SHORTENED_NOTE = "(Answer shortened.)"

# Status values returned in every response.
STATUS_OK = "ok"
STATUS_NO_EVIDENCE = "no_evidence"
STATUS_ERROR = "error"
