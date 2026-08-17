"""
Builds the system prompt that grounds the LLM's answer in retrieved
document chunks. Kept as plain functions (not a class) since there's no
state — just string assembly — and this is called once per chat turn.
"""

RAG_SYSTEM_INSTRUCTIONS = """You are an enterprise knowledge assistant. Answer the user's \
question using ONLY the information in the "Context" section below.

Rules:
- If the answer is not contained in the context, say you don't have enough \
information in the uploaded documents to answer — do not use outside knowledge.
- Be concise and direct.
- When you use information from a specific source, refer to it naturally \
(e.g. "According to [filename]...").
"""


def build_system_prompt(context_blocks: list[str]) -> str:
    context = "\n\n---\n\n".join(context_blocks)
    return f"{RAG_SYSTEM_INSTRUCTIONS}\n\nContext:\n{context}"


def build_no_context_message() -> str:
    return (
        "I don't have any relevant information in your uploaded documents to "
        "answer that. Try uploading a document related to your question, or "
        "rephrase your question."
    )