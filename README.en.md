[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/tanbopiao/pialuo)

<!-- mcp-name: io.github.tanbopiao/pialuo -->
[![pialuo PickAPlugin](https://pickaplugin.com/badge/pialuo.svg)](https://pickaplugin.com/p/pialuo)

# pialuo (爬罗剔抉，刮垢磨光)

[中文](README.md) | English

Lightweight web extraction and cleaning for AI agents — fetch public pages, strip noise, return clean Markdown as MCP tools. Independently rewritten; inspiration credited to the upstream.

[![中文MCP工具目录](https://tanbopiao.github.io/tanbopiao/badge/mcp-mulu.svg)](https://tanbopiao.github.io/tanbopiao/) [![Chinese MCP Directory](https://tanbopiao.github.io/tanbopiao/badge/mcp-mulu-en.svg)](https://tanbopiao.github.io/tanbopiao/en.html)

A lightweight web-fetching and content-distillation operator. Fetches pages, prunes noise by text density, and outputs LLM-friendly Markdown — or extracts structured JSON via a CSS-selector schema.

> The name comes from Han Yu's "Jin Xue Jie" (Advancement in Learning): "爬罗剔抉，刮垢磨光" — crawl and gather, sift and select, scrape off the grime and polish. Gathering and selecting is exactly what fetch → clean → distill does.

Pure Python standard library, zero third-party dependencies, single file of 666 lines.

## Usage

```bash
# Fetch and print cleaned Markdown
python pialuo.py https://www.python.org/

# Write to a file, show timing and memory
python pialuo.py https://www.python.org/ --out page.md --profile

# Extract structured JSON by schema (no LLM needed)
python pialuo.py https://www.python.org/ --schema schema.json
```

Schema format (JsonCss style):

```json
{
  "baseSelector": "ul.menu li",
  "fields": [
    {"name": "title", "selector": "a", "type": "text"},
    {"name": "url", "selector": "a", "type": "attribute", "attribute": "href"}
  ]
}
```

Supported selector subset: `tag`, `.class`, `#id`, and descendant whitespace combinators.

## MCP server

`mcp_server.py` in the repo provides an MCP service over JSON-RPC 2.0 stdio (zero dependencies); any MCP-capable client can connect directly:

```bash
python mcp_server.py
```

Tools:
- `fetch_page(url, timeout?, retries?, word_threshold?)` — fetch a page and clean it into LLM-friendly Markdown;
- `extract_structured(url, schema)` — structured extraction via a JsonCss-style schema, no LLM needed.

## Trade-offs vs. Crawl4AI

| Dimension | Crawl4AI (upstream) | pialuo (this operator) |
|---|---|---|
| Positioning | full-featured agent crawling framework | one operator: fetch → clean → extract |
| Code shape | 543 py files, ~156k lines | single file, 666 lines |
| Dependencies | 25+ (Playwright, numpy, litellm, etc.) | 0 (pure stdlib) |
| Deployment | Docker image 8.2GB, requires 4GB RAM | one py file, run directly |
| Idle memory | 538MB (measured) | process RSS peak ~25MB (incl. interpreter baseline); parsing a 51KB page peaks at 0.78MB tracemalloc |
| 51KB page processing time | — | parse + prune + render 78ms |
| Fetch scheduling | asyncio concurrency/retry/robots/cache | synchronous fetch/retry/robots (cache cut) |
| Text-density pruning | PruningContentFilter | same idea, self-built: tokenized noise matching + word-count threshold + link density |
| Structured extraction | JsonCss/JsonXPath + LLM strategies | JsonCss subset (LLM strategies cut) |
| Browser/JS execution | Playwright/patchright dual stack | none — dynamically rendered pages yield no body text |
| Docker API service layer | 1211-line server.py (upstream vulnerability hotspot) | no such layer, no attack surface |
| CLI/Web UI/MCP/PDF/proxy/deep crawl | yes | all cut |

**Core scenario covered**: static-page fetch → strip nav/footer/ads → LLM-friendly Markdown; CSS-selector schema → structured JSON. Measured on the python.org homepage: news lists, success stories and PSF intro are fully preserved; nav/banners/scripts are stripped.

**Honest limits**: pages requiring JS rendering (e.g. Bing search results) yield no body text; no browser, no JS execution, no concurrency scheduling, no cache, no proxy rotation.

## Idea credit

Credit for the functionality, architecture and logic ideas goes to [Crawl4AI](https://github.com/unclecode/crawl4ai) (Apache-2.0). This repo is an **independent rewrite with no code lineage to upstream**; per Crawl4AI's Attribution Requirement, the source is credited above when distributed publicly.

## Rewrite philosophy

Fine external works can be re-created in function, architecture and logic — but the operator code is always self-written and refined; scan deeply before adopting, always credit when rewriting, and come out an order of magnitude lighter.

## License

MIT (see LICENSE).

## Install (PyPI)

```bash
pip install pialuo         # the operator + MCP entrypoint pialuo-mcp (stdio JSON-RPC 2.0)
```

CLI: `pialuo <url>` (`--schema` structured extraction, `--json`, `--no-robots`, etc.); MCP server: `pialuo-mcp`.
Boundary: no browser, no JS — dynamically rendered pages yield no body text.

## MCP Client Configuration

Published on PyPI as `pialuo`. For MCP clients (Cline, Cherry Studio, Cursor, etc.):

```json
{
  "mcpServers": {
    "pialuo": {
      "command": "uvx",
      "args": ["--from", "pialuo", "pialuo-mcp"]
    }
  }
}
```

---

*tanbopiao ｜ Works catalog: [github.com/tanbopiao](https://github.com/tanbopiao)*

<!-- ECOSYSTEM:START -->
---
**Ecosystem navigation**: this work belongs to the [Yuanshu tool shelf](https://github.com/tanbopiao) (21 MCP servers, auto-aggregated).
Siblings: [tanze](https://github.com/tanbopiao/tanze) (deep research) · [wengu](https://github.com/tanbopiao/wengu) (cross-session memory) · [jiwei](https://github.com/tanbopiao/jiwei) (pixel effects) · [constraint-runtime](https://github.com/tanbopiao/constraint-runtime) (constraint governance) · [agent-eval-engine](https://github.com/tanbopiao/agent-eval-engine) (verifiable evaluation) · [all works](https://github.com/tanbopiao)
<!-- ECOSYSTEM:END -->


<!-- STAR:START -->
---
💡 If this tool is useful to you, a ⭐ on the repo helps other developers discover it.
<!-- STAR:END -->

<!-- PORTAL:START (auto portal links, do not remove) -->

---

<p align="center">
  🌐 <a href="https://www.huodouai.com">火斗云智 AIOS · 官网</a> ｜
  🧩 <a href="https://www.modelscope.cn/profile/zongyuanroot">魔搭 · ModelScope</a> ｜
  🧭 <a href="https://github.com/tanbopiao#从这里开始--start-here">更多作品 · 门面导航</a>
</p>

<p align="center"><sub>Portal links auto-appended · 只增不覆盖 · Powered by YUANSHU</sub></p>
<!-- PORTAL:END -->
