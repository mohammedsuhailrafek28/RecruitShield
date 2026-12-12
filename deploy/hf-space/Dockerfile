# Hugging Face Docker Space (single container): Next.js on :7860 (public), FastAPI on 127.0.0.1:8000 (internal only).
# Hardware: "Nvidia L4" recommended (bf16 = the evaluated configuration). Without a GPU it runs the CPU fallback.
# Copy to the Space repository root as ./Dockerfile together with the project files (see docs/deployment/CLOUD_DEPLOYMENT.md).
FROM node:22-slim AS web
ENV RECRUITSHIELD_API_URL=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1
WORKDIR /repo
COPY reports reports
COPY demo demo
COPY configs configs
COPY frontend-stitch/package.json frontend-stitch/package-lock.json frontend-stitch/
RUN cd frontend-stitch && npm ci
COPY frontend-stitch frontend-stitch
RUN cd frontend-stitch && npm run build

FROM python:3.12-slim
ARG WITH_GPU=1
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 NEXT_TELEMETRY_DISABLED=1 NODE_ENV=production
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY --from=web /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx && useradd -m -u 1000 user
WORKDIR /app
COPY backend/pyproject.toml backend/pyproject.toml
COPY backend/recruitshield backend/recruitshield
COPY requirements-inference-windows.txt /tmp/req-inference.txt
RUN pip install "./backend[ml]" huggingface_hub \
 && if [ "$WITH_GPU" = "1" ]; then pip install torch --index-url https://download.pytorch.org/whl/cu128 && pip install -r /tmp/req-inference.txt; fi
COPY --from=web --chown=user /repo/frontend-stitch /app/web
COPY --chown=user deploy/hf-space/start.sh /app/start.sh
USER user
ENV HOME=/home/user RECRUITSHIELD_PUBLIC_DEMO=1 RECRUITSHIELD_TRUST_PROXY=1
EXPOSE 7860
CMD ["bash", "/app/start.sh"]
