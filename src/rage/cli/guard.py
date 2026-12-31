from pathlib import Path

from rage.constants import RAG_REGISTER


def rag_guard() -> None:
    if not Path(RAG_REGISTER).is_file():
        msg = f"rage CLI is only supported for managed RAG directories which must have a '{RAG_REGISTER}' file. If you want to register this as a RAG directory use `touch {RAG_REGISTER}`."
        raise ValueError(msg)
