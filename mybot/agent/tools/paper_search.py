"""Paper search tool: search academic papers via arXiv or Semantic Scholar."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

import httpx

from mybot.agent.tools.base import Tool

_SS_FIELDS = "title,abstract,authors,year,externalIds,openAccessPdf,url"
_USER_AGENT = "mybot/1.0"


class PaperSearchTool(Tool):
    """Search academic papers using arXiv or Semantic Scholar."""

    def __init__(self, proxy: str | None = None, max_results: int = 5):
        self.proxy = proxy
        self._max_results = max_results

    @property
    def name(self) -> str:
        return "paper_search"

    @property
    def description(self) -> str:
        return (
            "Search academic papers. source='arxiv' queries arXiv.org; "
            "source='semantic_scholar' queries the Semantic Scholar API. "
            "Returns title, authors, year, abstract snippet, and URL for each paper."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query (keywords, title, author, etc.)",
                },
                "source": {
                    "type": "string",
                    "enum": ["arxiv", "semantic_scholar"],
                    "description": "Which database to search ('arxiv' or 'semantic_scholar')",
                    "default": "arxiv",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Number of results to return (1-20)",
                    "minimum": 1,
                    "maximum": 20,
                },
            },
            "required": ["query"],
        }

    async def execute(
        self,
        query: str,
        source: str = "arxiv",
        max_results: int | None = None,
        **kwargs: Any,
    ) -> str:
        n = min(max(max_results or self._max_results, 1), 20)
        src = source.strip().lower()
        if src == "arxiv":
            return await self._search_arxiv(query, n)
        elif src == "semantic_scholar":
            return await self._search_semantic_scholar(query, n)
        else:
            return f"Error: unknown source '{source}'. Use 'arxiv' or 'semantic_scholar'."

    # ------------------------------------------------------------------ arXiv

    async def _search_arxiv(self, query: str, n: int) -> str:
        params = {
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": n,
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
        try:
            async with httpx.AsyncClient(proxy=self.proxy, timeout=15.0) as client:
                r = await client.get(
                    "https://export.arxiv.org/api/query",
                    params=params,
                    headers={"User-Agent": _USER_AGENT},
                )
                r.raise_for_status()
            return self._parse_arxiv(query, r.text, n)
        except Exception as e:
            return f"arXiv search error: {e}"

    def _parse_arxiv(self, query: str, xml_text: str, n: int) -> str:
        ns = {
            "atom": "http://www.w3.org/2005/Atom",
        }
        root = ET.fromstring(xml_text)
        entries = root.findall("atom:entry", ns)
        if not entries:
            return f"No arXiv results for: {query}"

        lines = [f"arXiv results for: {query}\n"]
        for i, entry in enumerate(entries[:n], 1):
            title = (entry.findtext("atom:title", "", ns) or "").strip().replace("\n", " ")
            abstract = (entry.findtext("atom:summary", "", ns) or "").strip().replace("\n", " ")
            if len(abstract) > 300:
                abstract = abstract[:300] + "…"
            authors = [
                a.findtext("atom:name", "", ns)
                for a in entry.findall("atom:author", ns)
            ]
            author_str = ", ".join(authors[:3])
            if len(authors) > 3:
                author_str += " et al."
            year_raw = entry.findtext("atom:published", "", ns) or ""
            year = year_raw[:4] if year_raw else ""
            link = ""
            for lnk in entry.findall("atom:link", ns):
                if lnk.get("type") == "text/html":
                    link = lnk.get("href", "")
                    break
            if not link:
                link = entry.findtext("atom:id", "", ns) or ""

            lines.append(f"{i}. {title} ({year})")
            lines.append(f"   Authors: {author_str}")
            lines.append(f"   URL: {link}")
            lines.append(f"   Abstract: {abstract}")
        return "\n".join(lines)

    # -------------------------------------------------------- Semantic Scholar

    async def _search_semantic_scholar(self, query: str, n: int) -> str:
        params = {"query": query, "limit": n, "fields": _SS_FIELDS}
        try:
            async with httpx.AsyncClient(proxy=self.proxy, timeout=15.0) as client:
                r = await client.get(
                    "https://api.semanticscholar.org/graph/v1/paper/search",
                    params=params,
                    headers={"User-Agent": _USER_AGENT},
                )
                r.raise_for_status()
            return self._parse_semantic_scholar(query, r.json(), n)
        except Exception as e:
            return f"Semantic Scholar search error: {e}"

    def _parse_semantic_scholar(self, query: str, data: dict, n: int) -> str:
        papers = data.get("data", [])
        if not papers:
            return f"No Semantic Scholar results for: {query}"

        lines = [f"Semantic Scholar results for: {query}\n"]
        for i, paper in enumerate(papers[:n], 1):
            title = paper.get("title", "") or ""
            year = str(paper.get("year")) if paper.get("year") else ""
            authors = [a.get("name", "") for a in (paper.get("authors") or [])]
            author_str = ", ".join(authors[:3])
            if len(authors) > 3:
                author_str += " et al."
            abstract = (paper.get("abstract") or "").replace("\n", " ")
            if len(abstract) > 300:
                abstract = abstract[:300] + "…"
            pdf_info = paper.get("openAccessPdf") or {}
            link = pdf_info.get("url") or paper.get("url") or ""
            if not link:
                ext = paper.get("externalIds") or {}
                arxiv_id = ext.get("ArXiv")
                if arxiv_id:
                    link = f"https://arxiv.org/abs/{arxiv_id}"

            lines.append(f"{i}. {title} ({year})")
            lines.append(f"   Authors: {author_str}")
            lines.append(f"   URL: {link}")
            if abstract:
                lines.append(f"   Abstract: {abstract}")
        return "\n".join(lines)
