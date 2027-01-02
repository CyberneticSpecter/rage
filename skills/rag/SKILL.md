---
name: rag
description: Skill for Retrieval Augmented Generation (RAG) workflows. Use when investigating large documents or HTML files from the web or local documents.
---

# Retrieval Augmented Generation (RAG) Workflow
At a high level, the workflow involves:

1. Directory setup
2. Document Parsing
3. Document Indexing (Preparing the vector index)
4. Search (with tools to find relevant texts, visualize and read particular pages, track citations)
5. Final Grounded Answer Generation

# Directory Setup
First, check whether your working directory is a special "RAG directory".
Run `rag is-rag-dir` in bash to check.

## If `is-rag-dir` returns True
Relative to your pwd, `sources/` serves as the directory for RAG input documents.
Any document to investigate must either already be in `sources/` or be copied into it.

## If `is-rag-dir` returns False
Use `.artifacts/rag` (relative to your pwd) as the RAG directory; create it if it does not exist.
Inside `.artifacts/rag/`, create `sources/` and put any relevant input documents for RAG there.

If your working directory is not a RAG directory, run `cd .artifacts/rag/ && rag <sub-command>` to use the `rag` tools.

## Web Data
Any documents downloaded from the web during the current session — including large HTML documents (e.g., company filings) — must be kept under `sources/web-data/`.

`sources/` can contain a directory tree with sub-folders. All documents inside are fair game for RAG.

# Document Parsing
Before inquiring about any document in `sources/`, it must be parsed.
To parse, from the RAG directory root, call `rag parse <glob pattern>`. Use a generous timeout budget (e.g., 30 minutes).

The glob specifies what to parse. To parse everything, use `rag parse "sources/**"`. Targets must be under `sources/`.

Glob semantics are the same as ripgrep/globset: braces `{a,b}`, `**`,
and `!`-prefixed negations with last-match-wins precedence. A slash-less
glob such as `sources/*.pdf` matches a basename at any depth.

Examples:
* single pattern: `rag parse "sources/*"`
* multiple patterns: `rag parse "sources/philosophy/*" "sources/science/*"`
* braces: `rag parse "sources/{philosophy,science}/*"`
* negation: `rag parse "sources/**" "!sources/history/**"`

`rag parse-status <glob pattern>` shows the parsing status for the same pattern.

Parsing supports nearly all document types, and every successful parse is cached, so you can call it again after adding new documents without redundant computation.

Keep parsing lazy: if the user asks about only a specific subdirectory or specific file patterns, parse only those.

**IMPORTANT:** While targeting by specific file path is fine (e.g., `sources/philosophy/descartes.pdf`), other extension-specific glob patterns (e.g., `sources/philosophy/*.pdf`) are not reliable (avoid using them).

### Parsing Error Handling
If only some target files fail to parse (due to unsupported formats or other failures), you can still continue with what you have, but propagate and expose the issues to the user in your final answer.

### Injecting Web URL Metadata
If a newly parsed document was downloaded from the web in this session, use `rag inject-url --source-file=<source file> --url=<web url>` (from the RAG directory root) to record its web source metadata. This must be done after parsing and before indexing.
The injected URL can later be fetched via `rag retrieval-metadata` (described in a later section).

# Document Indexing
After parsing, from the RAG directory root, call `rag index` to index the data for search. Use a generous timeout budget (e.g., 30 minutes).
You can use `rag index-status` to check whether everything is indexed.

Indexing is incremental: `rag index` can and should be called again when new documents are parsed.

`rag index` and `rag index-status` internally use the equivalent of `cd parses && zg <subcommand>`, so do not be confused by status messages or errors referring to "parses/". You should still use `rag index` and `rag index-status` from the RAG directory root.

Do not change any `zg` embedding configuration, and ignore any `zg` reports about embedding recommendations.
Raise any blockers to the user.

**IMPORTANT:** `rag index-status` only tells you whether already parsed documents are indexed (and can return a NOT FOUND error if nothing is parsed).
So an index can be "ready" but *stale* if relevant documents are not yet parsed. You should always call `rag parse` (and `rag inject-url` if required) once before `rag index`/`rag index-status` to make sure the parsed base is not stale.

# Search
Once parsing is complete, the RAG directory will contain a `parses/` directory that mirrors the target source files under `sources/`.

Each source file is turned into a paginated Markdown document in `parses/`.
A file like `sources/philosophy/descartes.pdf`, when parsed, will exist as `parses/philosophy/descartes.md`.

From the RAG directory root, you can do the following:

* Use the `ffgrep`/`fffind` tools (if available) for fuzzy query search.
* `cd parses && zg --rg <pattern>` for exact search with ripgrep semantics.
* `cd parses && zg <query> -g <glob-pattern> --limit n` for hybrid search (vector + BM25). A limit of around 10–20 is recommended. Without a glob pattern, it searches the whole `parses` directory. You can also use only BM25 with the `--fts` flag or only vector search with the `--vector` flag. You can use multiple glob patterns with `-g pattern1 -g pattern2`.

### Glob Semantics
The glob syntax is the same as for `rag parse`.
Since the `zg` call runs from inside `parses/`, the glob must target files inside it.
So, for a source glob like `sources/philosophy/*`, the `zg` glob when running `cd parses &&` should be `philosophy/*` (the mirror under `parses/`). Note: since every parsed file is converted to Markdown, a source file like `sources/philosophy/descartes.pdf` must be targeted as `philosophy/descartes.md` when running `cd parses &&`.

### Retrieval Metadata
From these tools, you get search hits with parsed file names and relevant line ranges.
You can use them to get further metadata with `rag retrieval-metadata --parse-file=<parse-file, e.g. parses/philosophy/descartes.md> --line-start=<line-start> --line-end=<line-end>`. This returns metadata such as the corresponding source file in `sources/`, the link to use for citation (`citation_path`), the page number range intersecting those lines, and so on.

### Page Navigation
All the data is paginated, so you may also want to investigate a specific page in isolation. For example, once you know that a relevant line range belongs to page x (via `rag retrieval-metadata`), you may want to read the full page, or check the initial pages for broad topical understanding.

For that, use:

`rag read-page --source-file=<source file, e.g. sources/philosophy/descartes.pdf> --page-no=<page-no>` to get the parsed text of a page.

When the parsed text is garbled due to upstream parsing or OCR issues (especially with equations or tables), or if the content is visual (such as a chart), you should screenshot the page:

`rag screenshot-page --source-file=<source file, e.g. sources/philosophy/descartes.pdf> --page-no=<page-no>`

NOTE: page number here is the 1-indexed parsed page numbers or pdf viewer page numbers: not any printed page number. It is not possible to navigate based on that. Although, often printed page numbers (if any) is at some short +k distance from the parsed page number - as a rule of thumb.

# Final Grounded Answer Generation
You can use the above steps freely in an agentic manner. If you have web access, you can download new documents and parse them after an initial search, and so on.

Finally, synthesize an answer from everything you found.
Every factual claim sourced from external knowledge (web data or `sources/` data) must be cited.

## Citation
For citation, use citation markers such as [1], [2], and [3], and give the list of references at the end under a `# References` section.

Use a reference format like:

"""
    -[<citation_number>] [absolute source file path](file://<absolute path to citation-path>#page=<page number>); <url>; pg <page number>
         -<brief verbatim quotation that supports the cited portion>
         -<other quotes>
"""
(Use nested Markdown list formatting as above for references.)
(`<url>` is only needed for web-downloaded documents; omit it otherwise. Use three slashes in `file:///` for an absolute Unix path.)

Example citation:

"""
    -[1] [/home/rag/sources/philosophy/descartes.pdf](file:///home/rag/.citations/philosophy/descartes.pdf#page=2); http://descartes.com; pg 2
         -"I think therefore I am"
"""

Note: `page` / `pg` refers to the 1-indexed parsed page number returned by `rag retrieval-metadata`, which may differ from the document's printed page number.

Keep the citation plain without codeblocks.

`rag retrieval-metadata` returns the source file path, citation path (which are distinct), and page numbers, all relative to the RAG directory, for the relevant sections. You can derive the absolute paths by checking your pwd and the path to the RAG directory from there.

Each citation number must cover at most one passage on a single page. To cite support from other places, create separate citations.

# Tips
* You can use divide-and-conquer/map-reduce strategies when researching. For example, split relevant sections or pages (divide), then use sub-agents to parse the information and consolidate the results.
* Consider using Codemode to orchestrate and compose multiple sub-agents and tool calls — passing context around as variables or file paths instead of loading it into your view.
* Plan for citations ahead of time. Track and propagate citations throughout the pipeline, including through any sub-agents you use. A scratch file can help with coordination and tracking.
