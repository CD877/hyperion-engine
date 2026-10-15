"""Pinned offline encoder. Identity is available only after local byte verification."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Any

from hyperion.config import get_settings

ENCODER_VERSION = (
    "sentence-transformers/all-MiniLM-L6-v2@c9745ed1d9f207416be6d2e6f8de32d1f16199bf;"
    "sha256=338a97afe513c8ca18351d5c4fdf6e2931f5ad5858fb982d09b5d9a4c4ab9c3d"
)
MANIFEST_SHA256 = ENCODER_VERSION.split("sha256=")[1]
_cached_model: Any = None


@lru_cache(maxsize=4)
def verify_artifact(directory: str) -> bool:
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        return False
    paths = sorted(
        (p for p in root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(root).as_posix()
    )
    if len(paths) != 11 or any(p.is_symlink() for p in paths):
        return False
    manifest = ""
    for path in paths:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        manifest += f"{digest}  {path.relative_to(root).as_posix()}\n"
    return hashlib.sha256(manifest.encode()).hexdigest() == MANIFEST_SHA256


def verified_encoder_version() -> str | None:
    directory = get_settings().encoder_directory
    return ENCODER_VERSION if directory and verify_artifact(directory) else None


def load_encoder() -> Any:
    global _cached_model
    if verified_encoder_version() is None:
        raise RuntimeError("verified_local_encoder_unavailable")
    if _cached_model is None:
        from sentence_transformers import SentenceTransformer

        _cached_model = SentenceTransformer(
            get_settings().encoder_directory, local_files_only=True, device="cpu"
        )
    return _cached_model
