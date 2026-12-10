# n8n workflows — 只做调度，不做业务

## 设计原则

**n8n 在这个架构里只负责三件事：定时、重试、通知。** 所有业务逻辑都在 `pipelines/` 里，因为：

- 业务逻辑放在 JS Code 节点里，调试成本比 Python 高一个量级；
- 业务逻辑放 n8n 里，将来换编排工具要全部重写；
- n8n 的 Community 版是 Sustainable Use License：**不要让它成为你卖出去的产品的内核**。

判断标准很简单：如果这段逻辑需要单元测试，它就不该写在 n8n 节点里。

## 导入

n8n → Workflows → Import from File → 选择下面的 JSON。

导入后先改一个地方：所有 HTTP Request 的 `url` 默认是 `http://127.0.0.1:8787`，指向本机的 kit 服务。如果 kit 跑在别的机器或容器里，改成实际地址。

## 清单

| 文件 | 触发 | 作用 |
|---|---|---|
| `01-run-one-sku.json` | 手动 | 调 `POST /api/run` 跑一个 SKU manifest |
| `02-weekly-review-export.json` | 每周一 09:00 | 调 `GET /api/export.csv` 拉审核表 |
| `03-daily-pending-reminder.json` | 每天 09:30 | 数待审核条目，推送到你的通知渠道（最后一个节点默认禁用） |

## 前置条件

kit 的 HTTP 服务必须先起来：

```bash
python -m pipelines.cli serve --port 8787
```

## 什么时候才需要更复杂的 n8n

只有同时满足这三条时才值得把逻辑搬进 n8n：

1. 需要连接外部 SaaS（邮件、Slack、Google Sheets、社媒平台）；
2. 有多个客户、每个客户的外部系统不同；
3. 这段编排不需要单元测试，坏了重跑就行。

否则留在 Python 里。

## 不要做的事

- 不要在 n8n 里写 ComfyUI 节点图或 ffmpeg 命令 —— 这两个都有更适合的地方（ComfyUI 自己的 API、`backend_media`）。
- 不要把客户 API Key 写进 n8n 的 Code 节点，用 n8n 的 Credentials。
- 不要给客户开放 n8n 编辑器。给客户的是审核网页，不是工作流编辑器（这也是 n8n 许可的边界）。
