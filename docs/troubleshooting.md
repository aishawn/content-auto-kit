# 排错

## 先跑 doctor

```bash
python -m pipelines.cli doctor
```

它一次性告诉你：Python 版本、ffmpeg/ffprobe 是否可用、provider 是否配置、数据库能不能写。

## 常见问题

### `ffmpeg not found`

只影响 `--render-video`。规划和入库不受影响（会生成 `edl-v*.json`）。

```powershell
winget install --id Gyan.FFmpeg -e
```

装完重开终端，`ffmpeg -version` 有输出才算成功。装在非 PATH 目录就设 `FFMPEG_PATH`。

### `Not enough footage for a 18s video: need 6 distinct shots ... only 4 usable`

这是**设计如此**：不允许同一镜头重复使用。三种解法：

1. 加素材（首选）
2. 调小 `target_video_seconds`（最低 15）
3. 调大 `shot_seconds`（最高 3.5）

### `Manifest missing required keys`

`client` / `sku` / `product` / `assets` 四个字段必须存在。

### `Client context not found`

`clients/<client>/` 下缺三个 md 文件。参考 `clients/neelpure/` 复制一份。

### `ADVIDAI_HOST / ADVIDAI_API_KEY not set`

用了 `--mode auto` 但没有密钥。要么填 `.env`，要么加 `--mode mock`。

### `AdVidAI returned an error: Insufficient credits`

生产环境的积分校验。充值，或在本地 `.env` 里设 `SKIP_CREDIT_CHECK=true` 只对本地生效。

### 图片背景补出来有鬼影 / 产品被改

不要继续调 prompt。先查两件事：

1. 参考图是不是传进去了（AdVidAI 模式要求 `product.images` 是公网 URL）
2. mask 是不是盖住了产品区域

`skills/video-quality-review` 的第一道检查就是产品还原度，不过就退回，不讨论"差不多"。

### 审核台能打开但列表空

```bash
python -m pipelines.cli list
```

如果 CLI 也是空，说明还没跑过 run；如果 CLI 有而网页空，检查是不是把服务起在了不同的工作目录（数据库路径默认相对仓库根）。

### 端口被占用

```bash
python -m pipelines.cli serve --port 8790
```

同时把 n8n 工作流里的 `url` 改成新端口。

## 仍然不行

把这三条贴出来，基本能定位：

```bash
python -m pipelines.cli doctor
python -m pipelines.cli list --limit 5
cat var/exports/*.csv | head -5
```
