# RecruitShield backend (FastAPI): rules + EMSCAD statistical baseline, optionally the Adaption-trained Gemma LoRA.
#   docker build -f deploy/backend.Dockerfile --target cpu -t recruitshield-backend:cpu .
#   docker build -f deploy/backend.Dockerfile --target gpu -t recruitshield-backend:gpu .
# One uvicorn worker by design: the model is held in-process and SQLite is single-writer; concurrency is bounded in the app.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    RECRUITSHIELD_DB=/data/recruitshield.sqlite3 RECRUITSHIELD_BASELINE_DIR=/models/baseline HF_HOME=/data/hf
RUN useradd --create-home --uid 10001 rs && mkdir -p /data /models && chown rs:rs /data
WORKDIR /app
COPY demo /app/demo
COPY backend/pyproject.toml backend/pyproject.toml
COPY backend/recruitshield backend/recruitshield
RUN pip install "./backend[ml]"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4)"
USER rs
CMD ["uvicorn", "recruitshield.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]

# CPU fallback: genuine rules + EMSCAD statistical inference; the trained-model channel reports itself unavailable.
FROM base AS cpu

# GPU: PyTorch CUDA 12.8 wheels (bundle the CUDA runtime; the host needs only the NVIDIA driver + container toolkit).
FROM base AS gpu
USER root
COPY requirements-inference-windows.txt /tmp/req-inference.txt
RUN pip install torch --index-url https://download.pytorch.org/whl/cu128 && pip install -r /tmp/req-inference.txt
USER rs
