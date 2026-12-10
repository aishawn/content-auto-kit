# 安装

## 需要什么

| 依赖 | 是否必须 | 说明 |
|---|---|---|
| Python 3.10+ | 必须 | 只用标准库，不装任何 pip 包 |
| ffmpeg / ffprobe | 视频渲染需要 | 只跑文案和图片可以暂时不装 |
| Git | 推仓库需要 | — |
| n8n | 可选 | 只用来定时与通知 |
| ComfyUI | 可选 | 做去 Logo / 复杂图像工作流时才需要 |

## 三步跑通（不花钱）

```bash
cd content-auto-kit

# 1. 自检：告诉你缺什么
python -m pipelines.cli doctor

# 2. 初始化库与目录
python -m pipelines.cli init

# 3. 用 mock 模式跑一个示例 SKU（不调用任何 API）
python -m pipelines.cli run --manifest examples/neelpure-crystal-award/sku.json --mode mock
```

看到 `rows 9` 左右就成功了：3 张场景图 + 3 套平台文案 + 3 条视频计划。

```bash
python -m pipelines.cli list
python -m pipelines.cli export
```

## 开审核台

```bash
python -m pipelines.cli serve --port 8787
```

浏览器打开 http://127.0.0.1:8787 ，可以运行、看结果、通过/退回、导出 CSV。

## 装 ffmpeg

Windows:

```powershell
winget install --id Gyan.FFmpeg -e
# 或
scoop install ffmpeg
```

macOS:

```bash
brew install ffmpeg
```

Linux:

```bash
sudo apt-get install -y ffmpeg fonts-noto-core
```

装完验证：

```bash
ffmpeg -version
ffprobe -version
```

装好后加 `--render-video` 才会真的编码：

```bash
python -m pipelines.cli run --manifest examples/neelpure-crystal-award/sku.json --mode mock --render-video
```

> 示例里的 `clips/*.mp4` 是占位文本文件，**渲染前必须换成真实实拍片段**，否则 ffmpeg 会明确报错。这是故意的：宁可在渲染时报错，也不要在成片里塞假内容。

## 接真实 API

```bash
cp .env.example .env
```

填 `ADVIDAI_HOST` + `ADVIDAI_API_KEY`（复用你已有的图片生成能力），或填
`LLM_BASE_URL` + `LLM_API_KEY` + `LLM_MODEL`（任意 OpenAI 兼容接口出文案）。

然后：

```bash
python -m pipelines.cli run --manifest examples/neelpure-crystal-award/sku.json --mode auto
```

`auto` 的逻辑：有密钥走真实 API，缺密钥自动退回 mock，不会中途炸。

## 复用 backend_media（英文配音 + 对齐字幕）

这是"不复制 AdVidAI 代码"的关键一步：直接调它已有的服务，不重写 TTS。

```bash
# 在 ads/v1 仓库里起 backend_media
cd backend_media && uvicorn app:app --host 127.0.0.1 --port 8801
```

然后 `.env`：

```text
BACKEND_MEDIA_BASE_URL=http://127.0.0.1:8801
```

验证与使用：

```bash
python -m pipelines.cli doctor      # 会显示 backend_media reachable
python -m pipelines.cli run --manifest examples/neelpure-crystal-award/sku.json \
  --mode auto --render-video --voiceover
```

manifest 里需要 `voiceover_text`（英文，18 秒约 45 词）。
配音拿不到时不会中断，会自动退回"用分镜文案当字幕"。

## Docker

```bash
docker compose -f deploy/docker-compose.yml up -d
```

kit 在 `127.0.0.1:8787`，n8n 在 `127.0.0.1:5678`。

## 目录约定

```
clients/<client>/       每个客户一份 markdown 知识（品牌/风格/产品规则）
examples/<sku>/         示例 manifest + 占位素材
skills/                 给 Agent 读的方法论文档
workflows/n8n/          导入用的工作流 JSON
pipelines/              真正执行代码（唯一需要维护的代码）
web/                    审核台
var/                    运行时产物与数据库（已在 .gitignore）
```
