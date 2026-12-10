#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pialuo MCP 服务：JSON-RPC 2.0 over stdio（零依赖，照道统算子谱模式）。

启动：python3 mcp_server.py
工具：
  fetch_page(url)          —— 抓取网页并清洗为 LLM 友好的 Markdown；
  extract_structured(url, schema) —— 按 JsonCss 风格 schema 做结构化提取。

无凭据依赖：本服务不读取、不存储任何密钥。
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pialuo  # noqa: E402

TOOLS_META = {
    "fetch_page": {
        "desc": "爬罗抓取：抓取公开网页，文本密度剪枝清洗后输出 LLM 友好的 Markdown。纯静态解析，动态渲染页拿不到正文（边界如实）。",
        "schema": {"type": "object",
                   "properties": {
                       "url": {"type": "string", "description": "目标网页 URL"},
                       "timeout": {"type": "integer", "description": "单次请求超时秒数，默认 20"},
                       "retries": {"type": "integer", "description": "失败重试次数，默认 2"},
                       "word_threshold": {"type": "integer", "description": "文本密度剪枝阈值，默认 10"}},
                   "required": ["url"]},
    },
    "extract_structured": {
        "desc": "剔抉提取：按 JsonCss 风格 schema（baseSelector + fields 列表，字段含 name/selector/type/attribute）对网页做结构化提取，无需 LLM。",
        "schema": {"type": "object",
                   "properties": {
                       "url": {"type": "string", "description": "目标网页 URL"},
                       "schema": {"type": "object", "description": "JsonCss 风格提取 schema"}},
                   "required": ["url", "schema"]},
    },
}


def tool_fetch_page(args: dict) -> dict:
    url = str(args.get("url", "")).strip()
    if not url:
        return {"ok": False, "error": "url required"}
    html, final_url = pialuo.fetch(
        url, timeout=int(args.get("timeout", 20)),
        retries=int(args.get("retries", 2)), check_robots=True)
    root = pialuo.parse_html(html)
    pialuo.prune_tree(root, word_count_threshold=int(args.get("word_threshold", 10)))
    markdown = pialuo.to_markdown(root, base_url=final_url)
    return {"ok": True, "url": final_url, "markdown": markdown}


def tool_extract_structured(args: dict) -> dict:
    url = str(args.get("url", "")).strip()
    schema = args.get("schema")
    if not url or not isinstance(schema, dict):
        return {"ok": False, "error": "url and schema(object) required"}
    html, final_url = pialuo.fetch(url, timeout=20, retries=2, check_robots=True)
    data = pialuo.extract(html, schema, base_url=final_url)
    return {"ok": True, "url": final_url, "data": data}


DISPATCH = {"fetch_page": tool_fetch_page, "extract_structured": tool_extract_structured}


def handle(req: dict) -> dict | None:
    method, rid = req.get("method"), req.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "pialuo", "version": pialuo.__version__}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "tools": [{"name": n, "description": m["desc"], "inputSchema": m["schema"]}
                      for n, m in TOOLS_META.items()]}}
    if method == "tools/call":
        params = req.get("params") or {}
        name = params.get("name")
        # MCP 规范字段为 params.arguments；兼容历史 params.args
        args = params.get("arguments") or params.get("args") or {}
        is_error = False
        try:
            out = DISPATCH[name](args)
            if out.get("ok"):
                if name == "extract_structured":
                    text = json.dumps(out["data"], ensure_ascii=False, indent=2)
                else:
                    text = out.get("markdown") or json.dumps(out.get("data"), ensure_ascii=False)
            else:
                text = json.dumps(out, ensure_ascii=False)
                is_error = True
        except PermissionError as exc:
            text = f"robots 拒绝: {exc}"
            is_error = True
        except Exception as exc:  # 工具内异常转文本，不中断服务
            text = f"{name} failed: {exc}"
            is_error = True
        result = {"content": [{"type": "text", "text": text}]}
        if is_error:
            result["isError"] = True
        return {"jsonrpc": "2.0", "id": rid, "result": result}
    if method == "notifications/initialized":
        return None
    if rid is not None:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found"}}
    return None


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(req)
        if resp is not None:
            print(json.dumps(resp, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
