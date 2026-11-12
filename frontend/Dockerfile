# syntax=docker/dockerfile:1
FROM docker.io/library/node:22.23.5-bookworm-slim@sha256:47725aca53d3295ec2d3be8f62726599b3033cc262edc2c7e429909b3ac599fc AS build
RUN npm install --global pnpm@9.15.9 --ignore-scripts --no-audit --no-fund
WORKDIR /opt/hyperion/frontend
COPY package.json pnpm-lock.yaml ./
RUN --mount=type=cache,id=hyperion-q2-pnpm-9159,target=/root/.local/share/pnpm/store pnpm install --frozen-lockfile
COPY . .
ARG NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_TELEMETRY_DISABLED=1
RUN pnpm build && pnpm prune --prod

FROM docker.io/library/node:22.23.5-bookworm-slim@sha256:47725aca53d3295ec2d3be8f62726599b3033cc262edc2c7e429909b3ac599fc
ARG OS_SECURITY_DATE=2026-10-16
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/* && groupadd --gid 10001 hyperion && useradd --uid 10001 --gid 10001 --create-home --no-log-init hyperion
COPY --from=build /usr/local/lib/node_modules/pnpm /usr/local/lib/node_modules/pnpm
RUN ln -s /usr/local/lib/node_modules/pnpm/bin/pnpm.cjs /usr/local/bin/pnpm
WORKDIR /opt/hyperion/frontend
COPY --from=build /opt/hyperion/frontend ./
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOME=/tmp/home
ARG REVISION
LABEL org.opencontainers.image.revision=$REVISION io.hyperion.purpose=private-release
USER 10001:10001
CMD ["pnpm", "start", "--hostname", "0.0.0.0", "--port", "3000"]
