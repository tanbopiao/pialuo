# Crawl4AI 深扫准入报告（轻量化复刻七步流程·第 1 步）

**判定：通过** —— 可进入收编定名与轻量复刻。理由：Apache-2.0 宽松许可（含一条致谢附加条款，符合收录前提）；未发现可报告的新 Critical/High；已知漏洞全部修复于 v0.9.5/v0.9.6；且其高危面集中在 Docker API 服务层——恰是复刻时整层砍掉的部分。

扫描时间：2026-11-30。扫描方式：GitHub 直接 git clone（沙箱出站本次可达），543 个 py 文件、约 15.6 万行全量清点。

## 一、身份与信任链

- 仓库：github.com/unclecode/crawl4ai，约 86.6K stars（Apify GitHub API 数据，2026-10-30），最新版 0.9.6（2026-11-20），Python 3.10+。
- 许可证：Apache-2.0，LICENSE 末尾附 Attribution Requirement 附加条款（要求公开分发/发表时注明 Crawl4AI 出处）。属宽松许可，收录前提满足；README 致谢条款覆盖此要求，无额外负担。

## 二、全量汇点清点（不抽样）

1. **eval/exec**：仅 PyTorch 模型的 model.eval()（模型推理模式，非代码执行），无字符串 eval/exec 汇点。旧版 exec 式 hook 系统已在 v0.9.0 移除（CRITICAL 级修复，现改为声明式 hook_registry）。
2. **子进程**：4 处——cli.py（启动本地浏览器）、model_loader.py（git clone 下载 spaCy 模型，URL 硬编码）、install.py（playwright install）、utils.py（sysctl 读内存）。均非请求体可达。
3. **动态反序列化**：pickle 仅 2 处——legacy/llmtxt.py 从自身 docs_dir 读 bm25_index.pkl（自写缓存，利用需先有本地写原语，Low）；adaptive_crawler.py 仅 import 未使用（死导入）。async_configs.py:241 有 unpickle 风险注释，对应 CosineStrategy.model_name 已禁。
4. **网络请求**：76 处（aiohttp/httpx/requests），分布在 15 个文件；核心是 async_crawler_strategy、async_url_seeder、browser_manager。
5. **文件写入**：77 处，含下载路径（已有 _safe_download_filepath 做 basename+realpath+O_NOFOLLOW 约束）。
6. **凭据处理**：cli.py 将 LLM token 明文存 ~/.crawl4ai/global.yml（本地文件权限问题，Medium 以下，官方未列；仅 CLI 场景，不在复刻范围）。

## 三、调用链可达性分档

- **公开 API/默认路径可达**：Docker API 请求体 → untrusted 门控（async_configs.py:160 起，Provenance.TRUSTED/UNTRUSTED 双轨）。门控为类型白名单 + 全局禁字段（js_code/code/command/文件路径类）+ 每类字段允许清单 + 数值钳制（超时 60s、PDF 100MiB/2000 页、视口 4000 等），fail-closed 兜底。
- **仅开发者/可选路径可达**：子进程 4 处、pickle 缓存、CLI token 存储、/execute_js（默认 403，需 CRAWL4AI_EXECUTE_JS_ENABLED=true）、深爬取策略（需 CRAWL4AI_ALLOW_DEEP_CRAWL=true）。
- **库内（SDK 直调）默认 TRUSTED**：SSRF 类问题在库场景被官方明示"调用者自选 URL，无可防御面"。

## 四、Critical/High 评估

官方 SECURITY.md 维护了完整 advisory 表（v0.8.8→v0.9.6 共 30+ 条），质量很高。关键历史：v0.9.0 两个 CRITICAL（未认证 API 绑 0.0.0.0；请求体 hook 代码 RCE）、多个 HIGH（SSRF/路径穿越/extra_args 注入/{"type":"dict"} 包装绕过泄露 LLM 密钥）、v0.9.5 ReDoS（CVE-2026-115508，CNNVD-2026-35255875）。全部修复于当前版本。

本轮独立推演未发现可报告的新 Critical/High：wait_for 的 js: 前缀对 untrusted 已显式 400 并强制加 css: 前缀（async_configs.py:527）；css_selector 已改为参数传入 evaluate（0.9.5 修复）；regex 类字段全部禁用。

## 五、官方议题查重

GitHub API 本次不通，改以仓库内 SECURITY.md/SECURITY-CREDITS.md/CHANGELOG.md 为准——官方将全部已知漏洞连同 GHSA 编号、修复版本、报告者致谢完整列明，覆盖 SSRF/ReDoS/反序列化/路径穿越/XSS/DoS 全谱系，无同类未登记发现。

## 六、红蓝自攻

**红方（攻击者视角）**尝试三条路：
1. untrusted 类型白名单绕过——白名单严格排除 LLMConfig/ProxyConfig/DeepCrawl 全族，{"type":"dict"} 包装绕过已在 0.9.4 修复且 from_kwargs 携带 provenance；
2. wait_for JS 注入——js:/()/function 前缀 400，非 css: 值强制加前缀，css: 分支不回落 JS；
3. schema 内嵌 regex——_has_regex_field 递归遍历 dict/list 拦截（含 type 步骤列表形式，正是 GHSA-8696 的补丁）。

三条路均有现成防御。**蓝方复核**：门控设计 fail-closed（未列字段即丢弃，新 SDK 字段不自动开口子），全局禁字段兜底覆盖未来新增策略类的文件写/代码执行/路由参数。结论：当前版本防御到位。

## 七、轻量化复刻可行性

**值得提炼的核心编排**：
1. 抓取调度：asyncio 并发 + 重试 + robots.txt 检查 + 缓存模式（bypass/read/write）；
2. HTML→清洗→Markdown：PruningContentFilter（按节点文本密度剪枝去导航/页脚）+ BM25ContentFilter（查询相关过滤）+ word_count_threshold——这是其"LLM 友好 Markdown"的核心，纯 re/html.parser 可复刻；
3. 结构化提取：JsonCss/JsonXPath schema 提取（CSS 选择器→字段映射，无需 LLM）+ LLM 提取策略（prompt 模板生成 schema→litellm 调用→JSON 解析）；
4. 智能等待：css: 选择器等待 + 页面就绪判定。

**必须砍掉**：Playwright/patchright 双浏览器栈、Docker API 服务层（1211 行 server.py + 20 余个模块，恰是全部 CRITICAL/HIGH 的聚集地）、CLI、Web UI/playground/dashboard、MCP endpoint、PDF 处理器、深度爬取策略族、代理轮换、虚拟滚动、spaCy/NLTK 词干模型、云端 SDK。

**资源对比**：上游 Docker 镜像 8.2GB、空闲内存 538MB、要求 4GB RAM（Geekflare 实测）；pip 依赖 25+（含 numpy/pillow/nltk/litellm）。复刻版纯标准库单文件（urllib.request + html.parser + re + json），预期 <1MB 代码、峰值内存 MB 级，比上游低 2~3 个数量级。

**与 tanze 互补**：tanze 解决"搜什么"（Bing 检索→选题→报告），本算子解决"拿到页面后怎么喂给 LLM"（清洗剪枝→Markdown/结构化 JSON），可作为 tanze fetch 环节的升级组件，也可独立成第二个 MCP 工具。

**风险备注**：
1. LICENSE 附加致谢条款，README 致谢时按其指定文案注明即可；
2. 上游漏洞史集中在"把不可信请求体喂给重配置面"的场景，复刻版无服务层、无浏览器、无插件策略，攻击面天然消失；
3. 若后续给复刻版加 LLM 提取，注意不要重开 model_name/regex 类自由字段。

**结论：通过，进入第 2 步收编定名。**

定名：**pialuo「爬罗剔抉，刮垢磨光」**（韩愈《进学解》）——"爬罗"即爬取搜集，"剔抉"即挑选提炼。
