# 日常运维

## 一次交付的完整循环

```
客户给素材 + 产品信息
   ↓ 你把它写成一个 sku.json（10 分钟）
python -m pipelines.cli run --manifest ... --mode auto --render-video
   ↓ 产物进内容表，状态 ready_for_review
审核台逐条看：图 / 视频 / 文案
   ↓ 通过 or 退回（退回要写原因）
python -m pipelines.cli export   →  发客户确认
```

## 新增一个客户

1. 建 `clients/<client>/` 三个文件：`brand-profile.md`、`content-style.md`、`product-rules.md`
2. 参考 `clients/neelpure/` 的写法：**只写可判定的事实与规则，不写形容词**
3. 跑一次 mock，看输出的钩子和语气对不对，再改规则
4. 规则稳定后，才接真实 API

新增客户不需要改任何 Python 代码。这是这套东西能复制给多家的前提。

## 新增一个 SKU

在 `examples/<name>/` 下建 `sku.json` + 素材目录。字段含义：

| 字段 | 作用 | 注意 |
|---|---|---|
| `client` | 决定读哪份客户知识 | 必须与 `clients/` 目录同名 |
| `sku` | 产物命名与审核表分组 | 稳定不变，别用中文 |
| `product.*` | 文案的事实来源 | 空的字段宁可不填，不要猜 |
| `product.images` | 图生图的参考图 URL | AdVidAI 模式需要公网可访问地址 |
| `product.sensitive_marks` | 需移除的敏感元素清单 | 与授权记录配套 |
| `assets[].caption` | 视频字幕文本 | 一行别超 24 字符 |
| `target_video_seconds` | 成片目标时长 | 会被 clamp 到 15–30 秒 |
| `shot_seconds` | 单镜头时长 | 会被 clamp 到 2.5–3.5 秒 |
| `video_count` | 出几条片 | 素材不足会直接报错，不会循环复用 |

素材数量的硬约束：`ceil(target_video_seconds / shot_seconds)` 个**不重复**片段。
例如 18 秒 / 3 秒 = 6 个片段/条；出 3 条最好准备 8 个以上。

## 重跑语义

- 每次 `run` 都是一个新的 `run_id`，旧记录不删。审核表里按 `run_id` 可以区分批次。
- 想重跑一个 SKU：直接再跑一次，然后在审核台只看最新 run。
- 想只重做一部分：`--skip scenes,copy` 或 `--skip video`。
- 单步失败不会污染表：失败的步骤只写 warning，成功的条目照常入库。

## 哪些环节故意保留人工

| 环节 | 为什么不全自动 |
|---|---|
| 去 Logo / 敏感信息 | 需要授权记录，且必须人工确认"产品没被改" |
| 选片 | 自动挑高光镜头目前不可靠，人工指定 3–5 个片段的成本更低 |
| 文案终审 | 平台敏感词、客户事实错误只有人能兜住 |
| 成片验收 | 用 `skills/video-quality-review` 五道检查，缺一项就退回 |

这套流程的目标是"每条内容的人工时间从 40 分钟降到 8 分钟"，不是"零人工"。
对客户也要这样讲，否则验收时预期会崩。

## 成本怎么估

- mock 模式：0 元，用于流程验证和给客户演示界面。
- 图片：按 provider 单张计价 × 3 张/SKU。
- 文案：按 token 计价，一个 SKU 三平台约几千 token。
- 视频：ffmpeg 本地渲染，只有机器时间；如果用 AI 补镜头才产生模型费用。

给客户的报价里要把"人工审核时间"算进去，那是这套交付真正的成本项。

## 备份

只需要备份两样：

1. `var/content.db`（内容表与审核状态）
2. `clients/`（客户知识与规则）

产物文件（`var/assets/`）可以重跑，不必备份。
