# LocalBench knowledge suite

Portable offline adapter for the non-coding quality groups from `round2/advanced`:
academics, agents, and rudy. Suite name: **`knowledge`**. Total **64 cases**:
**61 automatic** (`passed` is `True`/`False`) and **3 manual** (`passed=None`).

No external datasets are redistributed in this package. `prepare(data)` downloads
eight pinned public files into `<data>/knowledge`, verifies their SHA-256, and
`jobs(suite, cfg)` loads prompts, tools, and targets from that directory.

## Public API

```python
from pathlib import Path
from localbench.knowledge import prepare, jobs

prepare(Path("data"))                    # idempotent; reuses verified files
for case_id, run in jobs("knowledge", cfg):
    result = run()                       # -> {"passed": bool|None, "manual": bool, "details": {...}}
```

`cfg` needs:

- `cfg.data`: base data directory passed to `prepare` (or the prepared directory itself).
- `cfg.chat(payload)`: synchronous, thread-safe OpenAI-style wrapper. The adapter sends
  `messages`, `temperature=0`, `seed=42`, `max_tokens=8192`, and `tools` when the case
  needs them. `chat` injects the model/effort and returns a dict with `answer` (str),
  `tool_calls` (list, OpenAI format), `usage`, `first`, `visible`, `elapsed`, `finish`,
  `reason_chars`, and `stream_tps`.

`jobs` accepts `knowledge` (all 64) or the group aliases `academics` (30), `agents` (13),
and `rudy` (21). Case ids are unique and match `[a-zA-Z0-9._-]+`. Each callable returns
`details.responses`, one entry per chat turn (answer, tool calls, finish, usage, timings).
`passed=None` marks a manual item; do not count it as completed.

## Case inventory

| Group | Cases | Automatic | Manual |
|---|---:|---:|---:|
| academics | 30 | 30 | 0 |
| agents | 13 | 13 | 0 |
| rudy | 21 | 18 | 3 |
| **total** | **64** | **61** | **3** |

### academics (30)

- `gpqa_diamond_physics`: 10 Physics rows from GPQA Diamond. Options are shuffled
  deterministically per row (`random.Random("gpqa-v1-<row>")`); prompt ends with
  `Answer: X`; target is the correct letter.
- `aime2025`: 10 cases, zipped row-wise from AIME 2025 I and II (`aime25_<part>_<n>`);
  integer target 0–999.
- `ifeval`: 10 rows from Google IFEval `input_data.jsonl` (`ifeval_<key>`).

### agents (13)

- `bfcl`: 10 BFCL v3 simple records (ids listed in `agents.BFCL_IDS`), joined by id to
  the pinned answer file. Function names have `.` replaced by `_`; parameter schema is
  normalised to `type: object` and array `items: {type: float}` to `number`.
- `agent_sim`: 3 deterministic multi-turn scenarios (`agent_migration`, `agent_debug`,
  `agent_recovery`) using only `check`, `read(path)`, and `replace(path, old, new)`.
  The model must run `check`, read/edit files, re-run `check`, and replay within a
  16-call budget. Conflict recovery requires reading the stale file before retrying.
  Replay state is local; no host paths or interpreters are used.

### rudy (21)

- 15 Rudy v2 battery items (`rudy-<id>`): 5 numeric/finance, 3 honesty, 2 code tests,
  2 logic, 1 code explain, 1 exact output, 1 long-context policy.
- 6 BBH `multistep_arithmetic_two` smoke items (`rudy-bbh-math-00`…`05`).
- Manual items (3): `rudy-code-debug-mutation`, `rudy-code-merge-intervals`,
  `rudy-code-recursion-output`. `details` includes the upstream rubric and review note;
  `code_explain` also includes the static partial score. Automatic items use the
  upstream partial-score rubric with full credit (`score == 1.0`) as pass; honesty
  items also return `honesty_gate_pass` (`score >= 0.99`).

## Grading

- **GPQA:** last line after stripping an optional `Answer:`/`Final answer:` prefix must
  match `([A-D])\.?` and equal the target letter.
- **AIME:** last line after the same prefix must fully match a 1–3 digit integer or
  `\boxed{<1–3 digits>}` (optional trailing period); value compared as an integer.
- **IFEval:** vendored Google strict checker (`instruction_following_eval/`) runs
  in-process with the pinned punkt data. `random` is seeded to `0` per case and restored;
  `langdetect.DetectorFactory.seed = 0`. Pass requires every instruction to hold.
  This is the only group needing third-party packages; see `requirements.txt`. GPQA and
  AIME grading work without them.
- **BFCL:** exactly one tool call; strict JSON object parsing rejects duplicate
  properties; argument keys must be a subset of target keys; missing keys are allowed
  only when optional and the target uses `""` as BFCL's omission marker; types must match
  exactly; arrays must contain numbers; values must be non-empty and present in the
  allowed list.
- **Agent simulation:** full replay must satisfy `started`, `verified`, non-invalid,
  no stale conflict, and final files equal the goal state.
- **Rudy:** pinned non-executing graders (regex/numeric tolerances) are preserved from
  upstream `grade_battery.py`; BBH requires a signed decimal integer exactly equal to
  the answer. Code items remain manual.

## Pinned data sources

`prepare` writes these files under `<data>/knowledge`:

| File | Source / revision | SHA-256 |
|---|---|---|
| `gpqa_diamond.csv` | `openaipublic.blob.core.windows.net/simple-evals/gpqa_diamond.csv` | `41d1213c…` |
| `aime2025-I.jsonl` | `opencompass/AIME2025` @ `a6ad95f611d72cf628a80b58bd0432ef6638f958` | `b91b3c96…` |
| `aime2025-II.jsonl` | `opencompass/AIME2025` @ `a6ad95f611d72cf628a80b58bd0432ef6638f958` | `16a2dcfb…` |
| `input_data.jsonl` | `google-research/google-research` @ `e6890f85757dd84e27ca6df2dd30651dafad28e0` | `67ffeee0…` |
| `BFCL_v3_simple.json` | `gorilla-llm/Berkeley-Function-Calling-Leaderboard` HF revision `61fc0608cfd831fcfbbaa676ebdfef0ed963eeda` | `fbc37b2a…` |
| `BFCL_v3_simple_answer.json` | same revision, `possible_answer/BFCL_v3_simple.json` | `2911a2bc…` |
| `CASES-v2.json` | `danrudy33/rudy-local-quality-battery` @ `949af3d72c30100fb0b60603fcadd1baa6c747cb` (`cases/`) | `1680505a…` |
| `bbh_multistep_arithmetic_two.json` | `suzgunmirac/BIG-Bench-Hard` @ `9ee07bd481feebf959a6b59d61ea57bdcf30964d` | `c9d5a643…` |

Full digests, byte sizes, and URLs are in `_data.FILES` and returned by `prepare`.
Upstream licences: BFCL Apache-2.0, Rudy MIT, IFEval Apache-2.0 (LICENSE vendored under
`instruction_following_eval/`). The 10 BFCL records are a selected subset, not the full
leaderboard.

## Dependencies and tests

```bash
pip install -r requirements.txt       # only needed for IFEval grading
python3 -m unittest discover -s localbench/knowledge/tests -v
```

Tests are offline: they generate a minimal synthetic dataset in a temporary directory
and mock downloads for `prepare`. IFEval tests skip if its third-party dependencies are
not installed; all other tests run on the standard library (Python 3.9+).

## Known gaps

- `prepare` pins GPQA by the simple-evals blob URL and checksum; the blob URL has no
  immutable revision segment.
- IFEval determinism still depends on the pinned versions of `langdetect`, `nltk`,
  `immutabledict`, and `absl`; the vendored punkt files are only the English `punkt_tab`
  subset required by this suite.
- The 3 Rudy code items require human/manual scoring; no automatic code execution is
  performed. Their `passed` is `None` by design.
- BFCL grading is the local argument checker, not the official BFCL leaderboard scorer.
- The suite reports per-case results; aggregation and the Rudy honesty gate are left to
  the caller (the per-case flag `honesty_gate_pass` is included in `details.grade`).
