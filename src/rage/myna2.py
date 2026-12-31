from myna_ocr import Converter

# import typer
import typer
from pathlib import Path


def pdf2md(
    file: str, out_file: str, model_dir: str = ".model/", threads: int = 4
) -> None:
    conv = Converter(model_dir, threads=threads)
    out_md: list[str] = []
    for index, page in conv.convert(file):
        out_md.append(f"---Page: {index + 1}---\n")
        out_md.append(page.markdown)

    with Path(out_file).open("w") as fp:
        fp.write("\n".join(out_md))


if __name__ == "__main__":
    typer.run(pdf2md)
