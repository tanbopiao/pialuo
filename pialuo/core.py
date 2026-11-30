#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pialuo —— 爬罗剔抉，刮垢磨光（韩愈《进学解》）

轻量化网页抓取与内容提炼算子。理念致谢 Crawl4AI（Apache-2.0）：
本文件为独立重写，无任何上游代码血缘；只提炼其核心编排逻辑——
抓取调度（重试/robots）、文本密度剪枝清洗、CSS 选择器结构化提取。

设计取舍（对齐轻量化复刻标准）：
- 纯标准库（urllib / html.parser / re / json），零第三方依赖；
- 无浏览器、无 JS 执行：动态渲染页面拿不到正文，边界如实；
- 单文件、函数直调，不引框架；
- 密钥凭据不入档：本文件不读取、不存储任何凭据。

用法：
    python pialuo.py <url> [--schema schema.json] [--out out.md] [--json]
                     [--timeout 20] [--retries 2] [--no-robots]
                     [--word-threshold 40] [--profile]
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

# ============================================================================
# 一、DOM 树：比 html.parser 事件模型更好用的轻量树
# ============================================================================

# 不产生子节点的空元素（HTML5 规范）
VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}


class Node:
    """极简 DOM 节点。#text 为文本节点，#root 为虚拟根。"""

    __slots__ = ("tag", "attrs", "parent", "children", "text")

    def __init__(self, tag, attrs=None, parent=None, text=""):
        self.tag = tag
        self.attrs = dict(attrs or {})
        self.parent = parent
        self.children = []
        self.text = text  # 仅 #text 节点使用

    def get(self, name, default=None):
        return self.attrs.get(name, default)


class TreeBuilder(HTMLParser):
    """把 HTML 解析为 Node 树。对错配标签做容错：栈内就近匹配。"""

    def __init__(self):
        # convert_charrefs=True：实体（&amp; 等）自动转成字符
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, parent=self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, attrs, parent=self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        # 容错：从栈顶向下找最近的同名开标签；找不到就忽略（如 </p> 多余）
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if data:
            node = Node("#text", parent=self.stack[-1], text=data)
            self.stack[-1].children.append(node)


def parse_html(html):
    builder = TreeBuilder()
    try:
        builder.feed(html)
        builder.close()
    except Exception:
        # html.parser 对极端残缺页面也可能抛错；尽力保留已解析部分
        pass
    return builder.root


def iter_elements(node):
    """先序遍历所有元素节点（跳过 #text / #root）。"""
    for child in node.children:
        if child.tag != "#text":
            yield child
            yield from iter_elements(child)


def get_text(node):
    """收集节点内全部文本，空白归一。"""
    parts = []

    def walk(n):
        if n.tag == "#text":
            parts.append(n.text)
        else:
            if n.tag == "br":
                parts.append(" ")
            for c in n.children:
                walk(c)

    walk(node)
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def classes(node):
    return set((node.get("class") or "").split())


def serialize(node):
    """把子树还原为 HTML 字符串（供 schema 的 html 类型字段用）。"""
    if node.tag == "#text":
        return node.text
    attrs = "".join(
        ' {}="{}"'.format(k, v.replace('"', "&quot;"))
        for k, v in node.attrs.items()
    )
    inner = "".join(serialize(c) for c in node.children)
    if node.tag in VOID_TAGS:
        return "<{}{}>".format(node.tag, attrs)
    return "<{}{}>{}</{}>".format(node.tag, attrs, inner, node.tag)


# ============================================================================
# 二、CSS 选择器子集：tag / .class / #id / 后代空格组合
# ============================================================================

_SIMPLE_RE = re.compile(r"^([a-zA-Z][\w-]*|\*)?((?:[.#][\w-]+)*)$")
_CONST_RE = re.compile(r"[.#][\w-]+")


def parse_selector(selector):
    """'div.article p.title' → [(tag, [约束]), ...] 从左到右。"""
    parts = []
    for token in selector.split():
        m = _SIMPLE_RE.match(token)
        if not m:
            raise ValueError("不支持的选择器片段: %r" % token)
        tag = m.group(1)
        cons = _CONST_RE.findall(m.group(2) or "")
        parts.append((tag.lower() if tag and tag != "*" else tag, cons))
    return parts


def _matches_simple(el, tag, cons):
    if tag and tag != "*" and el.tag != tag:
        return False
    for c in cons:
        if c.startswith("."):
            if c[1:] not in classes(el):
                return False
        elif c.startswith("#"):
            if el.get("id") != c[1:]:
                return False
    return True


def _matches_chain(el, parts):
    """后代组合匹配：末段匹配自身，其余段匹配任意祖先。"""
    if not parts:
        return True
    tag, cons = parts[-1]
    if not _matches_simple(el, tag, cons):
        return False
    rest = parts[:-1]
    if not rest:
        return True
    p = el.parent
    while p is not None and p.tag != "#root":
        if _matches_chain(p, rest):
            return True
        p = p.parent
    return False


def select(root, selector):
    parts = parse_selector(selector)
    return [el for el in iter_elements(root) if _matches_chain(el, parts)]


# ============================================================================
# 三、内容清洗：文本密度剪枝 → LLM 友好 Markdown
#    对齐上游 PruningContentFilter 思路：按节点文本密度打分，
#    剔除导航/页脚/广告/脚本样式；word_count_threshold 控制剪枝粒度。
# ============================================================================

# 整体剔除的标签：无正文价值
STRIP_TAGS = {
    "script", "style", "noscript", "template", "svg", "iframe",
    "canvas", "link", "meta", "form", "button", "select", "option",
    "dialog", "video", "audio", "object", "embed",
}
# 结构性噪音标签：导航/页脚等
STRUCT_TAGS = {"nav", "header", "footer", "aside"}
# class/id 命中即视为噪音（导航、广告、分享条、面包屑……）。
# 按分词精确匹配：class/id 以空白、-、_ 切分后比对词表，
# 避免子串误伤（如 id="touchnav-wrapper" 含 "nav" 但并非导航）。
NOISE_TOKENS = {
    "nav", "navbar", "topnav", "subnav", "sidenav", "sidebar",
    "footer", "header", "comment", "comments", "advert", "advertisement",
    "ad", "ads", "banner", "social", "share", "sharing", "related",
    "breadcrumb", "breadcrumbs", "pagination", "promo", "promotion",
    "subscribe", "newsletter", "cookie", "cookies", "popup", "modal",
    "donate", "sponsor", "sponsorship",
}


def _is_noise_node(el):
    ident = " ".join([el.get("class") or "", el.get("id") or ""])
    if not ident.strip():
        return False
    tokens = set(re.split(r"[\s_\-]+", ident.lower()))
    return bool(tokens & NOISE_TOKENS)
# 小文本也不剪的有意义标签
KEEP_SMALL = {
    "h1", "h2", "h3", "h4", "h5", "h6", "li", "td", "th",
    "blockquote", "figcaption", "dt", "dd", "caption", "pre", "code",
    "title",
}
# 行内元素：依附于所在块，不参与块级剪枝（否则段落里的链接会被误剪）
INLINE_TAGS = {
    "a", "code", "strong", "em", "b", "i", "u", "span", "small",
    "sup", "sub", "abbr", "time", "mark", "kbd", "samp", "cite", "q",
}
# 容器标签：自身不直接产文本，文本来自子节点，不参与"小文本剪枝"
# （否则 ul/table/head 会被整棵误剪——它们的文本都在 KEEP_SMALL 子节点里）
CONTAINER_TAGS = {
    "html", "head", "body", "article", "section", "main", "div",
    "ul", "ol", "table", "thead", "tbody", "tfoot", "tr", "dl", "figure",
}


def _count_words(text):
    """词数统计：拉丁文按词、中文按字（对齐上游 word_count_threshold 语义）。"""
    latin = len(re.findall(r"[A-Za-z0-9]+", text))
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    return latin + cjk


def _subtree_stats(node):
    """返回 (总文本长度, 链接文本长度, 子树词数)。"""
    total, link = 0, 0

    def walk(n, in_link):
        nonlocal total, link
        if n.tag == "#text":
            t = len(n.text)
            total += t
            if in_link:
                link += t
            return
        for c in n.children:
            walk(c, in_link or c.tag == "a")

    walk(node, False)
    words = _count_words(get_text(node))
    return total, link, words


def prune_tree(root, word_count_threshold=10):
    """两轮剪枝：① 标签/类名规则剔除；② 文本密度打分剔除。
    word_count_threshold 按词计（拉丁文按词、中文按字），对齐上游语义。"""

    def drop(node):
        if node.parent is not None:
            node.parent.children.remove(node)
            node.parent = None

    # ① 规则剔除
    for el in list(iter_elements(root)):
        if el.parent is None:
            continue  # 已被父级连带剔除
        if el.tag in STRIP_TAGS or el.tag in STRUCT_TAGS:
            drop(el)
            continue
        if _is_noise_node(el):
            drop(el)

    # ② 密度打分：自底向上，低密度节点剪掉
    for el in list(iter_elements(root)):
        if el.parent is None or el.tag == "#text":
            continue
        total, link, words = _subtree_stats(el)
        link_ratio = link / total if total else 0.0
        # 行内元素豁免块级剪枝
        if el.tag in INLINE_TAGS:
            continue
        # 链接占比过高的短块（导航/目录特征）→ 剪（KEEP_SMALL 除外）
        if el.tag not in KEEP_SMALL and link_ratio > 0.6 and total < 200:
            drop(el)
            continue
        # 容器与有意义标签不参与小文本剪枝
        if el.tag in KEEP_SMALL or el.tag in CONTAINER_TAGS:
            continue
        # 文本太少的叶子块（低于阈值）→ 剪
        if words < word_count_threshold:
            drop(el)

    # 清掉空壳节点（无文本无可见子元素）
    def clean(n):
        for c in list(n.children):
            clean(c)
            if c.tag != "#text" and not c.children and c.tag not in VOID_TAGS:
                n.children.remove(c)

    clean(root)
    return root


# ---- Markdown 渲染 --------------------------------------------------------

_BLOCK_TAGS = {
    "p", "div", "section", "article", "main", "ul", "ol", "table",
    "pre", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "hr",
    "figure", "dl", "address",
}


def _render_inline(node, base_url):
    """行内内容：文本 + 链接 + 代码 + 换行。"""
    if node.tag == "#text":
        return node.text
    if node.tag == "br":
        return "\n"
    if node.tag == "a":
        text = "".join(_render_inline(c, base_url) for c in node.children).strip()
        href = node.get("href")
        if href and text:
            abs_href = urllib.parse.urljoin(base_url, href.strip())
            return "[%s](%s)" % (text, abs_href)
        return text
    if node.tag == "img":
        # 图片对 LLM 阅读是噪音：丢弃，仅保留 alt 文本（如有）
        return node.get("alt") or ""
    inner = "".join(_render_inline(c, base_url) for c in node.children)
    if node.tag in ("code", "kbd", "samp"):
        return "`%s`" % inner if inner.strip() else inner
    return inner


def _render_blocks(node, base_url, list_depth=0):
    """块级渲染：产出 Markdown 块列表。"""
    blocks = []
    for c in node.children:
        if c.tag == "#text":
            t = c.text.strip()
            if t:
                blocks.append(t)
            continue
        tag = c.tag
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(tag[1])
            text = _render_inline(c, base_url).strip()
            if text:
                blocks.append("#" * level + " " + text)
        elif tag == "p":
            text = _render_inline(c, base_url).strip()
            if text:
                blocks.append(text)
        elif tag in ("ul", "ol"):
            lines = _render_list(c, base_url, list_depth)
            if lines:
                blocks.append("\n".join(lines))
        elif tag == "pre":
            code = get_text(c)
            if code:
                blocks.append("```\n%s\n```" % code)
        elif tag == "blockquote":
            text = _render_inline(c, base_url).strip()
            if text:
                blocks.append("> " + text)
        elif tag == "table":
            md = _render_table(c, base_url)
            if md:
                blocks.append(md)
        elif tag == "hr":
            blocks.append("---")
        elif tag == "dl":
            for item in c.children:
                if item.tag == "dt":
                    t = _render_inline(item, base_url).strip()
                    if t:
                        blocks.append("**%s**" % t)
                elif item.tag == "dd":
                    t = _render_inline(item, base_url).strip()
                    if t:
                        blocks.append(t)
        elif tag == "figure":
            blocks.extend(_render_blocks(c, base_url, list_depth))
        else:
            # div/section/article/main 等容器：递归展开
            blocks.extend(_render_blocks(c, base_url, list_depth))
    return blocks


def _render_list(list_node, base_url, depth):
    lines = []
    ordered = list_node.tag == "ol"
    idx = 0
    for li in list_node.children:
        if li.tag != "li":
            continue
        idx += 1
        marker = "%d. " % idx if ordered else "- "
        # li 的直接行内内容（不含嵌套列表）
        inner_parts = []
        nested = []
        for sub in li.children:
            if sub.tag in ("ul", "ol"):
                nested.append(sub)
            else:
                inner_parts.append(_render_inline(sub, base_url))
        text = re.sub(r"\s+", " ", "".join(inner_parts)).strip()
        indent = "  " * depth
        lines.append("%s%s%s" % (indent, marker, text))
        for sub in nested:
            lines.extend(_render_list(sub, base_url, depth + 1))
    return lines


def _render_table(table, base_url):
    rows = []
    for tr in iter_elements(table):
        if tr.tag != "tr":
            continue
        cells = [
            _render_inline(td, base_url).strip().replace("|", "\\|")
            for td in tr.children
            if td.tag in ("td", "th")
        ]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    for r in rows[1:]:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


def to_markdown(root, base_url=""):
    """清洗后的树 → LLM 友好 Markdown。文档标题作为一级标题。"""
    # 提取 <title>
    title = ""
    for el in iter_elements(root):
        if el.tag == "title":
            title = get_text(el)
            break
    body = root
    for el in iter_elements(root):
        if el.tag == "body":
            body = el
            break
    blocks = _render_blocks(body, base_url)
    if title:
        blocks.insert(0, "# " + title)
    # 压缩 3 连以上空行
    md = "\n\n".join(blocks)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


# ============================================================================
# 四、抓取调度：重试 + UA + robots.txt（对齐上游核心编排，砍掉缓存/代理）
# ============================================================================

_robots_cache = {}


def robots_allows(url, ua=UA, timeout=8):
    """robots.txt 检查。robots 拿不到（404/网络错误）时放行——与上游一致。"""
    parsed = urllib.parse.urlsplit(url)
    origin = "%s://%s" % (parsed.scheme, parsed.netloc)
    if origin in _robots_cache:
        return _robots_cache[origin]
    allowed = True
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(origin + "/robots.txt")
    try:
        req = urllib.request.Request(origin + "/robots.txt", headers={"User-Agent": ua})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                rp.parse(resp.read().decode("utf-8", errors="replace"))
                allowed = rp.can_fetch(ua, url)
            # 非 200（404 等）视为无限制
    except Exception:
        allowed = True  # 拿不到 robots 不阻塞抓取
    _robots_cache[origin] = allowed
    return allowed


def fetch(url, timeout=20, retries=2, check_robots=True, ua=UA):
    """抓取网页 → (html, final_url)。带指数退避重试。"""
    if check_robots and not robots_allows(url, ua=ua):
        raise PermissionError("robots.txt 不允许抓取: %s" % url)
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": ua, "Accept": "text/html,application/xhtml+xml"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                m = re.search(r"charset=([\w-]+)", ctype)
                charset = m.group(1) if m else "utf-8"
                try:
                    html = raw.decode(charset, errors="replace")
                except LookupError:
                    html = raw.decode("utf-8", errors="replace")
                return html, resp.geturl()
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as e:
            last_err = e
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))  # 退避重试
    raise last_err


# ============================================================================
# 五、结构化提取：JsonCss 风格 schema → JSON（无需 LLM）
# ============================================================================

def extract(html, schema, base_url=""):
    """
    schema 形如（对齐上游 JsonCss 约定，字段名两种风格都收）：
        {
          "baseSelector": "div.item",        # 或 base_selector
          "fields": [
            {"name": "title", "selector": "h2", "type": "text"},
            {"name": "url",   "selector": "a", "type": "attribute", "attribute": "href"},
            {"name": "raw",   "type": "html"}
          ]
        }
    返回 list[dict]。
    """
    root = parse_html(html)
    base_sel = schema.get("baseSelector") or schema.get("base_selector")
    fields = schema.get("fields", [])
    results = []
    bases = select(root, base_sel) if base_sel else [root]
    for base in bases:
        item = {}
        for f in fields:
            name = f.get("name")
            sel = f.get("selector")
            ftype = f.get("type", "text")
            nodes = select(base, sel) if sel else [base]
            if not nodes:
                item[name] = None
                continue
            n = nodes[0]
            if ftype == "text":
                item[name] = get_text(n) or None
            elif ftype == "attribute":
                attr = f.get("attribute", "")
                v = n.get(attr)
                item[name] = urllib.parse.urljoin(base_url, v) if (attr == "href" or attr == "src") and v else v
            elif ftype == "html":
                item[name] = "".join(serialize(c) for c in n.children)
            else:
                item[name] = None
        results.append(item)
    return results


# ============================================================================
# 六、CLI
# ============================================================================

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="pialuo —— 轻量网页抓取与内容提炼（爬罗剔抉，刮垢磨光）"
    )
    parser.add_argument("url", help="目标网页 URL")
    parser.add_argument("--schema", help="JsonCss 风格 schema JSON 文件路径")
    parser.add_argument("--out", help="输出文件路径（默认打印到 stdout）")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")
    parser.add_argument("--timeout", type=int, default=20, help="单次请求超时秒数")
    parser.add_argument("--retries", type=int, default=2, help="失败重试次数")
    parser.add_argument("--no-robots", action="store_true", help="跳过 robots.txt 检查")
    parser.add_argument("--word-threshold", type=int, default=10,
                        help="文本密度剪枝阈值（词数：拉丁文按词、中文按字），默认 10")
    parser.add_argument("--profile", action="store_true",
                        help="输出耗时与内存峰值（tracemalloc）")
    args = parser.parse_args(argv)

    t0 = time.perf_counter()
    if args.profile:
        import tracemalloc
        tracemalloc.start()

    try:
        html, final_url = fetch(args.url, timeout=args.timeout,
                                retries=args.retries, check_robots=not args.no_robots)
    except PermissionError as e:
        print("错误: %s" % e, file=sys.stderr)
        return 3
    except Exception as e:
        print("抓取失败: %s" % e, file=sys.stderr)
        return 1

    t_fetch = time.perf_counter() - t0

    if args.schema:
        with open(args.schema, "r", encoding="utf-8") as f:
            schema = json.load(f)
        data = extract(html, schema, base_url=final_url)
        output = json.dumps(data, ensure_ascii=False, indent=2)
    else:
        root = parse_html(html)
        prune_tree(root, word_count_threshold=args.word_threshold)
        output = to_markdown(root, base_url=final_url)
        if args.json:
            output = json.dumps({"url": final_url, "markdown": output},
                                ensure_ascii=False, indent=2)

    t_total = time.perf_counter() - t0

    if args.profile:
        current, peak = tracemalloc.get_traced_memory()
        print("[profile] 抓取耗时 %.2fs | 总耗时 %.2fs | 内存峰值 %.1f MB"
              % (t_fetch, t_total, peak / 1024 / 1024), file=sys.stderr)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output)
        print("已写入 %s（%d 字符，抓取 %.2fs，总耗时 %.2fs）"
              % (args.out, len(output), t_fetch, t_total), file=sys.stderr)
    else:
        try:
            print(output)
        except BrokenPipeError:
            # 下游管道提前关闭（如 head）时安静退出
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
