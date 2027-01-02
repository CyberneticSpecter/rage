# RAGE

Local-first minimal CLI for Retrieval Augmented Generation (for AI agents and maybe humans).

## What it offers

* Support all kinds of documents for RAG (pdfs, images, html, office extensions: doc, docx, pptx etc., text-like files: .md, txt, rts etc., calibre supported formats like epub, mobi, azw etc.,) (for full support see [here](src/rage/file_classify.py))
* Parsing via [Myna-OCR](https://github.com/BevinV/myna-ocr) - which utilizes a strong, lite, neural OCR (uses pre-existing text-layer if available) that can run on CPU. We generate markdown with pagination marker for citation.
* Maintain a mirrored `parses` directory of source files as markdown. Enables search on that directory via [zg](https://github.com/zvec-ai/zvec-grep), grep/fff and co.
* Tools for agents to dynamically read page text/visualize page image (for garbled parses) and retrieve metadata (page, source file, citation path) from line ranges returned by `zg` or other bash tools (allowing [RLM](https://arxiv.org/abs/2512.24601) and agentic RAG)
* Searchable PDF representation maintained (mirroring source file directory) for all raw documents, which can be used for visual citation via page number, document name, and quotes that agents can design.
* [RAG skill](skills/rag.SKILL.md) for agents on how to run this workflow.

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

* [**OpenWebUI**](https://openwebui.com/): It's nice (albiet the UI can have some awkwardness and a couple of catches here and there) - highly customizable. In theory, I can still have all the desiredata with it by setting external service for parsing and everything. But either way, it's inbuilt parsing is still pdfium/fitz-based. It's default supports are for Docling/MinerU group. The other pain point is that [pi-web-access](https://pi.dev/packages/pi-web-access) (or its [lean version](https://pi.dev/packages/@ssk_dev/pi-web-access-lean?name=pi-web)) is pretty good. I set a fallback mechanism where it tries free-tier exa, then non api parallel-mcp as fallback, then keenable, ddgs etc. This works quite well. OpenWebUI seems weaker on this aspect - there is no fallback mechanism or non-api based exa/parallel-mcp setup. I was also considering SearchXNG but it's also painful to setup and my local agent also warned of limitations of it from bot-blocking/captchas that can arise with it for API usage. There is probably some config you can hack around, but that's another separate ordeal. Anecdotally, it did seem pi with web-access was able to find and research more niche but appropriate items more consistently than openwebui with ddgs+auto.

* [**Unsloth Desktop**](https://unsloth.ai/docs/desktop): I do like the direction it is moving. This seems very promising. But ultimately, it's less customizeable than openwebui. The parsing is still pdfium/fitz-style. It's RAG also seemed more basic. For instance, on asking for a summary, it seemed to be relying on hybrid search with awkward queries - instead of navigating particular early pages for topical understanding. I even probed about it, and it seems it can use fitz in python code mode and do a lot of stuff, but possibly because of lack of preset tools and recipes it mostly don't. In openwebui the agent actually seemed to use more tools - including grep tools, page visualization tool (built with tool-creation) and the answer quality seemed a bit better (anecdotal/subjective). But otherwise, Unsloth is very strong as low-friction user-friendly app that just works out-of-the-box. 

Either way, I liked both of them, but neither left me completely satisfied.

So, overall, I decided to just build a CLI myself to fill in some of the gaps.
</details>


## Setup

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

NOTE: This project relies on myna-ocr which depends on pythin 3.14 or less for ONNX as of writing this.

### Install

Make sure you have git and uv. Then:

```sh
git clone https://github.com/CyberneticSpecter/rage.git
cd rage
uv tool install .
```

### Configurations

**Zvec-Grep (zg) Configurations**
Setup up `zg` as you would like. For instance set your [desired default embedding](https://zvec.org/en/docs/zvec-grep/embedding-models/#defaults-and-overrides):

```bash
zg --config model set local/embeddinggemma-300m --default
```

A future update to `zg` may also release support to use custom connections/endpoint for embeddings (based on PRs merged). But not supported in the release version as of writing this.

You can also set your environment variable `export ZVEC_GREP_EMBEDDING_CONCURRENCY=4` for embedding concurrency (default 1, I use 4).

In my personal experience on a mac M5, some models are unreasonably slow like `gte-moderbert-base/qwen-embedding-0.6b` when indexing. It's most likely some optimization issue in zg - because otherwise similar class of models work better with omlx or llama.cpp in OpenWebUI/Unsloth. `nomic-embed-text-v1.5` and `embeddinggemma-300m` were more tolerable in terms of latency. But if you want the fastest indexing speed, you would want the potion models or bekko-256 model.

**Myna-OCR Configurations**
This repo uses myna-ocr and this requires a model download.

This can be done with:

```
hf download greasebird/myna-ocr --local-dir ~/.myna
```

This assumes you have `hf` installed. If not, do `pip install huggingface-hub` beforehand.

**RAGE Configurations**
These are the environment configurations for this repo. 
Set these environment variables as needed (`.env.example` shows the expected names and defaults)

| Variable | Default | Purpose |
| --- | --- | --- |
| `RAGE_THREADS` | `4` | OCR threads per worker process |
| `RAGE_CORES` | `8` | Number of OCR worker processes |
| `RAGE_OCR_MODEL` | `~/.myna` | Directory containing the myna-ocr model (`det.onnx`) |

`RAGE_OCR_MODEL` should be where you are storing the myna-ocr model - same as `--local-dir` during `hf download`.

NOTE: If you are in some sandbox like seabelt and need calibre conversions (for epub/mobi etc.), you may need to set: `QTWEBENGINE_DISABLE_SANDBOX=1` in the env.


## Usage Guide

The idea of use is similar to the idea of "folder" creation or "project" creation in Unsloth/OpenWebUI.
There you can create folders and add files to them that serve as the RAG knowledge base.

You need to do the same for this tool, but instead of a separate UI, the RAG folders are just ordinary folders in your filesystem.

Let's say you have an ordinary folder `rag_dir`.
All you need to do is keep files that you want to investigate under `rag_dir/sources/`.
You can use any sub-directory structure inside `sources/` (like `rag_dir/philosophy/descartes.pdf`, `rag_dir/ai/attention-is-all-you-need.pdf`).

That's it and you are ready to use the rag tool.

Now go inside the `rag_dir` from your terminal:

```bash
cd rag_dir
```

Parse everything:

```bash
rag parse "sources/**"
```

(alternatively, parse a subset of files using different glob patterns - see `rag parse --help`)

Once parsed, there will be a mirror of the source documents under `parses/` in the rag directory. Everything will be parsed as a "paginated" markdown (page numbered by a special marker). There will be also a `.citation/` folder (hidden) as a mirror of the source documents but as search-able pdfs (everything becomes pdf --- and you can use this as a side-utility as well if you want to convert a bunch of stuff into pdf).

You can also check the parse status with:

```bash
rag parse-status "sources/**"
```

When parsing is done, prepare index (which make the parsing search-ready):

```bash
rag index
```

This will index your parsed files with `zg` making it ready to search.

Then you can do any retrieval on `parses/` directory using `cd parses && zg <query>` or use other grep tools. 
See [here](https://zvec.org/en/docs/zvec-grep/search/) for the guide on using `zg`

With this you already can have the tool to search across multiple documents in different format in the terminal.
There are more tools; check: `rag --help` but they start to become more relevant for an AI agent.


### Agent Integration

Add the [rag skill](skills/rag/SKILL.md) for your favorite agent and provide it access to this CLI and zg.
That's all for agent integration to start working.

I am primarily using [Pi](https://pi.dev/) as the coding agent.

**Recommendations**
* Keep sub-agents tool available to the agents (e.g. [pi-lean-subagent](https://github.com/awesamarth/pi-lean-subagents) for pi) as some instructions in the skill suggests using it.
* (Less important) Keep some fff-search tool (e.g [pi-fff](https://pi.dev/packages/@ff-labs/pi-fff)) (for typo-resistant grepseek style exploration)
* Keep web-access (e.g. [pi-web-access-lean](https://pi.dev/packages/@ssk_dev/pi-web-access-lean?name=pi-web)) for combining RAG with web search - allowing RAG on web-downloaded documents on demand.
* Read [rag skill](skills/rag/SKILL.md) yourself too; to better understand the agent workflow, and adjust instructions for your custom need (for example it suggests a few things about sub-agents/fff/web-access - which you can remove if you don't use them)..

For transparency, I am also sharing a modified version of my [APPEND_SYSTEM.md](APPEND_SYSTEM.md) prompt (which also adds some emphasis on when to use RAG) that I use for Pi. You can modify it for your own need.

### The Agent Workflow at a Glance

Agents can drive the local RAG directory from the shell:

```sh
rag parse "sources/**"                 # convert + OCR sources into parses/*.md
rag parse-status                       # Follow up on parsing status
rag inject-url --source-file sources/foo.pdf --url https://example.com/foo.pdf  # To add url metadata if download from web.
rag index                              # build the local zg index
rag index-status                       # Follow up on index-status
cd parses && zg <query> --limit=10     # hybrid search to get parsed file names, relevant line ranges
                                       # (other search can be also used - fff/rg)
rag retrieval-metadata --parse-file parses/foo.md --line-start 10 --line-end 20 # get page no., citation paths, url etc.
rag read-page --source-file sources/foo.pdf --page-no 3 # read specific page
rag screenshot-page --source-file sources/foo.pdf --page-no 3 # screenshot specific page (allows the agent to "see" when a parsing is garbled)
```

Since the parses are markdown files, the agent can also use filesystem tools and [RLM](https://arxiv.org/abs/2512.24601) capabilities in codemode and with subagents.

### Answer Citations
Citations are generated based on the format specified in the [skill](skills/rag/SKILL.md). You can update there based on which citation format you need. 

### Cleanup CLI
This section is primarily for humans (these clean up operations are better done with human deliberation and explicit intent rather than willy nilly by agents). 

In a RAG directory, you can clean up the existing zg vector index with:

```bash
rag-clean index-data
```

You need to do this, if you need to update your vector index or rebuild them (`rag index`) for a new embedding model.

If you want to clean up the current parsed documents and other intermediate parsing artifacts and citation data, use:

```bash
rag-clean parse-data
```
This still keeps your original source files (under `sources/`) as it is, but cleans up any parsing-associated data.
This would also delete the zg vector index. 

### Cautions
1. Avoid base file name collisions in `sources/`. Two files with the same basename in the same directory with different extensions will create undesired side-effect. 
2. `rag parse` uses the earlier parses as cache. So when you add a new file, it will only parse the new file not the old ones even if they matches your glob. If you can to update the older parse, you can use `rag-clean parse-data`. 
3. Be careful with extension-sensitive globs like "sources/philosophy/*.pdf" during parsing. This is because all documents become markdown in `parses/`. So to have a counterpart glob during `zg search` you will need to do something like `-g "philosophy/*.md"` with `cd parse && zg <query>`. But since even epub, docx and others will also be .md this will capture more than just the pdf. So if your target is to "search only documents that were originally pdfs in a directory", this is currently not possible as cleanly.
4. Use with other document QA tools like [pi-docparser](https://pi.dev/packages/pi-docparser) is not recommended - as this can create multiple ways of doing similar things which can confuse the agent or make it choose less-optimal paths. 
5. If you are already using `zg` for a different purpose like coding use with coding-specialized emebeddings, the integration with this RAG CLI can be awkward. You may need to specify in prompt for the agent to explicitly specify the embedding to use for the other non-RAG use cases keeping the default for the RAG use.

## Under the Hood
<details>
<summary>Technical Design</summary>

### During `rag parse`
1. Every documents get converted to PDF or image files (via either calibre, blood-browser, pillow, or libre-office based on file type). New converted files are kept in `.conversions/`. 
2. Every pdf and image files from `sources/` and `.conversions` get parsed by [myna-ocr](https://github.com/BevinV/myna-ocr) (which supports primarily pdf and images). This repo postprocesses the output to create "paginated" markdown (using ---Page: X--- delimiters) where page corresponds to the pdf. Also for every parsing an output searchable pdf is also created and kept under `.citations/`. The parsed markdown themselves are kept under `parses/`. Each directory mirrors the sub-path within `sources/`. Source metadata is also injected into the parses so that they can be fetched later when search on the parses.

### During `rag index`
1. All stale `parses` and `.citations/` data (with no `sources/` correspondent), get deleted.
2. `.conversions` get deleted as they should not be needed after this stage. 
3. Uses `zg --index` on the remaining `parses` directory.

### Metadata Retrieval
1. `zg` can return the relevant parsed files and line range. Based on the pagination marker in the markdown we can get the page numbers and based on the injected source data during parsing, we can get source file info as well. This is done by `rag retrieval-metadata`.
2. `rag read-page` finds the mirrored parsed markdown file of a requested source file, and seeks out the content under specified page in that markdown.
3. `rag screenshot-page` uses the `.citations/` mirrored pdf file (that all parsed documents have) to get the page image (using pypdfium2) of the requested page and puts into a tmp directory by default (providing the pathname as output so tha the agent can read the image with its read tool).

### Questions

**Q1: Why myna-ocr?**

A: It's ideal for a local-first tool. It is a middle-ground between more resource-extensive tools like Docling/MinerU and layout-agnostic parsing with pdfium/fitz/markitdown (when it comes to pdf) with less sensitivity to equations/tables. This is similar to `liteparse` but shows more promise in benchmarks than with `liteparse+OCRia Nano 1.5`.

**Q2: Why turn *literally* everything to pdf in the end?**

Partly this follows the same strategy of `liteparse` which too turns most documents like docx/pptx with pdf - then uses the same downstream operations. However, there is less justification when the input is itself markdown/txt. Turning them into pdf (with Pandoc+typst) and then parsing them back to markdown is insane. I still chose to be insane for one reason. Having a uniform citation visualization + pagination system. PDF comes with pagination that allows more structured exploration for agents and also for citations provide a "jumpt to page" ability (especially in absence of use of byte range or bounding boxes for citation which requires more plumbing). I was thinking about building off from this a citation visualization hack of some sort - which would then only require maintaining a pdf browser and programmtic connection to it whenever a citation is clicked. Primarily for this potential simplification, I made some of these insane choices. 
</details>

## Limitation:
1. Given that this is only a CLI tool agnostic to any particular agent interface, the citation useability is limited. In `herdr` it should still generate clickable citation links (`ctrl+left click`) but it would, at best, open the cited pdf representation in your default pdf viewer. It may not jump into the relevant page and you would manually need to do that by reading the citation description. 
2. The tool keeps a lot of mirrored copy of the same file. Example, one source epub can become a converted pdf in `.conversions` and then also a searchable pdf in `.citations` and then a markdown parse in `parses`. `.conversions` will get cleaned up during indexing, but still it can at least 2x at your storage.  
3. It is designed to be local first and mainly for around 1-20 documents RAG. The skill specifies using generous timeout - around 30 minutes. You may need more for large scale jobs. For more large scale, you can still pre-index your RAG folder manually (with `rag parse` and `rag index`) - and then give it to the agent to be more efficient and not be bit by timeout issues with agent tools. WARNING: `zg` (as of writing this) have no checkpointing/caching if an index is broken midway.
4. CLI tools with calibre/libreoffice conversion support can be painful to setup for agent use in a sandboxed environment. There can be generally more risks in making full CLI available to the model. For instance the agent is free to change zg config that is undesired and pollute future use. A mcp may provide better isolation and security control.
5. There is no real benchmark for the overall system. Ultimately, this is mostly a wrapper tool building on pre-existing pre-benchmarked solutions (myna-ocr, zg with standard emebeddings) - and just exposing them as tools to an agent.
6. The search only goes up to hybrid search. The agent can also specify whether to use bm25 exclusively or vector search exclusively, but that's mostly it. There is no Graph RAG, there is no reranker support or anything else. Part of the reason for this is that: 
    1. Agentic RAG already (should theoretically) compensates for those lack by allowing iterative search.
    2. GraphRAG indexing can be slower and more difficult to maintain. 
    3. Reranker (Or Decision API models) would require hosting yet another model to compete for local memory and can add latency for each search. Especially if you have only one local machine with limited budget and using different inference engines that cannot swap out models for each other -- things get messy fast. 

## AI use Disclosure
Some local AI like `deepseek flash 4.1 1214`, `Hy4.1 flash`, and `Muse Glimmer 1.5` were used with Pi as assistance.
The primary coding and setup were done mostly manually. Lots of manual refactoring too for AI choices I did not like.
Most of AI suggestions were reviewed manually and done in a very controlled fashion with a tight lease. 
Limitation: tests were mostly random stuff that AI generated and I didn't bother too much with it. But did a bunch of sanity tests locally both as a human and also via AI agents with the RAG skill.

## Credits
* Myna-OCR for the parsing foundation and other helper codes for page rendering/searchable pdf creation.
* zg for search CLI.
* All the conversion supporting tools (Pandoc+typst, Calibre, LibreOffice, blood-browser).
* pi-docparser/liteparse for design inspirations.
* Local models + Pi (`deepseek flash 4.1 1214`, `Hy4.1 flash`, and `Muse Glimmer 1.5`)for their coding assistance.
