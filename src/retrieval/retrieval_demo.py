"""Retrieval demo: runs a semantic search against the existing vector index.

Run it from the project root (build the index first with
python -m src.retrieval.index_builder):

    python -m src.retrieval.retrieval_demo
    python -m src.retrieval.retrieval_demo "How long do solar panels last?" --top-k 3

Prints each retrieved chunk with its topic, source document, page and
similarity score, exactly as returned by the retriever.
"""

import argparse
import logging
import sys

from . import config
from .retriever import RetrievalError, Retriever

DEFAULT_QUERY = "What are the advantages of rooftop solar panels?"


def print_results(response):
    print("Query:")
    print(response["query"])
    if not response["results"]:
        print()
        print("No results were returned.")
        return
    for number, result in enumerate(response["results"], start=1):
        print()
        print(f"Result {number}")
        print(f"Topic: {str(result['topic']).title()}")
        print(f"Document: {result['source_file']}")
        if result.get("title"):
            print(f"Title: {result['title']}")
        print(f"Page: {result['page_number']}")
        print(f"Chunk ID: {result['chunk_id']}")
        print()
        print("Retrieved Text:")
        print(result["text"])
        print()
        print("Similarity Score:")
        print(result["score"])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Search the vector index and show the retrieved chunks.")
    parser.add_argument("query", nargs="?", default=DEFAULT_QUERY)
    parser.add_argument("--top-k", type=int, default=config.DEFAULT_TOP_K)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    retriever = Retriever()
    try:
        if retriever.vector_store.count() == 0:
            print("The vector index is empty. Build it first with: python -m src.retrieval.index_builder")
            return 1
        response = retriever.search(args.query, top_k=args.top_k)
    except (ValueError, RetrievalError) as error:
        print(f"Error: {error}")
        return 1
    print_results(response)
    return 0


if __name__ == "__main__":
    sys.exit(main())
