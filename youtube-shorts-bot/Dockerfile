FROM python:3.11-slim

# ── System deps ──────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    fonts-dejavu-core \
    libglib2.0-0 libsm6 libxext6 libxrender-dev libgomp1 \
    curl unzip \
    && rm -rf /var/lib/apt/lists/*

# ── Deno (yt-dlp needs it to bypass YouTube bot detection) ───
RUN curl -fsSL https://deno.land/install.sh | sh
ENV DENO_INSTALL=/root/.deno
ENV PATH=$DENO_INSTALL/bin:$PATH

WORKDIR /app

# ── Python dependencies ──────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Application code ─────────────────────────────────────────
COPY bot/      ./bot/
COPY pipeline/ ./pipeline/

# ── Optional: pre-baked cookies (can also pass via env var) ──
COPY youtube_cookies.txt* ./

# ── Font cache + runtime dirs ─────────────────────────────────
RUN fc-cache -fv && mkdir -p /app/sessions /app/music

# ── Environment ──────────────────────────────────────────────
ENV PIPELINE_DIR=/app/pipeline
ENV PYTHONPATH=/app/bot:/app/pipeline

CMD ["python", "bot/bot.py"]
