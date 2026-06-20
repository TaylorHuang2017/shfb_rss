"""项目配置常量。

集中管理腾讯新闻接口、抓取目标作者、RSS 元信息以及增量保留窗口等参数。
"""
from __future__ import annotations

import os

# 目标作者主页（用户提供的 URL 中的 mid）。
AUTHOR_MID: str = os.getenv("AUTHOR_MID", "5022388")
AUTHOR_PAGE_URL: str = f"https://news.qq.com/omn/author/{AUTHOR_MID}"

# 腾讯新闻官方接口（参考 RSSHub tencent/news/author 路由）。
USER_HOMEPAGE_API: str = "https://i.news.qq.com/i/getUserHomepageInfo"
NEWS_LIST_API: str = "https://i.news.qq.com/getSubNewsMixedList"

# RSS 元信息。
RSS_TITLE_FALLBACK: str = "腾讯新闻 · 作者订阅"
RSS_LANGUAGE: str = "zh-CN"

# 增量合并窗口：保留最近 N 天的文章，避免 feed 无限增长。
RETENTION_DAYS: int = int(os.getenv("RETENTION_DAYS", "7"))

# Azure Blob Storage 相关配置（通过 GitHub Secrets 注入）。
AZURE_CONNECTION_STRING: str = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "")
AZURE_CONTAINER: str = os.getenv("AZURE_STORAGE_CONTAINER", "rss")
AZURE_BLOB_NAME: str = os.getenv("AZURE_BLOB_NAME", f"tencent-author-{AUTHOR_MID}.xml")

# HTTP 请求伪装头。
DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://news.qq.com/",
    "Accept": "application/json, text/plain, */*",
}

# 网络请求超时（秒）。
HTTP_TIMEOUT: float = 15.0
