FROM python:3.12-slim-bookworm

# Spark runs on Java. p7zip is needed because the data archive uses Deflate64,
# which neither Python's zipfile nor Spark can read.
RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-17-jre-headless p7zip-full procps \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /usr/local/bin/uv

RUN useradd --create-home app && mkdir -p /work /opt/venv /scratch && chown app:app /work /opt/venv /scratch
USER app
WORKDIR /work

# The environment lives outside /work so that mounting the repository does not hide it.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_HTTP_TIMEOUT=300

COPY --chown=app:app pyproject.toml uv.lock README.md ./
COPY --chown=app:app src ./src
RUN uv sync --frozen
COPY --chown=app:app tests ./tests

CMD ["pytest", "-p", "no:cacheprovider"]
