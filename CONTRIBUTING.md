# Contributing local benchmark results

Run the [portable CLI](README.md#portable-cli-portable-10) from a clean checkout. Submit a **new directory** per run under `submissions/`, not changes to older scores, `results/` or `RESULTS.json`. The latter is a generated legacy index. A pull request is sufficient; no direct push to `main` is necessary.

## 1. Verify the measurement

Activate the same environment and use the output directory from your actual run. Example:

```sh
RUN=runs/full
./bench verify --out "$RUN"
python -m unittest discover -s localbench -t .  # checks runner code, not your scores
git rev-parse HEAD
```

Record the commit **on which the benchmark ran**. Check `report.md` against the requested plan. If verification finds missing jobs or transport errors, rerun the original command with the same output directory to resume. Do not retry incorrect answers selectively. For a deliberately partial submission, label it **partial**, explain missing sections and preserve the original denominators. A successful `verify` of a smoke run or `--limit 1` is not a full result.

## 2. Stage reviewed summaries only

Use a unique public slug identifying date, hardware, model and run. Replace this example. Use a new branch in your clone; if you lack write access, first fork on GitHub and run `gh repo fork bcdub/local-benchmarks --remote --clone=false` or configure your fork as the push remote.

```sh
ID=2026-12-30-m5-ultra-example-01
DEST=submissions/$ID
git switch -c "results/$ID"
mkdir -p submissions
mkdir "$DEST" && cp "$RUN/report.csv" "$RUN/report.md" "$DEST/"
```

Create `NOTES.md` inside that directory with the following fields. The CSV and Markdown summarize per-section correct/scored counts, errors, unscored jobs and seconds. They intentionally omit model identity, so the notes are required.

```text
Status: full / selected suites / partial (reason and missing jobs)
Benchmark commit and protocol:
Public model ID, weight revision, quantization and draft model:
Engine version, template, Python version and OS:
Hardware, accelerator count, memory capacity and other resident models:
Context per request, slots, cache state and warmup:
Tokenizer and dataset revisions, access or fixture differences:
Command with placeholders for endpoint and private paths:
Efforts actually honored, temperature and overrides:
Strict vs relaxed scoring, manual items and unsupported capabilities:
Observations, errors and limitations:
```

For speed, client scaling or memory comparisons include an optional reviewed `metrics.csv` with numeric aggregates by workload, effort, context target and client width. Include units, sample counts, failed requests, actual prompt tokens, timing definitions and memory counter source. Separate warmups, queued requests and different configurations. Do not equate unified RSS with GPU allocations. Never combine manipulated integrity cases with quality scores.

**Public repository:** never stage the whole run, `report.json`, `plan.json`, per-case JSON, logs, credentials, hostnames, local account paths, weights, generated code, chat transcripts or dataset prompts/solutions. The raw report can include model text and tool arguments. Inspect even the summaries and notes before sharing. Keep the original run privately for audit.

## 3. Open the pull request

```sh
git add -- "$DEST/NOTES.md" "$DEST/report.csv" "$DEST/report.md"
# Optionally: git add -- "$DEST/metrics.csv"
git diff --cached --check
git diff --cached --stat
git diff --cached
# Stop here if any private or unrelated files are staged.
git commit -m "Add local measurements: $ID"
git push -u origin "results/$ID"
gh pr create --repo bcdub/local-benchmarks --base main --title "Results: $ID" --body "Scope, environment, coverage and verification: $DEST/NOTES.md"
```

If using a fork, push to the fork remote instead of `origin` and specify `--head YOUR_GITHUB_NAME:results/$ID` on `gh pr create`. Alternatively open **Compare & pull request** in GitHub. Share the resulting PR URL. Do not describe a submission as merged until it appears on `main`.
