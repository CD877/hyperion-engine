"""Stopped-app catalog-only transfer from verified protected baseline files."""

import argparse
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

from private_catalog_bootstrap import validate_input

ROOT = Path(__file__).resolve().parents[1]


def run(args, env=None):
    value = subprocess.run(
        [str(a) for a in args], env=env, capture_output=True, text=True
    )
    if value.returncode:
        # Only bounded tool diagnostics are emitted; raw database/provider messages stay private.
        category = re.search(r"catalog_bootstrap: FAILED [A-Za-z_]+", value.stderr)
        raise RuntimeError(
            "private_catalog_command_failed:"
            + Path(str(args[0])).name
            + (":" + category.group(0) if category else "")
        )
    return value.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    env_file = Path(os.environ["PRIVATE_ENV_FILE"])
    run([sys.executable, ROOT / "scripts/private-config-check.py", env_file])
    accepted = validate_input(args.manifest, args.catalog, args.manifest_sha256)
    values = dict(
        line.split("=", 1)
        for line in env_file.read_text().splitlines()
        if line and not line.startswith("#")
    )
    project = values["PRIVATE_PROJECT"]
    if not re.fullmatch("hyperion-private-[0-9a-f]{12}", project):
        raise ValueError("explicit_private_project_required")
    if os.name == "nt":
        script = """$ErrorActionPreference='Stop'; $sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value; foreach($p in @($env:Q2_CATALOG_MANIFEST,$env:Q2_CATALOG_FILE)){ $a=Get-Acl -LiteralPath $p; if($a.GetOwner([System.Security.Principal.SecurityIdentifier]).Value -ne $sid){exit 2}; foreach($r in $a.GetAccessRules($true,$true,[System.Security.Principal.SecurityIdentifier])){if($r.AccessControlType -eq 'Allow' -and $r.IdentityReference.Value -notin @($sid,'S-1-5-18')){exit 3}}}; Write-Output 'catalog_input_acl: PASS'"""
        run(
            [
                shutil.which("pwsh.exe")
                or sys.exit(
                    "PowerShell 7 pwsh.exe is required for qualified Windows ACL operations"
                ),
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
            ],
            env={
                **os.environ,
                "Q2_CATALOG_MANIFEST": str(Path(args.manifest).resolve()),
                "Q2_CATALOG_FILE": str(accepted["path"].resolve()),
            },
        )
    else:
        for path in (Path(args.manifest), accepted["path"]):
            if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
                raise ValueError("private_input_modes_required")
    compose = [
        "docker",
        "compose",
        "--env-file",
        env_file,
        "-p",
        project,
        "-f",
        ROOT / "infra/docker-compose.yml",
        "-f",
        ROOT / "infra/docker-compose.private.yml",
    ]
    if set(run([*compose, "ps", "--status", "running", "--services"]).split()) & {
        "api",
        "worker",
    }:
        raise ValueError("stop_api_worker_before_bootstrap")
    receipt_root = env_file.parent / "bootstrap-receipts"
    if receipt_root.is_symlink() or receipt_root.is_junction():
        raise ValueError("regular_receipt_directory_required")
    receipt_root.mkdir(exist_ok=True)
    output = receipt_root / secrets.token_hex(6)
    output.mkdir(exist_ok=False)
    mounts = []
    for host, target in (
        (ROOT / "scripts/private_catalog_bootstrap.py", "/bootstrap/tool.py"),
        (Path(args.manifest).resolve(), "/bootstrap/manifest.json"),
        (accepted["path"].resolve(), "/bootstrap/catalog.jsonl"),
    ):
        mounts += ["--volume", str(host).replace("\\", "/") + ":" + target + ":ro"]
    mounts += ["--volume", str(output).replace("\\", "/") + ":/bootstrap-output"]
    result = run(
        [
            *compose,
            "run",
            "--rm",
            "--no-deps",
            "--entrypoint",
            "python",
            *mounts,
            "migrate",
            "/bootstrap/tool.py",
            "--manifest",
            "/bootstrap/manifest.json",
            "--catalog",
            "/bootstrap/catalog.jsonl",
            "--manifest-sha256",
            args.manifest_sha256,
            "--database",
            values["POSTGRES_DB"],
            "--receipt",
            "/bootstrap-output/catalog.json",
        ]
    )
    print(result.strip())


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(
            "private_catalog_bootstrap: FAILED "
            + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__)
        )
