# ── Mule Shield Backend — Production Dockerfile ─────────────────────────────
# Targets:
#   Render free web service  (auto-detects $PORT, default 8000)
#   Hugging Face Spaces      (expects port 7860)
#
# Build: docker build -t mule-shield-backend .
# Run:   docker run -p 7860:7860 -e DATABASE_URL=... mule-shield-backend

FROM python:3.11-slim

# System deps for asyncpg native compilation
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (layer-cached unless requirements.txt changes)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY . .

# Create data directory for model weights and generated datasets
RUN mkdir -p data

# HF Spaces requires port 7860; Render injects $PORT at runtime
ENV PORT=7860

# Health check — Render and HF Spaces both probe this
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:${PORT}/health || exit 1

EXPOSE 7860

CMD uvicorn main:app --host 0.0.0.0 --port ${PORT}
