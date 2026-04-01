"""PDF reader tool: extract text and metadata from PDF files using PyMuPDF."""

from __future__ import annotations

import os
from typing import Any

import pymupdf

from mybot.agent.tools.base import Tool


class PDFReaderTool(Tool):
    """Extract text and metadata from PDF files."""

    def __init__(self, workspace: str | None = None):
        self.workspace = workspace

    @property
    def name(self) -> str:
        return "pdf_reader"

    @property
    def description(self) -> str:
        return (
            "Extract text content and metadata from a PDF file. "
            "Supports reading the full document or a specific page range. "
            "Returns extracted text along with basic metadata (title, author, page count, etc.)."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the PDF file (absolute or relative to workspace).",
                },
                "start_page": {
                    "type": "integer",
                    "description": (
                        "1-indexed start page number. Defaults to 1 (first page). "
                        "Use together with end_page to read a specific range."
                    ),
                },
                "end_page": {
                    "type": "integer",
                    "description": (
                        "1-indexed end page number (inclusive). "
                        "Defaults to the last page of the document."
                    ),
                },
                "metadata_only": {
                    "type": "boolean",
                    "description": "If true, return only document metadata without text content.",
                    "default": False,
                },
            },
            "required": ["path"],
        }

    def _resolve_path(self, path: str) -> str:
        """Resolve a path, optionally relative to the workspace."""
        if os.path.isabs(path):
            return path
        if self.workspace:
            return os.path.join(self.workspace, path)
        return os.path.abspath(path)

    async def execute(
        self,
        path: str,
        start_page: int | None = None,
        end_page: int | None = None,
        metadata_only: bool = False,
        **kwargs: Any,
    ) -> str:
        resolved = self._resolve_path(path)

        if not os.path.isfile(resolved):
            return f"Error: file not found – {resolved}"

        try:
            doc = pymupdf.open(resolved)
        except Exception as e:
            return f"Error opening PDF: {e}"

        try:
            total_pages = len(doc)

            # --- metadata ---
            meta = doc.metadata or {}
            meta_lines = [
                f"File: {os.path.basename(resolved)}",
                f"Pages: {total_pages}",
            ]
            for key in ("title", "author", "subject", "keywords", "creator", "producer"):
                value = meta.get(key)
                if value:
                    meta_lines.append(f"{key.capitalize()}: {value}")

            if metadata_only:
                doc.close()
                return "\n".join(meta_lines)

            # --- page range ---
            start = max((start_page or 1) - 1, 0)
            end = min((end_page or total_pages) - 1, total_pages - 1)

            if start > end:
                doc.close()
                return f"Error: start_page ({start + 1}) is greater than end_page ({end + 1})."

            meta_lines.append(f"Reading pages: {start + 1}–{end + 1}")

            # --- extract text ---
            text_parts: list[str] = []
            for page_num in range(start, end + 1):
                page = doc[page_num]
                text = page.get_text("text")
                text_parts.append(f"--- Page {page_num + 1} ---\n{text.strip()}")

            doc.close()

            content = "\n\n".join(text_parts)
            # Truncate if excessively long to stay within reasonable output size
            max_chars = 30_000
            if len(content) > max_chars:
                content = content[:max_chars] + "\n\n… [truncated, use page range to read more]"

            return "\n".join(meta_lines) + "\n\n" + content

        except Exception as e:
            doc.close()
            return f"Error reading PDF: {e}"
