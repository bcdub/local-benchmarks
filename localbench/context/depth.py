"""Portable 1M-aware concurrent depth suite.

Each job is one (target_tokens, clients) wave.  The fixture is the same
three-record retrieval prompt used by round7/depth.py; admission checks use the
same prompt-token windows, and the memory guard is sampled before and during
the wave on macOS or NVIDIA hosts.
"""
from __future__ import annotations

import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import memory

WORDS = (
    "north train green street boat red west town house east book cold water night hand "
    "field road blue stone home chair paper tree ship rain day south"
).split()
RECORD_NAMES = ("A", "B", "C")
INSTRUCTION = (
    "Return the RECORD values A,B,C in order. Reply only with three numbers "
    "separated by commas, no spaces."
)
SPECIAL_DEPTH = 374188
DEFAULT_DEPTHS = (65536, 131072, 262144, 374188, 524288, 786432, 1048576)


def fixture(seed: int, n: int) -> tuple[str, str]:
    rng = random.Random(seed)
    key = [str(rng.randrange(10_000_000, 99_999_999)) for _ in range(3)]
    parts = [f"Batch {seed}; ignore filler."]
    for i, fraction in enumerate((0.04, 0.46, 0.45, 0.05)):
        parts.append(" ".join(rng.choices(WORDS, k=int(n * fraction))))
        if i < 3:
            parts.append(f"RECORD {RECORD_NAMES[i]} = {key[i]}")
    parts.append(INSTRUCTION)
    return "\n".join(parts), ",".join(key)


def source(seed: int, n: int, width: int, index: int) -> tuple[str, str]:
    words = n - 950 + (1024 if n == SPECIAL_DEPTH else 0)
    return fixture(seed, words)


def _admitted(n: int, prompt_tokens) -> bool | None:
    if prompt_tokens is None:
        return None
    if n == SPECIAL_DEPTH:
        return n <= prompt_tokens <= n + 1024
    return n - 1800 <= prompt_tokens <= n - 512


def _request(cfg, prompt: str, key: str, barrier: threading.Barrier) -> dict:
    payload = dict(
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=512,
        stream=True,
        stream_options={"include_usage": True},
    )
    barrier.wait(timeout=float(getattr(cfg, "timeout", 300)))
    started = time.perf_counter()
    try:
        rec = cfg.chat(payload)
        answer = (rec.get("answer", "") or "").strip()
        usage = rec.get("usage") or {}
        return dict(
            key=key,
            answer=answer[:200],
            passed=answer == key,
            prompt_tokens=usage.get("prompt_tokens") if isinstance(usage, dict) else None,
            elapsed=rec.get("elapsed", time.perf_counter() - started),
            first=rec.get("first"),
            visible=rec.get("visible"),
            finish=rec.get("finish"),
            usage=usage,
            stream_tps=rec.get("stream_tps"),
            error=None,
        )
    except Exception as exc:
        return dict(
            key=key,
            answer="",
            passed=False,
            prompt_tokens=None,
            elapsed=time.perf_counter() - started,
            error=repr(exc),
        )


def _monitor(cfg, stop: threading.Event, state: dict):
    pid = getattr(cfg, "pid", None)
    gpu = int(getattr(cfg, "gpu", 0) or 0)
    while not stop.is_set():
        snap = memory.growth(memory.sample(pid=pid, gpu=gpu), state.get("baseline"))
        if not memory.safe(snap, state.get("baseline")):
            state["tripped"] = True
            state["reason"] = memory.reason(snap, state.get("baseline"))
        peak = dict(state['peak'])
        for key, value in snap.items():
            if type(value) in (int, float):
                select = min if 'free' in key else max
                peak[key] = select(peak[key], value) if peak.get(key) is not None else value
        state['peak'] = peak
        stop.wait(0.25)


def _wave(cfg, n: int, width: int) -> dict:
    pid = getattr(cfg, "pid", None)
    gpu = int(getattr(cfg, "gpu", 0) or 0)
    baseline = memory.sample(pid=pid, gpu=gpu)
    if not memory.safe(baseline):
        return dict(
            passed=None,
            correct=0,
            total=width,
            target_tokens=n,
            clients=width,
            admitted=0,
            guard_tripped=True,
            guard_reason=memory.reason(baseline),
            memory=dict(baseline=baseline, peak=baseline),
            requests=[],
            note="memory guard tripped before wave",
        )

    barrier = threading.Barrier(width)
    prompts = [source(n * 1000 + width * 10 + i, n, width, i) for i in range(width)]
    state = dict(baseline=baseline, peak=baseline, tripped=False, reason="ok")
    stop = threading.Event()
    watcher = threading.Thread(target=_monitor, args=(cfg, stop, state), daemon=True)
    watcher.start()
    started = time.perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=width) as pool:
            futures = [
                pool.submit(_request, cfg, prompt, key, barrier)
                for prompt, key in prompts
            ]
            requests = [future.result() for future in futures]
    finally:
        stop.set()
        watcher.join(timeout=2.0)
    elapsed = time.perf_counter() - started

    for request in requests:
        request["admitted"] = _admitted(n, request.get("prompt_tokens"))
    ok = sum(1 for request in requests if request["passed"])
    errors = sum(1 for request in requests if request["error"])
    known = [request["admitted"] for request in requests if request["admitted"] is not None]
    admitted = sum(1 for value in known if value) if known else None
    admission_ok = True if admitted is None else admitted == width
    if state["tripped"]:
        passed = None
    else:
        passed = bool(ok == width and errors == 0 and admission_ok)
    return dict(
        passed=passed,
        correct=ok,
        total=width,
        target_tokens=n,
        clients=width,
        admitted=admitted,
        admission_ok=admission_ok,
        errors=errors,
        elapsed_s=round(elapsed, 6),
        guard_tripped=bool(state["tripped"]),
        guard_reason=state["reason"],
        memory=dict(baseline=baseline, peak=state['peak'],
                    growth_mib_per_client={
                        k: round(max(0, state['peak'][k] - baseline[k]) / width, 3)
                        for k in ('rss_mb','physical_mb','gpu_used_mb')
                        if baseline.get(k) is not None and state['peak'].get(k) is not None
                    }),
        requests=requests,
    )


def jobs(suite, cfg):
    if suite != "depth":
        raise ValueError(f"depth suite cannot handle {suite!r}")
    context = int(getattr(cfg, "context", 65536))
    depths = tuple(int(d) for d in getattr(cfg, "depths", DEFAULT_DEPTHS))
    widths = tuple(int(w) for w in getattr(cfg, "widths", (1, 2, 4, 8)))
    for n in depths:
        if n <= 0:
            raise ValueError(f"invalid depth: {n}")
        if n > context:
            continue
        for width in widths:
            if width <= 0:
                raise ValueError(f"invalid width: {width}")
            def run(n=n, width=width):
                return _wave(cfg, n, width)
            yield f"depth-{n}-w{width}", run
