"""Configured-path verification must observe installation/change without loading a model."""

import hashlib
from pathlib import Path

from hyperion.catalog import encoder


def install(root: Path):
    root.mkdir(exist_ok=True)
    for i in range(11):
        (root / f"{i:02}.bin").write_bytes(f"public-synthetic-{i}".encode())
    manifest = "".join(
        hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n"
        for p in sorted(root.iterdir())
    )
    return hashlib.sha256(manifest.encode()).hexdigest()


def test_same_path_missing_then_installed_then_changed_is_rechecked(tmp_path, monkeypatch):
    root = tmp_path / "encoder"
    assert encoder.verify_artifact(str(root)) is False
    digest = install(root)
    monkeypatch.setattr(encoder, "MANIFEST_SHA256", digest)
    assert encoder.verify_artifact(str(root)) is True
    (root / "00.bin").write_bytes(b"changed")
    assert encoder.verify_artifact(str(root)) is False


def test_verified_path_removal_invalidates_and_unchanged_reads_reuse_hashes(tmp_path, monkeypatch):
    root = tmp_path / "encoder"
    monkeypatch.setattr(encoder, "MANIFEST_SHA256", install(root))
    original = hashlib.file_digest
    calls = []

    def count(stream, algorithm):
        calls.append(1)
        return original(stream, algorithm)

    monkeypatch.setattr(hashlib, "file_digest", count)
    assert encoder.verify_artifact(str(root)) is True
    assert len(calls) == 11
    assert encoder.verify_artifact(str(root)) is True
    assert len(calls) == 11
    (root / "00.bin").unlink()
    assert encoder.verify_artifact(str(root)) is False
