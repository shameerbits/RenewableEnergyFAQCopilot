
import streamlit as st

from src.conversation.conversation_demo import build_orchestrator
from src.response import citation_manager


# Initialize the conversation backend only once.
@st.cache_resource
def load_orchestrator():
    orchestrator, generator = build_orchestrator(offline=True)
    return orchestrator


orchestrator = load_orchestrator()

# Maintain conversation state across Streamlit reruns.
if "session_id" not in st.session_state:
    st.session_state.session_id = orchestrator.start_session()

if "messages" not in st.session_state:
    st.session_state.messages = []
# Display the application heading.
st.title("Renewable Energy FAQ Copilot")

st.caption(
    "Ask questions about solar energy, wind energy, batteries, "
    "and other renewable-energy topics."
)


# Display messages from the current conversation.
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

        # Display source information when the backend provides it.
        if message.get("sources"):
            st.caption("Sources")
            for source in message["sources"]:
                st.write(citation_manager.format_source(source))

# Accept a new question from the user.
user_prompt = st.chat_input("Ask a question about renewable energy...")

if user_prompt:
    # Display the user's message immediately.
    with st.chat_message("user"):
        st.markdown(user_prompt)

    # Save the user's message in the conversation history.
    st.session_state.messages.append({
        "role": "user",
        "content": user_prompt
    })

    # Generate a response using the existing conversation backend.
    with st.chat_message("assistant"):
        with st.spinner("Finding an answer..."):
            try:
                response = orchestrator.process_message(
                    st.session_state.session_id,
                    user_prompt
                )

                answer = response.get("answer") or "I couldn't generate an answer."
                sources = response.get("sources", [])

                st.markdown(answer)

                if sources:
                    st.caption("Sources")
                    for source in sources:
                        st.write(citation_manager.format_source(source))

                # Save the assistant's response.
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                    "sources": sources
                })

            except Exception as error:
                st.error(f"Something went wrong while processing your question: {error}")