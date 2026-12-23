FROM redis:8.12.2-alpine@sha256:7c001f908c1ff6b7cb87fabf75dce17abea4de0f4a4a1e26d94a43a7c2a4ddb2
ARG OS_SECURITY_DATE=2026-10-16
RUN apk upgrade --no-cache
ARG REVISION
LABEL org.opencontainers.image.revision=$REVISION io.hyperion.purpose=private-datastore io.hyperion.datastore.family=redis7.4
