FROM redis:7.4.11-alpine@sha256:ca0acbb137c1dc3339c8b147a58fd6f42775d4599327b50e7b116c23de501af2
ARG OS_SECURITY_DATE=2026-10-16
RUN apk upgrade --no-cache
ARG REVISION
LABEL org.opencontainers.image.revision=$REVISION io.hyperion.purpose=private-datastore io.hyperion.datastore.family=redis7.4
