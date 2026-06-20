"""脚本入口：抓取 -> 合并 -> 生成 RSS -> 上传 Blob。

支持环境变量 DRY_RUN=1 进行本地干跑（仅写入 output/feed.xml 不上传）。
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from . import config
from .crawler import fetch_author_articles
from .rss_builder import build_rss_xml, merge_items, parse_existing_feed
from .storage import download_existing_feed, upload_feed

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s - %(message)s"


def _setup_logging() -> None:
    """初始化日志，输出到 stdout，便于 GitHub Actions 直接展示。"""
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, stream=sys.stdout)


def _is_dry_run() -> bool:
    """判断是否处于本地 dry-run 模式。"""
    return os.getenv("DRY_RUN", "").lower() in {"1", "true", "yes"}


def main() -> int:
    """主流程。

    Returns:
        进程退出码：0 表示成功，1 表示无新数据但成功，2 表示抓取失败。
    """
    _setup_logging()
    logger = logging.getLogger("shfb_rss")
    logger.info("开始抓取作者 mid=%s", config.AUTHOR_MID)

    try:
        author, fresh_items = fetch_author_articles(config.AUTHOR_MID)
    except Exception:  # noqa: BLE001 - 网络异常需统一捕获并返回非零退出码
        logger.exception("抓取失败")
        return 2

    if not fresh_items:
        logger.warning("本次未抓到任何文章，仍将基于历史 RSS 重新生成")

    existing_xml = None if _is_dry_run() else download_existing_feed()
    existing_items = parse_existing_feed(existing_xml)
    logger.info("历史条目 %d，新抓条目 %d", len(existing_items), len(fresh_items))

    merged = merge_items(fresh_items, existing_items)
    logger.info("合并后保留条目 %d（最近 %d 天）", len(merged), config.RETENTION_DAYS)

    xml_bytes = build_rss_xml(author, merged)

    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)
    local_path = output_dir / "feed.xml"
    local_path.write_bytes(xml_bytes)
    logger.info("RSS 已写入 %s（%d 字节）", local_path, len(xml_bytes))

    if _is_dry_run():
        logger.info("DRY_RUN=1，跳过 Blob 上传")
        return 0

    url = upload_feed(xml_bytes)
    if url:
        logger.info("RSS 公网地址：%s", url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
