"""RSS 生成与增量合并。

将 NewsItem 列表渲染为 RSS 2.0 XML，并支持与既有 RSS（来自 Blob）合并去重，
保留最近 N 天条目。
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Iterable
from xml.etree import ElementTree as ET

from feedgen.feed import FeedGenerator

from . import config
from .crawler import AuthorInfo, NewsItem

logger = logging.getLogger(__name__)


def merge_items(
    new_items: Iterable[NewsItem],
    existing_items: Iterable[NewsItem],
    retention_days: int = config.RETENTION_DAYS,
) -> list[NewsItem]:
    """按 guid 去重合并，并按发布时间倒序保留最近 N 天的条目。

    Args:
        new_items: 本次抓取到的条目。
        existing_items: 上次 RSS 中的历史条目。
        retention_days: 保留最近多少天的条目。

    Returns:
        合并、去重、过滤后的条目列表（按 pub_date 降序）。
    """
    by_guid: dict[str, NewsItem] = {}
    # 历史先入，新数据覆盖（标题或封面可能更新）。
    for item in existing_items:
        by_guid[item.guid] = item
    for item in new_items:
        by_guid[item.guid] = item

    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=retention_days)
    merged = [it for it in by_guid.values() if it.pub_date >= cutoff]
    merged.sort(key=lambda it: it.pub_date, reverse=True)
    return merged


def build_rss_xml(author: AuthorInfo, items: list[NewsItem]) -> bytes:
    """根据作者信息和条目列表生成 RSS 2.0 XML 字节串。

    Args:
        author: 作者信息，用于 channel 元数据。
        items: 已合并去重的条目列表。

    Returns:
        UTF-8 编码的 RSS XML 字节串。
    """
    fg = FeedGenerator()
    fg.title(author.nick or config.RSS_TITLE_FALLBACK)
    fg.link(href=config.AUTHOR_PAGE_URL, rel="alternate")
    fg.description(author.desc or f"腾讯新闻作者 {author.nick or config.AUTHOR_MID} 的最新文章")
    fg.language(config.RSS_LANGUAGE)
    fg.generator("shfb_rss / feedgen")
    if author.avatar:
        fg.image(url=author.avatar, title=author.nick or config.RSS_TITLE_FALLBACK, link=config.AUTHOR_PAGE_URL)
    fg.lastBuildDate(datetime.now(tz=timezone.utc))

    for item in items:
        fe = fg.add_entry(order="append")
        fe.guid(item.guid, permalink=True)
        fe.title(item.title)
        fe.link(href=item.link)
        if item.author:
            # RSS 2.0 author 要求 email 格式，使用 dc:creator 更通用，feedgen 通过 author dict 兼容。
            fe.author({"name": item.author})
        fe.pubDate(item.pub_date)

        # 描述：封面图 + 摘要。
        description_parts: list[str] = []
        if item.cover:
            description_parts.append(
                f'<p><img src="{item.cover}" referrerpolicy="no-referrer" style="max-width:100%"/></p>'
            )
        if item.summary:
            description_parts.append(f"<p>{item.summary}</p>")
        if not description_parts:
            description_parts.append(f'<p><a href="{item.link}">{item.title}</a></p>')
        fe.description("".join(description_parts))

        if item.cover:
            # 大多数 RSS 阅读器支持 enclosure 作为媒体附件。
            fe.enclosure(item.cover, 0, "image/jpeg")

    return fg.rss_str(pretty=True, encoding="utf-8")


def parse_existing_feed(xml_bytes: bytes | None) -> list[NewsItem]:
    """从既有 RSS XML 中解析出历史条目。

    Args:
        xml_bytes: 已存在的 RSS XML 字节串，None 或空则视为无历史。

    Returns:
        历史条目列表；解析失败时返回空列表（不抛异常，避免阻塞流程）。
    """
    if not xml_bytes:
        return []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        logger.warning("既有 RSS 解析失败，将忽略历史: %s", exc)
        return []

    channel = root.find("channel")
    if channel is None:
        return []

    items: list[NewsItem] = []
    for item_el in channel.findall("item"):
        title = (item_el.findtext("title") or "").strip()
        link = (item_el.findtext("link") or "").strip()
        guid = (item_el.findtext("guid") or link).strip()
        pub_date_str = (item_el.findtext("pubDate") or "").strip()
        description = (item_el.findtext("description") or "").strip()
        author_el = item_el.findtext("author") or ""
        # dc:creator
        ns = {"dc": "http://purl.org/dc/elements/1.1/"}
        creator = item_el.findtext("dc:creator", default="", namespaces=ns)
        author_name = (creator or author_el or "").strip()

        if not title or not link or not pub_date_str:
            continue

        try:
            from email.utils import parsedate_to_datetime

            pub_date = parsedate_to_datetime(pub_date_str)
            if pub_date.tzinfo is None:
                pub_date = pub_date.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue

        cover = ""
        enclosure = item_el.find("enclosure")
        if enclosure is not None:
            cover = enclosure.attrib.get("url", "")

        items.append(
            NewsItem(
                guid=guid,
                title=title,
                link=link,
                pub_date=pub_date,
                cover=cover,
                author=author_name,
                summary=description,
            )
        )
    return items
