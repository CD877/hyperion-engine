"""Actual Docker COPY proof: nested synthetic secrets/logs/backups never enter contexts."""

from pathlib import Path
import secrets
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def run(args):
    value = subprocess.run(
        [str(a) for a in args], capture_output=True, text=True, check=True
    )
    return value.stdout.strip()


def main():
    task = secrets.token_hex(6)
    for name in ("backend", "frontend"):
        context = ROOT / name
        scratch = context / "src" / ("q2_context_" + task)
        if scratch.exists():
            raise RuntimeError("context_probe_path_exists")
        image = None
        container = None
        try:
            for relative in (
                ".env.q2-negative",
                "logs/secret.log",
                "backups/archive.sql.gz",
                ".cache/private",
                "__pycache__/private.pyc",
            ):
                path = scratch / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("synthetic context exclusion sentinel")
            with tempfile.TemporaryDirectory(prefix="hyperion-context-proof-") as temp:
                temp = Path(temp)
                dockerfile = temp / "Dockerfile"
                dockerfile.write_text("FROM scratch\nCOPY . /context/\n")
                image = run(
                    [
                        "docker",
                        "build",
                        "--quiet",
                        "--label",
                        "io.hyperion.context.task=" + task,
                        "-f",
                        dockerfile,
                        context,
                    ]
                )
                container = run(
                    [
                        "docker",
                        "create",
                        "--label",
                        "io.hyperion.context.task=" + task,
                        image,
                        "/never-executed",
                    ]
                )
                archive = temp / "context.tar"
                run(["docker", "export", "--output", archive, container])
                with tarfile.open(archive) as stream:
                    bad = [
                        member.name
                        for member in stream
                        if member.isfile() and "q2_context_" + task in member.name
                    ]
                if bad:
                    raise AssertionError("nested_private_context_exclusion:" + name)
            print("context_copy_" + name + ": PASS")
        finally:
            if container:
                label = run(
                    [
                        "docker",
                        "inspect",
                        "--format",
                        '{{index .Config.Labels "io.hyperion.context.task"}}',
                        container,
                    ]
                )
                if label != task:
                    raise RuntimeError("context_container_identity")
                run(["docker", "rm", container])
            if image:
                label = run(
                    [
                        "docker",
                        "image",
                        "inspect",
                        "--format",
                        '{{index .Config.Labels "io.hyperion.context.task"}}',
                        image,
                    ]
                )
                if label != task:
                    raise RuntimeError("context_image_identity")
                run(["docker", "image", "rm", image])
            if (
                scratch.resolve().parent != (context / "src").resolve()
                or scratch.name != "q2_context_" + task
            ):
                raise RuntimeError("context_scratch_scope")
            shutil.rmtree(scratch)


if __name__ == "__main__":
    main()
