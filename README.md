# RAGE

Local-first minimal CLI for Retrieval Augmented Generation (for AI agents and maybe humans).

## What it offers

* Support all kinds of documents for RAG (pdfs, images, html, office extensions: doc, docx, pptx etc., text-like files: .md, txt, rts etc., calibre supported formats like epub, mobi, azw etc.,) (for full support see [here](src/rage/file_classify.py))
* Parsing via [Myna-OCR](https://github.com/BevinV/myna-ocr) - PDF parsing based on a strong, lite neural OCR that can run on CPU. We generate markdown with pagination marker for citation.
* Maintain a mirrored `parses` directory of source files.
* Enables search via [zg](https://github.com/zvec-ai/zvec-grep) and grep/fff and co.
* Tools for agents to dynamically read page text/visualize page image (for garbled parses) and retrieve metadata (page, source file, citation path) from line ranges returned by `zg`.
* Searchable PDF representation maintained (mirroring source file directory) for all raw documents, which can be used for visual citation via page number, document name, and quotes that agents can design.
* RAG skills for agents on how to run this workflow.

## Why this? (Long Story)

There are a lot of RAG CLI and UI tools already available. But, as of writing this README (1/1/2027) one feature often tend to fall short: the document parsing foundation. Most tend to use just pdfium/fitz-style solutions for pdf - which are not robust for parsing layout structures, tables, and equations. 

Now, some tools, do support integration with Docling/MinerU and such. And, yes, they may be the best we can get in the open, but it can require separate serving or can be on the slower side in parsing - competing with memory if already a large local LLM is loaded (e.g. in Apple's unified memory).

So instead, I was looking for a middle-way solution.
Here, [pi-docparser](https://pi.dev/packages/pi-docparser) is interesting. It can be easily added to Pi (the coding agent that I am using). It offers tools like `document_parse`/`document_search` which the agent can use. It uses [liteparse](https://github.com/run-llama/liteparse.git) in the backend, which is exactly the kind of middle-ground solution -- should be theoretically better than pdfium/fitz, can actually do OCR for scanned pages, and is much faster and lite than docling and co. 

But I started to face some limitations:
* It pins older versions of liteparse and does not actually integrate with the best OCR liteparse offer (OCRia Nano 1.5). I found some [forks](https://github.com/inno1314/pi-docparser) that seems to have newer version but required some fiddling to get OCRia Nano. Also some fiddling to lift limitations in how many page to parse and so on. It's fine but that already pushes me to just make my own stuff at that point.
* Document support does not cover epub and such (also limited in liteparse).
* `document_search` feature is service-able - but it is a form of doing CTRL+F, it's not standard RAG-grade hybrid-search over multiple documents.

A temporary solution that I had been using was:

* Use a custom modification of a [pi-docparser fork](https://github.com/inno1314/pi-docparser) for document parsing.
* Use `zg` + grep/ffgrep etc. for RAG search (Pi given direct access to `zg` CLI)

And this hanged together by a hand-made skill. That worked well but it is clumsy:

* It required essentially almsot writing pseudocode in natural language in skill on how to manage a RAG directory - e.g. where the parsed data are maintained and so on. Ideally these should be done internally withing tool call. But this is the consequence of combining two independent tools.
* I also wanted citations - at least pointing to pages. But `zg` itself cannot return page - it is just working on full markdown parses and it has no conception of a page here. This required asking the agent to do some regex hack to search for page marker that pi-docparser injects. Works. But a clumsy hack.

To remove the burden of maintaining some side modification of pi-docparser which itself may get out of sync with upstream liteparse again, I was considered whether I can just ask Pi to directly use liteparse CLI for parsing but then there was another issue - liteparse does not inject page number at all in their parses. pi-docparser handled it and injected them in post. I could do the same, but then it's not an existing out-of-the-box solution. 

Moreover, we still did not solve the lacking support of epub and such.

So, I decided to just build a CLI myself to fill in these gaps. 



Instead of liteparse, I decided to use the newly released [myna-ocr](https://github.com/BevinV/myna-ocr) which is more lite and on a similar latency-tier which showing better benchmark performances. 

Out of the box as a CLI it was still limited in some aspects: the markdown parses of pdf have no formal page marker or metadata to link back to the original source for citation. 

There is a shortcut to this, which is just citing on the markdown itself -- which is effectively what NotebookLM (GeminiNotebook) and all its open-source brethens (OpenNotebook, Surfsense etc.) also do. But I am not a fan of these. Those parses are rarely perfect, and can be hard to read - and mapping them to my pdf reader is extra work. I know, it's a minor aesthetic problem, but it is a problem for me. 

Either way, what myna-ocr do provide is some good programmatic API to 






This repository, instead, considers a middle way - a solution like [liteparse](https://github.com/run-llama/liteparse.git) which is fast, and simple to setup. They are not SOTA but can be good enough for simple solution locally and theoretically should be better than standard pdfium-like solution.

However, liteparse itself does not insert or maintain page numbers when turning pdf to markdown marking it hard to use for *citation* (e.g. getting the relevant page of the source document supporting a claim). Of course, the data is somewhere and one can do something to 



* Lack of strong document parsing (e.g. just using pdfium/-like libra)

- Sources live under `sources/`.
- PDFs and images are OCR'd into page-marked Markdown under `parses/`.
- Other formats are converted to PDF (or PNG) first so every source gets page-level treatment.
- A searchable PDF copy is kept under `.citations/` so retrieved passages can be cited back to the exact page.
- `zg` builds a local hybrid index over the parsed Markdown.
- Agents can use `rag retrieval-metadata`, `rag read-page`, and `rag screenshot-page` to inspect and cite passages.

The index, converted artifacts, and citations stay local, inspectable, and reproducible.

## Setup

### Install

```sh
pip install rage
```

### Pre-requisites

Install [`zg`](https://github.com/zvec-ai/zvec-grep) (`@zvec/zvec-grep`). Mandatory for search (the "Retrieval" (R) in RAG) support.

```sh
npm install -g @zvec/zvec-grep
```

Optional, based on need:

#### For epub/mobi/azw and similar file support:
Install [Calibre](https://calibre-ebook.com/download). 

Make sure `ebook-convert` CLI is available in PATH.
The tool comes with `calibre`.

#### For office document (doc, docx, pptx etc.) support:
Install [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/). 

Make sure `soffice` CLI is available in PATH.

#### For markdown/txt/rtf-like file support:
1. Install [pandoc](https://pandoc.org/installing.html).
2. Install [typst](https://typst.app/docs/installation/).

#### For support for HTML/HTM etc.
Install [`blood-browser`](https://bloodbrowser.context.dev) (`@context-dot-dev/blood-browser`) CLI.

```sh
npm install -g @context-dot-dev/blood-browser
```

### Exact Versions Used in Test (Locally)

| Component | Version |
| --- | --- |
| macOS | 26.5.1 (build 25F80) |
| Python (project venv) | 3.13.17 |
| zg | 0.3.1 |
| pandoc | 3.15 |
| typst | 0.15.1 |
| LibreOffice | 26.8.4.1 |
| Calibre | 9.17.0 |
| blood-browser | 0.1.10 |

NOTE: This project relies on myna-ocr which depends on 

### Environmental Configurations

Set these environment variables as needed (`.env.example` shows the expected names and defaults):

| Variable | Default | Purpose |
| --- | --- | --- |
| `RAGE_THREADS` | `4` | OCR threads per worker process |
| `RAGE_CORES` | `8` | Number of OCR worker processes |
| `RAGE_OCR_MODEL` | `~/.myna` | Directory containing the myna-ocr model (`det.onnx`) |

Note: If you are in some sandbox like seabelt, you may need to set: QTWEBENGINE_DISABLE_SANDBOX=1 in the env.


### Agent Integration

Agents can drive the local RAG directory from the shell:

```sh
rag parse "sources/**"                 # convert + OCR sources into parses/*.md
rag index                              # build the local zg index
rag retrieval-metadata --parse-file parses/foo.md --line-start 10 --line-end 20
rag read-page --source-file sources/foo.pdf --page-no 3
rag screenshot-page --source-file sources/foo.pdf --page-no 3
rag screenshot-page --source-file sources/foo.pdf --page-no 3 --output-dir .screenshots
rag inject-url --source-file sources/foo.pdf --url https://example.com/foo.pdf
```

Use `zg` for the actual search over `parses/`. `rag retrieval-metadata` maps a
result's line range to its source path, page range, citation path, and optional
URL; `rag read-page` and `rag screenshot-page` let an agent inspect the relevant
page without loading the whole document. `rag screenshot-page` saves
`{stem}_p{page_no}.png` (e.g. `foo_p3.png`) under `--output-dir`, defaulting to
`<tempdir>/rag-screenshots` (honouring `$TMPDIR`), and echoes the absolute path
so an agent can read the image directly.

## Development

Requires [uv](https://docs.astral.sh/uv/) (it manages the `.venv`,
dependencies, and lockfile — no separate `venv`/`pip` setup needed).

```sh
make setup    # uv sync + pre-commit hooks
make test     # pytest with coverage
make lint     # ruff check
make typecheck # pyright (strict)
make all      # lint + typecheck + test
make build    # sdist + wheel into dist/
```

## Publishing

```sh
UV_PUBLISH_TOKEN=<pypi-token> make publish       # PyPI
UV_PUBLISH_TOKEN=<testpypi-token> make publish-test  # TestPyPI
```

Bump `__version__` in `src/rage/__init__.py` (the single source of truth;
`pyproject.toml` reads it via hatchling) before releasing.
