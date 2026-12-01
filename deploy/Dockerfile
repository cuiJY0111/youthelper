FROM python:3.11-slim

# 优题助手后端镜像：跑在 NAS / 常开小主机 / 云服务器上，电脑关机也能用。
# 核心 HTTP 层只用标准库，这里额外装 edge-tts（口语题合成录音要联网）。
WORKDIR /app

COPY youthelper/ /app/youthelper/
COPY desktop.py run.py /app/

RUN pip install --no-cache-dir edge-tts

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    YOUTHELPER_HOME=/data \
    YOUTHELPER_TOKEN="" \
    YOUTHELPER_PASSWORD=""

VOLUME ["/data"]
EXPOSE 8770

# 口令从环境变量注入，不落盘；访问令牌没设就不校验（只在本机用时建议设上）。
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8770/api/ping',timeout=4).status==200 else 1)"

CMD ["python", "-m", "youthelper", "web", "--host", "0.0.0.0", "--port", "8770"]