# syntax=docker/dockerfile:1.7

# -----------------------------------------------------------------------------
# Stage 1: builder - build wheels for akande and its runtime dependencies
# -----------------------------------------------------------------------------
FROM python:3.15-slim-bookworm@sha256:575f8bc12ec26542e0678bc6b60e385218248019d433157ec327264a78c3a853 AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Build deps for native wheels (PyAudio needs portaudio headers, etc.)
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        portaudio19-dev \
        python3-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY pyproject.toml requirements.txt setup.cfg setup.py README.md ./
COPY docker/build-requirements.txt ./docker/
COPY akande ./akande
COPY man ./man

# Pin pip >=26.1.2 to clear PYSEC-2026-196, CVE-2025-8869, CVE-2026-1703,
# CVE-2026-3219, CVE-2026-6357 (all in the bundled pip; runtime deps
# are clean per pip-audit on the lockfile). The build tools are pinned
# by hash in docker/build-requirements.txt (compiled from its .in file).
RUN python -m pip install --require-hashes -r docker/build-requirements.txt \
    && python -m pip wheel --wheel-dir /wheels -r requirements.txt \
    && python -m pip wheel --wheel-dir /wheels .

# -----------------------------------------------------------------------------
# Stage 2: runtime - minimal image with only what's needed at run time
# -----------------------------------------------------------------------------
FROM python:3.15-slim-bookworm@sha256:575f8bc12ec26542e0678bc6b60e385218248019d433157ec327264a78c3a853 AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    AKANDE_HOST=0.0.0.0 \
    AKANDE_PORT=8080

# Runtime system deps: PortAudio runtime, PulseAudio client, ffmpeg, tini.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates \
        ffmpeg \
        libportaudio2 \
        libsndfile1 \
        pulseaudio-utils \
        tini \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 1000 akande \
    && useradd  --system --uid 1000 --gid akande --create-home --home-dir /home/akande akande

WORKDIR /app

COPY --from=builder /wheels /wheels
RUN python -m pip install --no-index --find-links=/wheels akande \
    && rm -rf /wheels

# Application assets (Web UI, public/static, docs)
COPY --chown=akande:akande public ./public
COPY --chown=akande:akande pulse-client.conf /etc/pulse/client.conf

USER akande

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request, sys; \
        sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3).status == 200 else 1)" \
        || exit 1

# tini handles PID 1 duties (signal forwarding, zombie reaping).
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python", "-m", "akande"]
