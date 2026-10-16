FROM pgvector/pgvector:pg16@sha256:6f2fedef8e4311682b3a5989a21bf527d3310ab5421258ad6e41e52955c16294
ARG OS_SECURITY_DATE=2026-10-16
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
ARG REVISION
LABEL org.opencontainers.image.revision=$REVISION io.hyperion.purpose=private-datastore io.hyperion.datastore.family=postgres16
