# Conversation State and Context Handling

## 1. Purpose

The Renewable Energy FAQ Copilot is designed to support multi-turn conversations rather than processing each user query independently.

Conversational memory enables the system to retain relevant information from previous interactions within a session and use it to interpret subsequent questions.

This capability is particularly useful when users ask follow-up questions, refer to previously discussed concepts or request further explanations without repeating the complete context.

---

## 2. Selected Memory Mechanism

The initial implementation will use application-managed short-term conversational memory.

The Memory Manager will maintain conversation history using Python data structures. The memory will be managed by the application and supplied to the prompt during subsequent interactions.

Because the user interface is a Streamlit application, the conversation data is stored in Streamlit session state. The Memory Manager decides what is stored and retrieved, and session state keeps that data for the duration of the browser session. Section 4 explains how the two work together.

### Memory design

| Attribute | Design |
|---|---|
| Memory type | Short-term conversational memory |
| Memory management | Custom Python Memory Manager |
| Storage mechanism | In-memory data structure held in Streamlit session state |
| Session identification | Session ID generated once per browser session and kept in session state |
| Stored information | Cleaned user question, assistant answer and the answer's sources |
| Retrieval strategy | Last 5 question–answer pairs (10 messages) |
| Context usage | Injected into the prompt, and used to rewrite follow-up questions into standalone retrieval queries |
| Update strategy | Add the question and answer when the status is `ok` or `no_evidence`; never for invalid input or errors |
| Persistence | Temporary, in-memory |
| Initial lifetime | Until the browser session ends, the user clears the chat, or the server restarts |

---

## 3. Session Management

Each conversation will be associated with a session identifier.

When a user first opens the application in a browser, the Streamlit UI generates a unique session identifier (for example, a UUID) and stores it in Streamlit session state. The identifier stays the same for later questions in that browser session.

Selecting Clear Chat calls `memory.clear(session_id)` and then generates a new session identifier, so the next question starts a new conversation with no history.

The session identifier will allow the application to distinguish between different conversations and maintain their respective histories.

The Memory Manager will use the session identifier to retrieve and update the appropriate conversation state.

Conceptually, the memory structure may be represented as:

    conversations = {
        "session_001": [
            {"role": "user", "content": "What is solar energy?", "sources": []},
            {"role": "assistant",
             "content": "Solar energy is energy obtained from sunlight [1].",
             "sources": [{"source": "solar-basics.pdf", "title": "Solar Energy Basics", "page": 2}]}
        ],
        "session_002": [
            {"role": "user", "content": "What is wind energy?", "sources": []},
            {"role": "assistant",
             "content": "Wind energy is derived from moving air [1].",
             "sources": [{"source": "wind-basics.pdf", "title": "Wind Energy Basics", "page": 1}]}
        ]
    }

The sources are stored with each answer so that the UI can redraw the full chat, with citations, from the history on every re-run.

This is a conceptual representation of the planned memory structure. The actual implementation may use a different Python data structure.

Streamlit session state is already separate for each browser session, so in practice each session's state will hold one conversation. The session identifier is still kept so that logs, tests and a possible future persistent store can identify conversations.

---

## 4. Streamlit Session State and the Memory Manager

The application uses Streamlit session state and a custom Memory Manager together. They have different roles.

### Why session state is needed

Streamlit re-runs the entire `app.py` script from top to bottom every time the user interacts with the page, such as submitting a question. Ordinary Python variables are re-created on each re-run, so a history list held in a normal variable would be lost after every question.

`st.session_state` is a dictionary-like object that Streamlit keeps between re-runs for each browser session. Values stored in it survive re-runs and are not shared with other users or browser tabs.

### Division of responsibility

| Concern | Streamlit session state | Memory Manager |
|---|---|---|
| Role | Storage container | Memory logic |
| Keeps data across script re-runs | Yes | No, it uses the storage it is given |
| Separates data per browser session | Yes | No, it relies on the storage it is given |
| Adds user and assistant turns | No | Yes |
| Selects the recent turns for the prompt | No | Yes |
| Limits history length | No | Yes |
| Clears the conversation | No | Yes, when requested by the UI |
| Depends on Streamlit | Yes | No |

Session state answers the question "where is the history kept?". The Memory Manager answers "what is stored, and what is passed to the prompt?".

### How they connect

On each re-run, the Streamlit UI:

1. Checks whether the session identifier and conversation history exist in `st.session_state`, and creates them if this is the first run.
2. Creates the Memory Manager and passes it the history storage held in session state.
3. Passes the Memory Manager to the Conversation Controller (or passes the controller a reference to it).

The Memory Manager then reads and updates that storage. Because the storage is the object kept in session state, every change the Memory Manager makes is still there on the next re-run.

Conceptually:

    # app.py (Streamlit UI)
    if "session_id" not in st.session_state:
        st.session_state.session_id = str(uuid.uuid4())
        st.session_state.conversations = {}

    memory = MemoryManager(storage=st.session_state.conversations, max_turns=5)

    # memory_manager.py (no Streamlit import)
    class MemoryManager:
        def __init__(self, storage, max_turns):
            self.storage = storage        # any dict: session state in the app, {} in tests
            self.max_turns = max_turns    # question-answer pairs, so 5 pairs = 10 messages

        def get_recent_history(self, session_id): ...   # last max_turns pairs, citation markers removed
        def add_turn(self, session_id, question, answer, sources): ...   # appends, then trims
        def clear(self, session_id): ...

This is a conceptual design. Class names, method names and the history limit may change during implementation.

### Design benefits

- The Memory Manager can be unit-tested with pytest using a plain Python dictionary, without running Streamlit.
- The memory logic (turn limits, what is stored, what is skipped on errors) stays in one component instead of being spread through UI code.
- The storage could later be replaced with SQLite or another persistent store without changing the Conversation Controller or the Prompt Builder.
- The chat messages shown on screen are rendered from the same history, so the displayed conversation and the conversation memory stay consistent.

---

## 5. Memory Retrieval Strategy

The initial implementation will use recent-turn conversational history: the last 5 question–answer pairs.

When a new query is received:

1. The Conversation Controller identifies the active session.
2. The Memory Manager returns the recent conversation history for that session (**state read**).
3. The history is used in two places:
   - **Retrieval query:** if the question is a follow-up, the LLM rewrites it into one standalone search question using the recent turns, so a follow-up such as "What are its advantages?" is searched as "What are the advantages of solar energy?". If the rewrite fails, up to the last 2 user questions are placed before the current question instead ("What is solar energy? What are its advantages?").
   - **Prompt:** the Prompt Builder adds the history as earlier messages, so the LLM can work out what words like "it" and "its" refer to.
4. The LLM generates a response using the history, the retrieved passages and the current question.

Citation markers such as `[1]` are removed from earlier answers before they are added to the prompt, because those numbers referred to passages from an earlier turn.

The history window is limited to control prompt size and token usage. The system prompt tells the LLM to use the history only to understand the question, not as a source of facts.

A question that names a new topic is treated as a topic change and searched on its own, so earlier questions do not pull in passages about the old topic.

---

## 6. Memory Update Strategy

The Conversation Controller updates memory after validation and **before** returning the response to the UI. The UI then draws the chat from the updated history.

What is stored depends on the outcome:

| Outcome (status) | Stored? | Reason |
|---|---|---|
| Answer (`ok`) | Yes: question, answer and sources | Needed for follow-up questions |
| Not enough information (`no_evidence`) | Yes: question and the fixed reply | It is a real reply; a follow-up such as "What about wind instead?" still needs the context |
| Invalid input (`invalid_input`) | No | There is nothing meaningful to remember |
| Error (`error`) | No | A failed request should not appear in the history or affect later prompts |

When a pair is added and the history is longer than 5 pairs, the oldest pair is removed.

Messages for invalid input and errors are shown to the user for the current run only and disappear on the next interaction.

---

## 7. Multi-Turn Conversation Example

### Turn 1

User:

What is solar energy?

Assistant:

Solar energy is energy obtained from sunlight. It can be converted into electricity using photovoltaic panels or used for heating.

The user query and assistant response are stored in the conversation memory.

### Turn 2

User:

What are its advantages?

The Memory Manager retrieves the previous conversation.

The Controller searches the knowledge base with the retrieval query "What is solar energy? What are its advantages?", so the passages are about solar energy.

The Prompt Builder combines:

- Previous user question: What is solar energy?
- Previous assistant response
- Current user question: What are its advantages?
- Retrieved renewable-energy knowledge passages

Assistant:

Solar energy has several advantages, including renewable availability, reduced operational emissions and low operating costs. In this context, "its" refers to solar energy discussed in the previous turn.

### Turn 3

User:

How does it generate electricity?

The Memory Manager retrieves the recent conversation history, allowing the system to interpret "it" as solar energy.

The question is a follow-up, so the LLM rewrites it as "How does solar energy generate electricity?" and the search returns solar and photovoltaic passages.

If the rewrite fails, the fallback query "What is solar energy? What are its advantages? How does it generate electricity?" is used. It includes the last 2 user questions, so the topic from Turn 1 is still present; with only the single previous question, the query would never mention solar energy.

The Prompt Builder combines the conversational context, retrieved knowledge and current question.

The assistant then explains how photovoltaic panels convert sunlight into electrical energy.

This example demonstrates the use of conversational context across multiple turns.

---

## 8. Conversational Memory and RAG Knowledge

The application uses two distinct context mechanisms.

### Conversational Memory

Conversational memory stores information about the interaction between the user and the assistant.

Examples:

- Previous questions
- Previous assistant responses
- Previously discussed topics
- Context required to interpret follow-up questions

The Memory Manager is responsible for this information.

### Retrieval-Augmented Generation (RAG)

RAG retrieves external knowledge from the renewable-energy document collection.

Examples:

- Solar photovoltaic principles
- Wind turbine operation
- Renewable-energy terminology
- Solar panel characteristics
- Wind-energy concepts

The Retriever and Vector Store Manager are responsible for this information.

### Combined Context

The Prompt Builder combines:

- Current user query
- Relevant conversational history
- Retrieved renewable-energy knowledge
- System instructions

The LLM uses the combined context to generate a response.

Conversational memory and document retrieval serve different purposes and are maintained as separate components.

---

## 9. Memory Workflow

The memory workflow is as follows:

This follows the standard query order in [component_architecture.md](../architecture/component_architecture.md) Section 7.2.

1. Streamlit UI receives the user query from the browser and reads the session identifier from session state.
2. Conversation Controller receives the query; the Input Processor validates it.
3. Memory Manager returns the recent history (**state read**).
4. Controller builds the retrieval query: the question as typed, or for a follow-up an LLM-rewritten standalone question (fallback: up to the last 2 user questions and the current question).
5. Retriever retrieves relevant renewable-energy passages; if none reaches the threshold, the fixed "not enough information" reply is used and steps 6–8 are skipped.
6. Prompt Builder combines the query, conversation history and passages.
7. LLM Client generates a response.
8. Response Validator validates the response.
9. Memory Manager stores the question and answer if the status is `ok` or `no_evidence` (**state update**).
10. Controller returns the response, and the UI displays it.
11. On the next interaction, Streamlit re-runs the script and the updated history is available again from session state.

---

## 10. Memory Limitations

The initial memory mechanism is intentionally lightweight.

Limitations include:

- Memory is maintained in server RAM through Streamlit session state.
- Memory is lost when the browser session ends (for example, the tab is closed or the page is reloaded), when the user clears the chat, or when the Streamlit server restarts.
- Each browser tab has its own session, so a conversation cannot be continued in a different tab or on a different device.
- Conversation history is limited to the last 5 question–answer pairs.
- Follow-up rewriting only sees the last 2 question–answer pairs, so a reference to a topic from further back may not be resolved. An ambiguous reference (for example "they" after an answer that mentions both panels and batteries) is resolved to one reading, which may not be the one the user meant.
- No long-term user profile memory is implemented.
- No persistent cross-session memory is implemented.
- No automatic summarization of older conversations is implemented in the initial version.

These limitations are acceptable for the initial prototype and provide opportunities for future enhancements.

---

## 11. Future Enhancements

Possible future memory enhancements include:

- Persistent conversation storage using SQLite or PostgreSQL.
- Conversation history retrieval across sessions.
- Summarization of older conversation history.
- Long-term memory for user preferences.
- Memory management policies based on relevance.
- Memory pruning to manage context-window usage.
- Session export and recovery.

These enhancements are not part of the initial implementation unless required during subsequent project development.

---

## 12. Design Justification

Application-managed short-term memory provides a simple and transparent mechanism for demonstrating conversational context handling.

The approach allows the project team to explicitly implement and test memory retrieval, context injection and memory updates.

It avoids introducing an additional database dependency during the initial development phase while allowing the Memory Manager to be extended later to support persistent storage.

Using Streamlit session state as the storage layer handles Streamlit's re-run model and per-browser-session separation without extra code. Keeping the memory logic in a separate Memory Manager keeps it independent of the UI framework and testable on its own.

The design also separates conversational memory from the RAG knowledge retrieval mechanism, making the system modular and easier to test.
