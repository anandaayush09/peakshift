# Both images are fixed by their digest; Dependabot proposes new ones.
FROM ghcr.io/astral-sh/uv:0.12.13@sha256:b485bd65cc2cf1c9a93b3554012c9c3778cf7b1b5fd3d3096ce9e1226c97e1e6 AS uv

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2

# Spark runs on Java. p7zip is needed because the data archive uses Deflate64,
# which neither Python's zipfile nor Spark can read.
RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-17-jre-headless p7zip-full procps \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /usr/local/bin/uv

RUN useradd --create-home app && mkdir -p /work /opt/venv /scratch && chown app:app /work /opt/venv /scratch
USER app
WORKDIR /work

# The environment lives outside /work so that mounting the repository does not hide it.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_HTTP_TIMEOUT=300 \
    UV_LINK_MODE=copy

COPY --chown=app:app pyproject.toml uv.lock README.md ./
COPY --chown=app:app src ./src
# The cache keeps downloaded packages between builds, so a new dependency does not fetch Spark again.
RUN --mount=type=cache,target=/var/cache/uv,uid=1000,gid=1000 UV_CACHE_DIR=/var/cache/uv uv sync --frozen
COPY --chown=app:app tests ./tests
COPY --chown=app:app app ./app
COPY --chown=app:app .streamlit ./.streamlit
# The result files, the documents and the report, for the tests that check one against the other.
COPY --chown=app:app results ./results
COPY --chown=app:app docs ./docs
COPY --chown=app:app bi ./bi

CMD ["pytest", "-p", "no:cacheprovider"]
