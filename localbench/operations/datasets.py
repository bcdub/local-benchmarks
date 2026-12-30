"""Pinned download, verification and cache handling for the Niceley archives.

The archives are not redistributed with this package.  ``prepare`` downloads
the two pinned ZIP files into the caller supplied data directory, verifies the
ZIP digests, unpacks them and checks every unpacked file against the archive's
own ``sha256.json`` manifest.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

BASE_URL = "https://niceley.ai/benchmarks/"

# Digests of the archives pinned from niceley.ai.  The same digests are
# printed on the benchmark page; ``prepare`` refuses any archive whose bytes
# do not hash to these values.
PINNED = {
    "part-12": {
        "url": BASE_URL + "part-12.zip",
        "sha256": "cae93abe6174dd52bf5da523b744c66d83131e8c0699500791c373d56fbc8fa6",
    },
    "inventory-12": {
        "url": BASE_URL + "inventory-12.zip",
        "sha256": "0ad78791575f90d38a949a4b89c7e47ff37f148c57d9f860e39f913b547a696f",
    },
}

# Digests of the key data files as published in each archive's sha256.json.
# Used only to tell the official dataset apart from synthetic test fixtures.
OFFICIAL_QUESTIONS_SHA256 = "91e2acb5423a87f2f1e5ed79d3c31c6a9d5482c5d7485cc06a2a4887f0ea3957"
OFFICIAL_TASK_SHA256 = "2c677070f5ebd60a33e98bba024a0b6fac059c2cc86f27abf534e026d2e2c626"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path):
    return json.loads(Path(path).read_bytes())


def _download(url: str, dest: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "localbench-operations/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response, dest.open("wb") as handle:
        shutil.copyfileobj(response, handle)


def _safe_extract(archive: zipfile.ZipFile, target: Path) -> None:
    for info in archive.infolist():
        name = info.filename
        if name.startswith("/") or ".." in Path(name).parts:
            raise ValueError(f"unsafe archive member: {name!r}")
    archive.extractall(target)


def verify_tree(root: Path, strict: bool = False) -> bool:
    """Check an unpacked directory against its sha256.json manifest."""
    manifest_path = Path(root) / "sha256.json"
    if not manifest_path.is_file():
        if strict:
            raise ValueError(f"missing sha256.json in {root}")
        return False
    try:
        manifest = read_json(manifest_path)
    except ValueError:
        if strict:
            raise
        return False
    if not isinstance(manifest, dict) or not manifest:
        if strict:
            raise ValueError(f"empty sha256.json in {root}")
        return False
    for name, expected in manifest.items():
        candidate = Path(root) / name
        if not candidate.is_file():
            if strict:
                raise ValueError(f"missing unpacked file: {name}")
            return False
        actual = sha256_file(candidate)
        if actual != expected:
            if strict:
                raise ValueError(f"checksum mismatch for {name}: {actual} != {expected}")
            return False
    return True


def ensure(name: str, data: Path) -> Path:
    """Return the verified unpacked directory for ``name`` under ``data``."""
    if name not in PINNED:
        raise KeyError(name)
    data = Path(data).expanduser()
    data.mkdir(parents=True, exist_ok=True)
    spec = PINNED[name]
    root = data / name

    if root.is_dir() and verify_tree(root):
        return root

    archive = data / f"{name}.zip"
    if not archive.is_file() or sha256_file(archive) != spec["sha256"]:
        tmp_archive = data / f".{name}.zip.part"
        try:
            _download(spec["url"], tmp_archive)
            digest = sha256_file(tmp_archive)
            if digest != spec["sha256"]:
                raise ValueError(
                    f"{name} archive digest mismatch: {digest} != {spec['sha256']}"
                )
            os.replace(tmp_archive, archive)
        finally:
            tmp_archive.unlink(missing_ok=True)

    tmp_dir = Path(tempfile.mkdtemp(dir=data, prefix=f".{name}-"))
    try:
        with zipfile.ZipFile(archive) as zf:
            _safe_extract(zf, tmp_dir)
        verify_tree(tmp_dir, strict=True)
        if root.exists():
            shutil.rmtree(root)
        tmp_dir.rename(root)
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    return root


def load_questions(data: Path) -> dict:
    return read_json(ensure("part-12", data) / "questions.json")


def load_inventory(data: Path) -> dict:
    return read_json(ensure("inventory-12", data) / "task.json")
