# Lakshmi - container for Hugging Face Spaces (Docker SDK) or any Docker host. Listens on $PORT (default 7860).
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
USER user
ENV PATH=/home/user/.local/bin:$PATH PIP_NO_CACHE_DIR=1 ASTRA_DATA_DIR=/home/user/data ASTRA_THEME=teal ASTRA_NO_LOGIN=0 PORT=7860
WORKDIR /home/user/app
COPY --chown=user requirements-portable.txt .
# CPU-only PyTorch (the default Linux wheel pulls ~3 GB of CUDA libraries); same pinned version
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-portable.txt
COPY --chown=user . .
EXPOSE 7860
# --proxy-headers: behind the host's HTTPS proxy, so secure cookies and the Google redirect URI use https
CMD ["sh", "-c", "exec python -m uvicorn server.app:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
