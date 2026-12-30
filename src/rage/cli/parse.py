from pathlib import Path
from myna_ocr import Converter
import glob
from concurrent.futures import ProcessPoolExecutor, as_completed
import multiprocessing as mp

from rage.constants import RAG_REGISTER, SOURCE_DIR, PARSE_DIR
from rage.cli.common import get_mirror_parse_file, rag_guard
from rage.config import config
from tqdm import tqdm
import typer

_PDF_EXTENSION = ".pdf"

_conv: Converter | None = None

def _init_worker() -> None:
    global _conv
    _conv = Converter(config.ocr_model, threads=config.threads)


def _pdf2md(file: str) -> None:
    assert _conv is not None
    out_md: list[str] = [f"SOURCE: {file}\n"]
    for index, page in _conv.convert(file):
        out_md.append(f"---Page: {index+1}---\n")
        out_md.append(page.markdown)

    md_path = get_mirror_parse_file(file)
    with md_path.open("w") as fp:
        fp.write("\n".join(out_md))


def _pdfs2mds(files: list[str]) -> list[str]:
    failed: list[str] = []
    with ProcessPoolExecutor(max_workers=config.cores, mp_context=mp.get_context("spawn"),
                             initializer=_init_worker,) as pool:
        futures = {pool.submit(_pdf2md, f): f for f in files}
        for fut in tqdm(as_completed(futures), total=len(futures), desc="Markdownifying "):
            try:
                fut.result()
            except Exception as e:  # one bad file must not stop the batch
                failed.append(f"{futures[fut]}: {e}")
    return failed

def parse(pattern: str) -> None:

    rag_guard()
    if not pattern.startswith(SOURCE_DIR):
        msg = f"parse glob must begin with '{SOURCE_DIR}'."
        raise ValueError(msg)

    pdf_files: list[str] = []
    for file in glob.iglob(pattern):
        is_pdf = file.lower().endswith(_PDF_EXTENSION)
        if (not config.overwrite_parses) and not is_pdf and Path(file).with_suffix(_PDF_EXTENSION).is_file():
            # means this file is already converted as pdf and a pdf variant exist
            # We will parse that pdf variant, we can skip this file.
            continue
        if is_pdf:
            if (not config.overwrite_parses) and get_mirror_parse_file(file).is_file():
                # already parsed
                continue
            pdf_files.append(file)

    if not pdf_files:
        return

    fails = _pdfs2mds(pdf_files)
    if fails:
        typer.echo(f"Failures during parsing: {fails}")
