"""Validate explicit private files without printing their contents."""
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

def fields(path):
    return dict(line.split("=", 1) for line in Path(path).read_text().splitlines() if line and not line.startswith("#"))

def main():
    values = fields(sys.argv[1])
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB", "REDIS_PASSWORD", "PRIVATE_RUNTIME_ENV", "PRIVATE_JOURNAL_PRIMARY", "PRIVATE_JOURNAL_RECOVERY", "PRIVATE_MODEL_CONTEXT"):
        if not values.get(key):
            raise ValueError("required_config")
    if values["POSTGRES_USER"] in {"postgres", "hyperion"} or values["POSTGRES_PASSWORD"] in {"hyperion", "password", "changeme"}:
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
    for key in ("DATABASE_URL", "REDIS_URL", "ERASURE_JOURNAL_PATH", "ERASURE_JOURNAL_COPY_PATH"):
        if not app.get(key):
            raise ValueError("missing_runtime_config")
    if urlsplit(app["DATABASE_URL"].replace("postgresql+asyncpg", "postgresql")).hostname != "postgres" or urlsplit(app["REDIS_URL"]).hostname != "redis":
        raise ValueError("private_datastore_hosts")
    for key in ("PRIVATE_JOURNAL_PRIMARY", "PRIVATE_JOURNAL_RECOVERY"):
        root = Path(values[key])
        if not root.is_dir() or root.is_symlink() or not (root / "journal" / "intents.jsonl").is_file():
            raise ValueError("missing_existing_journal")
    if Path(values["PRIVATE_JOURNAL_PRIMARY"]).resolve() == Path(values["PRIVATE_JOURNAL_RECOVERY"]).resolve():
        raise ValueError("journal_alias")
    api = values.get("PRIVATE_API_URL", "http://127.0.0.1:8000")
    frontend = app.get("FRONTEND_URL", "")
    for url in (api, frontend):
        if urlsplit(url).hostname != "127.0.0.1" or urlsplit(url).scheme != "http":
            raise ValueError("explicit_endpoint_review_required")
    if app.get("STEAM_OPENID_REALM") != api or app.get("STEAM_OPENID_RETURN_TO") != api + "/auth/steam/callback":
        raise ValueError("openid_origin")
    if app.get("SESSION_COOKIE_SECURE", "").lower() != "false":
        raise ValueError("local_cookie_origin")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", values.get("PRIVATE_BACKEND_IMAGE", "")) or not re.fullmatch(r"sha256:[a-f0-9]{64}", values.get("PRIVATE_WEB_IMAGE", "")):
        raise ValueError("immutable_image_required")
    for key in ("PRIVATE_POSTGRES_IMAGE", "PRIVATE_REDIS_IMAGE"):
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", values.get(key, "")):
            raise ValueError("immutable_patched_datastore_required")
    print("private_prerequisites: PASS")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError):
        sys.exit("private_prerequisites: invalid/missing explicit protected configuration")
