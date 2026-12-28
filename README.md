[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/tanbopiao/pialuo)

> 保存网络锚点：[github.com/tanbopiao](https://github.com/tanbopiao)（网络枢纽）· [huodouai.com](https://huodouai.com)（维护者站点）· 对齐收编网络装修标准
<!-- mcp-name: io.github.tanbopiao/pialuo -->
[![pialuo PickAPlugin](https://pickaplugin.com/badge/pialuo.svg)](https://pickaplugin.com/p/pialuo)

# pialuo —— 爬罗剔抉，刮垢磨光

[中文](README.md) | English

Lightweight web extraction and cleaning for AI agents — fetch public pages, strip noise, return clean Markdown as MCP tools. Independently rewritten; inspiration credited to the upstream.

[![中文MCP工具目录](https://tanbopiao.github.io/tanbopiao/badge/mcp-mulu.svg)](https://tanbopiao.github.io/tanbopiao/) [![Chinese MCP Directory](https://tanbopiao.github.io/tanbopiao/badge/mcp-mulu-en.svg)](https://tanbopiao.github.io/tanbopiao/en.html)
轻量化网页抓取与内容提炼算子。抓取网页、按文本密度剪枝去噪，输出 LLM 友好的
Markdown 或按 CSS 选择器 schema 提取结构化 JSON。

> 名字取自韩愈《进学解》："爬罗剔抉，刮垢磨光"——爬罗（搜集）剔抉（挑选），
> 正是"抓取→清洗→提炼"这件事。

纯 Python 标准库实现，零第三方依赖，单文件 666 行。

## 安装

```bash
pip install pialuo
```

装完即得两个命令：`pialuo`（命令行抓取）和 `pialuo-mcp`（MCP 服务）。

## 用法（pip 安装后）

```bash
# 抓取并输出清洗后的 Markdown
pialuo https://www.python.org/

# 输出到文件，显示耗时与内存
pialuo https://www.python.org/ --out page.md --profile

# 按 schema 提取结构化 JSON（无需 LLM）
pialuo https://www.python.org/ --schema schema.json
```

## MCP 服务

pip 安装后直接启动，任何支持 MCP 的客户端可接入：

```bash
pialuo-mcp    # stdio JSON-RPC 2.0，零依赖
```

工具：
- `fetch_page(url, timeout?, retries?, word_threshold?)` —— 抓取网页并清洗为 LLM 友好 Markdown；
- `extract_structured(url, schema)` —— 按 JsonCss 风格 schema 做结构化提取，无需 LLM。

## 克隆仓库运行

从源码克隆本仓时，也可直接用仓库内文件：

```bash
python pialuo.py https://www.python.org/          # 算子本体
python mcp_server.py                              # MCP 服务
```

## schema 格式

```json
{
  "baseSelector": "ul.menu li",
  "fields": [
    {"name": "title", "selector": "a", "type": "text"},
    {"name": "url", "selector": "a", "type": "attribute", "attribute": "href"}
  ]
}
```

选择器支持子集：`tag`、`.class`、`#id`、后代空格组合。

## MCP 服务

仓库内 `mcp_server.py` 提供 JSON-RPC 2.0 over stdio 的 MCP 服务（零依赖），
任何支持 MCP 的客户端可直接接入：

```bash
python mcp_server.py
```

工具：
- `fetch_page(url, timeout?, retries?, word_threshold?)` —— 抓取网页并清洗为 LLM 友好 Markdown；
- `extract_structured(url, schema)` —— 按 JsonCss 风格 schema 做结构化提取，无需 LLM。

## 与 Crawl4AI 的取舍对比

| 维度 | Crawl4AI（上游） | pialuo（本算子） |
|---|---|---|
| 定位 | 全功能 Agent 爬取框架 | 单一算子：抓取→清洗→提取 |
| 代码形态 | 543 个 py 文件、约 15.6 万行 | 单文件 666 行 |
| 依赖 | 25+（Playwright、numpy、litellm 等） | 0（纯标准库） |
| 部署形态 | Docker 镜像 8.2GB，要求 4GB RAM | 一个 py 文件直接跑 |
| 空闲内存 | 538MB（实测） | 进程 RSS 峰值约 25MB（含解释器基线），解析 51KB 页面 tracemalloc 峰值 0.78MB |
| 51KB 页面处理耗时 | — | 解析+剪枝+渲染 78ms |
| 抓取调度 | asyncio 并发/重试/robots/缓存 | 同步抓取/重试/robots（缓存砍掉） |
| 文本密度剪枝 | PruningContentFilter | 同思路自研：分词噪音匹配 + 词数阈值 + 链接密度 |
| 结构化提取 | JsonCss/JsonXPath + LLM 策略 | JsonCss 子集（LLM 策略砍掉） |
| 浏览器/JS 执行 | Playwright/patchright 双栈 | 无——动态渲染页面拿不到正文 |
| Docker API 服务层 | 1211 行 server.py（上游漏洞聚集地） | 无此层，攻击面不存在 |
| CLI/Web UI/MCP/PDF/代理/深爬取 | 有 | 全部砍掉 |

**功能对齐的核心场景**：静态页抓取 → 去导航/页脚/广告 → LLM 友好 Markdown；
CSS 选择器 schema → 结构化 JSON。实测 python.org 首页：新闻列表、成功故事、
PSF 介绍等正文完整保留，导航/横幅/脚本剔除。

**如实边界**：需要 JS 渲染的页面（如 Bing 首页搜索结果）拿不到正文；
无浏览器、无 JS 执行、无并发调度、无缓存、无代理轮换。

## 理念致谢

本项目功能、架构与逻辑思路致谢 [Crawl4AI](https://github.com/unclecode/crawl4ai)
（Apache-2.0）。本仓库为**独立重写，无任何上游代码血缘**；依 Crawl4AI 许可证之
Attribution Requirement，公开分发时注明出处如上。

## 复刻哲学

外来佳作功能、架构、逻辑皆可复刻，算子代码必自研完善；收编先深扫，复刻必致谢，轻量一个量级。

## 许可证

MIT（见 LICENSE）。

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

*元极恒一 · ZONGYUAN-ROOT · tanbopiao ｜ 体系主页：[github.com/tanbopiao](https://github.com/tanbopiao)*

<!-- ECOSYSTEM:START -->
---
**生态导航**：本作品属于 [元枢工具货架](https://github.com/tanbopiao)（44 件 MCP，自动聚合）。
同门：[tanze](https://github.com/tanbopiao/tanze)（深研） · [wengu](https://github.com/tanbopiao/wengu)（跨会话记忆） · [jiwei](https://github.com/tanbopiao/jiwei)（像素特效） · [constraint-runtime](https://github.com/tanbopiao/constraint-runtime)（约束治理） · [agent-eval-engine](https://github.com/tanbopiao/agent-eval-engine)（可验证评测） · [全部作品](https://github.com/tanbopiao)
<!-- ECOSYSTEM:END -->


<!-- STAR:START -->
---
💡 如果这个工具对你有用，欢迎给仓库点个 ⭐，让更多开发者找到它。
<!-- STAR:END -->

<!-- PORTAL:START (auto portal links, do not remove) -->

---

<p align="center">
  🌐 <a href="https://www.huodouai.com">火斗云智AIOS · 官网</a> ｜
  🧩 <a href="https://www.modelscope.cn/profile/zongyuanroot">魔搭 · ModelScope</a> ｜
  🧭 <a href="https://github.com/tanbopiao#从这里开始--start-here">更多作品 · 门面导航</a>
</p>

<p align="center"><sub>Portal links auto-appended · 只增不覆盖 · Powered by 火斗云智AIOS</sub></p>
<!-- PORTAL:END -->


## Contact / 联系

- Email: [195162494@qq.com](mailto:195162494@qq.com)
- Website / 官网: [huodouai.com](https://www.huodouai.com)


## FAQ

**What is pialuo?**
pialuo —— 爬罗剔抉，刮垢磨光 (pialuo) — Lightweight web extraction and cleaning for AI agents — fetch public pages, strip noise, return clean Markdown as MCP to. It is an original work of the tanbopiao preservation network, aligned with the network's curation standard and actively maintained.

**Who maintains this repository?**
The [tanbopiao preservation network](https://github.com/tanbopiao) — maintainer site: [huodouai.com](https://huodouai.com).

**Is this part of a larger network?**
Yes. It belongs to the [tanbopiao preservation network](https://github.com/tanbopiao), whose curation standard this repository follows; see [huodouai.com](https://huodouai.com) for the maintainer site.

## Agent 一键接入

```bash
pip install pialuo
```

- 自装手册：[docs/agent-setup.md](docs/agent-setup.md)
- 技能卡：[SKILL.md](SKILL.md)
