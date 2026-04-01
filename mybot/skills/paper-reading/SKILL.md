---
name: paper-reading
description: "Search, download, and read academic papers from arXiv. Analyze PDF content to answer user questions about research papers."
metadata: {"nanobot":{"emoji":"📄","requires":{"bins":["curl"],"tools":["arxiv","exec","pdf_reader","list_dir"]}}}
---

# Paper Reading

Read and analyze academic papers. Follow the steps below **in order**.

## 1. Check Local Papers

Before searching or downloading, check if the paper already exists locally:

```tool
list_dir(path="papers")
```

If a matching PDF is found, skip directly to **Step 4 (Read & Analyze)**.

## 2. Search on arXiv

If the paper is not available locally, use the `arxiv` tool to find it:

```tool
arxiv(query="<user query or paper title>", max_results=5)
```

- If the user provides an arXiv ID (e.g. `2301.00234`), search with that ID directly.
- If the user provides a paper title or topic, use keywords to search.
- Present the search results to help the user confirm which paper to read.
- Note the arXiv ID (e.g. `2301.00234`) from the result — you will need it for downloading.

## 3. Download the PDF

Create the local papers directory and download the PDF using `exec`:

```tool
exec(command="mkdir -p papers && curl -L -o papers/<arxiv_id>.pdf https://arxiv.org/pdf/<arxiv_id>.pdf", timeout=120)
```

On Windows, use:
```tool
exec(command="if not exist papers mkdir papers && curl -L -o papers/<arxiv_id>.pdf https://arxiv.org/pdf/<arxiv_id>.pdf", timeout=120)
```

Replace `<arxiv_id>` with the actual arXiv ID (e.g. `2301.00234`). The `-L` flag follows redirects.

After downloading, verify the file exists:
```tool
list_dir(path="papers")
```

## 4. Read & Analyze the PDF

Use the `pdf_reader` tool to extract text from the downloaded PDF:

```tool
pdf_reader(path="papers/<arxiv_id>.pdf")
```

If the paper is long (many pages), read it in sections:

- **Metadata overview**: `pdf_reader(path="papers/<arxiv_id>.pdf", metadata_only=true)`
- **First pages (abstract, intro)**: `pdf_reader(path="papers/<arxiv_id>.pdf", start_page=1, end_page=5)`
- **Specific sections**: use appropriate page ranges based on the paper structure

## 5. Answer the User's Question

Based on the extracted content:

- **Summarize**: Provide a structured summary covering motivation, method, experiments, and conclusions.
- **Explain**: Break down complex concepts, formulas, or algorithms in plain language.
- **Compare**: If asked, compare with other papers or methods.
- **Critique**: Offer strengths, weaknesses, and potential improvements if requested.
- **Translate**: If the user speaks a different language than the paper, translate key findings.

Always cite specific sections or page numbers when referencing paper content.

## Tips

- arXiv PDF URL pattern: `https://arxiv.org/pdf/<id>.pdf` (e.g. `https://arxiv.org/pdf/2301.00234.pdf`)
- arXiv abstract URL pattern: `https://arxiv.org/abs/<id>`
- If `curl` download fails, try the `web_fetch` tool as a fallback to get the abstract page.
- For very long papers, read the abstract and conclusion first, then dive into specific sections the user asks about.
- Papers directory is relative to the workspace root.
