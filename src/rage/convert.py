"""Pre-conversion of non-PDF sources to a canonical PDF/image under `conversions/`.

Each backend takes an input file and an output path (already mirrored under
`conversions/`) and raises on failure; callers record failures and continue.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple

from tqdm import tqdm

from rage.config import config
from rage.file_classify import FileDecision, file_classify
from rage.mirror import get_mirror_conversion_file, get_mirror_parse_file


def _run(cmd: list[str], *, timeout: int | None = None) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        msg = f"{cmd[0]} failed ({result.returncode}): {result.stderr.strip()}"
        raise RuntimeError(msg)


def copy_as_pdf(input_file: str, output_file: str) -> None:
    """Copy a PDF whose name does not end in `.pdf` to a canonical `.pdf` path."""
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(input_file, output_file)


def webp_to_png(input_file: str, output_file: str) -> None:
    """Rasterize a WebP to PNG (Pillow), which myna-ocr reads directly."""
    from PIL import Image

    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    with Image.open(input_file) as image:
        image.convert("RGB").save(output_file, format="PNG")


def _office_one(input_files: list[str], outdir: str) -> None:
    """One soffice call for a group of inputs sharing an output directory."""
    _run(
        [
            "soffice",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            outdir,
            *input_files,
        ]
    )


def office_batch_to_pdf(jobs: list[tuple[str, str]]) -> list[str]:
    """Convert office files to PDF, one soffice call per output directory.

    `jobs` are `(input_file, output_file)` pairs.  Returns failure strings.
    """
    by_outdir: dict[str, list[tuple[str, str]]] = {}
    for input_file, output_file in jobs:
        by_outdir.setdefault(str(Path(output_file).parent), []).append(
            (input_file, output_file)
        )
    failed: list[str] = []
    for outdir, group in tqdm(
        by_outdir.items(), desc="Office converting ", disable=not by_outdir
    ):
        Path(outdir).mkdir(parents=True, exist_ok=True)
        try:
            _office_one([job[0] for job in group], outdir)
        except Exception as e:  # one bad group must not stop the batch
            failed.extend(f"{job[0]}: {e}" for job in group)
            continue
        for input_file, output_file in group:
            if not Path(output_file).is_file():
                failed.append(f"{input_file}: no PDF produced at {output_file}")
    return failed


def _epub_one(job: tuple[str, str]) -> None:
    input_file, output_file = job
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    _run(["ebook-convert", input_file, output_file])


def epubs_to_pdf(jobs: list[tuple[str, str]]) -> list[str]:
    """Convert epubs to PDF, one `ebook-convert` at a time.

    Deliberately serial: concurrent `ebook-convert` processes crash
    intermittently inside QtWebEngine/Chromium initialisation (identical
    inputs, one passes and one segfaults), so parallelism only buys
    flakiness here.
    """
    failed: list[str] = []
    for job in tqdm(jobs, desc="EPUB converting ", disable=not jobs):
        try:
            _epub_one(job)
        except Exception as e:  # one bad epub must not stop the batch
            failed.append(f"{job[0]}: {e}")
    return failed


def html_to_pdf(input_file: str, output_file: str) -> None:
    """Print an HTML file to PDF with blood-browser (keeps a text layer)."""
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "blood-browser",
            "pdf",
            Path(input_file).resolve().as_uri(),
            "-o",
            output_file,
        ]
    )
    if not Path(output_file).is_file():
        msg = f"blood-browser produced no PDF at {output_file}"
        raise RuntimeError(msg)


def _copy_text(file: str) -> None:
    """Add source and copy a text file to its `.md` mirror, atomically."""
    content = Path(file).read_text(encoding="utf-8")
    content = f"SOURCE: original={file}\n\n---Page: 1---\n\n{content}"
    md_path = get_mirror_parse_file(file)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a sibling temp file and rename atomically, so an interrupted
    # run never leaves a partial .md that the skip-if-parsed check would trust.
    tmp_path = md_path.with_name(md_path.name + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fp:
        fp.write(content)
    os.replace(tmp_path, md_path)


class Conversions(NamedTuple):
    """Result of the non-text pre-conversion stage."""

    converts: list[tuple[str, str]]  # (parse-ready file, source file)
    errors: list[str]


def _convert(files: list[str], kinds: dict[str, FileDecision]) -> Conversions:
    """Convert non-direct files to canonical PDFs/images under `conversions/`."""
    converts: list[tuple[str, str]] = []
    conversion_errors: list[str] = []
    by_kind: dict[FileDecision, list[str]] = {}
    for file in files:
        kind = kinds[file]
        if kind == FileDecision.DIRECT:
            converts.append((file, file))
        else:
            by_kind.setdefault(kind, []).append(file)

    def target_for(file: str, kind: FileDecision) -> Path:
        return get_mirror_conversion_file(
            file, ".png" if kind == FileDecision.WEBP else ".pdf"
        )

    def cached(file: str, kind: FileDecision) -> Path | None:
        target = target_for(file, kind)
        return target if not config.overwrite_parses and target.is_file() else None

    def missing_tool(kind: FileDecision, tool: str) -> bool:
        if shutil.which(tool) is None:
            conversion_errors.extend(
                f"{file}: {tool} not found" for file in by_kind.get(kind, [])
            )
            return True
        return False

    for file in by_kind.get(FileDecision.PDF_COPY, []):
        if (target := cached(file, FileDecision.PDF_COPY)) is not None:
            converts.append((str(target), file))
            continue
        try:
            copy_as_pdf(file, str(target_for(file, FileDecision.PDF_COPY)))
        except Exception as e:
            conversion_errors.append(f"{file}: {e}")
        else:
            converts.append((str(target_for(file, FileDecision.PDF_COPY)), file))

    for file in by_kind.get(FileDecision.WEBP, []):
        if (target := cached(file, FileDecision.WEBP)) is not None:
            converts.append((str(target), file))
            continue
        try:
            webp_to_png(file, str(target_for(file, FileDecision.WEBP)))
        except Exception as e:
            conversion_errors.append(f"{file}: {e}")
        else:
            converts.append((str(target_for(file, FileDecision.WEBP)), file))

    if by_kind.get(FileDecision.HTML) and not missing_tool(
        FileDecision.HTML, "blood-browser"
    ):
        html_files: list[str] = []
        for file in by_kind[FileDecision.HTML]:
            if (target := cached(file, FileDecision.HTML)) is not None:
                converts.append((str(target), file))
                continue
            html_files.append(file)

        for file in tqdm(html_files, desc="HTML converting ", disable=not html_files):
            try:
                html_to_pdf(file, str(target_for(file, FileDecision.HTML)))
            except Exception as e:
                conversion_errors.append(f"{file}: {e}")
            else:
                converts.append((str(target_for(file, FileDecision.HTML)), file))

    if by_kind.get(FileDecision.OFFICE) and not missing_tool(
        FileDecision.OFFICE, "soffice"
    ):
        converts.extend(
            [
                (str(target), file)
                for file in by_kind[FileDecision.OFFICE]
                if (target := cached(file, FileDecision.OFFICE)) is not None
            ]
        )
        pending = [
            (file, str(target_for(file, FileDecision.OFFICE)))
            for file in by_kind[FileDecision.OFFICE]
            if cached(file, FileDecision.OFFICE) is None
        ]
        if pending:
            conversion_errors.extend(office_batch_to_pdf(pending))
        converts.extend(
            (output, file) for file, output in pending if Path(output).is_file()
        )

    if by_kind.get(FileDecision.EPUB) and not missing_tool(
        FileDecision.EPUB, "ebook-convert"
    ):
        pending = [
            (file, str(target_for(file, FileDecision.EPUB)))
            for file in by_kind[FileDecision.EPUB]
            if cached(file, FileDecision.EPUB) is None
        ]
        converts.extend(
            (str(target), file)
            for file in by_kind[FileDecision.EPUB]
            if (target := cached(file, FileDecision.EPUB)) is not None
        )
        if pending:
            conversion_errors.extend(epubs_to_pdf(pending))

        converts.extend(
            (output, file) for file, output in pending if Path(output).is_file()
        )

    return Conversions(converts=converts, errors=conversion_errors)


class ConversionData(NamedTuple):
    """Result of `convert`: parse-ready files plus failure buckets."""

    converts: list[tuple[str, str]]  # (parse-ready file, source file)
    errors: list[str]
    unsupported: list[str]


def convert(files: list[str]) -> ConversionData:
    """Classify and pre-convert `files` to parse-ready PDFs/images."""
    kinds = {file: file_classify(file) for file in files}
    supported = [file for file in files if kinds[file] != FileDecision.UNSUPPORTED]
    unsupported = [file for file in files if kinds[file] == FileDecision.UNSUPPORTED]

    # Text-like files go straight to their `.md` mirror (parses cache only).
    conversion_errors: list[str] = []
    for file in supported:
        if kinds[file] != FileDecision.TXT:
            continue
        if not config.overwrite_parses and get_mirror_parse_file(file).is_file():
            continue
        try:
            _copy_text(file)
        except Exception as e:
            conversion_errors.append(f"{file}: {e}")

    converts, _convert_errors = _convert(
        [file for file in supported if kinds[file] != FileDecision.TXT], kinds
    )
    conversion_errors.extend(_convert_errors)

    return ConversionData(
        converts=converts, errors=conversion_errors, unsupported=unsupported
    )
