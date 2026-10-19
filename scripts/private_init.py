"""Explicit fresh private configuration/journal setup. Startup never calls this."""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(args):
    value = subprocess.run([str(a) for a in args], capture_output=True, text=True)
    if value.returncode:
        raise RuntimeError("private_init_command_failed:" + Path(str(args[0])).name)
    return value.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-image", required=True)
    parser.add_argument("--web-image", required=True)
    parser.add_argument("--postgres-image", required=True)
    parser.add_argument("--redis-image", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--model-context", required=True)
    args = parser.parse_args()
    if not re.fullmatch("[a-f0-9]{40}", args.revision) or any(
        not re.fullmatch("sha256:[a-f0-9]{64}", v)
        for v in (
            args.backend_image,
            args.web_image,
            args.postgres_image,
            args.redis_image,
        )
    ):
        parser.error("exact image IDs/revision required")
    for image in (args.backend_image, args.web_image):
        actual = run(
            [
                "docker",
                "image",
                "inspect",
                "--format",
                '{{index .Config.Labels "org.opencontainers.image.revision"}}',
                image,
            ]
        ).strip()
        if actual != args.revision:
            raise ValueError("image_revision_mismatch")
    for image, family in (
        (args.postgres_image, "postgres16"),
        (args.redis_image, "redis7.4"),
    ):
        if (
            run(
                [
                    "docker",
                    "image",
                    "inspect",
                    "--format",
                    '{{index .Config.Labels "io.hyperion.datastore.family"}}',
                    image,
                ]
            ).strip()
            != family
        ):
            raise ValueError("patched_datastore_image_family_mismatch")
    task = secrets.token_hex(6)
    project = "hyperion-private-" + task
    for resource in (
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            "label=com.docker.compose.project=" + project,
        ],
        [
            "docker",
            "volume",
            "ls",
            "-q",
            "--filter",
            "label=com.docker.compose.project=" + project,
        ],
    ):
        if run(resource).strip():
            raise ValueError("new_project_required")
    if os.name != "nt":
        raise RuntimeError("use documented explicit Linux private root preparation")
    powershell = shutil.which("pwsh.exe") or sys.exit(
        "PowerShell 7 pwsh.exe is required for qualified Windows ACL operations"
    )
    roots = json.loads(
        run(
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-File",
                ROOT / "scripts/private-host-setup.ps1",
                "-TaskId",
                task,
            ]
        )
    )
    config = Path(roots["config_root"])
    pending = ROOT / ".cache" / "private-setup-last.json"
    pending.parent.mkdir(parents=True, exist_ok=True)
    pending.write_text(json.dumps(roots, indent=2))
    postgres_user = "hp_" + task
    postgres_db = "hyperion_private_" + task
    postgres_password = secrets.token_hex(32)
    redis_password = secrets.token_hex(32)
    runtime = {
        "DATABASE_URL": f"postgresql+asyncpg://{postgres_user}:{postgres_password}@postgres:5432/{postgres_db}",
        "REDIS_URL": f"redis://:{redis_password}@redis:6379/0",
        "SESSION_SECRET": secrets.token_urlsafe(48),
        "NONCE_SECRET": secrets.token_urlsafe(48),
        "CSRF_SECRET": secrets.token_urlsafe(48),
        "FRONTEND_URL": "http://127.0.0.1:3000",
        "STEAM_OPENID_REALM": "http://127.0.0.1:8000",
        "STEAM_OPENID_RETURN_TO": "http://127.0.0.1:8000/auth/steam/callback",
        "SESSION_COOKIE_SECURE": "false",
        "ENVIRONMENT": "private",
        "STEAM_API_KEY": "",
        "ANTHROPIC_API_KEY": "",
        "ERASURE_JOURNAL_PATH": "/var/lib/hyperion-erasure/journal/intents.jsonl",
        "ERASURE_JOURNAL_COPY_PATH": "/var/lib/hyperion-erasure-recovery/journal/intents.jsonl",
    }
    runtime_path = config / "runtime.env"
    runtime_path.write_text("".join(f"{k}={v}\n" for k, v in runtime.items()))
    values = {
        "PRIVATE_PROJECT": project,
        "PRIVATE_REVISION": args.revision,
        "PRIVATE_POSTGRES_IMAGE": args.postgres_image,
        "PRIVATE_REDIS_IMAGE": args.redis_image,
        "PRIVATE_BACKEND_IMAGE": args.backend_image,
        "PRIVATE_WEB_IMAGE": args.web_image,
        "PRIVATE_MODEL_CONTEXT": str(Path(args.model_context).resolve()).replace(
            "\\", "/"
        ),
        "PRIVATE_RUNTIME_ENV": str(runtime_path).replace("\\", "/"),
        "PRIVATE_JOURNAL_PRIMARY": roots["primary"].replace("\\", "/"),
        "PRIVATE_JOURNAL_RECOVERY": roots["recovery"].replace("\\", "/"),
        "PRIVATE_BIND_HOST": "127.0.0.1",
        "PRIVATE_API_URL": "http://127.0.0.1:8000",
        "PRIVATE_API_PORT": "8000",
        "PRIVATE_WEB_PORT": "3000",
        "POSTGRES_USER": postgres_user,
        "POSTGRES_PASSWORD": postgres_password,
        "POSTGRES_DB": postgres_db,
        "REDIS_PASSWORD": redis_password,
    }
    env_path = config / "compose.env"
    env_path.write_text("".join(f"{k}={v}\n" for k, v in values.items()))
    # Root helper is restricted to new marker-checked mounts and CAP_CHOWN.
    mounts = []
    for key, dest in (
        ("primary", "primary"),
        ("recovery", "recovery"),
        ("config_root", "config"),
    ):
        mounts += [
            "--mount",
            "type=bind,source="
            + roots[key].replace("\\", "/")
            + ",target=/mount/"
            + dest
            + (",readonly" if dest == "config" else ""),
        ]
    code = (
        "import os; from pathlib import Path; "
        + "; ".join(
            f"assert Path('/mount/{dest}/.hyperion-owned-task').read_text()=='{task}'"
            for dest in ("primary", "recovery", "config")
        )
        + "; "
        + "; ".join(
            f"os.chmod('/mount/{dest}',0o700); os.chown('/mount/{dest}',10001,10001)"
            for dest in ("primary", "recovery")
        )
    )
    base = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--label",
        "io.hyperion.purpose=private-setup",
        "--label",
        "io.hyperion.private.task=" + task,
    ]
    run(
        [
            *base,
            "--user",
            "0:0",
            "--cap-add",
            "CHOWN",
            *mounts,
            "--entrypoint",
            "python",
            args.backend_image,
            "-c",
            code,
        ]
    )
    app_mounts = [
        "--mount",
        "type=bind,source="
        + str(runtime_path).replace("\\", "/")
        + ",target=/opt/hyperion/backend/.env,readonly",
    ]
    for key, dest in (
        ("primary", "/var/lib/hyperion-erasure"),
        ("recovery", "/var/lib/hyperion-erasure-recovery"),
    ):
        app_mounts += [
            "--mount",
            "type=bind,source=" + roots[key].replace("\\", "/") + ",target=" + dest,
        ]
    run(
        [
            *base,
            *app_mounts,
            "--entrypoint",
            "python",
            args.backend_image,
            "-m",
            "hyperion.privacy",
            "initialize",
            "--quarantined",
            "--empty-backup-set-confirmed",
        ]
    )
    receipt = {
        "task": task,
        "project": project,
        "config_root": str(config),
        "compose_env": str(env_path),
        "journal_primary": roots["primary"],
        "journal_recovery": roots["recovery"],
        "revision": args.revision,
        "images": {"backend": args.backend_image, "web": args.web_image},
        "secrets": "fresh-distinct-generated/Steam-disabled",
        "topology": roots["topology"],
    }
    (config / "setup-receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit("private_init: FAILED " + type(exc).__name__)
