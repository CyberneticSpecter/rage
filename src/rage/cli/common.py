from pathlib import Path
from rage.constants import SOURCE_DIR, PARSE_DIR, RAG_REGISTER


def get_mirror_parse_file(src_file: str) -> Path:
    return Path(PARSE_DIR) / Path(src_file).relative_to(SOURCE_DIR).with_suffix(".md")


def rag_guard() -> None:
    if not Path(RAG_REGISTER).is_file():
        msg = f"rage CLI is only supported for managed RAG directories which must have a '{RAG_REGISTER}' file. If you want to register this as a RAG directory use `touch {RAG_REGISTER}`."
        raise ValueError(msg)
