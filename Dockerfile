# ── Noctomoth Discord Bot ─────────────────────────────────────────────────────
FROM python:3.12-slim

# System dependencies:
#   ffmpeg      – audio encoding/decoding for discord.py voice
#   libopus-dev – Opus codec required by discord.py[voice]
#   libffi-dev  – PyNaCl native build
#   gcc         – compile native extensions
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        libopus-dev \
        libffi-dev \
        gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (layer cache friendly)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy bot source
COPY bot.py .
#COPY prompt.py .

# Voice line folders are mounted at runtime (see docker-compose.yml)
# but we create empty placeholders so the image is self-contained for testing
RUN mkdir -p voice-start voice-stop voice-random

# The bot reads its token from the environment – never bake secrets into images
ENV DISCORD_TOKEN=""
ENV OPENAI_API_KEY=""
ENV VOICE_DIR_START="voice-start"
ENV VOICE_DIR_STOP="voice-stop"
ENV VOICE_DIR_RANDOM="voice-random"
ENV INTERVAL_MIN="120"
ENV INTERVAL_MAX="300"

CMD ["python", "-u", "bot.py"]