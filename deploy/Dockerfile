FROM python:3.12-slim

# ffmpeg 是唯一必须的系统依赖：切片、调色、拼接、压字幕都靠它。
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

ENV PYTHONUNBUFFERED=1 \
    CONTENT_KIT_VAR=/data \
    CONTENT_KIT_DB=/data/content.db \
    CONTENT_KIT_ASSETS=/data/assets \
    CONTENT_KIT_EXPORTS=/data/exports

VOLUME ["/data"]
EXPOSE 8787

CMD ["python", "-m", "pipelines.cli", "serve", "--host", "0.0.0.0", "--port", "8787"]
