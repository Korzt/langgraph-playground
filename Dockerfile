# agentlab API: RAG over the CBO outlook, answering with page citations.
# Multi-stage: dependencies and the embedding model are built in a venv, then copied into
# a slim runtime that runs as a non-root user. Every wheel is prebuilt, so no compilers.

FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /build
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-deps .
# Bake the embedding model into the image, so start-up needs no download.
ENV FASTEMBED_CACHE_PATH=/opt/fastembed
RUN python -c "from agentlab.config import Config; from fastembed import TextEmbedding; TextEmbedding(Config().embedding_model)"

FROM python:3.12-slim
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /data && chown app /data
COPY --from=build /opt/venv /opt/venv
COPY --from=build --chown=app /opt/fastembed /opt/fastembed
WORKDIR /app
COPY prompts ./prompts
COPY resources ./resources
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/opt/fastembed \
    PROMPTS_DIR=/app/prompts \
    RAG_DOCUMENT=/app/resources/cbo-budget-and-economic-outlook.pdf \
    CHROMA_DIR=/data/chroma \
    DRAFTS_DIR=/data/drafts
USER app
EXPOSE 8000
# Start-up builds the vector store on first run (a minute or so on CPU), hence the grace.
HEALTHCHECK --interval=15s --timeout=5s --start-period=180s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]
CMD ["uvicorn", "agentlab.api:app", "--host", "0.0.0.0", "--port", "8000"]
