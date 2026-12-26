FROM python:3.12-slim

# Prevent Python from writing .pyc files and ensure logs flush immediately
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# System dependencies:
# - ffmpeg: required for yt-dlp audio extraction/post-processing
# - curl: useful for health checks and diagnostics
# - ca-certificates: required for HTTPS downloads
# - tini: proper signal handling (especially for long-running downloads)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        curl \
        ca-certificates \
        tini \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first to leverage Docker layer caching
COPY requirements.txt /app/requirements.txt
# The image runs the command-line version, so it needs neither the window toolkit nor the exe builder
RUN pip install --no-cache-dir --upgrade pip \
    && grep -viE '^(pyside6|pyinstaller)' requirements.txt > cli.txt \
    && pip install --no-cache-dir -r cli.txt && rm cli.txt

# Without a JavaScript runtime, YouTube refuses some downloads
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno

# Copy the application code
COPY . /app

# Create necessary directories and set appropriate permissions
RUN cp config.json.example config.json \
    && mkdir -p /app/data /app/data/exportify /app/music /app/export \
    && useradd -m -u 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python", "main.py"]
