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


ArtifactStamp = tuple[tuple[str, int, int, int, int, int], ...]


def _artifact_stamp(root: Path) -> ArtifactStamp | None:
    if not root.is_dir() or root.is_symlink() or root.is_junction():
        return None
    paths = []
    for path in root.rglob("*"):
        if path.is_symlink() or path.is_junction():
            return None
        if path.is_file():
            stat = path.stat()
            paths.append(
                (
                    path.relative_to(root).as_posix(),
                    stat.st_dev,
                    stat.st_ino,
                    stat.st_size,
                    stat.st_mtime_ns,
                    stat.st_ctime_ns,
                )
            )
    return tuple(sorted(paths)) if len(paths) == 11 else None


@lru_cache(maxsize=4)
def _verify_unchanged(directory: str, expected_digest: str, stamp: ArtifactStamp) -> bool:
    root = Path(directory)
    manifest = ""
    for relative, *_ in stamp:
        with (root / relative).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        manifest += f"{digest}  {relative}\n"
    # Reject a tree that changed while its bytes were being checked.
    return (
        hashlib.sha256(manifest.encode()).hexdigest() == expected_digest
        and _artifact_stamp(root) == stamp
    )


def verify_artifact(directory: str) -> bool:
    """Stat the small tree on every read; rehash only after observed file changes.

    Missing paths are never cached. Warm unchanged reads do not reload or hash
    model weights, while installation/removal/replacement invalidates verification.
    """
    try:
        stamp = _artifact_stamp(Path(directory))
        return stamp is not None and _verify_unchanged(directory, MANIFEST_SHA256, stamp)
    except OSError:
        return False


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
