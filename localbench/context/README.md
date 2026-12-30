# localbench.context

Portable, offline-testable ports of the LocalBench context suites. The package
lives in `localbench/context/` and exports:

```python
from localbench.context import prepare, jobs

manifest = prepare(Path("/some/data"))      # writes pinned fixtures under data/context
for case_id, run in jobs("ladder", cfg):
    result = run()                          # passed bool, or None when manual
```

`run()` returns a dict. `passed` is `True`/`False`, or `None` when the case is
manual (for example the memory guard tripped before or during a depth wave).
Compound jobs include `correct` and `total`; every result also carries its
suite-specific details.

## Suites

### `ladder` — RULER ladder (`niah_single_1`, `vt`)

- 2 tasks x sizes `8, 32, 64, 128, 256` = 10 jobs.
- A size is emitted only when `size * 1024 <= cfg.context` (e.g. 64K context
  yields the six 8/32/64 cases).
- Prompt targets and filler are pinned/generated, not redistributed from RULER.
  Each case uses the RULER task template and `n = size * 1024 - 384 - 128 - 24`.
- When `cfg.tokenizer` is set, prompts are refitted with the same filler
  redistribution and evidence-preservation checks as `round3/grid_ladder.py`.
  `cfg.tokenizer` accepts a `tokenizer.json` file, a directory containing one,
  or a Tekken-num3 GGUF directory/file.
- Grading matches `round2/advanced/ladder.py`: case-insensitive substring hits
  against each target, `passed = all(hits)`, with `recall`, `correct`, `total`.
- `usage.prompt_tokens` (when returned) is checked against the prompt cap and
  reported as `prompt_tokens_ok`.

### `concurrency` — record-ID screen

- Widths come from `cfg.widths` (default `(1, 2, 4, 8)`), 3 repeats per width.
- Each wave uses `threading.Barrier(width)`, unique record keys
  (`f"{width}{repeat}{index}5739"`), the archive filler from
  `round3/concurrency_screen.py`, `temperature=0`, `max_tokens=512`.
- `passed` requires every request to answer with exactly its key and no errors;
  `correct`, `total`, `errors`, `elapsed_s` and per-request details are included.

### `depth` — 1M-aware concurrent depth waves

- Depths come from `cfg.depths`; widths from `cfg.widths`. One job is emitted per
  `(depth, width)` pair where `depth <= cfg.context`.
- The prompt is the round7 three-`RECORD` retrieval fixture, generated from a
  deterministic seed (`depth * 1000 + width * 10 + index`), with the original
  special case for depth `374188` (+1024 filler words).
- Admission mirrors `round7/depth.py`:
  - normal depth: `depth - 1800 <= prompt_tokens <= depth - 512`
  - `374188`: `depth <= prompt_tokens <= depth + 1024`
  Missing usage is treated as unknown admission rather than a failure.
- Memory guard:
  - macOS: free memory >= 12% and swap growth < 1024 MiB.
  - NVIDIA: free GPU memory >= 10% and GPU used growth < 1024 MiB.
  Telemetry is best-effort; if unavailable the wave is allowed. If the guard
  trips before/during a wave, `passed` is `None` (manual), `guard_tripped` is
  true, and `guard_reason` explains why.
- `passed` is true only when all answers match exactly, all requests succeed,
  and all known prompt-token counts are admitted.

## Fixtures

`prepare(data)` writes only inside `Path(data)/context`:

- `ladder/<task>-<size>.json` — 10 pinned case files.
- `manifest.json` — version, task/size lists, and SHA-256 of every fixture.

Generation uses `random.Random(512 + size)`, fixed templates/filler, and the
same `FILL` line as `round3/grid_ladder.py`. `prepare` is idempotent and
byte-deterministic. No network or external data is used.

## Configuration

`cfg` is duck-typed. The fields used are:

- `data` (Path), `chat(payload)` (synchronous, thread-safe, OpenAI-style; the
  wrapper injects model/effort), `context`, `widths`, `depths`, `timeout`.
- `tokenizer` (optional), `pid`/`gpu` (optional telemetry targets).
- `effort`, `endpoint`, `seed` are accepted and ignored by these suites.

Requests use `temperature=0`, `stream=True`, `stream_options.include_usage=True`,
and either `max_tokens=384` (ladder), `512` (concurrency/depth).

## Tests

```sh
cd portable-publish
~/LocalBench/.venv/bin/python -B -m unittest localbench.context.test_context -v
```

Tests are fully offline: a fake `chat` implements the prompt/answer shapes, and
a temporary directory holds prepared fixtures. `requirements.txt` pins the only
non-stdlib runtime dependency, `tokenizers==0.23.3`.

## Known gaps

- Ladder fixtures are generated locally rather than copied from RULER's
  `validation.jsonl`; token counts are exact only when `cfg.tokenizer` is set.
- Live serving, model routing, port/process management, router restore checks,
  and the original `ask("Reply only with 221.", "221")` smoke check from
  `round7/depth.py` are outside this module.
- Depth waves do not stream per-token metrics from a server or retry partial
  streams; they rely on `cfg.chat`'s returned dict.
- Memory sampling is best-effort and platform-specific; macOS uses
  `memory_pressure`/`sysctl`, NVIDIA uses `nvidia-smi`, other hosts expose only
  generic fields.
