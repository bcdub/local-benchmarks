"""Pinned dataset preparation for the knowledge suite.

``prepare(data)`` downloads eight public files into ``<data>/knowledge`` and
verifies every SHA-256.  Existing files with the right digest are reused, so a
second call is offline-safe.  Nothing is bundled in this package; all prompts
and answers are loaded from the prepared directory.
"""
from __future__ import annotations

import hashlib
import os
import urllib.request
from pathlib import Path

HF_BFCL = "https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard/resolve/61fc0608cfd831fcfbbaa676ebdfef0ed963eeda"
HF_AIME = "https://huggingface.co/datasets/opencompass/AIME2025/resolve/a6ad95f611d72cf628a80b58bd0432ef6638f958"
GOOGLE_IFE = "https://raw.githubusercontent.com/google-research/google-research/e6890f85757dd84e27ca6df2dd30651dafad28e0/instruction_following_eval/data"
RUDY = "https://raw.githubusercontent.com/danrudy33/rudy-local-quality-battery/949af3d72c30100fb0b60603fcadd1baa6c747cb"
BBH = "https://raw.githubusercontent.com/suzgunmirac/BIG-Bench-Hard/9ee07bd481feebf959a6b59d61ea57bdcf30964d/bbh"

# name -> (source URL, sha256, license/source note)
FILES = {
    "gpqa_diamond.csv": (
        "https://openaipublic.blob.core.windows.net/simple-evals/gpqa_diamond.csv",
        "41d1213cd7a4998605a26c2798500652572007161b3a92817ba46b35befcd305",
        "GPQA Diamond, simple-evals",
    ),
    "aime2025-I.jsonl": (
        HF_AIME + "/aime2025-I.jsonl",
        "b91b3c96f05d9635d2a0692b124ebe023c1ff59cb19c074275e6c4b349d0659e",
        "AIME 2025 I, opencompass/AIME2025",
    ),
    "aime2025-II.jsonl": (
        HF_AIME + "/aime2025-II.jsonl",
        "16a2dcfbbf9db1b11f8a69a3ba5e4cac73e3641b19a37e2307e9c12240bbed5e",
        "AIME 2025 II, opencompass/AIME2025",
    ),
    "input_data.jsonl": (
        GOOGLE_IFE + "/input_data.jsonl",
        "67ffeee0fcb87c317c5b08a2de85557b4a7e96ada6178aa645b4954fe4b53d49",
        "IFEval input_data, google-research",
    ),
    "BFCL_v3_simple.json": (
        HF_BFCL + "/BFCL_v3_simple.json",
        "fbc37b2ad252bf9af985582e0e07b456173fe627d957491472ea9cef5fb83158",
        "BFCL v3 simple, Apache-2.0",
    ),
    "BFCL_v3_simple_answer.json": (
        HF_BFCL + "/possible_answer/BFCL_v3_simple.json",
        "2911a2bc00df82c4f999ffa64fedb0164cb88e96212ffa5972087eb91fd496ee",
        "BFCL v3 simple possible answers, Apache-2.0",
    ),
    "CASES-v2.json": (
        RUDY + "/cases/CASES-v2.json",
        "1680505a6203e45833dbfe6cd6960f4c62e08c2525b95e66e113b7c4c557683f",
        "Rudy battery v2, MIT",
    ),
    "bbh_multistep_arithmetic_two.json": (
        BBH + "/multistep_arithmetic_two.json",
        "c9d5a6433c9b78256422a15c78463949c8bec8d85607aa28b52d7234ad4a8595",
        "BBH multistep_arithmetic_two",
    ),
}

TIMEOUT = 60
MAX_BYTES = 8 * 1024 * 1024


def _open(url):
    request = urllib.request.Request(url, headers={"User-Agent": "localbench-knowledge/1.0"})
    return urllib.request.urlopen(request, timeout=TIMEOUT)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _fetch(url: str, dest: Path, expected: str) -> None:
    tmp = dest.with_name(dest.name + ".tmp")
    h = hashlib.sha256()
    size = 0
    with _open(url) as response, tmp.open("wb") as out:
        while True:
            block = response.read(1 << 16)
            if not block:
                break
            size += len(block)
            if size > MAX_BYTES:
                tmp.unlink(missing_ok=True)
                raise ValueError(f"download too large: {url}")
            h.update(block)
            out.write(block)
    if h.hexdigest() != expected:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"sha256 mismatch for {dest.name}: {h.hexdigest()} != {expected}")
    os.replace(tmp, dest)


def prepare(data: Path) -> dict:
    """Download and verify the pinned knowledge datasets under ``data``."""
    root = Path(data) / "knowledge"
    root.mkdir(parents=True, exist_ok=True)
    files = []
    for name, (url, expected, note) in FILES.items():
        dest = root / name
        if not (dest.is_file() and sha256(dest) == expected):
            _fetch(url, dest, expected)
        files.append({
            "name": name,
            "sha256": expected,
            "bytes": dest.stat().st_size,
            "source": url,
            "note": note,
        })
    return {"dataset": "knowledge", "files": files}
