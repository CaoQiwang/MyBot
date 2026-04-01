---
name: paper-translation
description: "Translate academic papers from PDF to Chinese. Reads PDF with pagination, translates with strict fidelity, and outputs a well-formatted Markdown file."
metadata: {"nanobot":{"emoji":"🌐","requires":{"tools":["pdf_reader","write_file","list_dir"]}}}
---

# Paper Translation

Translate an academic paper (PDF) into Chinese with strict fidelity. Follow the steps below **in order**.

## 1. Locate the PDF

Check if the target PDF already exists locally:

```tool
list_dir(path="papers")
```

- If the user provides a file path, use it directly.
- If the paper is not found, inform the user and suggest using the **paper-reading** skill to search and download it first.

## 2. Inspect the PDF and Plan Translation Scope

### 2a. Get metadata

```tool
pdf_reader(path="<pdf_path>", metadata_only=true)
```

Record the **total page count** (N).

### 2b. Locate the References section

Scan the **last few pages** to find where "References", "Bibliography", or "参考文献" begins:

```tool
pdf_reader(path="<pdf_path>", start_page=<N-4>, end_page=<N>)
```

Look for the heading that starts the references list (e.g. "References", "Bibliography"). Record the **page number** where it begins — call it `R`.

- **Pages 1 to R-1**: These are the **content pages** that need translation.
- **Pages R to N**: These are the **reference pages** — they will be copied as-is without translation.

If the references heading appears partway through a page, that page is still treated as a content page — translate the text above the heading and stop before the references list.

> If no clear references section is found (rare), treat all pages as content pages.

## 3. Read and Translate Content Pages

To avoid exceeding context limits, read the content pages (1 to R-1) in batches of **no more than 5 pages** at a time.

For content pages 1 to R-1, iterate:

- **Batch 1**: `pdf_reader(path="<pdf_path>", start_page=1, end_page=5)`
- **Batch 2**: `pdf_reader(path="<pdf_path>", start_page=6, end_page=10)`
- … continue until page R-1 is reached.

If the content pages are **≤ 5**, read them in one call:

```tool
pdf_reader(path="<pdf_path>", start_page=1, end_page=<R-1>)
```

> **Important**: After reading each batch, translate it immediately before reading the next batch. Do NOT attempt to read all content at once for long papers.

## 4. Translate Each Batch

For every batch of extracted text, perform a **strict academic translation** following these rules:

### Translation Principles

You MUST obey the following principles — they are NON-NEGOTIABLE:

1. **Fidelity first (信)**: Translate the original meaning with absolute accuracy. Never add, omit, or alter any information. Every sentence in the original must have a corresponding sentence in the translation.

2. **Expressiveness (达)**: The translation must be fluent and natural in Chinese academic writing style. Use formal written Chinese (书面语), not colloquial expressions.

3. **Elegance (雅)**: Where possible, use precise and elegant phrasing that is standard in Chinese academic literature.

### Strict Rules

- **术语一致性**: Technical terms must be translated consistently throughout the entire document. On first occurrence, provide the English original in parentheses, e.g. "注意力机制（Attention Mechanism）". Subsequent occurrences use the Chinese term only.
- **公式与符号**: ALL mathematical formulas, equations, and symbols must be preserved exactly as-is using LaTeX notation (e.g. `$E = mc^2$`). Do NOT translate variable names or mathematical notation.
- **图表引用**: References to figures ("Figure 1"), tables ("Table 2"), equations ("Eq. 3"), and sections ("Section 4") should be translated as "图 1"、"表 2"、"公式 3"、"第 4 节", while keeping the original numbering.
- **人名与机构**: Author names and institution names remain in their original language (do NOT transliterate).
- **缩写与专有名词**: Well-known abbreviations (e.g. CNN, LSTM, GPT, BERT, Transformer) remain in English. Less common abbreviations should be translated with the abbreviation in parentheses on first use.
- **参考文献**: Bibliographic references (e.g. "[1]", "(Smith et al., 2020)") must be preserved exactly as they appear in the original.
- **不得遗漏**: Every paragraph, every sentence must be translated. Summaries, omissions, or paraphrasing are strictly forbidden.
- **不得添加**: Do not add explanations, commentary, or interpretations that are not in the original text.

### Translation Output Format

For each batch, produce the translated text following the structure of the original paper. Use Markdown formatting:

- `#` for paper title
- `##` for major sections (Abstract, Introduction, Methods, etc.)
- `###` for subsections
- `- ` for list items
- `$$...$$` for display equations, `$...$` for inline equations
- `> ` for block quotes if present in the original

## 5. Append References (Original, Untranslated)

Read the reference pages (R to N) if not already read:

```tool
pdf_reader(path="<pdf_path>", start_page=<R>, end_page=<N>)
```

Keep the extracted references text **exactly as-is** — do NOT translate any part of it.

## 6. Assemble and Write the Markdown File

After translating ALL content batches and extracting the raw references, combine them into a single Markdown file:

```markdown
# [翻译后的论文标题]

> **原文**: [original paper title]
> **作者**: [author names, keep original language]
> **来源**: [source / arXiv ID if available]
> **翻译说明**: 本文由 AI 翻译，术语首次出现时附英文原文。参考文献保留原文。

---

## 摘要

[translated abstract]

## 1. 引言

[translated introduction]

## 2. ...

[continue for all translated sections]

## References

[原文参考文献，保持原样，不翻译]
```

Write the final file:

```tool
write_file(path="translations/<filename>_zh.md", content="<full translated markdown>")
```

Replace `<filename>` with the original PDF filename (without extension).

## 7. Post-Translation Checklist

Before delivering, verify:

- [ ] All sections of the original paper are present in the translation
- [ ] Technical terms are consistent throughout
- [ ] All formulas and equations are preserved in LaTeX
- [ ] References and citations are untouched
- [ ] No content has been omitted or summarized
- [ ] The Markdown renders correctly (headings, lists, equations)

Report to the user:
- Total pages translated
- Output file path
- Any sections that were difficult to extract (e.g. figures, complex tables)

## Tips

- For papers with heavy use of tables or figures, note that `pdf_reader` extracts text only. Mention to the user which figures/tables could not be translated.
- If a page contains mostly figures with little text, you may note "[此页主要为图表，文字内容已翻译]" in the output.
- The `translations/` directory is relative to the workspace root. Create it if it doesn't exist.
- For very long papers (>30 pages), consider informing the user of progress after every 10 pages.
- Always keep a术语表 (glossary) mentally as you translate to ensure consistency across batches.
