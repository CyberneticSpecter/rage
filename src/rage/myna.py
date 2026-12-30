from myna_ocr import Converter
# import typer
import fire

def pdf2md(file: str, model_dir: str = ".model/", threads: int = 4) -> None:
    conv = Converter(model_dir, threads=threads)
    for index, page in conv.convert(file):
        print(index)
        print(page.markdown)                  # reading-order HTML

if __name__ == '__main__':
  fire.Fire(pdf2md)
