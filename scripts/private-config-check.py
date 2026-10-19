"""Validate explicit private files without printing their contents."""

import argparse
import ipaddress
import json
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit


def fields(path):
    return dict(
        line.split("=", 1)
        for line in Path(path).read_text().splitlines()
        if line and not line.startswith("#")
    )


def bind_host(values):
    """Loopback by default; otherwise one explicit private LAN IPv4 (never wildcard/public)."""
    host = values.get("PRIVATE_BIND_HOST", "127.0.0.1")
    if host == "127.0.0.1":
        return host
    address = ipaddress.ip_address(host)  # ValueError for names, ports or malformed input
    if (
        address.version != 4
        or not address.is_private
        or address.is_loopback
        or address.is_unspecified
        or address.is_link_local
        or address.is_multicast
    ):
        raise ValueError("explicit_private_bind_host_required")
    return host


def validate_prerequisites(values):
    for key in (
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DB",
        "REDIS_PASSWORD",
        "PRIVATE_RUNTIME_ENV",
        "PRIVATE_JOURNAL_PRIMARY",
        "PRIVATE_JOURNAL_RECOVERY",
        "PRIVATE_MODEL_CONTEXT",
    ):
        if not values.get(key):
            raise ValueError("required_config")
    if values["POSTGRES_USER"] in {"postgres", "hyperion"} or values[
        "POSTGRES_PASSWORD"
    ] in {"hyperion", "password", "changeme"}:
        raise ValueError("default_credentials")
    if len(values["POSTGRES_PASSWORD"]) < 32 or len(values["REDIS_PASSWORD"]) < 32:
        raise ValueError("weak_datastore_secret")
    runtime = Path(values["PRIVATE_RUNTIME_ENV"])
    if not runtime.is_file() or runtime.is_symlink():
        raise ValueError("missing_runtime_secret_mount")
    app = fields(runtime)
    for key in ("SESSION_SECRET", "NONCE_SECRET", "CSRF_SECRET"):
        if len(app.get(key, "")) < 32:
            raise ValueError("missing_app_secret")
    if len({app[k] for k in ("SESSION_SECRET", "NONCE_SECRET", "CSRF_SECRET")}) != 3:
        raise ValueError("distinct_app_secrets")
    for key in (
        "DATABASE_URL",
        "REDIS_URL",
        "ERASURE_JOURNAL_PATH",
        "ERASURE_JOURNAL_COPY_PATH",
    ):
        if not app.get(key):
            raise ValueError("missing_runtime_config")
    if (
        urlsplit(
            app["DATABASE_URL"].replace("postgresql+asyncpg", "postgresql")
        ).hostname
        != "postgres"
        or urlsplit(app["REDIS_URL"]).hostname != "redis"
    ):
        raise ValueError("private_datastore_hosts")
    for key in ("PRIVATE_JOURNAL_PRIMARY", "PRIVATE_JOURNAL_RECOVERY"):
        root = Path(values[key])
        if (
            not root.is_dir()
            or root.is_symlink()
            or not (root / "journal" / "intents.jsonl").is_file()
        ):
            raise ValueError("missing_existing_journal")
    if (
        Path(values["PRIVATE_JOURNAL_PRIMARY"]).resolve()
        == Path(values["PRIVATE_JOURNAL_RECOVERY"]).resolve()
    ):
        raise ValueError("journal_alias")
    host = bind_host(values)
    # On loopback, the name "localhost" is the same perimeter. Microsoft's Web redirect
    # platform accepts plain http only for "localhost", so the Xbox lane's confidential
    # sign-in needs the package to run on that name.
    allowed = {host, "localhost"} if host == "127.0.0.1" else {host}
    api = values.get("PRIVATE_API_URL", "http://127.0.0.1:8000")
    frontend = app.get("FRONTEND_URL", "")
    names = set()
    for url in (api, frontend):
        parts = urlsplit(url)
        if parts.hostname not in allowed or parts.scheme != "http":
            raise ValueError("explicit_endpoint_review_required")
        names.add(parts.hostname)
    if len(names) != 1:
        # Host-only session cookies and CORS need API and web on one exact name.
        raise ValueError("explicit_endpoint_review_required")
    if app.get("XBOX_REDIRECT_URI") and app["XBOX_REDIRECT_URI"] != (
        api + "/connections/xbox/callback"
    ):
        raise ValueError("xbox_redirect_origin")
    if (
        app.get("STEAM_OPENID_REALM") != api
        or app.get("STEAM_OPENID_RETURN_TO") != api + "/auth/steam/callback"
    ):
        raise ValueError("openid_origin")
    if app.get("SESSION_COOKIE_SECURE", "").lower() != "false":
        raise ValueError("local_cookie_origin")
    if not re.fullmatch(
        r"sha256:[a-f0-9]{64}", values.get("PRIVATE_BACKEND_IMAGE", "")
    ) or not re.fullmatch(r"sha256:[a-f0-9]{64}", values.get("PRIVATE_WEB_IMAGE", "")):
        raise ValueError("immutable_image_required")
    for key in ("PRIVATE_POSTGRES_IMAGE", "PRIVATE_REDIS_IMAGE"):
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", values.get(key, "")):
            raise ValueError("immutable_patched_datastore_required")


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILES = (
    ROOT / "infra/docker-compose.yml",
    ROOT / "infra/docker-compose.private.yml",
)
DEFAULTS = {
    "PRIVATE_BIND_HOST": "127.0.0.1",
    "PRIVATE_API_URL": "http://127.0.0.1:8000",
    "PRIVATE_API_PORT": "8000",
    "PRIVATE_WEB_PORT": "3000",
}


def canonical_values(path):
    return {**DEFAULTS, **fields(path)}


def check_exports(values, environment=None):
    environment = os.environ if environment is None else environment
    inputs = {
        key
        for path in COMPOSE_FILES
        for key in re.findall(r"\$\{([A-Z][A-Z0-9_]*)", path.read_text())
    }
    for key in inputs:
        if key not in values or (
            key in environment and environment[key] != values[key]
        ):
            raise ValueError("inherited_or_missing_canonical_selection")


def validate_resolved_selection(config, values):
    # This existing validator emits no expanded configuration; compare in memory only.
    host = bind_host(values)
    runpy.run_path(str(ROOT / "scripts/tests/assert_private_config.py"))["validate"](
        config, ROOT, host
    )
    services = config["services"]
    images = {
        "api": "PRIVATE_BACKEND_IMAGE",
        "worker": "PRIVATE_BACKEND_IMAGE",
        "migrate": "PRIVATE_BACKEND_IMAGE",
        "web": "PRIVATE_WEB_IMAGE",
        "postgres": "PRIVATE_POSTGRES_IMAGE",
        "redis": "PRIVATE_REDIS_IMAGE",
    }
    for service, key in images.items():
        if services[service]["image"] != values[key]:
            raise ValueError("resolved_image_differs_from_canonical")
    mounts = {
        "/opt/hyperion/backend/.env": "PRIVATE_RUNTIME_ENV",
        "/var/lib/hyperion-erasure": "PRIVATE_JOURNAL_PRIMARY",
        "/var/lib/hyperion-erasure-recovery": "PRIVATE_JOURNAL_RECOVERY",
    }
    for service in ("api", "worker", "migrate"):
        selected = services[service]
        actual = {m["target"]: m["source"] for m in selected["volumes"]}
        for target, key in mounts.items():
            if Path(actual[target]).resolve() != Path(values[key]).resolve():
                raise ValueError("resolved_mount_differs_from_canonical")
        if (
            selected["labels"]["org.opencontainers.image.revision"]
            != values["PRIVATE_REVISION"]
            or selected["build"]["args"]["REVISION"] != values["PRIVATE_REVISION"]
            or Path(selected["build"]["additional_contexts"]["encoder"]).resolve()
            != Path(values["PRIVATE_MODEL_CONTEXT"]).resolve()
        ):
            raise ValueError("resolved_build_differs_from_canonical")
    web = services["web"]
    if (
        web["labels"]["org.opencontainers.image.revision"] != values["PRIVATE_REVISION"]
        or web["build"]["args"]["REVISION"] != values["PRIVATE_REVISION"]
        or web["build"]["args"]["NEXT_PUBLIC_API_URL"] != values["PRIVATE_API_URL"]
    ):
        raise ValueError("resolved_web_differs_from_canonical")
    for service, key, port in (
        ("api", "PRIVATE_API_PORT", 8000),
        ("web", "PRIVATE_WEB_PORT", 3000),
    ):
        binding = services[service]["ports"][0]
        if str(binding["published"]) != values[key] or binding["target"] != port:
            raise ValueError("resolved_port_differs_from_canonical")
        if binding.get("host_ip") != host:
            raise ValueError("resolved_bind_host_differs_from_canonical")
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        if services["postgres"]["environment"][key] != values[key]:
            raise ValueError("resolved_database_differs_from_canonical")
    if services["redis"]["command"][2] != values["REDIS_PASSWORD"]:
        raise ValueError("resolved_redis_differs_from_canonical")


def docker_output(args):
    return subprocess.run(
        [str(a) for a in args], capture_output=True, text=True, check=True, timeout=30
    ).stdout


def check_compose_selection(path, values):
    config = json.loads(
        docker_output(
            [
                "docker",
                "compose",
                "--env-file",
                path,
                "-p",
                values["PRIVATE_PROJECT"],
                "-f",
                COMPOSE_FILES[0],
                "-f",
                COMPOSE_FILES[1],
                "--profile",
                "ops",
                "config",
                "--format",
                "json",
            ]
        )
    )
    validate_resolved_selection(config, values)
    for key in (
        "PRIVATE_BACKEND_IMAGE",
        "PRIVATE_WEB_IMAGE",
        "PRIVATE_POSTGRES_IMAGE",
        "PRIVATE_REDIS_IMAGE",
    ):
        labels = (
            json.loads(
                docker_output(
                    [
                        "docker",
                        "image",
                        "inspect",
                        "--format",
                        "{{json .Config.Labels}}",
                        values[key],
                    ]
                )
            )
            or {}
        )
        if key in ("PRIVATE_BACKEND_IMAGE", "PRIVATE_WEB_IMAGE"):
            if (
                labels.get("org.opencontainers.image.revision")
                != values["PRIVATE_REVISION"]
            ):
                raise ValueError("selected_app_revision_mismatch")
        elif labels.get("io.hyperion.datastore.family") != (
            "postgres16" if key == "PRIVATE_POSTGRES_IMAGE" else "redis7.4"
        ):
            raise ValueError("selected_datastore_family_mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-exports", action="store_true")
    parser.add_argument("env_file")
    args = parser.parse_args()
    values = canonical_values(args.env_file)
    check_exports(values)
    if args.check_exports:
        return
    if not re.fullmatch(
        r"hyperion-private-[0-9a-f]{12}", values.get("PRIVATE_PROJECT", "")
    ) or not re.fullmatch(r"[0-9a-f]{40}", values.get("PRIVATE_REVISION", "")):
        raise ValueError("explicit_project_revision_required")
    validate_prerequisites(values)
    check_compose_selection(args.env_file, values)
    print("private_prerequisites: PASS canonical/resolved/images")


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        subprocess.SubprocessError,
    ):
        # Never print a raw Compose body, inherited value, command stderr or secret.
        sys.exit(
            "private_prerequisites: invalid/missing/conflicting explicit protected configuration"
        )
