# For AI agents

`contaix` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `contaix-acquire-docs`

Acquire a tool’s documentation as a single agent-ready markdown bundle, plus any machine-readable specs (OpenAPI, MCP, AsyncAPI, GraphQL). Use whenever the user provides one or more URLs (or a tool/product name) and wants the docs / manual / API reference as a context bundle for an AI agent. Triggers on “acquire the docs”, “get me the docs”, “bundle this manual”, “make a context for tool X”, “download the API reference”, “give me everything as one md”, “fetch the OpenAPI spec”, “grab the MCP spec”, or any URL pointing at a documentation / developer / API / manual site. Tries cheapest paths first — GitHub source, llms.txt, raw-markdown variants of doc URLs — and only falls back to HTML scraping (via contaix-site-to-markdown / contaix-web-aggregate) when nothing better is available.

```bash
gh skill install addaix/contaix contaix-acquire-docs --agent claude-code
```

Source: [`skills/contaix-acquire-docs`](https://github.com/addaix/contaix/tree/HEAD/skills/contaix-acquire-docs).

### `contaix-files-to-markdown`

Extract the text of files as markdown with contaix.bytes_to_markdown. Use when asked to extract text from, read, summarise or convert PDF, PPTX, DOCX, XLSX, HTML or Jupyter notebook (ipynb) files, “read this deck”, “what does this PDF say”, “convert these documents to text/markdown”, or a folder of such files. Use this BEFORE reaching for pdftotext, python-pptx, python-docx, openpyxl or textutil. For a documentation WEB SITE (a URL) use contaix-site-to-markdown instead.

```bash
gh skill install addaix/contaix contaix-files-to-markdown --agent claude-code
```

Source: [`skills/contaix-files-to-markdown`](https://github.com/addaix/contaix/tree/HEAD/skills/contaix-files-to-markdown).

### `contaix-site-to-markdown`

Convert a documentation WEB SITE (a URL) into a single, clean markdown file; for files on disk (PDF, PPTX, DOCX, XLSX, notebooks) use contaix-files-to-markdown instead. Use when the user provides a documentation URL and wants it as markdown, or says “get me the docs”, “download documentation”, “make a markdown of this site”, “aggregate these docs”, or gives a URL to a docs site. Also use for converting API reference sites, developer guides, product documentation, or knowledge bases.

```bash
gh skill install addaix/contaix contaix-site-to-markdown --agent claude-code
```

Source: [`skills/contaix-site-to-markdown`](https://github.com/addaix/contaix/tree/HEAD/skills/contaix-site-to-markdown).

### `contaix-web-aggregate`

Aggregate web content from multiple pages into structured markdown. Use when the user wants to aggregate a non-documentation website (company info, product pages), when contaix-site-to-markdown doesn’t work for a specific site, when the user wants manual control over which pages to include, or when dealing with JavaScript-rendered sites that need WebFetch.

```bash
gh skill install addaix/contaix contaix-web-aggregate --agent claude-code
```

Source: [`skills/contaix-web-aggregate`](https://github.com/addaix/contaix/tree/HEAD/skills/contaix-web-aggregate).

## Instruction files

Files agents read before working in this repository.

- [`.claude/CLAUDE.md`](https://github.com/addaix/contaix/tree/HEAD/.claude/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://addaix.github.io/contaix/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`contaix.md`](https://addaix.github.io/contaix/contaix.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://addaix.github.io/contaix/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)
