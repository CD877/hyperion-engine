"""Canonical private selection: synthetic inputs only, never launch Docker resources."""

import copy
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
BASH = "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else "/bin/bash"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CHECK = load("private_check", ROOT / "scripts/private-config-check.py")
sys.path.insert(0, str(ROOT / "scripts"))
CATALOG = load("private_catalog_operator", ROOT / "scripts/private_catalog_operator.py")


class CanonicalSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="hyperion-private-selection-")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        runtime = self.folder / "runtime.env"
        runtime.write_text(
            "SESSION_SECRET="
            + "a" * 48
            + "\nNONCE_SECRET="
            + "b" * 48
            + "\nCSRF_SECRET="
            + "c" * 48
            + "\nDATABASE_URL=postgresql+asyncpg://fixture:synthetic@postgres/fixture"
            + "\nREDIS_URL=redis://:synthetic@redis:6379/0"
            + "\nERASURE_JOURNAL_PATH=/primary/journal/intents.jsonl"
            + "\nERASURE_JOURNAL_COPY_PATH=/recovery/journal/intents.jsonl"
            + "\nFRONTEND_URL=http://127.0.0.1:3000"
            + "\nSTEAM_OPENID_REALM=http://127.0.0.1:8000"
            + "\nSTEAM_OPENID_RETURN_TO=http://127.0.0.1:8000/auth/steam/callback"
            + "\nSESSION_COOKIE_SECURE=false\n"
        )
        for name in ("primary", "recovery"):
            folder = self.folder / name / "journal"
            folder.mkdir(parents=True)
            (folder / "intents.jsonl").write_text("")
        self.values = {
            "PRIVATE_PROJECT": "hyperion-private-000000000001",
            "PRIVATE_REVISION": "1" * 40,
            "PRIVATE_BACKEND_IMAGE": "sha256:" + "c" * 64,
            "PRIVATE_WEB_IMAGE": "sha256:" + "d" * 64,
            "PRIVATE_POSTGRES_IMAGE": "sha256:" + "a" * 64,
            "PRIVATE_REDIS_IMAGE": "sha256:" + "b" * 64,
            "PRIVATE_RUNTIME_ENV": str(runtime),
            "PRIVATE_JOURNAL_PRIMARY": str(self.folder / "primary"),
            "PRIVATE_JOURNAL_RECOVERY": str(self.folder / "recovery"),
            "PRIVATE_MODEL_CONTEXT": str(self.folder / "model"),
            "PRIVATE_API_URL": "http://127.0.0.1:8000",
            "PRIVATE_API_PORT": "8000",
            "PRIVATE_WEB_PORT": "3000",
            "POSTGRES_USER": "fixture_private",
            "POSTGRES_DB": "fixture_private",
            "POSTGRES_PASSWORD": "q2-synthetic-postgres-" * 3,
            "REDIS_PASSWORD": "q2-synthetic-redis-" * 3,
        }
        self.env_file = self.folder / "compose.env"
        self.env_file.write_text(
            "".join(
                k + "=" + v.replace("\\", "/") + "\n" for k, v in self.values.items()
            )
        )
        self.values = CHECK.fields(self.env_file)
        self.env = {k: v for k, v in os.environ.items() if k not in self.values}
        self.env.update(
            PRIVATE_ENV_FILE=str(self.env_file), HYPERION_PYTHON=sys.executable
        )
        real_docker = shutil.which("docker")
        self.real_docker = real_docker
        result = subprocess.run(
            [
                real_docker,
                "compose",
                "--env-file",
                str(self.env_file),
                "-p",
                self.values["PRIVATE_PROJECT"],
                "-f",
                str(ROOT / "infra/docker-compose.yml"),
                "-f",
                str(ROOT / "infra/docker-compose.private.yml"),
                "--profile",
                "ops",
                "config",
                "--format",
                "json",
            ],
            env=self.env,
            capture_output=True,
            text=True,
            check=True,
        )
        self.config = json.loads(result.stdout)
        self.config_file = self.folder / "resolved.json"
        self.config_file.write_text(json.dumps(self.config))
        self.calls = self.folder / "mutations"
        docker = self.folder / "docker"
        docker.write_bytes(
            r"""#!/usr/bin/env bash
if [[ "$1" == image ]]; then
 if [[ "$*" == *revision* ]]; then printf '%s\n' "$Q2_REVISION"; else
  [[ "${!#}" == "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" ]] && echo postgres16 || echo redis7.4
 fi
elif [[ " $* " == *" config "* ]]; then cat "$Q2_RESOLVED";
elif [[ " $* " == *" ps "* ]]; then :;
else printf '%s\n' "$*" >> "$Q2_MUTATIONS"; exit 89;
fi
""".encode()
        )
        docker.chmod(0o700)
        self.env.update(
            PATH=str(self.folder) + os.pathsep + self.env["PATH"],
            Q2_REVISION=self.values["PRIVATE_REVISION"],
            Q2_RESOLVED=str(self.config_file),
            Q2_MUTATIONS=str(self.calls),
        )

    def test_conflicting_exports_cannot_reach_up_migrate_or_catalog_run(self):
        for key in self.values:
            env = {**self.env, key: "Q2_R1_CONFLICT_SENTINEL"}
            for script in ("private-up.sh", "private-migrate.sh"):
                self.calls.unlink(missing_ok=True)
                result = subprocess.run(
                    [BASH, str(ROOT / "scripts" / script)],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.calls.exists(), (key, script, "reached mutation"))
                self.assertNotIn(
                    "Q2_R1_CONFLICT_SENTINEL", result.stdout + result.stderr
                )
            mutations = []

            def command(args, env=None):
                if str(args[0]) == sys.executable:
                    result = subprocess.run(
                        [str(a) for a in args], capture_output=True, text=True
                    )
                    if result.returncode:
                        raise RuntimeError("canonical_selection_rejected")
                    return result.stdout
                if str(args[0]) == "docker" and "run" in args:
                    mutations.append("run")
                    raise RuntimeError("forbidden_mutation")
                return ""

            argv = [
                "catalog",
                "--manifest",
                "unused/manifest.json",
                "--catalog",
                "unused/catalog.jsonl",
                "--manifest-sha256",
                "0" * 64,
            ]
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(sys, "argv", argv),
                patch.object(CATALOG, "run", side_effect=command),
                patch.object(
                    CATALOG, "validate_input", return_value={"path": self.env_file}
                ),
            ):
                with self.assertRaises(Exception):
                    CATALOG.main()
            self.assertEqual(mutations, [], (key, "catalog reached run"))

    def test_resolved_selection_matches_every_protected_input(self):
        self.assertTrue(
            hasattr(CHECK, "validate_resolved_selection"),
            "resolved/canonical comparison missing",
        )
        CHECK.validate_resolved_selection(self.config, self.values)
        for role in ("api", "worker", "migrate", "web", "postgres", "redis"):
            changed = copy.deepcopy(self.config)
            changed["services"][role]["image"] = "sha256:" + "e" * 64
            with self.assertRaises(ValueError):
                CHECK.validate_resolved_selection(changed, self.values)
        for service in ("api", "worker", "migrate"):
            for target in (
                "/opt/hyperion/backend/.env",
                "/var/lib/hyperion-erasure",
                "/var/lib/hyperion-erasure-recovery",
            ):
                changed = copy.deepcopy(self.config)
                next(
                    m
                    for m in changed["services"][service]["volumes"]
                    if m["target"] == target
                )["source"] = str(self.folder / "override")
                with self.assertRaises(ValueError):
                    CHECK.validate_resolved_selection(changed, self.values)
        for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
            changed = copy.deepcopy(self.config)
            changed["services"]["postgres"]["environment"][key] = "conflict"
            with self.assertRaises(ValueError):
                CHECK.validate_resolved_selection(changed, self.values)
        for service in ("api", "worker", "migrate", "web"):
            changed = copy.deepcopy(self.config)
            changed["services"][service]["labels"][
                "org.opencontainers.image.revision"
            ] = "0" * 40
            with self.assertRaises(ValueError):
                CHECK.validate_resolved_selection(changed, self.values)
        for service in ("api", "web"):
            changed = copy.deepcopy(self.config)
            changed["services"][service]["ports"][0]["published"] = "9876"
            with self.assertRaises(ValueError):
                CHECK.validate_resolved_selection(changed, self.values)

    def test_actual_compose_override_is_rejected_without_printing_config(self):
        result = subprocess.run(
            [
                self.real_docker,
                "compose",
                "--env-file",
                str(self.env_file),
                "-p",
                self.values["PRIVATE_PROJECT"],
                "-f",
                str(ROOT / "infra/docker-compose.yml"),
                "-f",
                str(ROOT / "infra/docker-compose.private.yml"),
                "--profile",
                "ops",
                "config",
                "--format",
                "json",
            ],
            env={
                **self.env,
                "PRIVATE_BACKEND_IMAGE": "unverified-backend:synthetic-override",
            },
            capture_output=True,
            text=True,
            check=True,
        )
        resolved = json.loads(result.stdout)
        self.assertEqual(
            resolved["services"]["api"]["image"],
            "unverified-backend:synthetic-override",
        )
        with self.assertRaises(ValueError):
            CHECK.validate_resolved_selection(resolved, self.values)

    def test_defaults_and_selected_image_labels_are_canonical(self):
        values = dict(self.values)
        values.pop("PRIVATE_API_PORT")
        self.env_file.write_text("".join(k + "=" + v + "\n" for k, v in values.items()))
        canonical = CHECK.canonical_values(self.env_file)
        self.assertEqual(canonical["PRIVATE_API_PORT"], "8000")
        with self.assertRaises(ValueError):
            CHECK.check_exports(canonical, {"PRIVATE_API_PORT": "8001"})
        shell = subprocess.run(
            [
                BASH,
                "-c",
                'source "$1/scripts/private-common.sh"; private_config; [[ "$(private_value PRIVATE_API_PORT)" == 8000 ]]',
                "canonical-default",
                str(ROOT),
            ],
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            shell.returncode, 0, "shared shell getter lost canonical defaults"
        )
        images = {
            key: self.values[key]
            for key in (
                "PRIVATE_BACKEND_IMAGE",
                "PRIVATE_WEB_IMAGE",
                "PRIVATE_POSTGRES_IMAGE",
                "PRIVATE_REDIS_IMAGE",
            )
        }
        for bad in (None, *images):

            def output(args):
                if args[1] == "compose":
                    return json.dumps(self.config)
                key = next(k for k, v in images.items() if v == args[-1])
                labels = {
                    "org.opencontainers.image.revision": self.values[
                        "PRIVATE_REVISION"
                    ],
                    "io.hyperion.datastore.family": "postgres16"
                    if key == "PRIVATE_POSTGRES_IMAGE"
                    else "redis7.4",
                }
                if key == bad:
                    labels["org.opencontainers.image.revision"] = "0" * 40
                    labels["io.hyperion.datastore.family"] = "unverified"
                return json.dumps(labels)

            with patch.object(CHECK, "docker_output", side_effect=output):
                if bad is None:
                    CHECK.check_compose_selection(self.env_file, self.values)
                    output_stream = io.StringIO()
                    with (
                        patch.object(
                            sys, "argv", ["private-check", str(self.env_file)]
                        ),
                        patch.dict(os.environ, self.env, clear=True),
                        patch.object(sys, "stdout", output_stream),
                    ):
                        CHECK.main()
                    self.assertIn(
                        "PASS canonical/resolved/images", output_stream.getvalue()
                    )
                else:
                    with self.assertRaises(ValueError):
                        CHECK.check_compose_selection(self.env_file, self.values)
        for service in ("api", "worker", "migrate"):
            changed = copy.deepcopy(self.config)
            changed["services"][service]["build"]["additional_contexts"]["encoder"] = (
                str(self.folder / "other-model")
            )
            with self.assertRaises(ValueError):
                CHECK.validate_resolved_selection(changed, self.values)
        changed = copy.deepcopy(self.config)
        changed["services"]["redis"]["command"][2] = "other-credential"
        with self.assertRaises(ValueError):
            CHECK.validate_resolved_selection(changed, self.values)


if __name__ == "__main__":
    unittest.main()
