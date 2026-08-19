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

# Expose ports for documentation (Render uses $PORT, HF Spaces uses 7860, local uses 8000)
EXPOSE 8000 7860 10000

# Health check — probes dynamic $PORT (defaulting to 8000 if not set)
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

# Bind dynamically to $PORT supplied by host (Render/HF Spaces) or default to 8000
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]

