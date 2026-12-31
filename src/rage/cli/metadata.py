from dataclasses import dataclass

@dataclass
class RetrievalMetadata:
    page_start: int
    page_end: int
    source_path: str
    citation_path: str
    url: str | None

def inject_url_source(source_file: str) -> None:
    pass

def get_retrieval_metadata(source_file: str, line_start: int, line_end: int) -> RetrievalMetadata:
    pass
    # typer echo as json as well

def read_page(source_file: str, page_no: int) -> None:
    pass

def screenshot_page(source_file: str, page_no: int, output_path: str) -> None:
    pass
