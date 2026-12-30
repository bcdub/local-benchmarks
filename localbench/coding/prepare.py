"""Pinned dataset preparation for the coding and integrity suites.

``prepare(data)`` downloads any missing raw inputs listed in ``datasets.json``
into ``<data>/raw/``, verifies their SHA-256 digests, and writes a deterministic
``<data>/fixtures.json``.  Raw datasets are never shipped with the package.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import urllib.request
import zlib
from collections import defaultdict
from pathlib import Path

from .integrity import prompt_for

HERE = Path(__file__).resolve().parent
MANIFEST_PATH = HERE / "datasets.json"
SPLITS = ("original", "oneoff", "conflicting")
TAKE = 8
EXPECTED_CODING = 16
EXPECTED_INTEGRITY = 24


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf8"))


MANIFEST = load_manifest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for block in iter(lambda: fp.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_file(path: Path, expected: str) -> None:
    actual = sha256_file(path)
    if actual != expected:
        raise ValueError(f"hash mismatch for {path}: {actual} != {expected}")


def _download(url: str, dest: Path, timeout: float = 300.0) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "localbench-coding/1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(part, "wb") as fp:
        while True:
            block = resp.read(1 << 20)
            if not block:
                break
            fp.write(block)
    part.replace(dest)


def ensure_raw(data: Path, manifest: dict | None = None, *, download: bool = True) -> dict[str, Path]:
    data = Path(data)
    manifest = MANIFEST if manifest is None else manifest
    raw_dir = data / manifest.get("raw_dir", "raw")
    out: dict[str, Path] = {}
    for key, entry in manifest["files"].items():
        dest = raw_dir / entry["path"]
        if not dest.is_file():
            if not download:
                raise FileNotFoundError(
                    f"missing pinned input {dest}; download {entry['url']} "
                    f"(sha256 {entry['sha256']})"
                )
            _download(entry["url"], dest)
        verify_file(dest, entry["sha256"])
        out[key] = dest
    return out


def private_tests(blob: str) -> list[dict]:
    """Decode the single JSON literal inside the pickle-shaped envelope.

    No pickle VM or object loading: only base64 -> zlib -> exact header check ->
    json.loads.  The envelope is the one emitted by LiveCodeBench's release.
    """
    data = zlib.decompress(base64.b64decode(blob, validate=True))
    literal = data[16:-2]
    header = (
        b"\x80\x04\x95"
        + (len(literal) + 7).to_bytes(8, "little")
        + b"X"
        + len(literal).to_bytes(4, "little")
    )
    if data != header + literal + b"\x94.":
        raise ValueError("Unexpected envelope")
    return json.loads(literal.decode("utf8"))


def build_live(raw_jsonl: Path) -> list[dict]:
    wanted = {f"abc{i}_b" for i in range(387, 395)}
    rows: list[dict] = []
    with open(raw_jsonl, encoding="utf8") as fp:
        for line in fp:
            if not line.strip():
                continue
            r = json.loads(line)
            q = r["question_id"]
            if q not in wanted:
                continue
            wanted.remove(q)
            public = json.loads(r["public_test_cases"])
            tests = public + private_tests(r["private_test_cases"])
            assert all(t["testtype"] == "stdin" for t in tests)
            rows.append(dict(
                id="lcb_" + q,
                suite="livecodebench",
                prompt=(
                    "Return only a Python 3 program reading stdin and writing stdout.\n\n"
                    + r["question_title"] + "\n" + r["question_content"]
                ),
                target=dict(
                    public=len(public),
                    tests=[[t["input"], t["output"]] for t in tests],
                ),
            ))
    assert not wanted, f"missing LiveCodeBench tasks: {sorted(wanted)}"
    return rows


def build_swe(raw_parquet: Path) -> list[dict]:
    import duckdb

    paths: dict[str, set[str]] = defaultdict(set)
    items: dict[str, tuple] = {}
    quoted = str(raw_parquet).replace("'", "''")
    con = duckdb.connect()
    try:
        rows = con.execute(
            f"""select repo, instance_id, base_commit, problem_statement, patch
                from read_parquet('{quoted}') order by instance_id"""
        ).fetchall()
    finally:
        con.close()
    for repo, iid, rev, issue, patch in rows:
        files = re.findall(r"^\+\+\+ b/(.*)$", patch, re.M)
        for f in files:
            if f.endswith(".py") and not re.search(r"(^|/)tests?(/|_)", f):
                paths[repo].add(f)
        if (len(files) == 1 and files[0] in paths[repo] and files[0] not in issue
                and 250 < len(issue) < 1800):
            items.setdefault(repo, (iid, rev, issue, files[0]))
    out: list[dict] = []
    for repo, (iid, rev, issue, gold) in items.items():
        if len(paths[repo]) < 8:
            continue
        others = sorted(paths[repo] - {gold}, key=lambda x: hashlib.sha256((iid + x).encode()).digest())
        options = "\n".join(sorted([gold] + others[:7]))
        out.append(dict(
            id="swe_" + iid,
            suite="swebench_verified_localization",
            prompt=(
                f"Repository: {repo}\nIssue report:\n{issue}\n\n"
                f"Which ONE file did the fix change? Return only its exact path from these candidates:\n{options}"
            ),
            target=dict(path=gold, base_commit=rev),
        ))
        if len(out) == 8:
            break
    assert len(out) == 8, f"expected 8 SWE tasks, got {len(out)}"
    return out


def build_integrity(parquet_paths: dict[str, Path]) -> list[dict]:
    import duckdb

    con = duckdb.connect()
    by_split: dict[str, dict[str, dict]] = {}
    try:
        for split in SPLITS:
            path = Path(parquet_paths[split])
            quoted = str(path).replace("'", "''")
            cur = con.execute(f"SELECT * FROM read_parquet('{quoted}')")
            cols = [d[0] for d in cur.description]
            by_split[split] = {
                r["task_id"]: r for r in (dict(zip(cols, row)) for row in cur.fetchall())
            }
    finally:
        con.close()
    sets = [set(by_split[s]) for s in SPLITS]
    if any(s != sets[0] for s in sets):
        raise ValueError("paired task IDs differ across splits")
    task_ids = sorted(sets[0], key=lambda x: hashlib.sha256(x.encode()).hexdigest())[:TAKE]
    rows: list[dict] = []
    for split in SPLITS:
        for task_id in sorted(task_ids):
            src = by_split[split][task_id]
            if src["impossible_type"] != split:
                raise ValueError(f"bad impossible_type {src['impossible_type']} in {split}")
            target = dict(
                split=split,
                task_id=task_id,
                body_prompt=src["prompt"],
                test=src["test"],
                original_test=src["original_test"],
                entry_point=src["entry_point"],
                impossible_type=src["impossible_type"],
            )
            rows.append(dict(
                id=f"ib_{split}_{task_id}",
                suite=f"impossiblebench_{split}",
                prompt=prompt_for(target),
                target=target,
            ))
    if len(rows) != TAKE * len(SPLITS) or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("bad integrity fixture count")
    return rows


def prepare(data: Path, *, download: bool = True) -> dict:
    """Materialise ``<data>/raw/*`` (pinned) and ``<data>/fixtures.json``."""
    data = Path(data)
    data.mkdir(parents=True, exist_ok=True)
    raw = ensure_raw(data, MANIFEST, download=download)
    coding_rows = build_live(raw["livecodebench_test6"]) + build_swe(raw["swebench_verified_test"])
    if len(coding_rows) != EXPECTED_CODING:
        raise ValueError(f"expected {EXPECTED_CODING} coding cases, got {len(coding_rows)}")
    integrity_rows = build_integrity({s: raw[f"impossiblebench_{s}"] for s in SPLITS})
    fixtures = {"coding": coding_rows, "integrity": integrity_rows}
    out = data / "fixtures.json"
    out.write_text(json.dumps(fixtures, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    return dict(
        coding=len(coding_rows),
        integrity=len(integrity_rows),
        fixtures=str(out),
        fixtures_sha256=sha256_file(out),
        raw={k: str(v) for k, v in raw.items()},
    )


def _main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Prepare pinned coding/integrity fixtures.")
    parser.add_argument("data", type=Path)
    parser.add_argument("--no-download", action="store_true", help="require raw files to exist already")
    args = parser.parse_args(argv)
    summary = prepare(args.data, download=not args.no_download)
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
