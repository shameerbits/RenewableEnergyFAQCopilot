"""Settings for conversation orchestration (Task 7).

Values follow the Task 2 design (docs/design/conversation_state.md and
docs/architecture/component_architecture.md Sections 3-5). Keyword lists are
initial values for the rule-based intent and follow-up detection; extend them
here rather than in the code.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# Input rules I1-I4.
MAX_INPUT_CHARS = 500

# Conversation memory: last N question-answer pairs per session.
HISTORY_MAX_TURNS = 5

# Follow-up retrieval query: at most this many earlier user questions are
# placed before a follow-up question.
CONTEXT_QUESTIONS = 2

# How a follow-up is turned into a retrieval query:
#   "llm"   ask the language model for one standalone search question; if that
#           fails, fall back to the rule-based query (default)
#   "rules" earlier user questions + the follow-up (no extra LLM call)
# Tested on the built index: for "How long do they last?" after a solar
# question, the LLM rewrite retrieved the PV-lifetime documents (NLR, IEA PVPS);
# the rule-based query retrieved battery and general pages instead.
QUERY_REWRITE_MODE = os.getenv("QUERY_REWRITE", "llm").strip().lower()
# Longest accepted rewritten query; anything longer is treated as a failed rewrite.
MAX_REWRITE_CHARS = 300
# Characters of the previous answer shown to the rewriter (for "the second point").
REWRITE_ANSWER_CHARS = 600

# Chunks requested from the retriever (Task 6 default).
RETRIEVAL_TOP_K = 5

# Session IDs: letters, digits, "_" and "-", up to 64 characters.
SESSION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"

# User-facing messages.
EMPTY_INPUT_MESSAGE = "Please type a question."
TOO_LONG_MESSAGE = f"Please shorten your question to {MAX_INPUT_CHARS} characters or fewer."
INVALID_SESSION_MESSAGE = (
    "This conversation session is not valid. Please start a new conversation."
)
KNOWLEDGE_BASE_ERROR = "The knowledge base is unavailable right now. Please try again."
UNEXPECTED_ERROR = "Something went wrong while answering. Please try again."
OUT_OF_SCOPE_REPLY = (
    "I'm the Renewable Energy FAQ Copilot, so I can only help with questions about "
    "solar energy, wind energy and related topics such as batteries and energy "
    "efficiency. Try asking, for example, \"How do solar panels generate electricity?\""
)
CLARIFICATION_REPLY = (
    "Could you tell me a bit more about what you mean? For example, name the "
    "technology you are asking about (such as solar panels, wind turbines or home "
    "batteries)."
)
SMALL_TALK_REPLY = (
    "Hello! I'm the Renewable Energy FAQ Copilot. Ask me about solar energy, wind "
    "energy, batteries or energy efficiency, and I'll answer from my document "
    "collection with the sources I used."
)

# Topic keywords (topics match the folders in data/raw/).
TOPIC_KEYWORDS = {
    "solar": ("solar", "photovoltaic", "pv", "panel", "panels", "module", "modules",
              "inverter", "inverters", "rooftop", "sunlight", "irradiance", "net metering",
              "sun"),
    "wind": ("wind", "turbine", "turbines", "blade", "blades", "rotor", "offshore",
             "onshore", "anemometer"),
    "batteries": ("battery", "batteries", "storage", "lithium", "charge", "charging",
                  "discharge"),
    "energy_efficiency": ("efficiency", "efficient", "insulation", "appliance", "appliances",
                          "thermostat", "lighting", "energy saving", "energy-saving"),
    "renewable_energy_basics": ("renewable", "renewables", "emission", "emissions",
                                "greenhouse", "ghg", "climate", "carbon", "lifecycle",
                                "life cycle", "fossil", "hydropower", "geothermal",
                                "bioenergy"),
}

# General energy words: a question with one of these is in the domain even if
# it names no specific topic.
DOMAIN_KEYWORDS = ("energy", "electricity", "electric", "power", "kwh", "kw", "watt", "watts",
                   "grid", "utility", "generation", "generate", "install", "installation",
                   "maintenance", "warranty", "subsidy", "tariff", "meter", "metering")

# Words that refer back to something said earlier.
REFERENCE_WORDS = ("it", "its", "it's", "they", "them", "their", "theirs", "this", "that",
                   "these", "those", "he", "she", "one", "ones")
FOLLOW_UP_PHRASES = ("what about", "how about", "and what", "what else", "tell me more",
                     "more about", "explain more", "elaborate", "the first point",
                     "the second point", "the third point", "the last point",
                     "the first one", "the second one", "the last one", "you mentioned",
                     "you said", "above", "previous", "same", "instead")
COMPARISON_PHRASES = ("compare", "compared", "comparison", " vs ", " vs.", "versus",
                      "difference between", "differences between", "better than",
                      "worse than", "which is better", "pros and cons")
EXPLANATION_PHRASES = ("explain", "describe", "how does", "how do", "why does", "why do",
                       "why is", "why are", "what happens", "how is", "how are")

# Clearly unrelated requests: answered with a polite redirect, no retrieval.
# Creative or task requests are out of scope even if they mention energy
# ("tell me a joke about solar panels").
CREATIVE_REQUEST_PATTERNS = (
    r"\bjokes?\b", r"\bpoems?\b", r"\bsongs?\b", r"\blyrics\b", r"\bstory\b", r"\bhoroscope\b",
    r"\bwrite (?:me )?(?:a |an |some )?(?:code|program|script|essay|email|letter)\b",
    r"\btranslate\b",
)
# Unrelated subjects: out of scope only when the question has no energy words
# ("Will the weather be sunny?" is out of scope; "How does weather affect
# solar panels?" is not).
OFF_TOPIC_PATTERNS = (
    r"\brecipe\b", r"\bweather\b", r"\bforecast\b", r"\bmovies?\b", r"\bfilms?\b",
    r"\bfootball\b", r"\bcricket\b", r"\bstock price\b", r"\bbitcoin\b", r"\bcrypto",
    r"\bcapital of\b", r"\bpresident\b", r"\bprime minister\b", r"\bcelebrity\b",
)
SMALL_TALK_PATTERNS = (
    r"^(?:hi|hello|hey|hiya|good (?:morning|afternoon|evening))\b[\s!.,]*(?:there)?[\s!.]*$",
    r"^(?:thanks|thank you|thx|cheers)\b.*$",
    r"^(?:bye|goodbye|see you)\b.*$",
    r"^(?:who are you|what can you do|help)\??$",
)
