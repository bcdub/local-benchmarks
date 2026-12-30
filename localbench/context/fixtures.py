"""Pinned, generated fixtures for the portable context suites.

Nothing here downloads or redistributes RULER data.  The prompts use the same
task templates and grading rule as the LocalBench RULER ladder, but the needle,
chains and filler are generated deterministically from a pinned seed.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import struct
from pathlib import Path

VERSION = 1
TASKS = ("niah_single_1", "vt")
SIZES = (8, 32, 64, 128, 256)
LIMIT = 384
TEMPLATE = 128
FILL = "The grass is green. The sky is blue. The sun is yellow. Here we go. There and back again.\n"
# Calibrated from the RULER validation fixtures used by the original ladder.
CHARS_PER_TOKEN = 3.75

_WORDS = (
    "north train green street boat red west town house east book cold water night hand "
    "field road blue stone home chair paper tree ship rain day south"
).split()
_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_VOWELS = "AEIOU"


def _stable_json(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _allocate(units: int, weights: list[float]) -> list[int]:
    """Allocate whole filler units according to weights, preserving the sum."""
    if units <= 0:
        return [0] * len(weights)
    total = sum(max(0.0, w) for w in weights)
    if total <= 0:
        weights = [1.0] * len(weights)
        total = float(len(weights))
    raw = [units * max(0.0, w) / total for w in weights]
    out = [int(math.floor(x)) for x in raw]
    left = units - sum(out)
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - out[i], -i), reverse=True)
    for i in order[:left]:
        out[i] += 1
    return out


def _assemble(segments: list[str], units: int, weights: list[float]) -> str:
    """Insert FILL lines between segments without changing the evidence lines."""
    if len(segments) == 1:
        return segments[0] + FILL * units
    gaps = _allocate(units, weights)
    out = [segments[0]]
    for gap, segment in zip(gaps, segments[1:]):
        out.append(FILL * gap)
        out.append(segment)
    return "".join(out)


def _target_chars(n_tokens: int) -> int:
    return int(round(n_tokens * CHARS_PER_TOKEN))


def _niah(size: int) -> dict:
    rng = random.Random(512 + size)
    key = f"{rng.choice(_WORDS)}-{rng.choice(_WORDS)}"
    value = str(rng.randrange(1_000_000, 10_000_000))
    depth = rng.uniform(0.08, 0.92)
    cap = size * 1024 - LIMIT - TEMPLATE
    n = cap - 24
    prefix = (
        "A special magic number is hidden within the following text. Make sure to memorize it. "
        "I will quiz you about the number afterwards.\n"
    )
    evidence = f"One of the special magic numbers for {key} is: {value}.\n"
    suffix = f"What is the special magic number for {key} mentioned in the provided text?"
    segments = [prefix, evidence, suffix]
    core = sum(len(s) for s in segments)
    units = max(1, int(round((_target_chars(n) - core) / len(FILL))))
    prompt = _assemble(segments, units, [depth, 1.0 - depth])
    return dict(
        id=f"niah_single_1-{size}",
        suite="RULER-niah_single_1",
        task="niah_single_1",
        size=size,
        n=n,
        target=[value],
        key=key,
        prompt=prompt,
        seed=512 + size,
        filler_units=units,
    )


def _chain(rng: random.Random, hops: int = 4) -> tuple[list[str], str]:
    names = []
    used = set()
    while len(names) < hops + 1:
        name = "".join(rng.choice(_LETTERS if i % 2 == 0 else _VOWELS) for i in range(5))
        if name not in used:
            used.add(name)
            names.append(name)
    value = str(rng.randrange(10_000, 100_000))
    return names, value


def _chain_lines(names: list[str], value: str) -> list[str]:
    lines = [f"VAR {names[0]} = {value}"]
    for previous, name in zip(names, names[1:]):
        lines.append(f"VAR {name} = VAR {previous} ")
    return lines


def _vt(size: int) -> dict:
    rng = random.Random(512 + size)
    ex_names, ex_value = _chain(rng)
    names, value = _chain(rng)
    cap = size * 1024 - LIMIT - TEMPLATE
    n = cap - 24
    template = "Memorize and track the chain(s) of variable assignment hidden in the following text.\n\n"
    ex_lines = _chain_lines(ex_names, ex_value)
    ex_question = (
        f"\nQuestion: Find all variables that are assigned the value {ex_value} in the text above. "
        f"Answer: According to the chain(s) of variable assignment in the text above, {len(ex_names)} "
        f"variables are assigned the value {ex_value}, they are: {' '.join(ex_names)}\n\n"
    )
    ex_segments = [template] + [line + "\n" for line in ex_lines] + [ex_question]
    target_lines = _chain_lines(names, value)
    target_question = (
        f"\nQuestion: Find all variables that are assigned the value {value} in the text above."
    )
    target_segments = [template] + [line + "\n" for line in target_lines] + [target_question]

    core = sum(len(s) for s in ex_segments) + sum(len(s) for s in target_segments)
    total_units = max(1, int(round((_target_chars(n) - core) / len(FILL))))
    ex_units = min(16, max(1, total_units // 24))
    target_units = max(1, total_units - ex_units)
    ex_prompt = _assemble(ex_segments, ex_units, [1.0] * (len(ex_segments) - 1))
    target_prompt = _assemble(target_segments, target_units, [1.0] * (len(target_segments) - 1))
    prompt = ex_prompt + target_prompt
    return dict(
        id=f"vt-{size}",
        suite="RULER-vt",
        task="vt",
        size=size,
        n=n,
        target=list(names),
        key=value,
        prompt=prompt,
        seed=512 + size,
        filler_units=total_units,
    )


def fixture(task: str, size: int) -> dict:
    if task == "niah_single_1":
        return _niah(size)
    if task == "vt":
        return _vt(size)
    raise ValueError(f"unknown ladder task: {task}")


def _base(data: Path) -> Path:
    return Path(data) / "context"


def prepare(data: Path) -> dict:
    """Materialise the pinned ladder fixtures under ``data/context``.

    The function is idempotent and deterministic.  It writes only inside
    ``Path(data)/context`` and returns the manifest for callers/tests.
    """
    base = _base(data)
    ladder = base / "ladder"
    ladder.mkdir(parents=True, exist_ok=True)
    files = {}
    for task in TASKS:
        for size in SIZES:
            obj = fixture(task, size)
            payload = _stable_json(obj)
            path = ladder / f"{task}-{size}.json"
            path.write_bytes(payload)
            files[path.relative_to(base).as_posix()] = _sha256(payload)
    manifest = dict(
        version=VERSION,
        generator="localbench.context.fixtures",
        tasks=list(TASKS),
        sizes=list(SIZES),
        chars_per_token=CHARS_PER_TOKEN,
        files=files,
    )
    manifest_bytes = _stable_json(manifest)
    (base / "manifest.json").write_bytes(manifest_bytes)
    return manifest


def load_manifest(data: Path) -> dict:
    path = _base(data) / "manifest.json"
    if not path.exists():
        raise FileNotFoundError(f"missing {path}; run prepare(data) first")
    return json.loads(path.read_text())


def load_ladder(data: Path) -> list[dict]:
    base = _base(data)
    manifest = load_manifest(data)
    cases = []
    for task in manifest["tasks"]:
        for size in manifest["sizes"]:
            rel = f"ladder/{task}-{size}.json"
            digest = manifest["files"].get(rel)
            if digest is None:
                raise ValueError(f"fixture missing from manifest: {rel}")
            payload = (base / rel).read_bytes()
            if _sha256(payload) != digest:
                raise ValueError(f"corrupt fixture: {rel}")
            cases.append(json.loads(payload))
    return cases


def grade(case: dict, answer: str) -> dict:
    """Case-insensitive substring grading, matching round2/advanced/ladder.py."""
    text = (answer or "").lower()
    hits = [str(target).lower() in text for target in case["target"]]
    return dict(passed=all(hits), recall=(sum(hits) / len(hits)) if hits else 0.0, hits=hits)


def _count(tok, text: str) -> int:
    return len(tok.encode(text, add_special_tokens=False).ids)


def fit_case(case: dict, tok=None) -> tuple[dict, dict]:
    """Fit a prepared prompt to the size budget when a tokenizer is supplied.

    Without ``tok`` the pinned prepared prompt is used and the token count is
    the pinned character estimate.  With a tokenizer this mirrors the filler
    redistribution and evidence check in round3/grid_ladder.py.
    """
    original = prompt = case["prompt"]
    cap = case["size"] * 1024 - LIMIT - TEMPLATE
    original_units = original.count(FILL)
    meta = dict(
        source_tokens=case["n"],
        prompt_cap=cap,
        template_reserve=TEMPLATE,
        tokenizer=bool(tok),
        filler_delta=0,
    )
    if tok is None:
        estimated = int(round(len(prompt) / CHARS_PER_TOKEN))
        meta.update(estimated_prompt_tokens=estimated, fitted=False)
        return dict(case, prompt=prompt), meta

    before = n = _count(tok, prompt)
    units = original_units
    minimum = min(cap, case["n"]) * 0.99
    if n > cap or n < minimum:
        step = _count(tok, FILL * 11) - _count(tok, FILL * 10)
        if step <= 0:
            raise ValueError("tokenizer cannot measure filler")
        parts = original.split(FILL)
        total = len(parts) - 1
        if total <= 0:
            raise ValueError("not enough removable filler")
        for _ in range(4):
            delta = int((min(cap, case["n"]) - n) // step)
            units += delta
            if units <= 0:
                raise ValueError("not enough removable filler")
            prompt = parts[0] + "".join(
                FILL * (round(i * units / total) - round((i - 1) * units / total)) + part
                for i, part in enumerate(parts[1:], 1)
            )
            n = _count(tok, prompt)
            if minimum <= n <= cap:
                break
    if not (minimum <= n <= cap):
        raise ValueError(f"{case['id']} token budget: {n} vs {cap}")
    if not prompt.isascii():
        raise ValueError(f"{case['id']} prompt is not ASCII")
    if original.replace(FILL, "") != prompt.replace(FILL, ""):
        raise ValueError("RULER evidence changed")
    if not all(str(t) in prompt for t in case["target"]):
        raise ValueError("RULER evidence changed")
    if not grade(case, ", ".join(str(t) for t in case["target"]))["passed"] or grade(case, "")["passed"]:
        raise ValueError("grader self-test failed")
    meta.update(
        estimated_prompt_tokens=n,
        before_tokens=before,
        filler_delta=units - original_units,
        fitted=True,
    )
    return dict(case, prompt=prompt), meta


# ---- tokenizer loading (JSON or Tekken-num3 GGUF), ported from grid_ladder.py ----

def _vocab_bytes(path: Path) -> bytes:
    if path.is_file():
        return path.read_bytes()
    with sorted(path.glob("*.gguf"))[0].open("rb") as f:
        prefix = f.read(8192)
        if not prefix.startswith(b"GGUF\x03") or b"tekken-num3" not in prefix:
            raise ValueError("unsupported GGUF tokenizer")
        start = prefix.index(b"tokenizer.ggml.merges")
        f.seek(start)
        data = f.read(18_000_000)
    return data[: data.index(b"tokenizer.ggml.scores")]


def _tokenizer_from_bytes(data: bytes):
    from tokenizers import Tokenizer, Regex, models, pre_tokenizers

    if not data.startswith(b"tokenizer.ggml.merges"):
        tok = Tokenizer.from_str(data.decode())
        tok.no_truncation()
        tok.no_padding()
        return tok

    def strings(key):
        pos = data.index(key) + len(key)
        typ, element, count = struct.unpack_from("<IIQ", data, pos)
        if (typ, element) != (9, 8):
            raise ValueError("expected GGUF string array")
        pos += 16
        for _ in range(count):
            (n,) = struct.unpack_from("<Q", data, pos)
            pos += 8
            yield data[pos : pos + n].decode()
            pos += n

    vocab = {word: i for i, word in enumerate(strings(b"tokenizer.ggml.tokens"))}
    merges = [tuple(pair.split(" ", 1)) for pair in strings(b"tokenizer.ggml.merges")]
    tok = Tokenizer(models.BPE(vocab, merges, ignore_merges=True))
    pattern = (
        r"[^\r\nA-Za-z0-9]?[A-Z]*[a-z]+|[^\r\nA-Za-z0-9]?[A-Z]+[a-z]*|"
        r"\d{1,3}(?=(?:\d{3})*(?!\d))|\d{1,2}| ?[^\sA-Za-z0-9]+[\r\n/]*|\s*[\r\n]+|\s+(?!\S)|\s+"
    )
    tok.pre_tokenizer = pre_tokenizers.Sequence(
        [
            pre_tokenizers.Split(Regex(pattern), behavior="isolated"),
            pre_tokenizers.ByteLevel(add_prefix_space=False, use_regex=False),
        ]
    )
    return tok


def load_tokenizer(spec: str):
    path = Path(spec)
    if path.is_dir() and (path / "tokenizer.json").exists():
        path = path / "tokenizer.json"
    data = _vocab_bytes(path)
    return _tokenizer_from_bytes(data)
