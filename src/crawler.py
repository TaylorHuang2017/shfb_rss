"""腾讯新闻作者主页爬虫。

通过腾讯新闻官方接口拉取目标作者的最新文章列表，提取 RSS 所需字段：
标题、链接、发布时间、封面图片、作者、摘要。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import httpx

from . import config

logger = logging.getLogger(__name__)


@dataclass
class NewsItem:
    """单条新闻条目，对应 RSS 中的一条 entry。

    Attributes:
        guid: 唯一标识，通常使用文章 URL。
        title: 新闻标题。
        link: 文章详情页链接。
        pub_date: 发布时间（带时区，UTC）。
        cover: 封面图片 URL，可为空。
        author: 作者名。
        summary: 摘要文本。
    """

    guid: str
    title: str
    link: str
    pub_date: datetime
    cover: str = ""
    author: str = ""
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        """序列化为可保存的字典。"""
        return {
            "guid": self.guid,
            "title": self.title,
            "link": self.link,
            "pub_date": self.pub_date.isoformat(),
            "cover": self.cover,
            "author": self.author,
            "summary": self.summary,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "NewsItem":
        """从字典反序列化。"""
        return cls(
            guid=raw["guid"],
            title=raw["title"],
            link=raw["link"],
            pub_date=datetime.fromisoformat(raw["pub_date"]),
            cover=raw.get("cover", ""),
            author=raw.get("author", ""),
            summary=raw.get("summary", ""),
        )


@dataclass
class AuthorInfo:
    """作者基础信息。"""

    nick: str = ""
    desc: str = ""
    avatar: str = ""
    suid: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


def _fetch_author_info(client: httpx.Client, mid: str) -> AuthorInfo:
    """请求作者主页信息接口，提取 nick、suid 等。

    Args:
        client: 复用的 httpx 客户端。
        mid: 作者 ID（数字字符串使用 chlid 参数）。

    Returns:
        AuthorInfo: 作者基础信息。
    """
    user_type = "chlid" if mid.isdigit() else "guestSuid"
    params = {user_type: mid}
    resp = client.get(config.USER_HOMEPAGE_API, params=params)
    resp.raise_for_status()
    data = resp.json() or {}
    user = data.get("userinfo") or {}
    return AuthorInfo(
        nick=user.get("nick", ""),
        desc=user.get("user_desc", ""),
        avatar=user.get("shareImg", "") or user.get("head_url", ""),
        suid=user.get("suid", ""),
        raw=user,
    )


def _fetch_news_list(client: httpx.Client, suid: str) -> list[dict[str, Any]]:
    """请求作者的文章列表接口。

    Args:
        client: 复用的 httpx 客户端。
        suid: 作者 suid（来自 getUserHomepageInfo）。

    Returns:
        原始 newslist 数组，列表元素为字典。
    """
    params = {"guestSuid": suid, "tabId": "om_index"}
    resp = client.get(config.NEWS_LIST_API, params=params)
    resp.raise_for_status()
    data = resp.json() or {}
    items = data.get("newslist") or []
    if not isinstance(items, list):
        return []
    return items


def _pick_cover(raw: dict[str, Any]) -> str:
    """从原始字典中挑选合适的封面图字段。

    腾讯新闻不同文章类型字段不一致，按优先级回退取值。

    Args:
        raw: 原始 news 字典。

    Returns:
        封面图 URL，若无可用字段则返回空字符串。
    """
    candidates: list[Any] = [
        raw.get("miniProShareImage"),
        raw.get("miniVideoPic"),
        raw.get("origin_img"),
        raw.get("shareImg"),
    ]
    # thumbnails 通常是 [{url: ...}, ...]
    thumbnails = raw.get("thumbnails") or raw.get("thumbnails_qqnews")
    if isinstance(thumbnails, list) and thumbnails:
        first = thumbnails[0]
        if isinstance(first, dict):
            candidates.append(first.get("url"))
        elif isinstance(first, str):
            candidates.append(first)
    for url in candidates:
        if isinstance(url, str) and url.startswith("http"):
            return url
    return ""


def _normalize_item(raw: dict[str, Any], default_author: str) -> NewsItem | None:
    """将原始字段标准化为 NewsItem。

    Args:
        raw: 接口返回的单条记录。
        default_author: 当 source 缺失时使用的作者名。

    Returns:
        标准化后的 NewsItem；若关键字段缺失则返回 None。
    """
    title = (raw.get("title") or "").strip()
    link = (raw.get("url") or "").strip()
    timestamp = raw.get("timestamp")
    if not title or not link or not timestamp:
        return None
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return None
    pub_date = datetime.fromtimestamp(ts, tz=timezone.utc)

    return NewsItem(
        guid=link,
        title=title,
        link=link,
        pub_date=pub_date,
        cover=_pick_cover(raw),
        author=(raw.get("source") or default_author or "").strip(),
        summary=(raw.get("abstract") or "").strip(),
    )


def fetch_author_articles(mid: str = config.AUTHOR_MID) -> tuple[AuthorInfo, list[NewsItem]]:
    """抓取指定作者的最新文章列表。

    Args:
        mid: 腾讯新闻作者 ID。

    Returns:
        (作者信息, 标准化新闻条目列表)。
    """
    with httpx.Client(headers=config.DEFAULT_HEADERS, timeout=config.HTTP_TIMEOUT, follow_redirects=True) as client:
        author = _fetch_author_info(client, mid)
        if not author.suid:
            logger.warning("未取到作者 suid，mid=%s, raw=%s", mid, author.raw)
            return author, []
        raw_list = _fetch_news_list(client, author.suid)

    items: list[NewsItem] = []
    for raw in raw_list:
        item = _normalize_item(raw, default_author=author.nick)
        if item is not None:
            items.append(item)

    logger.info("作者 %s 抓取到 %d 条文章", author.nick or mid, len(items))
    return author, items
