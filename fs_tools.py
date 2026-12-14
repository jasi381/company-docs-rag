"""File system tools (from Milestone 1), extended to keep document structure.

PDF and DOCX files are returned as Markdown, so headings and tables survive extraction
and the chunker can split on them.

Each function returns plain JSON-serialisable data (dicts / lists) so the
result can be handed straight back to an LLM as a tool result.

Supported document types for reading/searching: .pdf, .docx, .txt (and .md).
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from pathlib import Path

TEXT_EXTENSIONS = {".txt", ".md"}
SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | {".pdf", ".docx"}
CONTEXT_CHARS = 80  # characters of surrounding text returned on each side of a search hit


def _metadata(path: Path) -> dict:
    stat = path.stat()
    return {
        "name": path.name,
        "path": str(path),
        "extension": path.suffix.lower(),
        "size_bytes": stat.st_size,
        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
    }


def _table_to_markdown(rows: list[list[str | None]]) -> str:
    cells = [[" ".join((c or "").split()) for c in row] for row in rows]
    lines = ["| " + " | ".join(row) + " |" for row in cells]
    lines.insert(1, "|" + " --- |" * len(cells[0]))
    return "\n".join(lines)


def _pdf_to_markdown(path: Path) -> tuple[str, int]:
    """PDFs carry no heading markup, so headings are recovered from font size."""
    import pdfplumber

    blocks: list[tuple[float | None, str]] = []  # (font size, text); size None = table
    sizes: Counter = Counter()
    with pdfplumber.open(path) as pdf:
        page_count = len(pdf.pages)
        for page in pdf.pages:
            tables = page.find_tables()
            prose = page
            for table in tables:
                prose = prose.outside_bbox(table.bbox)
            items = [(t.bbox[1], None, _table_to_markdown(t.extract())) for t in tables]
            for line in prose.extract_text_lines():
                size = round(line["chars"][0]["size"], 1)
                sizes[size] += len(line["text"])
                items.append((line["top"], size, line["text"].strip()))
            blocks += [(size, text) for _, size, text in sorted(items, key=lambda i: i[0])]

    body = sizes.most_common(1)[0][0] if sizes else 0
    heading_level = {s: i + 1 for i, s in enumerate(sorted((s for s in sizes if s > body), reverse=True))}
    out = []
    for size, text in blocks:
        if size is None:
            out.append(f"\n{text}\n")
        elif size in heading_level:
            out.append(f"\n{'#' * heading_level[size]} {text}\n")
        else:
            out.append(text)
    return "\n".join(out), page_count


def _docx_to_markdown(path: Path) -> tuple[str, int]:
    from docx import Document
    from docx.table import Table

    doc = Document(path)
    out = []
    for block in doc.iter_inner_content():  # paragraphs and tables in document order
        if isinstance(block, Table):
            out.append(_table_to_markdown([[c.text for c in row.cells] for row in block.rows]))
            continue
        style = block.style.name if block.style else ""
        if style == "Title":
            out.append(f"# {block.text}")
        elif style.startswith("Heading "):
            out.append(f"{'#' * int(style.split()[-1])} {block.text}")
        elif style.startswith("List"):
            out.append(f"- {block.text}")
        else:
            out.append(block.text)
    return "\n\n".join(out), len(doc.paragraphs)


def _extract_text(path: Path) -> tuple[str, dict]:
    """Return (markdown_text, extra_metadata) for a supported file. Raises on failure."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        text, pages = _pdf_to_markdown(path)
        return text, {"pages": pages}
    if ext == ".docx":
        text, paragraphs = _docx_to_markdown(path)
        return text, {"paragraphs": paragraphs}
    if ext in TEXT_EXTENSIONS:
        return path.read_text(encoding="utf-8", errors="replace"), {}
    raise ValueError(
        f"Unsupported file type '{ext}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
    )


def read_file(filepath: str) -> dict:
    """Read a document (PDF, DOCX, TXT or MD) and extract its text as Markdown.

    Args:
        filepath: Path to the file.

    Returns:
        On success: {"success": True, "content": str, "metadata": {...}}
        On failure: {"success": False, "filepath": str, "error": str}
    """
    path = Path(filepath)
    try:
        if not path.exists():
            raise FileNotFoundError(f"File not found: {filepath}")
        if not path.is_file():
            raise IsADirectoryError(f"Not a file: {filepath}")
        text, extra = _extract_text(path)
        metadata = _metadata(path) | extra
        metadata["word_count"] = len(text.split())
        metadata["char_count"] = len(text)
        return {"success": True, "content": text, "metadata": metadata}
    except Exception as exc:  # graceful: corrupt PDFs, permissions, bad encodings, ...
        return {"success": False, "filepath": filepath, "error": f"{type(exc).__name__}: {exc}"}


def list_files(directory: str, extension: str | None = None) -> list:
    """List files in a directory (non-recursive), optionally filtered by extension.

    Args:
        directory: Directory to list.
        extension: Optional filter such as ".pdf" or "pdf" (case-insensitive).

    Returns:
        A list of {"name", "path", "extension", "size_bytes", "modified"} dicts,
        sorted by name.

    Raises:
        FileNotFoundError / NotADirectoryError if `directory` is not a directory.
    """
    path = Path(directory)
    if not path.exists():
        raise FileNotFoundError(f"Directory not found: {directory}")
    if not path.is_dir():
        raise NotADirectoryError(f"Not a directory: {directory}")

    wanted = None
    if extension:
        wanted = extension.lower() if extension.startswith(".") else f".{extension.lower()}"

    return [
        _metadata(p)
        for p in sorted(path.iterdir(), key=lambda p: p.name.lower())
        if p.is_file() and not p.name.startswith(".") and (wanted is None or p.suffix.lower() == wanted)
    ]


def write_file(filepath: str, content: str) -> dict:
    """Write text content to a file, creating parent directories if needed.

    Overwrites the file if it already exists.

    Returns:
        On success: {"success": True, "filepath": str, "bytes_written": int, "created": bool}
        On failure: {"success": False, "filepath": str, "error": str}
    """
    path = Path(filepath)
    try:
        existed = path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = content.encode("utf-8")
        path.write_bytes(data)
        return {
            "success": True,
            "filepath": str(path),
            "bytes_written": len(data),
            "created": not existed,
        }
    except Exception as exc:
        return {"success": False, "filepath": filepath, "error": f"{type(exc).__name__}: {exc}"}


def search_in_file(filepath: str, keyword: str) -> dict:
    """Case-insensitive keyword search inside a file, with surrounding context.

    Returns:
        On success: {"success": True, "filepath", "keyword", "match_count",
                     "matches": [{"line": int, "position": int, "context": str}, ...]}
        On failure: {"success": False, "filepath": str, "error": str}
    """
    if not keyword or not keyword.strip():
        return {"success": False, "filepath": filepath, "error": "Keyword must not be empty"}

    result = read_file(filepath)
    if not result["success"]:
        return result
    text = result["content"]

    matches = []
    for m in re.finditer(re.escape(keyword), text, flags=re.IGNORECASE):
        start, end = max(0, m.start() - CONTEXT_CHARS), min(len(text), m.end() + CONTEXT_CHARS)
        context = " ".join(text[start:end].split())  # collapse newlines/whitespace
        matches.append({
            "line": text.count("\n", 0, m.start()) + 1,
            "position": m.start(),
            "context": ("..." if start > 0 else "") + context + ("..." if end < len(text) else ""),
        })

    return {
        "success": True,
        "filepath": filepath,
        "keyword": keyword,
        "match_count": len(matches),
        "matches": matches,
    }
