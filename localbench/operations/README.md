# Operations suites (Local-89 and Inventory-12)

Port of the round-6 `Local-89` and `Inventory-12` runs to the public package.
Suites: `operations` (Niceley `part-12`) and `inventory` (Niceley
`inventory-12`). No model is contacted by `prepare`; jobs only call
`cfg.chat`.

## Public API

```python
from pathlib import Path
from localbench.operations import prepare, jobs

plan = prepare(Path("data"))          # download, verify, unpack, describe
for case_id, run in jobs("operations", cfg):
    result = run()
    assert result["passed"] in (True, False, None)
```

* `prepare(data: Path) -> dict` — downloads both pinned archives into
  `data`, checks the ZIP SHA-256, unpacks them, verifies every file against
  the archive's own `sha256.json`, checks case/request counts and rebuilds
  the trimmed Recall prompts. Returns a JSON-serializable plan (archives,
  suites, trims, settings). Already verified directories are reused offline.
* `jobs(suite, cfg)` — yields `(case_id, zero_arg_callable)` for `suite`
  (`"operations"` or `"inventory"`, plus a few aliases such as `"ops"`).
  Each callable returns a dict:
  * `passed`: `True` or `False` (no manual/optimization cases exist here);
  * `details`: JSON-serializable record with the group/case, each member
    request and its normalized response, plus `strict` and
    `format_relaxed` flags;
  * `correct` and `total` (ints): only for compound cases (quiz pairs and
    ticket call + follow-up). Inventory steps are single cases; their shift
    totals are in `details`.

`cfg` provides `cfg.data` (Path used by `prepare`), `cfg.effort`, and
`cfg.chat(payload)` (sync OpenAI-style wrapper). The module puts `messages`,
`tools`/`tool_choice` where present, `temperature=0`, `seed=42` and
`max_tokens` into each payload; `cfg.chat` injects the model/effort and
returns a dict with `answer`, `tool_calls` (OpenAI format), `usage`,
`first`, `visible`, `elapsed`, `finish`, `reason_chars`, `stream_tps`.

## Pinned inputs

Archives are **not** redistributed. `prepare` fetches and verifies:

| archive | URL | SHA-256 |
| --- | --- | --- |
| `part-12.zip` | https://niceley.ai/benchmarks/part-12.zip | `cae93abe6174dd52bf5da523b744c66d83131e8c0699500791c373d56fbc8fa6` |
| `inventory-12.zip` | https://niceley.ai/benchmarks/inventory-12.zip | `0ad78791575f90d38a949a4b89c7e47ff37f148c57d9f860e39f913b547a696f` |

Unpacked layout: `<data>/part-12/questions.json`, `<data>/inventory-12/task.json`.
The request uses a plain `User-Agent` header because niceley.ai rejects the
default `Python-urllib` agent with HTTP 403.

## Local-89 scoring (`operations`)

* 121 requests produce 89 scored cases across 10 groups.
* Quiz groups (`Applied reasoning`, `Programming`): case `Xnn` requires both
  orders (`Xnn` and `Xnna`/`Xnnb`), strict reply must equal the expected
  letter exactly; format-relaxed strips ` *`.` from both ends.
* Tool groups (`Forced call`, `Tool selection`, `Additional UTC calls`):
  exactly one tool call whose name and JSON arguments match; strict also
  requires empty answer text, `finish == "tool_calls"` and a non-empty call
  id. Missing ids fail strict only (the ported log's known limitation).
  `callN` is followed by `followN`, whose prompt replaces
  `__REPLY_CALL_ID__` with the id returned by the first call (or
  `missing-call`), so call cases are compound (2 members).
* `Title`: 1–8 whitespace-separated words, none of `\n " ` # *`, and the
  lowercased reply contains at least one expected keyword as a substring.
* Other groups (`Decisions`, `Schema`, `Additional decisions`, `Recall`):
  structural JSON equality (key order ignored, duplicate keys rejected);
  format-relaxed also strips one surrounding Markdown code fence.
* Any member with `finish` other than `stop`/`tool_calls` fails. A chat
  exception is recorded as `finish: "error"` with the message and never
  aborts the suite.
* `max_tokens` is 16384, except `long3` which uses 3100.

### Recall prompt trims

`long1`–`long3` exceed the 65,536-token window. Only filler lines were
shortened: keep the first and last line, every line containing `RECORD `, and
lines whose index modulo 100 is below `101 - step`. Steps and resulting line
counts are pinned (verified against the archive by SHA-256):

| key | step | lines | chars | trimmed SHA-256 |
| --- | --- | --- | --- | --- |
| `long1` | 1 | 255 | 39995 | `e29958494e6ab37002f4605643142a505552d342be4cd69b9c7160ad503b93e7` |
| `long2` | 54 | 989 | 156882 | `213328bdc99539c98db765018d0a7fc4167064ab6dc3feeb6dd9453f5de879a5` |
| `long3` | 55 | 1841 | 292268 | `07130872e71f70759d25fadc50645310a364e97fd189835c037b78f39ae584cf` |

`prepare` raises if the rebuilt prompt's line count or SHA-256 differs from
these constants.

## Inventory-12 scoring (`inventory`)

* `task.json` has `rules` (system message) and 12 rows (steps).
* The 12 steps yield 12 cases keyed `inventory-<row id>` (e.g.
  `inventory-page1`, `inventory-handoff1`, `inventory-close3`), matching the
  round-6 per-step scores. Four consecutive steps form one internal shift
  (3 shifts); each step's `details` carries `shift`, `step`,
  `prior_handoff`, `response`, `shift_correct`, `shift_total` and
  `shift_passed`.
* A shift starts a fresh conversation: system rules, then the first step's
  prompt prefixed with `Previous handoff: <last answer of prior shift>\n`
  (shifts 2 and 3 only; 2 handoffs total). Remaining steps append to the same
  message list. All four steps are attempted even after an error; answers are
  never corrected.
* A step passes when `finish == "stop"`, no tool calls, and the answer is
  ASCII, at most 1024 characters, and structurally equal JSON with no
  duplicate keys. `max_tokens` is 16384.
* Shifts resolve lazily and cache; invoking any step of shift 3 first runs
  shifts 1→2→3 once (one request per step, 12 total).

## Determinism and failure handling

`temperature=0` and `seed=42` are requested for every call. `id_slot` is
stripped from prompts before sending. Each job caches its result, so calling
the same callable twice returns the same dict without extra requests.

## Tests

```sh
python -m unittest localbench.operations.tests.test_operations -v
LOCALBENCH_OPERATIONS_DATA=/path/to/prepared/data \
  python -m unittest localbench.operations.tests.test_operations -v
```

The suite is offline: it builds tiny synthetic ZIP archives (with their own
`sha256.json` manifests), patches `datasets.PINNED` to `file://` URLs and
drives the jobs with a fake `cfg.chat`. The optional official test downloads
from niceley.ai only when `LOCALBENCH_OPERATIONS_DATA` is set; otherwise it
is skipped.

`requirements.txt` lists no third-party packages: runtime and tests use only
the Python 3.12 standard library.

## Verification notes and gaps

* `prepare` was run against the live site: both archive digests, internal
  manifests, 89/121 operations counts, 12 inventory steps / 3 shifts and all
  three trimmed-prompt SHA-256 values matched the pinned constants.
* Recorded round-6 logs (`ops-20261227-130931`) were replayed through
  `jobs` for both models: all 89 cases and 121 request slots matched the
  recorded strict and format-relaxed grades (Sushi 89/89, Qwen 84/89), and
  all 12 inventory step cases matched the recorded per-step scores (12/12
  for both, 3/3 shifts passed).
* The trim algorithm is validated by SHA-256, not by re-tokenizing with the
  two original tokenizers (not part of this package).
* The local interpreter used to run the tests was Python 3.9.6; the code
  uses `from __future__ import annotations` and is intended for the pinned
  Python 3.12 environment.
* `archive_bytes` in the `prepare` plan is `None` when a previously unpacked
  cache directory is reused and the ZIP was removed.
