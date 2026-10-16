# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.11.7@sha256:733b4042187702f832f7fdecb3aff14a61b288c4ca37af188bb5715c1caebaf8 AS uv
FROM docker.io/library/python:3.12-slim-bookworm@sha256:2ed6491b93cd49272ee6de2b5a38440c3448360322c089fc23e370722d74179d AS dependencies
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /opt/hyperion/backend
COPY pyproject.toml uv.lock README.md ./
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
RUN --mount=type=cache,id=hyperion-q2-uv-0117,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project --no-build

FROM docker.io/library/python:3.12-slim-bookworm@sha256:2ed6491b93cd49272ee6de2b5a38440c3448360322c089fc23e370722d74179d AS runtime
ARG OS_SECURITY_DATE=2026-10-16
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/* && groupadd --gid 10001 hyperion && useradd --uid 10001 --gid 10001 --create-home --no-log-init hyperion
WORKDIR /opt/hyperion/backend
COPY --from=dependencies /opt/hyperion/backend/.venv ./.venv
COPY pyproject.toml uv.lock alembic.ini ./
COPY migrations ./migrations
COPY src ./src
COPY private_preflight.py /opt/hyperion/private_preflight.py
COPY --from=encoder /model /opt/hyperion/model
COPY --from=encoder /licenses /opt/hyperion/licenses
ENV PATH=/opt/hyperion/backend/.venv/bin:$PATH PYTHONPATH=/opt/hyperion/backend/src PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONTZPATH="" ENCODER_DIRECTORY=/opt/hyperion/model HOME=/tmp/home XDG_CACHE_HOME=/tmp/cache
ARG REVISION
LABEL org.opencontainers.image.revision=$REVISION io.hyperion.purpose=private-release
USER 10001:10001
ENTRYPOINT ["python", "/opt/hyperion/private_preflight.py"]
CMD ["uvicorn", "hyperion.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
