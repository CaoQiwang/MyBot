"""arXiv tool: search papers on arXiv.org."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

import httpx

from mybot.agent.tools.base import Tool

_ARXIV_API = "https://export.arxiv.org/api/query"
_USER_AGENT = "mybot/1.0"
_NS = {"atom": "http://www.w3.org/2005/Atom"}

_SORT_BY = {
    "relevance": "relevance",
    "date": "submittedDate",
    "updated": "lastUpdatedDate",
}


class ArxivTool(Tool):
    """Search academic papers on arXiv.org."""

    def __init__(self, proxy: str | None = None, max_results: int = 5):
        self.proxy = proxy
        self._max_results = max_results

    @property
    def name(self) -> str:
        return "arxiv"

    @property
    def description(self) -> str:
        return (
            "Search arXiv.org for academic papers. Supports keyword queries with "
            "optional category filter (e.g. 'cs.AI', 'cs.LG', 'stat.ML', 'physics') "
            "and sort order. Returns title, authors, year, arXiv ID, URL, and abstract."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Keywords, title, author, or arXiv ID to search for.",
                },
                "category": {
                    "type": "string",
                    "description": (
                        "Optional arXiv category to restrict the search, "
                        "e.g. 'cs.AI', 'cs.LG', 'stat.ML', 'quant-ph'. "
                        "Leave empty to search across all categories."
                    ),
                },
                "sort_by": {
                    "type": "string",
                    "enum": ["relevance", "date", "updated"],
                    "description": (
                        "'relevance' (default) – most relevant first; "
                        "'date' – newest submission first; "
                        "'updated' – most recently updated first."
                    ),
                    "default": "relevance",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Number of results to return (1-20, default 5).",
                    "minimum": 1,
                    "maximum": 20,
                },
            },
            "required": ["query"],
        }

    async def execute(
        self,
        query: str,
        category: str | None = None,
        sort_by: str = "relevance",
        max_results: int | None = None,
        **kwargs: Any,
    ) -> str:
        n = min(max(max_results or self._max_results, 1), 20)
        sort_key = _SORT_BY.get(sort_by.strip().lower(), "relevance")

        search_query = f"all:{query}"
        if category and category.strip():
            search_query = f"cat:{category.strip()} AND all:{query}"

        params = {
            "search_query": search_query,
            "start": 0,
            "max_results": n,
            "sortBy": sort_key,
            "sortOrder": "descending",
        }
        try:
            async with httpx.AsyncClient(proxy=self.proxy, timeout=15.0) as client:
                r = await client.get(
                    _ARXIV_API,
                    params=params,
                    headers={"User-Agent": _USER_AGENT},
                )
                r.raise_for_status()
            return _parse_response(query, r.text, n)
        except Exception as e:
            return f"arXiv search error: {e}"


def _parse_response(query: str, xml_text: str, n: int) -> str:
    root = ET.fromstring(xml_text)
    entries = root.findall("atom:entry", _NS)
    if not entries:
        return f"No arXiv results found for: {query}"

    lines = [f"arXiv results for: {query}\n"]
    for i, entry in enumerate(entries[:n], 1):
        title = (entry.findtext("atom:title", "", _NS) or "").strip().replace("\n", " ")
        abstract = (entry.findtext("atom:summary", "", _NS) or "").strip().replace("\n", " ")
        if len(abstract) > 300:
            abstract = abstract[:300] + "…"

        authors = [
            a.findtext("atom:name", "", _NS)
            for a in entry.findall("atom:author", _NS)
        ]
        author_str = ", ".join(authors[:3])
        if len(authors) > 3:
            author_str += " et al."

        published = entry.findtext("atom:published", "", _NS) or ""
        year = published[:4] if published else ""

        arxiv_id = ""
        url = ""
        raw_id = entry.findtext("atom:id", "", _NS) or ""
        if raw_id:
            arxiv_id = raw_id.rsplit("/", 1)[-1]
            url = raw_id if raw_id.startswith("http") else f"https://arxiv.org/abs/{arxiv_id}"

        for lnk in entry.findall("atom:link", _NS):
            if lnk.get("type") == "text/html":
                url = lnk.get("href", url)
                break

        lines.append(f"{i}. [{arxiv_id}] {title} ({year})")
        lines.append(f"   Authors: {author_str}")
        lines.append(f"   URL: {url}")
        lines.append(f"   Abstract: {abstract}")
    return "\n".join(lines)
