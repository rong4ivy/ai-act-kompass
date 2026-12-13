# AI Act Kompass: one container serving the page and API on port 8000 (put Caddy in front).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf

WORKDIR /app
# CPU-only PyTorch keeps the image small (no CUDA libraries).
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

# The corpus is committed; the search indexes and the embedding model are built into the image,
# so the container needs no network access except to the Mistral API.
COPY data/corpus ./data/corpus
RUN kompass index && chmod -R a+rX /opt/hf

ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
RUN useradd --system --uid 10001 --home /app kompass && mkdir -p /app/var \
    && chown kompass /app/var
USER kompass

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["kompass", "serve", "--host", "0.0.0.0", "--port", "8000"]
