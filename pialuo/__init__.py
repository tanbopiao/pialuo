# -*- coding: utf-8 -*-
"""爬罗剔抉 pialuo —— 轻量网页抓取与结构化提取算子

道统铭文：爬罗剔抉，刮垢磨光（韩愈《进学解》）
提炼自 Crawl4AI 的「抓取→清洗→结构化提取」核心思路，
零第三方依赖（纯标准库），单次抓取内存占用为个位数 MB 量级。
边界：无浏览器无 JS，动态渲染页拿不到正文。
"""
from .core import (  # noqa: F401
    extract,
    fetch,
    main,
    parse_html,
    prune_tree,
    select,
    to_markdown,
)

__version__ = "0.1.3"
