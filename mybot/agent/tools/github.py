"""GitHub repository tool: fetch repo metadata, README, file tree, and file content."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
from typing import Any
from urllib.parse import urlparse

import httpx

from mybot.agent.tools.base import Tool

logger = logging.getLogger(__name__)

_API_BASE = "https://api.github.com"
_RAW_BASE = "https://raw.githubusercontent.com"
_USER_AGENT = "mybot-github-tool/1.0"


def _parse_repo(repo: str) -> tuple[str, str] | None:
    """Parse owner/name from a GitHub URL or 'owner/name' string.

    Accepts:
      - https://github.com/owner/name
      - https://github.com/owner/name/...
      - github.com/owner/name
      - owner/name
    """
    repo = repo.strip().rstrip("/")

    # Full URL
    if "github.com" in repo:
        parsed = urlparse(repo if repo.startswith("http") else f"https://{repo}")
        parts = [p for p in parsed.path.strip("/").split("/") if p]
        if len(parts) >= 2:
            return parts[0], parts[1]
        return None

    # owner/name
    match = re.match(r"^([A-Za-z0-9_.\-]+)/([A-Za-z0-9_.\-]+)$", repo)
    if match:
        return match.group(1), match.group(2)

    return None


def _build_headers(token: str | None = None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": _USER_AGENT,
    }
    tok = token or os.environ.get("GITHUB_TOKEN", "")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    return headers


class GitHubRepoTool(Tool):
    """Interact with GitHub repositories: metadata, README, tree, and file content."""

    def __init__(self, token: str | None = None, proxy: str | None = None):
        self._token = token
        self._proxy = proxy

    @property
    def name(self) -> str:
        return "github_repo"

    @property
    def description(self) -> str:
        return (
            "Fetch GitHub repository info. Actions: "
            "'info' (metadata), 'readme' (README content), "
            "'tree' (file tree), 'file' (single file content)."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "repo": {
                    "type": "string",
                    "description": "Repository in 'owner/name' format or a GitHub URL.",
                },
                "action": {
                    "type": "string",
                    "enum": ["info", "readme", "tree", "file"],
                    "description": "Action to perform. Default: 'info'.",
                },
                "path": {
                    "type": "string",
                    "description": "File path for 'file' action, or subdirectory for 'tree' action.",
                },
                "ref": {
                    "type": "string",
                    "description": "Branch or tag name. Defaults to the repo's default branch.",
                },
            },
            "required": ["repo"],
        }

    async def execute(
        self,
        repo: str,
        action: str = "info",
        path: str = "",
        ref: str = "",
        **kwargs: Any,
    ) -> str:
        parsed = _parse_repo(repo)
        if not parsed:
            return json.dumps({"error": f"Cannot parse repo: '{repo}'. Use 'owner/name' or a GitHub URL."}, ensure_ascii=False)

        owner, name = parsed
        headers = _build_headers(self._token)

        try:
            if action == "info":
                return await self._get_info(owner, name, headers)
            elif action == "readme":
                return await self._get_readme(owner, name, ref, headers)
            elif action == "tree":
                return await self._get_tree(owner, name, ref, path, headers)
            elif action == "file":
                if not path:
                    return json.dumps({"error": "'file' action requires a 'path' parameter."}, ensure_ascii=False)
                return await self._get_file(owner, name, ref, path, headers)
            else:
                return json.dumps({"error": f"Unknown action: '{action}'. Use info/readme/tree/file."}, ensure_ascii=False)
        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            if status == 404:
                msg = f"Not found: {owner}/{name}" + (f" path={path}" if path else "")
            elif status == 403:
                msg = "Rate limited or forbidden. Set GITHUB_TOKEN env var for higher limits."
            else:
                msg = f"HTTP {status}: {e}"
            return json.dumps({"error": msg}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    async def _api_get(self, url: str, headers: dict[str, str], params: dict | None = None) -> httpx.Response:
        async with httpx.AsyncClient(proxy=self._proxy, timeout=30.0) as client:
            r = await client.get(url, headers=headers, params=params)
            r.raise_for_status()
            return r

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    async def _get_info(self, owner: str, name: str, headers: dict[str, str]) -> str:
        """Fetch repository metadata."""
        r = await self._api_get(f"{_API_BASE}/repos/{owner}/{name}", headers)
        data = r.json()
        info = {
            "full_name": data.get("full_name"),
            "description": data.get("description"),
            "language": data.get("language"),
            "stars": data.get("stargazers_count"),
            "forks": data.get("forks_count"),
            "open_issues": data.get("open_issues_count"),
            "default_branch": data.get("default_branch"),
            "topics": data.get("topics", []),
            "license": (data.get("license") or {}).get("spdx_id"),
            "created_at": data.get("created_at"),
            "updated_at": data.get("updated_at"),
            "html_url": data.get("html_url"),
        }
        return json.dumps(info, ensure_ascii=False, indent=2)

    async def _get_readme(self, owner: str, name: str, ref: str, headers: dict[str, str]) -> str:
        """Fetch and decode the repository README."""
        url = f"{_API_BASE}/repos/{owner}/{name}/readme"
        params = {"ref": ref} if ref else None
        r = await self._api_get(url, headers, params=params)
        data = r.json()

        content_b64 = data.get("content", "")
        encoding = data.get("encoding", "base64")
        if encoding == "base64" and content_b64:
            try:
                text = base64.b64decode(content_b64).decode("utf-8")
            except Exception:
                text = content_b64
        else:
            text = content_b64

        # Truncate very large READMEs
        max_chars = 80000
        truncated = len(text) > max_chars
        if truncated:
            text = text[:max_chars] + "\n\n... [truncated]"

        result = {
            "name": data.get("name"),
            "path": data.get("path"),
            "size": data.get("size"),
            "truncated": truncated,
            "content": text,
        }
        return json.dumps(result, ensure_ascii=False)

    async def _get_tree(self, owner: str, name: str, ref: str, path: str, headers: dict[str, str]) -> str:
        """Fetch the repository file tree."""
        # If no ref, get default branch first
        if not ref:
            info_r = await self._api_get(f"{_API_BASE}/repos/{owner}/{name}", headers)
            ref = info_r.json().get("default_branch", "main")

        url = f"{_API_BASE}/repos/{owner}/{name}/git/trees/{ref}"
        params: dict[str, Any] = {"recursive": "1"}
        r = await self._api_get(url, headers, params=params)
        data = r.json()

        tree = data.get("tree", [])
        is_truncated = data.get("truncated", False)

        # Filter by subdirectory if given
        if path:
            prefix = path.strip("/") + "/"
            tree = [item for item in tree if item.get("path", "").startswith(prefix)]

        # Format output
        lines = []
        for item in tree:
            item_path = item.get("path", "")
            item_type = item.get("type", "")  # blob or tree
            size = item.get("size")
            marker = "📁" if item_type == "tree" else "📄"
            size_str = f" ({size} bytes)" if size and item_type == "blob" else ""
            lines.append(f"{marker} {item_path}{size_str}")

        # Cap output
        max_items = 500
        total = len(lines)
        if total > max_items:
            lines = lines[:max_items]
            lines.append(f"\n... and {total - max_items} more items")

        result = {
            "repo": f"{owner}/{name}",
            "ref": ref,
            "total_items": total,
            "truncated": is_truncated or total > max_items,
            "tree": "\n".join(lines),
        }
        return json.dumps(result, ensure_ascii=False)

    async def _get_file(self, owner: str, name: str, ref: str, path: str, headers: dict[str, str]) -> str:
        """Fetch a single file's content."""
        url = f"{_API_BASE}/repos/{owner}/{name}/contents/{path.lstrip('/')}"
        params = {"ref": ref} if ref else None
        r = await self._api_get(url, headers, params=params)
        data = r.json()

        # Could be a directory listing
        if isinstance(data, list):
            entries = [{"name": e.get("name"), "type": e.get("type"), "size": e.get("size")} for e in data]
            return json.dumps({"type": "directory", "path": path, "entries": entries}, ensure_ascii=False, indent=2)

        content_b64 = data.get("content", "")
        encoding = data.get("encoding", "base64")
        if encoding == "base64" and content_b64:
            try:
                text = base64.b64decode(content_b64).decode("utf-8")
            except Exception:
                text = "[binary or decode error]"
        else:
            text = content_b64

        max_chars = 100000
        truncated = len(text) > max_chars
        if truncated:
            text = text[:max_chars] + "\n\n... [truncated]"

        result = {
            "name": data.get("name"),
            "path": data.get("path"),
            "size": data.get("size"),
            "truncated": truncated,
            "content": text,
        }
        return json.dumps(result, ensure_ascii=False)
