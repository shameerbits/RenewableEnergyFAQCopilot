
# Renewable Energy FAQ Copilot

A conversational question-answering application for renewable energy topics. The application uses an existing retrieval-augmented generation (RAG) and conversation backend, with a Streamlit interface.

## Prerequisites

- Python installed
- Project dependencies installed
- Renewable energy vector index built and available

## Installation

From the project root, run:

```bash
python -m pip install -r requirements.txt
```

## Run the Streamlit application

From the project root, run:

```bash
python -m streamlit run src/ui/app.py
```

The application will open in your browser, usually at:

`http://localhost:8501`

## Run the conversation demo in offline mode

```bash
python -m src.conversation.conversation_demo --script --offline
```

## Run automated tests

```bash
python -m pytest
```

## User interface

The Streamlit interface supports:

- Submitting renewable energy questions
- Displaying user and assistant messages
- Maintaining conversation context through a session ID
- Displaying source document and page references when provided by the backend
- Showing errors and unsupported-question responses
