FROM python:3.12-slim

RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ kaggle six

ENV KAGGLE_CONFIG_DIR=/work
WORKDIR /work

# Kaggle Model Proxy 凭证实际有效期约 20 分钟，刷新间隔设 10 分钟
CMD ["sh", "-c", "umask 077 && mkdir -p /root/.kaggle && cp /work/credentials.json /root/.kaggle/credentials.json && chmod 600 /root/.kaggle/credentials.json && while true; do if kaggle benchmarks auth -y --env-file /work/model_proxy.env; then echo kaggle-credentials-refreshed; sleep 600; else echo kaggle-credentials-refresh-failed; sleep 120; fi; done"]
