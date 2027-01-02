# RAGE

Local-first minimal CLI for Retrieval Augmented Generation (for AI agents and maybe humans).

## What it offers

* Support all kinds of documents for RAG (pdfs, images, html, office extensions: doc, docx, pptx etc., text-like files: .md, txt, rts etc., calibre supported formats like epub, mobi, azw etc.,) (for full support see [here](src/rage/file_classify.py))
* Parsing via [Myna-OCR](https://github.com/BevinV/myna-ocr) - PDF parsing based on a strong, lite, neural OCR (uses pre-existing text-layer if available) that can run on CPU. We generate markdown with pagination marker for citation.
* Maintain a mirrored `parses` directory of source files as markdown. Enables search on that directory via [zg](https://github.com/zvec-ai/zvec-grep), grep/fff and co.
* Tools for agents to dynamically read page text/visualize page image (for garbled parses) and retrieve metadata (page, source file, citation path) from line ranges returned by `zg` or other bash tools.
* Searchable PDF representation maintained (mirroring source file directory) for all raw documents, which can be used for visual citation via page number, document name, and quotes that agents can design.
* [RAG skill](skills/rag) for agents on how to run this workflow.

## Why this?

There are a lot of RAG CLI and UI tools already available. But they tend to fall short on one or more key aspects:

* Limited coverage of document support (e.g. not supporting epub/mobi)
* Reliance on weak pdf parsing (pdfium/fitz) that can garble equations/tables/charts or reliance of heavy parsing with Docling/MinerU or no parsing support at all.
* Lack of tools for an agentic RAG era - e.g. search via grep/fff (grepseek), navigate particular page numbers (e.g. find table of contents and adjust search accordingly), or dynamically visualize a page when the parsing is garbled or the content is a chart/image or mix-match with web-search (not just local RAG).
* Limited citation/grounding support. 
* Weak search system (no hybrid search with modern embedding). 

<details>
<summary>Long story why it came to this</summary>

There are a lot of RAG CLI and UI tools already available. 

But, as of writing this README (1/1/2027) one feature often tend to fall short: the document parsing foundation. Most tend to use just pdfium/fitz-style solutions for pdf - which are not robust for parsing layout structures, tables, and equations. 

Now, some tools, do support integration with Docling/MinerU and such. And, yes, they may be the best we can get in the open, but it can require separate serving or can be on the slower side in parsing - competing with memory if already a large local LLM is loaded (e.g. in Apple's unified memory).

So instead, I was looking for a middle-way solution.
Here, [pi-docparser](https://pi.dev/packages/pi-docparser) is interesting. It can be easily added to Pi (the coding agent that I am using). It offers tools like `document_parse`/`document_search` which the agent can use. It uses [liteparse](https://github.com/run-llama/liteparse.git) in the backend, which is exactly the kind of middle-ground solution -- should be theoretically better than pdfium/fitz, can actually do OCR for scanned pages, and is much faster and lite than docling and co. 

But I started to face some limitations:
* It pins older versions of liteparse and does not actually integrate with the best OCR liteparse offer (OCRia Nano 1.5). I found some [forks](https://github.com/inno1314/pi-docparser) that seems to have newer version but required some fiddling to get OCRia Nano. Also some fiddling to lift limitations in how many page to parse and so on. It's fine but that already pushes me to just make my own stuff at that point.
* Document support does not cover epub and such (also limited in liteparse).
* `document_search` feature is service-able - but it is a form of doing CTRL+F, it's not standard RAG-grade hybrid-search over multiple documents.

A temporary solution that I had been using was:

* Use a custom modification of a [pi-docparser fork](https://github.com/inno1314/pi-docparser) for document parsing to support by default higher page parsing and OCRia Nano 1.5.
* Use `zg` + grep/ffgrep (`pi-fff` for instance) etc. for RAG search (Pi given direct access to `zg` CLI)

And this hanged together by a hand-made skill. That worked well but it is clumsy:

* It required overrelying on the agents to do some work - e.g. instead of calling a simple tool, the agent has to write a code to look up page number via regex based on instructions in skill.

To remove the burden of maintaining some side modification of pi-docparser which itself may get out of sync with upstream liteparse again, I was considering whether I can just ask Pi to directly use liteparse CLI for parsing but then there was another issue - liteparse does not inject page number at all in their parses. pi-docparser handled it and injected them in post. Making it hard to just use liteparse directly.

I also explored some UI solutions:

* Openwebui: It's nice (albiet the UI can have some awkwardness and a couple of catches here and there) - highly customizable. In theory, I can still have all the desiredata with it by setting external service for parsing. But either way, it's inbuilt parsing is still pdfium/fitz based. I did add a tool for agents to visualize and summarize the content - effectively allowing OCR via sub-agent of sorts -- which works mostly but a bit ad hoc. Overall, I will probably still keep using Openwebui, but I do like the free flow use of coding agents in the terminal - so still wanted something that can integrate with terminal coding agents better like Pi. The other point is that pi-web-access (or its lean version) is pretty good. I set a fallback mechanism where it tries non api exa, then non api parallel-mcp as fallback, then keenable, ddgs etc. This works quite powerfully. OpenWebUI seems weaker on this aspect - there is no fallback mechanism or non-api based exa/parallel-mcp setup. I was also considering SearchXNG but it's also painful to setup and my local agent also warned of limitations of it from bot blocking/captchas that can arise with it. I did set up RustXNG and the experience was not so good. There is probably some config you can hack around, but that's another separate ordeal. Anecdotally, it did seem pi with web-access was able to find and research more niche but appropriate items more consistently than openwebui with ddgs+auto.

* Unsloth: I do like the direction it is moving. This seems very promising. But ultimately, it's less customizeable than openwebui. It's RAG also seemed more basic. For instance, on asking for a summary, it seemed to be relying on hybrid search with awkward queries - instead of navigating particular early pages for topical understanding. I even probed about it, and it seems it can use fitz in python code mode and do a lot of stuff, but it does not seem to be set up for a convenient access and the agent can be lazy. In openwebui the agent actually seemed to use more tools - including grep tools, visualization tool and the answer quality seemed a bit better (anecdotal/subjective). But otherwise, Unsloth is very strong as low-friction user-friendly app that just works out-of-the-box. 

Either way, I liked both of them, but neither left me completely satisfied.

So, overall, I decided to just build a CLI myself to fill in these gaps.
</details>

## Usage Guide

Let's say you have a directory `rag_dir`.
All you need to do is keep files that you want to investigate under `rag_dir/sources/`.
You can use any sub-directory structure inside `sources/`.

That's it and you are ready to use the rag tool.

Go to your rag directory with the `sources/` folder

```bash
cd rag_dir
```

Parse everything:

```bash
rag parse "sources/**"
```

(alternatively parse a subset of files using glob patterns - see `rag parse --help`)


Once parsed, there will be a mirror of the source documents under `parses/` in the rag directory. Everything will be parsed as a "paginated" markdown (page numbered by a special marker). There will be also a `.citation/` folder (hidden) as a mirror of the source documents but as search-able pdfs (everything becomes pdf).


Next run:

```bash
rag index
```

This will index your parsed files with `zg` making it ready to search.

Then you can do any retrieval using `cd parses && zg <query>` or use other grep tools. 

Rest of the tools are primarily for AI agents.

Add the [rag skill](skills/rag/SKILL.md) to your favorite coding agent with access to `zg` and `rag` CLI (from this repo) and it should be good to go. The skill is also useful for humans for expanded understanding of the intended workflow.


### Cleanup

This section is primarily for humans (These clean up operations are better done with human deliberation and explicit intent rather than willy nilly by agents). In a RAG directory

Use `rag-clean index-data` - to clean the existing zg index - if you need to update your vector index or rebuild them (`rag index`).

## High Level Architecture:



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
git clone 
cd 
uv tool install .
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

Add the [rag skill](skills/rag/SKILL.md) for your favorite agent and provide it access to this CLI and zg.
Also recommended:
* Keep sub-agents tool available (e.g. pi-lean-sub-agent for pi)
* Keep some fff-search tool (e.g pi-fff) (for typo-resistant grepseek)
* Keep web-access (e.g. pi-lean-web-access) for combining RAG with web search - allowing RAG on web-downloaded documents dynamically.

But ultimately it's upto you. 
Ultimately, it's also recommended to modify the SKILL.md based on your custom need (for example it suggests a few things about sub-agents/fff/web-access - which you can remove if you don't use them).

### The Agent Workflow at a Glance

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
