FROM pgvector/pgvector:pg16@sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30
ARG OS_SECURITY_DATE=2026-10-16
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
ARG REVISION
LABEL org.opencontainers.image.revision=$REVISION io.hyperion.purpose=private-datastore io.hyperion.datastore.family=postgres16
