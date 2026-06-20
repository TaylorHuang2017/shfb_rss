"""Azure Blob Storage 客户端封装。

提供 RSS XML 的下载与上传能力。当连接字符串未配置时返回 None / no-op，
便于本地 dry-run 模式调试。
"""
from __future__ import annotations

import logging

from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobServiceClient, ContentSettings

from . import config

logger = logging.getLogger(__name__)


def _get_blob_client():
    """构造 Blob 客户端；未配置连接串时返回 None。"""
    if not config.AZURE_CONNECTION_STRING:
        logger.info("AZURE_STORAGE_CONNECTION_STRING 未设置，跳过 Blob 操作")
        return None
    service = BlobServiceClient.from_connection_string(config.AZURE_CONNECTION_STRING)
    return service.get_blob_client(container=config.AZURE_CONTAINER, blob=config.AZURE_BLOB_NAME)


def download_existing_feed() -> bytes | None:
    """下载已有的 RSS XML。

    Returns:
        XML 字节串；若 Blob 不存在或未配置则返回 None。
    """
    client = _get_blob_client()
    if client is None:
        return None
    try:
        downloader = client.download_blob()
        data = downloader.readall()
        logger.info("已读取既有 RSS（%d 字节）", len(data))
        return data
    except ResourceNotFoundError:
        logger.info("Blob 尚不存在，将作为首次发布")
        return None


def upload_feed(xml_bytes: bytes) -> str | None:
    """上传 RSS XML 到 Blob，覆盖同名文件。

    Args:
        xml_bytes: 待上传的 RSS XML。

    Returns:
        Blob 的 URL（若上传成功且可获取）；未配置时返回 None。
    """
    client = _get_blob_client()
    if client is None:
        return None
    content_settings = ContentSettings(
        content_type="application/rss+xml; charset=utf-8",
        cache_control="public, max-age=300",
    )
    client.upload_blob(xml_bytes, overwrite=True, content_settings=content_settings)
    logger.info("已上传 RSS 到 Blob：%s", client.url)
    return client.url
