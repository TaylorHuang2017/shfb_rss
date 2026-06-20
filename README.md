# shfb_rss

云端定时爬取腾讯新闻作者主页（默认 `news.qq.com/omn/author/5022388`），生成 RSS 2.0 并发布到 Azure Blob Storage。

## 架构

- **运行平台**：GitHub Actions（cron 触发，**非虚拟机**、零运维）
- **抓取**：腾讯新闻官方 JSON 接口 `getUserHomepageInfo` + `getSubNewsMixedList`
- **RSS**：`feedgen` 生成 RSS 2.0，封面图既写入 `description` 也作为 `enclosure`
- **去重合并**：每次抓取后与 Blob 上既有 RSS 合并，按 GUID 去重，仅保留最近 N 天
- **存储**：Azure Blob Storage（容器开启匿名读后即可作为公开 RSS 订阅地址）

## 调度时间

`.github/workflows/rss.yml` 中的 cron：

| UTC | 北京时间 |
| --- | --- |
| 02:00 | 10:00 |
| 13:00 | 21:00 |

## 本地调试

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DRY_RUN = "1"
python -m src.main
```

`DRY_RUN=1` 模式下不会读写 Blob，仅在 `output/feed.xml` 生成本地 RSS。

## 部署

1. **创建 Azure 存储账户**与一个 Blob 容器（如 `rss`），将容器的 **匿名访问级别** 改为 `Blob (匿名读取访问 blob)`。
2. 在 GitHub 仓库 *Settings → Secrets and variables → Actions* 添加：
   - `AZURE_STORAGE_CONNECTION_STRING`（**Secret**，存储账户的连接字符串）
   - 可选 *Variables*：`AZURE_STORAGE_CONTAINER`、`AZURE_BLOB_NAME`
3. 推送到 `main` 后，工作流会按 cron 自动运行；也可在 *Actions → Build & Publish RSS → Run workflow* 手动触发一次。
4. 订阅地址：`https://<账户>.blob.core.windows.net/<容器>/<blob 名>`，例如 `https://myacct.blob.core.windows.net/rss/tencent-author-5022388.xml`。

## 替换为其他作者

修改工作流中的 `AUTHOR_MID` 与 `AZURE_BLOB_NAME` 即可，无需改代码。
