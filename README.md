# content-auto-kit

给"一个人 + Agent"用的内容自动化工具包：**把开源能力拼起来，自己只维护一层薄控制台。**

面向的场景很具体：一家做欧美市场的高端定制礼品工厂，需要把 3–5 款产品的图片/视频素材，
变成 Instagram / Facebook / TikTok 的成图和英文文案，交人工审核。
测试阶段不接社媒账号、不自动发布。

## 这是什么 / 不是什么

**是**：一套可重复运行的流水线 + 一个审核台 + 一叠客户知识文件（markdown）+ 几个 n8n 调度模板。

**不是**：
- 不是 SaaS。没有多租户、没有计费、没有权限体系。
- 不是工作流引擎。编排只有"按顺序调几步"，不是可视化拖拽。
- 不是发布工具。这一期不连任何社媒账号。
- 不是模型供应商。图片/文案都通过 provider 适配器调用现成能力。

## 架构

```
       ┌─────────────────────────────────────────────┐
       │  客户只看到这一层：上传 / 看结果 / 通过 / 退回  │  web/  (stdlib, 3 个接口)
       └───────────────────────┬─────────────────────┘
                               │
       ┌───────────────────────▼─────────────────────┐
       │  唯一要维护的代码：pipelines/                │
       │  manifest → 场景图 → 平台文案 → EDL → 渲染   │
       │                  → 内容表 → CSV              │
       └───────┬───────────────────────────┬─────────┘
               │                           │
   ┌───────────▼──────────┐    ┌───────────▼──────────────┐
   │ 图片：AdVidAI /      │    │ 视频：ffmpeg             │
   │ provider API         │    │ (切片→调色→拼接→字幕)     │
   │ 需要复杂流程再加     │    │ 需要 AI 补镜头再加        │
   │ ComfyUI              │    │ image-to-video            │
   └──────────────────────┘    └──────────────────────────┘
               │
   ┌───────────▼──────────┐    ┌──────────────────────────┐
   │ 文案：任意 OpenAI     │    │ 调度：n8n（只做定时/通知） │
   │ 兼容接口 + skills     │    │ 或一个 cron 就够          │
   └──────────────────────┘    └──────────────────────────┘
```

## 快速开始

```bash
cd content-auto-kit
python -m pipelines.cli doctor                                   # 看缺什么
python -m pipelines.cli init                                     # 建库和目录
python -m pipelines.cli run --manifest examples/neelpure-crystal-award/sku.json --mode mock
```

然后：

```bash
python -m pipelines.cli serve --port 8787     # 审核台 http://127.0.0.1:8787
python -m pipelines.cli list                   # 命令行看结果
python -m pipelines.cli export                 # 导出审核 CSV
```

`--mode mock` 不调用任何 API、不花钱，用来验证流程和给客户演示界面。
产物是带 MOCK 水印的占位 SVG + 模板文案，**故意不能被误当成成品**。

接真实能力：

```bash
cp .env.example .env     # 填 ADVIDAI_HOST/KEY 或 LLM_BASE_URL/KEY
python -m pipelines.cli run --manifest ... --mode auto --render-video
```

详见 [安装](docs/installation.md) · [运维](docs/operations.md) · [排错](docs/troubleshooting.md)。

## 目录

```
pipelines/            ← 唯一需要维护的代码（Python 标准库，零 pip 依赖）
  cli.py                doctor / init / run / list / review / export / serve
  manifest.py           SKU manifest 校验
  client_context.py     读取 clients/<client>/ 的品牌知识
  store.py              sqlite 内容表 + CSV 导出
  runner.py             编排与失败策略
  providers/            mock / advidai / llm 适配器
  steps/                scenes / copy / video_plan / video_render
web/                  审核台（stdlib http.server + 单页 HTML）
clients/<client>/     品牌档案、文案风格、产品与合规规则（markdown）
skills/               给 Agent 读的方法论（文案、产品理解、品牌语气、成片验收）
workflows/n8n/        导入用的调度模板 + 边界说明
comfyui/              什么时候才该上 ComfyUI
examples/             示例 SKU manifest + 占位素材
deploy/               Dockerfile + docker-compose
docs/                 安装 / 运维 / 排错
```

## 五个组件各自的活

| 组件 | 角色 | 你做什么 | 你**不**做什么 |
|---|---|---|---|
| `pipelines/` | 控制面 | 维护这一份代码 | 不重写工作流引擎 |
| n8n | 定时、重试、通知 | 导入 3 个模板 | 不把业务逻辑写进节点 |
| ComfyUI | 复杂图像工作流 | 用时再开（RunPod 按需） | 不自建常驻 GPU |
| Marketing Skills | 方法论 | 改造成 `skills/` 里的本地版本 | 不整套平行安装第二份 |
| DSH / Codex | 你的驾驶舱 | 研究、改配置、写文档 | 不进客户的生产依赖 |

## 三条硬规则（这是质量的关键）

1. **镜头保序**：按 manifest 顺序剪，不随机打乱。
2. **单镜头 2.5–3.5 秒**，且**不允许同一镜头在一条片里复用**。素材不够就报错，
   不要用重复帧凑时长——那是"看着像视频的幻灯片"。
3. **产品主体零生成**。场景图只改背景/光线/构图；去 Logo 只补被遮挡区域。
   任何改动产品形状、刻字、材质的产物直接退回。

## 为什么不把业务逻辑放 n8n

- n8n 的 Community 版是 **Sustainable Use License**：可以自用、可以替客户跑固定流程，
  但**不能**让它成为你卖出去的产品的内核，也不能让客户自己进编辑器改流程。
- JS Code 节点里写业务逻辑，调试和测试成本比 Python 高一个量级。
- 换编排工具时，Python 里的逻辑一行不用改。

所以 n8n 只负责"什么时候跑、失败了重试、跑完通知"，判断逻辑全在 `pipelines/`。
细节见 [workflows/n8n/README.md](workflows/n8n/README.md)。

## 测试

零依赖，标准库 unittest：

```bash
python -m unittest discover -s tests -v
```

12 个用例覆盖两处最容易悄悄坏掉的地方：

- **EDL 规则**：镜头不重复、三条片不相同、时长/节奏上下限、素材不足必须报错而不是循环复用。
- **backend_media 适配器**：对着一个本地桩服务验证 base64 音频解码、SRT 生成、语音参数透传、服务不可达时的可读报错。

## 与现有 AdVidAI 项目的关系：调用，不复制

不 fork 那个 Next.js 应用，但**它的服务能力全部复用**。判据是"这段能力是否有状态、是否已经有稳定接口"：

| AdVidAI 里已有的 | 复用方式 | 为什么不是复制 |
|---|---|---|
| 图片生成（image-to-image / 2k-4k） | [providers/advidai.py](pipelines/providers/advidai.py) 调 `POST /api/actions/ai.image.generate_and_wait` | provider 适配器一换就走，复制过来只会多一份要同步的模型列表 |
| 英文配音 + 字级字幕（edge-tts / Azure） | [services/backend_media.py](pipelines/services/backend_media.py) 调 `POST /api/media/tts`，拿回音频 + 对齐好的 SRT | TTS 的语音清单、限速、失败重试都在服务端，复制等于重写一遍 |
| 字幕排版 | 同上 `/api/media/subtitles`（不想配音、只要字卡时） | 同上 |
| 素材搜索（Pexels/Pixabay） | 调 `/api/materials/search`（需要 B-roll 时再接） | 已有的成对逻辑 |
| 视频合成 | **不复用**，kit 自己排 EDL 再渲染 | backend_media 的 compose 会把每段截到 5s 再随机循环凑时长，正是我们要去掉的行为 |

用法：

```bash
# .env 里设 BACKEND_MEDIA_BASE_URL，然后
python -m pipelines.cli run --manifest ... --mode auto --render-video --voiceover
```

加了 `--voiceover` 之后流程变成：先要配音 → 用配音时长决定成片长度 → 按 EDL 有序剪辑 → 压入对齐好的字幕 → 混音。配音拿不到时会自动退回"用分镜文案当字幕"，不会中断整个 run。

这样两边可以各自演进：kit 换 provider 不影响 AdVidAI，AdVidAI 升级配音模型 kit 自动受益。

## 两种交付方式

| | A. 工作流包 | B. 托管网页 |
|---|---|---|
| 客户看到 | JSON + 部署脚本 | 一个审核网页 |
| 客户需要技术能力 | 需要 | 不需要 |
| 你承担服务器 | 否 | 是 |
| 适合 | 有技术团队的企业 | 普通企业运营人员 |

**默认选 B**（本期 NeelPure 就是 B），因为付费测试阶段客户只关心"能不能出东西"。
无论哪种，都**不要**把 n8n 编辑器开放给客户。

## 现在还没做的

按优先级排列，都不是"忘了"，是刻意留到需要时再做：

1. **去 Logo 的 inpaint 步骤** —— 需要客户书面授权 + 人工确认，目前是半自动流程。
2. **ComfyUI 接入** —— 等 provider 表达不了工作流时再上（见 `comfyui/README.md`）。
3. **AI 补镜头（image-to-video）** —— 实拍不够时再加，走已有 provider 即可。
4. **社媒发布** —— 测试阶段明确不做；将来接 Postiz，接口隔离在 provider 层。
5. **语音配音与字级对齐** —— 当前字幕来自分镜文案，不是语音对齐。

## 推送到 GitHub

仓库已在本地初始化并完成首次提交（`main` 分支），remote 指向
`https://github.com/aishawn/content-auto-kit.git`。**只差最后一步 push**：

```bash
cd content-auto-kit
git push -u origin main
```

如果你在别的机器上重建，等价命令是：

```bash
git init && git add . && git commit -m "feat: content-auto-kit v0.1"
git branch -M main
git remote add origin https://github.com/aishawn/content-auto-kit.git
git push -u origin main
```

推送前确认 `.env` 没有被提交（`.gitignore` 已排除），也确认 `var/` 没进仓库。
实拍素材不要进 Git：放到对象存储或本地目录，用绝对路径或 URL 在 manifest 里引用。

## 路线图

- [x] manifest → 场景图 → 平台文案 → EDL → 内容表 → CSV
- [x] mock 模式全链路可跑（零成本验证）
- [x] 审核台 + 审核状态流转
- [x] n8n 调度模板
- [ ] `--render-video` 用真实素材跑通（等客户素材）
- [ ] inpaint 步骤（等授权流程）
- [ ] ComfyUI 接入（等遇到 provider 表达不了的工作流）
- [ ] Postiz 发布（等测试期结束）
