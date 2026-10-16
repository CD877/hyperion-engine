"""Resolved package invariants reject unsafe deployments without dumping config."""

import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "private_config", Path(__file__).with_name("assert_private_config.py")
)
module = importlib.util.module_from_spec(SPEC)
if Path(SPEC.origin).exists():
    SPEC.loader.exec_module(module)


def fixture():
    services = {}
    for name in ("api", "worker", "migrate", "web"):
        services[name] = {
            "image": "hyperion-" + ("web" if name == "web" else "backend") + ":test",
            "user": "10001:10001",
            "read_only": True,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "labels": {"org.opencontainers.image.revision": "a" * 40},
            "build": {
                "context": str(ROOT / ("frontend" if name == "web" else "backend"))
            },
            "volumes": []
            if name == "web"
            else [
                {
                    "type": "bind",
                    "source": "/private/runtime.env",
                    "target": "/opt/hyperion/backend/.env",
                    "read_only": True,
                },
                {
                    "type": "bind",
                    "source": "/private/primary",
                    "target": "/var/lib/hyperion-erasure",
                },
                {
                    "type": "bind",
                    "source": "/private/recovery",
                    "target": "/var/lib/hyperion-erasure-recovery",
                },
            ],
            "depends_on": {
                "postgres": {"condition": "service_healthy"},
                "redis": {"condition": "service_healthy"},
            },
            "command": ["python", "-m", "hyperion.sync", "worker"]
            if name == "worker"
            else ["app"],
            "healthcheck": {"test": ["CMD", "check"]},
        }
    for name in ("postgres", "redis"):
        services[name] = {
            "ports": [],
            "container_name": "private-" + name,
            "image": (
                "pgvector/pgvector:pg16"
                if name == "postgres"
                else "redis:7.4.11-alpine"
            )
            + "@sha256:"
            + "a" * 64,
        }
    services["api"]["ports"] = [
        {"host_ip": "127.0.0.1", "published": "8000", "target": 8000}
    ]
    services["web"]["ports"] = [
        {"host_ip": "127.0.0.1", "published": "3000", "target": 3000}
    ]
    return {"services": services}


class PrivateConfigTests(unittest.TestCase):
    def test_good_config(self):
        self.assertTrue(
            hasattr(module, "validate"), "private package validator missing"
        )
        module.validate(fixture(), ROOT)

    def test_unsafe_changes_fail_closed(self):
        changes = [
            (
                "database_port",
                lambda c: c["services"]["postgres"].update(
                    ports=[{"published": "5432"}]
                ),
            ),
            (
                "public_api",
                lambda c: c["services"]["api"]["ports"][0].update(host_ip="0.0.0.0"),
            ),
            (
                "floating_datastore",
                lambda c: c["services"]["redis"].update(image="redis:7.4.11-alpine"),
            ),
            (
                "wrong_datastore_major",
                lambda c: c["services"]["postgres"].update(
                    image="pgvector/pgvector:pg17@sha256:" + "a" * 64
                ),
            ),
            ("missing_worker", lambda c: c["services"].pop("worker")),
            (
                "wrong_worker",
                lambda c: c["services"]["worker"].update(command=["sleep", "infinity"]),
            ),
            ("root_user", lambda c: c["services"]["api"].update(user="0")),
            ("writable_root", lambda c: c["services"]["api"].update(read_only=False)),
            (
                "unsafe_context",
                lambda c: c["services"]["api"]["build"].update(context=str(ROOT)),
            ),
            (
                "dev_mount",
                lambda c: c["services"]["api"]["volumes"].append(
                    {"type": "bind", "source": str(ROOT), "target": "/app"}
                ),
            ),
            (
                "writable_secret",
                lambda c: c["services"]["api"]["volumes"][0].update(read_only=False),
            ),
            ("no_revision", lambda c: c["services"]["api"].update(labels={})),
            ("missing_readiness", lambda c: c["services"]["api"].pop("healthcheck")),
            (
                "datastore_not_ready",
                lambda c: c["services"]["worker"]["depends_on"]["postgres"].update(
                    condition="service_started"
                ),
            ),
        ]
        for name, mutate in changes:
            with self.subTest(name=name):
                config = copy.deepcopy(fixture())
                mutate(config)
                with self.assertRaises(ValueError):
                    module.validate(config, ROOT)


if __name__ == "__main__":
    unittest.main()
