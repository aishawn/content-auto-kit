# 交接文档 — content-auto-kit v0.1

> 交接对象：几周后的自己，或接手这个项目的第二个人。
> 目标：读完 10 分钟，能独立跑起来，并且知道哪里**不能**想当然。

## 一句话说清这是什么

把一份 `sku.json`（产品 + 素材 + 平台）变成 Instagram / Facebook / TikTok 的**场景图 + 英文文案 + 15–30 秒视频计划**，
全部落到一张可人工审核的内容表，并能导出 CSV 给客户。

**现状**：mock 全链路已验证；真实 API（图片/文案/配音）已接好但未对着生产服务验收。

| 事实 | 值 |
|---|---|
| 仓库 | https://github.com/aishawn/content-auto-kit （私有，`main` 已同步） |
| 本地 | `C:\shawn\1code\1project-new\content-auto-kit` |
| 提交 | 4 个，55 个受控文件 |
| 代码量 | `pipelines/` + `web/` 约 1980 行 Python，**零 pip 依赖** |
| 测试 | 12 个用例，`python -m unittest discover -s tests` |
| 一个 SKU 产出 | 9 行（3 图 + 3 文案 + 3 视频计划） |

## 五分钟接手

```bash
cd C:\shawn\1code\1project-new\content-auto-kit

python -m pipelines.cli doctor        # 告诉你缺什么（当前会报 ffmpeg 缺失）
python -m pipelines.cli run --manifest examples/neelpure-crystal-award/sku.json --mode mock
python -m unittest discover -s tests  # 12 个用例应全绿
python -m pipelines.cli serve --port 8787   # 审核台 http://127.0.0.1:8787
```

`--mode mock` 不花钱、不要密钥。产物是带 MOCK 水印的占位 SVG + 模板文案，**故意不能被误当成成品**。

## 已验证 vs 未验证

诚实区分，避免下一个人以为都验过了。

### 已验证（有具体证据）

| 项 | 怎么验的 | 结果 |
|---|---|---|
| mock 全链路 | `run --mode mock` | 9 行：3 图 / 3 文案 / 3 视频计划 |
| EDL 三条硬规则 | 12 个单元测试 | 镜头不重复、三条片不雷同、时长与节奏在范围内 |
| 素材不足的处理 | 单元测试 + 手工 | 直接报错并给出三种解法，不会循环复用 |
| 审核台 5 个接口 | 起服务 + HTTP 请求 | 列表 / 改状态 / 页面 / CSV / 媒体文件均 200 |
| 路径穿越防护 | 请求 `C:\Windows\win.ini` | 403 |
| 网页触发 = CLI 路径 | `POST /api/run` | 与 CLI 同一份 `run_pipeline`，`inserted` 一致 |
| n8n 模板 | 图可达性脚本 | 3 个工作流均从 trigger 可达、无悬空引用 |
| backend_media 适配器 | 对本地桩服务 6 个用例 | base64 解码、SRT 生成、参数透传、不可达报错 |
| 全新克隆 | 删掉 `var/` 重跑 | 通过，`git status` 干净 |
| 编码 | 逐字节校验 | 全部 UTF-8、无 BOM |

### 未验证（别当成已完成）

| 项 | 为什么没验 | 需要什么 |
|---|---|---|
| `--render-video` 真机渲染 | 本机无 ffmpeg，示例片段是占位文本文件 | 装 ffmpeg + 换真实素材 |
| `--voiceover` 对真实服务 | backend_media 未启动（依赖未装） | 起服务 + `BACKEND_MEDIA_BASE_URL` |
| 真实素材的产图/成片质量 | 没有客户素材 | 客户给 3–5 款产品素材 |
| 5 SKU 批量 | 只有一个示例 manifest | 批量 manifest |
| Docker 构建 | 未构建 | `docker compose -f deploy/docker-compose.yml up` |
| macOS / Linux | 只在 Windows 验过 | 换平台跑一次 tests |

## 谁的活是谁的

| 组件 | 负责 | 不负责 |
|---|---|---|
| `pipelines/` | 全部业务判断：prompt 组装、EDL、审核状态、CSV | 不做编排 UI、不做模型网关 |
| `web/` | 3 个接口 + 1 个页面 | 不做登录、权限、多租户 |
| n8n | 定时、重试、通知 | 不承载业务逻辑（见下） |
| backend_media（AdVidAI） | 英文配音、字幕对齐、ASR、帧分析 | 不负责剪辑顺序 |
| ComfyUI | 复杂多步图像工作流 | 未接入，只在必要时上用 |
| ffmpeg | 切片、调色、拼接、压字幕、混音 | — |

## 五个关键决策（以及为什么）

1. **业务逻辑放 Python，不放 n8n。**
   n8n 社区版是 Sustainable Use License：可以替客户跑固定流程，但**不能**成为你卖的产品内核，也不能让客户进编辑器改。另一个原因更实际：Code 节点里的逻辑没法单测。

2. **先出 EDL 再渲染。**
   `video_plan.py` 是纯 Python，没有 ffmpeg 也能验证"镜头顺序对不对、有没有重复"。渲染是最后一步，坏了不影响前面所有产物。

3. **mock 优先，且 mock 产物带水印。**
   零成本就能给客户演示界面、给老板看流程，同时不可能被误发出去。

4. **对 AdVidAI 只调用、不复制。**
   配音和字幕走 `POST /api/media/tts`；图片走 `ai.image.generate_and_wait`。
   **唯一故意不复用的是** `compose/short-ad`——它把每段截到 5 秒再随机打乱循环凑时长，那正是我们要替换的行为。

5. **独立仓库，放在 `ads/v1` 之外。**
   嵌在父仓库里会多一个未跟踪的嵌套 `.git`，长期污染 `git status`，也容易误提交。

## 已知坑（按踩到的顺序）

| 现象 | 原因 | 处理 |
|---|---|---|
| `ffmpeg not found` | 本机没装 | `winget install --id Gyan.FFmpeg -e`；不加 `--render-video` 时不影响其余流程 |
| 渲染时报"不是有效视频" | `examples/**/clips/*.mp4` 是**占位文本文件** | 换真实片段；故意不塞假视频 |
| `Cannot reach backend_media` | 服务没起 / 端口不对 | 起 `uvicorn app:app --port 8801`；不接配音就别说 `--voiceover` |
| 中文/破折号在 CMD 里变乱码 | Windows 控制台代码页 | 已在 `cli.py` 强制 stdout UTF-8；文件本身一直是 UTF-8 |
| n8n 工作流调不通 | 模板里 URL 硬编码 `127.0.0.1:8787` | 改端口后同步改三个 JSON |
| `var/` 删了会怎样 | 只存运行时产物和审核状态 | 可删，重跑生成；**`clients/` 不能删**，那是客户知识 |

## 跨仓库契约（重要）

`backend_media` 的 `TtsRequest` / `TtsResponse` / `TtsSrtCue` 现在是**跨仓库契约**：

- kit 依赖 `POST /api/media/tts` 返回 `contentBase64` / `duration` / `srtCues`（或 `srt`）。
- 改这几个字段名或语义，**会静默打断 kit 的配音链路**。
- 验证方式：改完在 kit 里跑 `python -m pipelines.cli doctor`（看 reachable）+ 一次 `--voiceover`。

## 文件地图（想改什么去哪儿）

| 想改 | 改这里 |
|---|---|
| 场景图的 prompt 与方法 | `pipelines/config.py` 的 `SCENE_PRESETS` + `pipelines/steps/scenes.py` |
| 各平台文案规格 | `pipelines/steps/copy.py` 的 `PLATFORM_SPECS` |
| 镜头节奏 / 时长上下限 | `pipelines/steps/video_plan.py` 顶部常量 |
| 调色与字幕样式 | `pipelines/steps/video_render.py` 的 `COLOR_GRADE` / `style` |
| 审核表字段 | `pipelines/store.py` 的 `CSV_COLUMNS` + `SCHEMA` |
| 客户口径（语气/禁忌/尺寸） | `clients/<client>/*.md`（**不需要改代码**） |
| 新增一个客户 | 复制 `clients/neelpure/` 改内容 |
| 审核台界面 | `web/static/index.html` |

## 交给别人（或客户）之前

- [ ] `.env` 没提交（`.gitignore` 已排除，但仍要确认一次）
- [ ] `examples/**/clips/` 里的占位片段已换成真实素材，或明确告知对方这是占位
- [ ] 客户 Logo/姓名授权的书面记录已归档，再跑去 Logo 步骤
- [ ] n8n 三个模板的 URL 改成实际地址
- [ ] 8787 端口不要直接暴露公网，前面加鉴权反代
- [ ] `var/content.db` 是否需要一并交付（里面有审核状态）

后续怎么走、按什么优先级排，见 [next-steps.md](next-steps.md)。
