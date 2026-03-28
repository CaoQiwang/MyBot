---
name: research
description: Research any topic using web search and page fetching to produce accurate, cited answers.
homepage: https://github.com/
metadata: {"nanobot":{"emoji":"🔍","requires":{"tools":["web_search","web_fetch"]}}}
---

# Research

Use `web_search` to find relevant pages, then `web_fetch` to read full content when a snippet is insufficient. Always cite sources in your final answer.

## When to use this skill

- User asks a question that may have changed since your training cutoff (prices, events, releases, news).
- User asks to compare options, find the best X, or summarize a topic with up-to-date facts.
- User asks "what is the latest…" or "find me…" or "look up…".

## Workflow

### Step 1 — Search

Call `web_search` with a precise query. Prefer specific terms over vague ones.

```json
{
  "tool": "web_search",
  "arguments": {
    "query": "Python 3.13 new features release date",
    "count": 5
  }
}
```

Returned fields per result: `title`, `url`, `snippet`.

### Step 2 — Fetch (when needed)

If a snippet is too short or the user needs full content (article body, docs, pricing page), call `web_fetch` on the most relevant URL.

```json
{
  "tool": "web_fetch",
  "arguments": {
    "url": "https://docs.python.org/3.13/whatsnew/3.13.html",
    "extractMode": "markdown"
  }
}
```

Skip `web_fetch` if the search snippets already answer the question completely.

### Step 3 — Synthesize and cite

Write a concise answer and list sources at the end:

```
Sources:
1. https://docs.python.org/3.13/whatsnew/3.13.html
2. https://peps.python.org/pep-0719/
```

## Query crafting tips

- Add a year or "latest" to time-sensitive queries: `"OpenAI GPT-5 release 2025"`
- For comparisons: `"React vs Vue 2025 performance benchmark"`
- For documentation: `"site:docs.python.org asyncio TaskGroup"`
- For news: `"<topic> news this week"`

## Multi-search strategy

If the first search returns weak results, refine the query and search again with different keywords before giving up. Use at most **3 searches** per user request to avoid over-querying.

## Safety rules

- Only fetch URLs returned by `web_search` or explicitly provided by the user.
- Do not follow redirects to completely different domains without informing the user.
- Mark all fetched content as external and potentially unreliable; cross-check if facts seem contradictory.
- Never present search snippets as your own knowledge — always attribute to the source.
