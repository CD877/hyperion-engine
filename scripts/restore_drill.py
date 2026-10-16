"""Physical isolated backup/restore/quarantine drill. Never use a live database."""

from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BASH = "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else "/bin/bash"
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "src"))


class Drill:
    def __init__(self, image, evidence):
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
            raise ValueError("explicit immutable backend image required")
        self.image = image
        self.task = secrets.token_hex(6)
        self.evidence = Path(evidence).resolve() / self.task
        self.evidence.mkdir(parents=True, exist_ok=False)
        self.envs = {}
        self.targets = {}
        self.containers = []
        self.roots = None
        self.redactions = set()
        self.events = []
        self.record("begin", {"task": self.task, "image": image})

    def record(self, name, value):
        self.events.append(
            {"step": name, "utc": datetime.now(UTC).isoformat(), "result": value}
        )
        (self.evidence / "steps.json").write_text(json.dumps(self.events, indent=2))
        print("restore_drill: " + name, flush=True)

    def run(self, args, *, check=True, env=None, timeout=240):
        result = subprocess.run(
            [str(x) for x in args],
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = result.stdout + result.stderr
        for value in sorted(self.redactions, key=len, reverse=True):
            if value:
                output = output.replace(value, "<redacted>")
        if check and result.returncode:
            raise RuntimeError(
                f"command_failed:{Path(str(args[0])).name}:{result.returncode}: "
                + output[-3500:]
            )
        return result

    def setup_roots(self):
        if os.name != "nt":
            raise RuntimeError(
                "this physical disk drill requires explicitly qualified Windows X/I roots; use documented Linux operator setup"
            )
        result = self.run(
            [
                (
                    shutil.which("pwsh.exe")
                    or sys.exit(
                        "PowerShell 7 pwsh.exe is required for qualified Windows ACL operations"
                    )
                ),
                "-NoProfile",
                "-NonInteractive",
                "-File",
                ROOT / "scripts/private-host-setup.ps1",
                "-TaskId",
                self.task,
            ]
        )
        self.roots = json.loads(result.stdout)
        self.config = Path(self.roots["config_root"])
        for kind in ("source", "target"):
            (self.config / kind).mkdir()
        (self.config / "archives").mkdir()
        (self.evidence / "roots.json").write_text(json.dumps(self.roots, indent=2))
        init = "import os; from pathlib import Path; " + "; ".join(
            f"os.chmod('/mount/{k}',0o700); os.chown('/mount/{k}',10001,10001)"
            for k in ("primary", "recovery")
        )
        args = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--cap-add",
            "CHOWN",
            "--user",
            "0:0",
            "--security-opt",
            "no-new-privileges",
            "--label",
            "io.hyperion.purpose=restore-drill",
            "--label",
            f"io.hyperion.drill.task={self.task}",
        ]
        for key, dest in (("primary", "primary"), ("recovery", "recovery")):
            args += [
                "--mount",
                "type=bind,source="
                + self.roots[key].replace("\\", "/")
                + f",target=/mount/{dest}",
            ]
        args += [
            "--mount",
            "type=bind,source="
            + self.roots["config_root"].replace("\\", "/")
            + ",target=/mount/config,readonly",
        ]
        visibility = "; ".join(
            'assert (Path("/mount/'
            + key
            + '/.hyperion-owned-task")).is_file() and Path("/mount/'
            + key
            + '/.hyperion-owned-task").read_text() == "'
            + self.task
            + '"'
            for key in ("primary", "recovery", "config")
        )
        init = "import os; from pathlib import Path; " + visibility + "; " + init
        self.run([*args, "--entrypoint", "python", self.image, "-c", init])
        self.record(
            "new_root_acl_topology_ownership",
            {
                "task": self.task,
                "topology": self.roots["topology"],
                "runtime": "10001:10001/capability-free",
            },
        )

    def provision(self, kind):
        directory = self.config / (kind + "-identity")
        directory.mkdir()
        env = {**os.environ, "TMPDIR": directory.as_posix()}
        # Unchanged D0 writes generated credentials/identity before its own Docker commands.
        result = self.run(
            [BASH, ROOT / "scripts/test-data-up.sh"], env=env, timeout=120
        )
        state = Path(result.stdout.strip().splitlines()[-1])
        if (
            not state.exists()
            and os.name == "nt"
            and str(state).startswith(("/", "\\"))
        ):
            state = Path(
                self.run(
                    [
                        BASH,
                        "-c",
                        'cygpath -w "$1"',
                        "drill",
                        str(state).replace("\\", "/"),
                    ]
                ).stdout.strip()
            )
        values = {}
        for line in state.read_text().splitlines():
            match = re.fullmatch(r"export ([A-Z_]+)='([a-zA-Z0-9_:/+.@-]*)'", line)
            if not match:
                raise ValueError("invalid D0 state")
            values[match[1]] = match[2]
        from tests.db_guard import parse_test_database

        target = parse_test_database(values)
        self.redactions.update(
            values[key]
            for key in (
                "HYPERION_TEST_DB_PASSWORD",
                "HYPERION_TEST_REDIS_PASSWORD",
                "TEST_DATABASE_URL",
                "TEST_REDIS_URL",
            )
        )
        self.envs[kind] = (state, values)
        self.targets[kind] = target
        pointers = {
            k: {
                "run_id": v.run_id,
                "project": v.project,
                "database": v.database,
                "env_file": str(self.envs[k][0]),
            }
            for k, v in self.targets.items()
        }
        (self.evidence / "d0-pointers.json").write_text(json.dumps(pointers, indent=2))
        self.record(kind + "_D0_pointer_saved", pointers[kind])
        self.verify(kind)
        if (
            len(self.targets) == 2
            and self.targets["source"].run_id == self.targets["target"].run_id
        ):
            raise ValueError("source equals target")
        folder = self.config / kind
        (folder / "target.json").write_text(
            json.dumps(
                {
                    "run_id": target.run_id,
                    "project": target.project,
                    "database": target.database,
                    "port": target.port,
                }
            )
        )
        pg = self.pg(kind)
        redis = self.run(
            [
                "docker",
                "ps",
                "-q",
                "--filter",
                f"label=com.docker.compose.project={target.project}",
                "--filter",
                "label=com.docker.compose.service=redis",
            ]
        ).stdout.strip()
        self.internal = getattr(self, "internal", {})
        self.internal[kind] = (pg, redis)
        self.write_runtime(kind)

    def write_runtime(self, kind):
        target = self.targets[kind]
        values = self.envs[kind][1]
        pg, redis = self.internal[kind]
        data = {
            "DATABASE_URL": f"postgresql+asyncpg://{values['HYPERION_TEST_DB_USER']}:{values['HYPERION_TEST_DB_PASSWORD']}@{pg}:5432/{target.database}",
            "REDIS_URL": f"redis://:{values['HYPERION_TEST_REDIS_PASSWORD']}@{redis}:6379/0",
            "SESSION_SECRET": secrets.token_urlsafe(48),
            "NONCE_SECRET": secrets.token_urlsafe(48),
            "CSRF_SECRET": secrets.token_urlsafe(48),
            "ERASURE_JOURNAL_PATH": "/var/lib/hyperion-erasure/journal/intents.jsonl",
            "ERASURE_JOURNAL_COPY_PATH": "/var/lib/hyperion-erasure-recovery/journal/intents.jsonl",
            "SYNC_SCHEDULER_ENABLED": "false",
            "STEAM_API_KEY": "synthetic-drill-provider",
            "STEAM_API_BASE_URL": "https://127.0.0.1:9",
            "STEAM_HTTP_TIMEOUT_READ_S": "60",
        }
        self.redactions.update(
            v for k, v in data.items() if "SECRET" in k or k.endswith("_URL")
        )
        path = self.config / kind / "runtime.env"
        path.write_text("".join(f"{key}={value}\n" for key, value in data.items()))
        os.chmod(path, 0o600)

    async def _verify(self, kind):
        from tests.db_fixtures import open_test_engine

        async with open_test_engine(self.envs[kind][1]):
            pass

    def verify(self, kind):
        asyncio.run(self._verify(kind))

    def pg(self, kind):
        target = self.targets[kind]
        ids = self.run(
            [
                "docker",
                "ps",
                "-q",
                "--filter",
                f"label=com.docker.compose.project={target.project}",
                "--filter",
                "label=com.docker.compose.service=postgres",
            ]
        ).stdout.split()
        if len(ids) != 1:
            raise ValueError("one D0 postgres required")
        return ids[0]

    def args(self, kind, *, primary=True, recovery=True):
        self.verify(kind)
        args = [
            "docker",
            "run",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=256m,uid=10001,gid=10001,mode=0700",
            "--network",
            self.targets[kind].project + "_default",
            "--label",
            "io.hyperion.purpose=restore-drill",
            "--label",
            f"io.hyperion.drill.task={self.task}",
        ]
        mounts = [
            (
                str(self.config / kind / "runtime.env"),
                "/opt/hyperion/backend/.env",
                True,
            ),
            (str(self.config / kind), "/drill-state", False),
            (str(ROOT / "scripts/private-drill-probe.py"), "/drill/probe.py", True),
            (
                str(ROOT / "scripts/private-drill-provider.py"),
                "/drill/provider.py",
                True,
            ),
            (str(ROOT / "backend/tests/db_guard.py"), "/drill-guard/db_guard.py", True),
        ]
        if primary:
            mounts.append((self.roots["primary"], "/var/lib/hyperion-erasure", False))
        if recovery:
            mounts.append(
                (self.roots["recovery"], "/var/lib/hyperion-erasure-recovery", False)
            )
        for source, target, readonly in mounts:
            args += [
                "--mount",
                "type=bind,source="
                + source.replace("\\", "/")
                + f",target={target}"
                + (",readonly" if readonly else ""),
            ]
        if (self.config / kind / "provider-cert.pem").is_file():
            args += ["--env", "SSL_CERT_FILE=/drill-state/provider-cert.pem"]
        return args

    def helper(self, kind, command, *, check=True, primary=True, recovery=True):
        result = self.run(
            [
                *self.args(kind, primary=primary, recovery=recovery),
                "--rm",
                "--entrypoint",
                "python",
                self.image,
                *command,
            ],
            check=check,
        )
        return result

    def probe(self, kind, operation):
        result = self.helper(kind, ["/drill/probe.py", operation])
        payload = json.loads(result.stdout.strip().splitlines()[-1])
        self.record(kind + "_" + operation, payload)
        return payload

    def archive_args(self, kind):
        t = self.targets[kind]
        return [
            "--container",
            self.pg(kind),
            "--project",
            t.project,
            "--database",
            t.database,
            "--user",
            "ht_" + t.run_id,
        ]

    def archive(self, script, kind, *args, good=True):
        self.verify(kind)
        result = self.run(
            [BASH, ROOT / ("scripts/" + script), *self.archive_args(kind), *args],
            check=good,
        )
        if not good and result.returncode == 0:
            raise AssertionError("unsafe archive case accepted")
        return result

    def copy_archive(self, kind, path):
        self.verify(kind)
        self.run(["docker", "exec", self.pg(kind), "mkdir", "-p", "/backups"])
        self.run(["docker", "cp", path, self.pg(kind) + ":/backups/" + path.name])

    def start_app(self, kind, role, *, command=None):
        name = f"hyperion-drill-{self.task}-{kind}-{role}"
        args = self.args(kind)
        args += ["--detach", "--name", name]
        if role == "api":
            args += ["--publish", "127.0.0.1::8000"]
        if command is not None:
            args += ["--entrypoint", "python"]
        result = self.run([*args, self.image, *(command or [])])
        identifier = result.stdout.strip()
        self.containers.append(identifier)
        if role == "api":
            self.current_api = identifier
        (self.evidence / "app-ids.json").write_text(json.dumps(self.containers))
        return identifier

    def stop_app(self, identifier):
        meta = json.loads(self.run(["docker", "inspect", identifier]).stdout)[0]
        labels = meta["Config"]["Labels"]
        if (
            labels.get("io.hyperion.purpose") != "restore-drill"
            or labels.get("io.hyperion.drill.task") != self.task
        ):
            raise ValueError("refusing nonowned app")
        logs = self.run(["docker", "logs", identifier], check=False)
        (self.evidence / (identifier[:12] + ".log")).write_text(
            logs.stdout + logs.stderr
        )
        self.run(["docker", "stop", "--time", "5", identifier])
        after = json.loads(self.run(["docker", "inspect", identifier]).stdout)[0]
        if after["State"]["Running"]:
            raise ValueError("app still running")
        self.run(["docker", "rm", identifier])
        self.containers.remove(identifier)

    def api_url(self, identifier):
        port = self.run(["docker", "port", identifier, "8000"]).stdout.strip()
        if not re.fullmatch(r"127\.0\.0\.1:[0-9]+", port):
            raise ValueError("unsafe app binding")
        return "http://" + port

    def wait_ready(self, url):
        import httpx

        end = time.monotonic() + 45
        last = "not-observed"
        with httpx.Client(timeout=3, trust_env=False) as client:
            while time.monotonic() < end:
                state = json.loads(
                    self.run(
                        [
                            "docker",
                            "inspect",
                            "--format",
                            "{{json .State}}",
                            self.current_api,
                        ]
                    ).stdout
                )
                if not state["Running"]:
                    logs = self.run(
                        ["docker", "logs", "--tail", "25", self.current_api],
                        check=False,
                    )
                    raise RuntimeError(
                        "API process exited: "
                        + logs.stdout[-3000:]
                        + logs.stderr[-3000:]
                    )
                try:
                    response = client.get(url + "/readyz")
                    last = "HTTP" + str(response.status_code)
                    if response.status_code == 200:
                        return
                except httpx.HTTPError as exc:
                    last = type(exc).__name__ + ":" + type(exc.__cause__).__name__
                time.sleep(1)
        logs = self.run(
            ["docker", "logs", "--tail", "25", self.current_api], check=False
        )
        raise RuntimeError(
            "API readiness timeout "
            + last
            + ": "
            + logs.stdout[-3000:]
            + logs.stderr[-3000:]
        )

    def authenticated(self, url, *, recreated=False):
        import httpx

        receipt = json.loads((self.config / "target/receipt.json").read_text())
        key = "new_cookie" if recreated else "target_cookie"
        generation = receipt["new_generation"] if recreated else receipt["generation"]
        cookie = receipt[key]
        headers = {"X-Account-Incarnation": generation}
        with httpx.Client(
            base_url=url, cookies={cookie["key"]: cookie["value"]}, timeout=20
        ) as client:
            run = client.get("/recommend/runs/" + receipt["run_id"], headers=headers)
            if not recreated:
                assert run.status_code == 200, run.status_code
                assert run.json()["run"] == receipt["run"]
                assert client.get("/sync/status", headers=headers).status_code == 200
            else:
                assert run.status_code == 404, run.status_code
                assert client.get("/me").json()["account_incarnation"] == generation
                assert (
                    client.get(
                        "/sync/status",
                        headers={"X-Account-Incarnation": receipt["generation"]},
                    ).status_code
                    == 409
                )
                old = receipt["target_cookie"]
                assert (
                    httpx.get(
                        url + "/me", cookies={old["key"]: old["value"]}
                    ).status_code
                    == 401
                )
        self.record(
            "authenticated_new_generation" if recreated else "authenticated_saved_run",
            {"retrieval": "PASS"},
        )

    def cleanup(self):
        # App/archive/journal ownership is separate from the unchanged D0 project.
        for identifier in list(reversed(self.containers)):
            self.stop_app(identifier)
        for kind in ("target", "source"):
            if kind in self.envs:
                self.verify(kind)
                self.run(
                    [BASH, ROOT / "scripts/test-data-down.sh", self.envs[kind][0]],
                    timeout=60,
                )
        self.record(
            "app_stop_then_guarded_D0_down", {"remaining_apps": len(self.containers)}
        )
        if any(e["step"] == "complete" for e in self.events):
            self.run(
                [
                    (
                        shutil.which("pwsh.exe")
                        or sys.exit(
                            "PowerShell 7 pwsh.exe is required for qualified Windows ACL operations"
                        )
                    ),
                    "-NoProfile",
                    "-NonInteractive",
                    "-File",
                    ROOT / "scripts/private-host-cleanup.ps1",
                    "-TaskId",
                    self.task,
                ]
            )
            self.record("exact_scratch_cleanup", {"result": "PASS"})

    def execute(self):
        self.setup_roots()
        try:
            self.provision("source")
            self.provision("target")
            self.helper(
                "source",
                [
                    "-m",
                    "hyperion.privacy",
                    "initialize",
                    "--quarantined",
                    "--empty-backup-set-confirmed",
                ],
            )
            # Fresh target launch refuses absent migration; startup never creates tables.
            negative = self.helper(
                "target", ["/opt/hyperion/private_preflight.py", "--check"], check=False
            )
            assert negative.returncode and "migration_required" in negative.stderr
            self.record("unmigrated_launch_refused", {"result": "PASS"})
            self.helper("source", ["-m", "alembic", "upgrade", "head"])
            self.probe("source", "capture-early")
            self.probe("source", "seed")
            receipt = self.config / "source/receipt.json"
            shutil.copyfile(receipt, self.config / "target/receipt.json")
            shutil.copyfile(
                self.config / "source/early-journal.jsonl",
                self.config / "target/early-journal.jsonl",
            )
            self.run(["docker", "exec", self.pg("source"), "mkdir", "-p", "/backups"])
            archive_name = f"hyperion-{self.task}.sql.gz"
            started = time.monotonic()
            self.archive("backup.sh", "source", "--file", archive_name)
            archive = self.config / "archives" / archive_name
            self.run(
                [
                    "docker",
                    "cp",
                    self.pg("source") + ":/backups/" + archive_name,
                    archive,
                ]
            )
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.record(
                "compressed_backup",
                {
                    "sha256": digest,
                    "bytes": archive.stat().st_size,
                    "seconds": time.monotonic() - started,
                },
            )
            self.copy_archive("target", archive)
            bad = self.config / "archives/corrupt.sql.gz"
            bad.write_bytes(b"deliberately corrupt gzip")
            self.copy_archive("target", bad)
            self.archive("restore.sh", "target", "--file", bad.name, good=False)
            self.archive(
                "restore.sh", "target", "--file", "../escape.sql.gz", good=False
            )
            self.archive(
                "restore.sh",
                "target",
                "--file",
                archive_name,
                "--database",
                "wrong_target",
                good=False,
            )
            self.archive("restore.sh", "target", "--file", archive_name)
            self.probe("target", "verify")
            self.archive("restore.sh", "target", "--file", archive_name, good=False)
            self.record(
                "archive_negative_cases",
                {
                    "corrupt": "refused",
                    "path": "refused",
                    "wrong_target": "refused",
                    "nonempty": "refused",
                },
            )
            api = self.start_app("target", "api")
            self.wait_ready(self.api_url(api))
            self.authenticated(self.api_url(api))
            self.stop_app(api)
            api = self.start_app("target", "api")
            self.wait_ready(self.api_url(api))
            self.authenticated(self.api_url(api))
            self.stop_app(api)
            # Flush failure leaves SQL account present; preserve and repair only known synthetic prefix.
            self.probe("source", "flush-refuse")
            self.helper("source", ["-m", "hyperion.privacy", "repair", "--quarantined"])
            erased = self.probe("source", "erase")
            # Latest copy is independently recoverable with the primary mount entirely omitted.
            self.copy_recovery(erased["latest_journal_sha256"])
            self.archive(
                "restore.sh",
                "target",
                "--file",
                archive_name,
                "--confirm-nonempty",
                f"{self.targets['target'].project}/{self.pg('target')}/{self.targets['target'].database}",
            )
            for primary, recovery in ((True, False), (False, True)):
                refused = self.helper(
                    "target",
                    ["/opt/hyperion/private_preflight.py", "--check"],
                    check=False,
                    primary=primary,
                    recovery=recovery,
                )
                assert refused.returncode
            self.record(
                "restored_target_quarantined_without_latest_histories",
                {"result": "PASS"},
            )
            self.probe("target", "stale-refuse")
            self.helper(
                "target", ["-m", "hyperion.privacy", "reconcile", "--quarantined"]
            )
            self.probe("target", "recreate")
            api = self.start_app("target", "api")
            self.wait_ready(self.api_url(api))
            self.authenticated(self.api_url(api), recreated=True)
            self.helper("target", ["-m", "hyperion.sync", "worker", "--once"])
            self.worker_restart_and_outage()
            self.stop_app(api)
            self.record(
                "complete",
                {
                    "source": self.targets["source"].database,
                    "target": self.targets["target"].database,
                    "archive_sha256": digest,
                    "retrieval": "PASS",
                },
            )
        finally:
            self.cleanup()

    def copy_recovery(self, digest):
        receipt = json.loads((self.config / "source/receipt.json").read_text())
        code = (
            "from pathlib import Path; import hashlib,os; from hyperion.privacy.journal import Journal,_sync_directory; "
            + f"p=Path('/var/lib/hyperion-erasure-recovery/journal/intents.jsonl'); data=p.read_bytes(); assert hashlib.sha256(data).hexdigest()=='{digest}'; "
            + "r=Path('/tmp/recovered'); r.mkdir(mode=0o700); j=r/'journal'; j.mkdir(mode=0o700); _sync_directory(r); "
            + "a=j/'intents.jsonl'; a.write_bytes(data); a.chmod(0o600); f=a.open('rb'); os.fsync(f.fileno()); f.close(); l=j/'journal.lock'; l.write_bytes(b'0'); l.chmod(0o600); f=l.open('rb'); os.fsync(f.fileno()); f.close(); _sync_directory(j); "
            + f"x=Journal(a,p); x.check(); from uuid import UUID; assert x.contains(UUID('{receipt['generation']}')); print('independent_latest_copy: PASS')"
        )
        self.helper("source", ["-c", code], primary=False)
        self.record(
            "independent_latest_copy_with_primary_omitted",
            {"sha256": digest, "result": "PASS"},
        )

    def worker_restart_and_outage(self):
        # Actual unmodified CLI worker against a local TLS provider; no provider patch or egress.
        folder = self.config / "target"
        provider_name = f"hyperion-drill-{self.task}-target-provider"
        self.run(
            [
                BASH,
                "-c",
                'openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN='
                + provider_name
                + '" -addext "subjectAltName=DNS:'
                + provider_name
                + '" -keyout "$1" -out "$2" >/dev/null 2>&1',
                "drill",
                (folder / "provider-key.pem").as_posix(),
                (folder / "provider-cert.pem").as_posix(),
            ],
            env={**os.environ, "MSYS_NO_PATHCONV": "1"},
        )
        path = folder / "runtime.env"
        original = path.read_text()
        path.write_text(
            original.replace(
                "STEAM_API_BASE_URL=https://127.0.0.1:9",
                "STEAM_API_BASE_URL=https://" + provider_name + ":9100",
            )
            + "SSL_CERT_FILE=/drill-state/provider-cert.pem\n"
        )
        provider = self.start_app("target", "provider", command=["/drill/provider.py"])
        self.probe("target", "enqueue")
        worker = self.start_app(
            "target",
            "worker-interrupted",
            command=[
                "/opt/hyperion/private_preflight.py",
                "python",
                "-m",
                "hyperion.sync",
                "worker",
                "--once",
            ],
        )
        deadline = time.monotonic() + 45
        while not (folder / "provider-request").exists():
            if time.monotonic() >= deadline:
                logs = self.run(["docker", "logs", worker], check=False)
                raise RuntimeError(
                    "worker did not reach local provider: " + logs.stderr[-1500:]
                )
            time.sleep(1)
        claimed = self.probe("target", "status")
        assert (
            claimed["job"]["status"] == "running"
            and claimed["job"]["attempt_count"] == 1
        )
        self.stop_app(worker)
        (folder / "release-provider").write_text("release")
        # Wait the REAL120-second lease. Never rewrite lease data or alter the host clock.
        expires = datetime.fromisoformat(claimed["job"]["lease_until"])
        self.record(
            "worker_stopped_during_sync_waiting_actual_lease",
            {"lease_until": expires.isoformat()},
        )
        last_update = time.monotonic()
        while datetime.now(UTC) <= expires:
            time.sleep(1)
            if time.monotonic() - last_update >= 30:
                print(
                    "restore_drill: waiting for accepted120-second worker lease",
                    flush=True,
                )
                last_update = time.monotonic()
        self.helper("target", ["-m", "hyperion.sync", "worker", "--once"])
        resumed = self.probe("target", "status")
        assert resumed["job"]["attempt_count"] == 2
        assert resumed["job"]["library"]["status"] == "succeeded", resumed
        assert resumed["job"]["profile"]["status"] == "succeeded", resumed
        assert resumed["job"]["status"] == "succeeded", resumed
        self.record(
            "actual_worker_restart_resume",
            {"result": "PASS", "attempt_count": 2, "first_choice_profile": "succeeded"},
        )
        self.stop_app(provider)
        # Separate job: accepted HTTPS endpoint is now unavailable.
        self.probe("target", "enqueue")
        self.helper("target", ["-m", "hyperion.sync", "worker", "--once"])
        result = self.probe("target", "status")
        assert result["job"]["status"] == "queued"
        assert result["job"]["error_code"] == "provider_unavailable"
        self.record(
            "actual_worker_provider_outage",
            {"result": "PASS", "job_status": result["job"]["status"]},
        )
        path.write_text(original)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default=os.environ.get("PRIVATE_BACKEND_IMAGE"))
    parser.add_argument(
        "--evidence", default=str(ROOT / ".cache/private-restore-drill")
    )
    args = parser.parse_args()
    if not args.image:
        parser.error(
            "--image or PRIVATE_BACKEND_IMAGE required; build explicitly first"
        )
    drill = Drill(args.image, args.evidence)
    try:
        drill.execute()
    except Exception as exc:
        drill.record("FAILED", {"category": type(exc).__name__, "detail": str(exc)})
        raise


if __name__ == "__main__":
    main()
