from pathlib import Path
from myna_ocr import Converter
import glob

from rage.constants import SOURCE_DIR, PARSE_DIR
from rage.config import config

_PDF_EXTENSION = ".pdf"

def _get_mirror_md_file(pdf_file: str) -> Path:
    return Path(PARSE_DIR) / Path(pdf_file).relative_to(SOURCE_DIR).with_suffix(".md")


def _pdf2md(file: str) -> None:
    conv = Converter(config.ocr_model, threads=config.threads)
    out_md: list[str] = [f"SOURCE: {file}\n"]
    for index, page in conv.convert(file):
        out_md.append(f"---Page: {index+1}---\n")
        out_md.append(page.markdown)

    md_path = _get_mirror_md_file(file)
    with md_path.open("w") as fp:
        fp.write("\n".join(out_md))

def _pdfs2mds(files: list[str]) -> None:
    # use config.core
    pass


def parse(pattern: str) -> None:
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
        if file.endswith(_PDF_EXTENSION):
            if (not config.overwrite_parses) and _get_mirror_md_file(file).is_file():
                # already parsed
                continue
            pdf_files.append(file)

    if not pdf_files:
        return



    _pdfs2mds(pdf_files)
