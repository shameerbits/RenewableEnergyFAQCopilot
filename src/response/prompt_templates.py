"""Grounding prompt for the RAG response generator (Task 8).

The prompt follows docs/design/component_interfaces.md Section 4.6:

1. One system message with the grounding rules.
2. The recent conversation history as alternating user/assistant messages,
   so the model can resolve references such as "it" or "they".
3. One final user message with the numbered passages and the question.

The wording lives here, separate from the application logic, so it can be
refined during testing without touching the generator.
"""

from . import config

SYSTEM_PROMPT = f"""You are the Renewable Energy FAQ Copilot, an educational assistant for solar energy, wind energy and related renewable-energy fundamentals (such as batteries, energy storage and energy efficiency).

Grounding rules:
1. Answer using ONLY the numbered context passages in the latest user message. Do not add facts from your own general knowledge.
2. After each statement, cite the passage(s) it comes from with their numbers, for example [1] or [2][3]. Use only passage numbers that were supplied.
3. Do not write document names, page numbers or web links yourself. The application adds the source list.
4. Do not invent technical facts. Only use numbers, percentages, prices and dates that appear in the passages.
5. If the passages answer only part of the question, answer that part and say clearly what the documents do not cover.
6. If passages disagree, point out the difference and cite each side.
7. If the passages do not contain enough information to answer any part of the question, reply with exactly: {config.INSUFFICIENT_EVIDENCE_TOKEN}
8. Use the conversation history only to understand what the user is referring to (for example, what "it" or "they" means). Do not treat earlier answers as a source of facts.
9. Do not give installation design, engineering, price quotes or vendor advice.
10. Explain technical terms in plain language suitable for a student or homeowner, in no more than 200 words."""

PASSAGE_TEMPLATE = "[{number}] (Source: {title}, {source_file}, page {page_number})\n{text}"

USER_TEMPLATE = """Context passages:

{passages}

Question: {question}
Answer using only the passages above and cite them as [1], [2] and so on."""


def format_passages(passages):
    """Render numbered passages for the prompt."""
    blocks = []
    for passage in passages:
        blocks.append(PASSAGE_TEMPLATE.format(
            number=passage["number"],
            title=passage.get("title") or passage["source_file"],
            source_file=passage["source_file"],
            page_number=passage.get("page_number", "?"),
            text=" ".join(str(passage["text"]).split()),
        ))
    return "\n\n".join(blocks)


def build_messages(question, history, passages):
    """Build the chat messages sent to the LLM.

    question  the user's question, as typed (cleaned), not the retrieval query
    history   earlier turns, [{"role": "user"|"assistant", "content": ...}],
              with citation markers already removed
    passages  numbered passages from citation_manager.number_passages()
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in history or []:
        if turn.get("role") in ("user", "assistant") and turn.get("content"):
            messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({
        "role": "user",
        "content": USER_TEMPLATE.format(passages=format_passages(passages), question=question),
    })
    return messages
