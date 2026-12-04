"""Conversation demo: multi-turn grounded Q&A in the terminal (Tasks 7-8).

Run from the project root (build the vector index first with
python -m src.retrieval.index_builder):

    python -m src.conversation.conversation_demo                 # interactive
    python -m src.conversation.conversation_demo --script         # scripted 5-scenario run
    python -m src.conversation.conversation_demo --offline        # no LLM (extractive mode)
    python -m src.conversation.conversation_demo --script --json out.json

Interactive commands: "exit" or "quit" to stop, "/reset" to clear the
conversation, "/history" to show the stored turns.

The Groq model needs GROQ_API_KEY in .env. Without it, use --offline: answers
are then built from passage sentences by application code, with no language
model, so they are less fluent but still carry real sources.
"""

import argparse
import json
import logging
import sys

from src.llm import ExtractiveClient
from src.response import ResponseGenerator, citation_manager
from src.response import config as response_config

from .orchestrator import ConversationOrchestrator

# Covers the assignment scenarios: grounded answer, follow-ups, topic change,
# comparison, missing information, out of scope, unclear and invalid input.
SCRIPT = [
    "How do solar panels generate electricity?",
    "What about at night?",
    "How long do they last?",
    "What is the exact installation cost of a 10 kW solar system in Kerala?",
    "How does a small wind turbine work?",
    "Compare solar panels and wind turbines for a home.",
    "How do I bake sourdough bread?",
    "Tell me a joke",
    "   ",
]
SCRIPT_UNCLEAR_SESSION = ["Is it better?"]


def print_response(response, show_passages=False):
    print(f"\nAssistant: {response['answer']}")
    details = [f"status={response['status']}", f"intent={response['intent']}"]
    if response.get("is_follow_up"):
        details.append("follow-up")
    if response.get("retrieval_used"):
        details.append(f"best_score={response.get('best_score')}")
        details.append(f"llm_called={response.get('llm_called')}")
        if response.get("model"):
            details.append(f"model={response['model']}")
    print(f"  [{', '.join(details)}; {response.get('latency_ms')} ms]")
    if response.get("search_query") and response["search_query"] != response["user_query"]:
        print(f"  Search query ({response.get('query_rewrite')}): {response['search_query']}")
    if response["sources"]:
        print("  Sources:")
        for source in response["sources"]:
            print(f"    {citation_manager.format_source(source)}")
    warnings = (response.get("validation") or {}).get("warnings") or []
    for warning in warnings:
        print(f"  Validation note: {warning}")
    if show_passages:
        for passage in response["passages"]:
            text = " ".join(str(passage["text"]).split())
            print(f"  [{passage['number']}] score={passage['score']} {passage['chunk_id']}: "
                  f"{text[:200]}...")


def build_orchestrator(offline):
    generator = ResponseGenerator(llm_client=ExtractiveClient() if offline else None)
    orchestrator = ConversationOrchestrator(response_generator=generator)
    return orchestrator, generator


def check_setup(orchestrator, generator):
    """Return a setup message if the index is empty or the LLM is not configured, else None."""
    try:
        if orchestrator.retriever.vector_store.count() == 0:
            return "The vector index is empty. Build it first with: python -m src.retrieval.index_builder"
        # Load the embedding model now, so the first answer's timing is not start-up time.
        orchestrator.retriever.embedding_service.embed_text("warm-up")
    except Exception as error:
        return f"The knowledge base could not be opened ({error})."
    if not getattr(generator.llm_client, "is_configured", True):
        return ("GROQ_API_KEY is not set. Add it to a .env file in the project root "
                "(see .env.example), or run with --offline.")
    return None


def run_script(orchestrator, show_passages):
    transcript = []
    for questions in (SCRIPT, SCRIPT_UNCLEAR_SESSION):
        session_id = orchestrator.start_session()
        print(f"\n=== Session: {session_id} ===")
        for question in questions:
            print(f"\nYou: {question}")
            response = orchestrator.process_message(session_id, question)
            print_response(response, show_passages)
            transcript.append(response)
    return transcript


def run_interactive(orchestrator, show_passages):
    session_id = orchestrator.start_session()
    print(f"Session: {session_id}")
    print('Type a question. Commands: "/reset", "/history", "exit".')
    while True:
        try:
            question = input("\nYou: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        command = question.strip().lower()
        if command in ("exit", "quit"):
            break
        if command == "/reset":
            orchestrator.reset_session(session_id)
            print("Conversation cleared.")
            continue
        if command == "/history":
            for message in orchestrator.get_history(session_id):
                print(f"  {message['role']}: {message['content'][:150]}")
            continue
        print_response(orchestrator.process_message(session_id, question), show_passages)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Multi-turn Renewable Energy FAQ Copilot demo.")
    parser.add_argument("--script", action="store_true", help="run the scripted conversation")
    parser.add_argument("--offline", action="store_true",
                        help="use the extractive offline mode instead of the LLM")
    parser.add_argument("--show-passages", action="store_true", help="print the retrieved passages")
    parser.add_argument("--json", metavar="PATH", help="with --script, save all responses as JSON")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    orchestrator, generator = build_orchestrator(args.offline)

    print("Renewable Energy FAQ Copilot")
    mode = "offline extractive (no LLM)" if args.offline else \
        f"{response_config.LLM_PROVIDER} / {getattr(generator.llm_client, 'model', '?')}"
    print(f"Answer mode: {mode}")
    problem = check_setup(orchestrator, generator)
    if problem:
        print(problem)
        return 1

    if args.script:
        transcript = run_script(orchestrator, args.show_passages)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as f:
                json.dump(transcript, f, indent=2, ensure_ascii=False)
            print(f"\nSaved {len(transcript)} responses to {args.json}")
    else:
        run_interactive(orchestrator, args.show_passages)
    return 0


if __name__ == "__main__":
    sys.exit(main())
