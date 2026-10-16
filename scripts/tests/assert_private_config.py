"""Validate synthetic resolved Compose input; output only invariant names."""

import json
from pathlib import Path
import re
import sys


def require(ok, name):
    if not ok:
        raise ValueError(name)


def validate(config, root):
    services = config.get("services", {})
    require(
        all(
            s in services
            for s in ("postgres", "redis", "api", "worker", "web", "migrate")
        ),
        "required_services",
    )
    for name in ("postgres", "redis"):
        pattern = (
            r"pgvector/pgvector:pg16@sha256:[a-f0-9]{64}"
            if name == "postgres"
            else r"redis:7\.4\.[0-9]+-alpine@sha256:[a-f0-9]{64}"
        )
        require(
            re.fullmatch(pattern, services[name].get("image", "")),
            "same_major_pinned_datastore",
        )
        require(not services[name].get("ports"), "no_datastore_ports")
        require(
            services[name].get("container_name") != "hyperion-" + name, "isolated_names"
        )
    for name in ("api", "web"):
        ports = services[name].get("ports", [])
        require(
            len(ports) == 1 and ports[0].get("host_ip") == "127.0.0.1", "loopback_only"
        )
    require(
        services["worker"].get("command")
        == ["python", "-m", "hyperion.sync", "worker"],
        "actual_worker",
    )
    for name in ("api", "worker", "migrate", "web"):
        service = services[name]
        require(service.get("user") == "10001:10001", "named_nonroot")
        require(service.get("read_only") is True, "readonly_root")
        require("ALL" in service.get("cap_drop", []), "capability_free")
        require(
            any(
                x.startswith("no-new-privileges")
                for x in service.get("security_opt", [])
            ),
            "no_new_privileges",
        )
        require(
            re.fullmatch(
                r"[0-9a-f]{40}",
                service.get("labels", {}).get("org.opencontainers.image.revision", ""),
            ),
            "revision_label",
        )
        context = service.get("build", {}).get("context", "")
        require(
            Path(context).resolve()
            == (root / ("frontend" if name == "web" else "backend")).resolve(),
            "bounded_build_context",
        )
        for mount in service.get("volumes", []):
            require(
                mount.get("target")
                in {
                    "/opt/hyperion/backend/.env",
                    "/var/lib/hyperion-erasure",
                    "/var/lib/hyperion-erasure-recovery",
                },
                "no_development_mounts",
            )
        if name != "web":
            secrets = [
                m
                for m in service.get("volumes", [])
                if m.get("target") == "/opt/hyperion/backend/.env"
            ]
            require(
                len(secrets) == 1
                and secrets[0].get("type") == "bind"
                and secrets[0].get("read_only") is True,
                "readonly_secret",
            )
            for datastore in ("postgres", "redis"):
                require(
                    service.get("depends_on", {}).get(datastore, {}).get("condition")
                    == "service_healthy",
                    "datastore_readiness",
                )
    require(services["api"].get("healthcheck"), "api_readiness")
    require(services["web"].get("healthcheck"), "web_readiness")
    require(
        services["api"]["image"]
        == services["worker"]["image"]
        == services["migrate"]["image"],
        "same_backend_image",
    )
    require(
        not services["worker"].get("ports") and not services["migrate"].get("ports"),
        "no_worker_ports",
    )


if __name__ == "__main__":
    try:
        validate(json.load(sys.stdin), Path(__file__).resolve().parents[2])
    except (ValueError, KeyError, TypeError) as exc:
        print(
            "private_config: FAIL "
            + (str(exc) if isinstance(exc, ValueError) else "invalid_shape"),
            file=sys.stderr,
        )
        sys.exit(1)
    print("private_config: PASS")
