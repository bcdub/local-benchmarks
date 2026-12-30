import argparse
import csv
import fcntl
import hashlib
import importlib
import itertools
import json
import os
import platform
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from types import SimpleNamespace

from . import PROTOCOL

modules = dict(
    smoke="probes",
    speed="probes",
    battery="probes",
    knowledge="knowledge",
    coding="coding",
    project="project",
    integrity="coding",
    operations="operations",
    inventory="operations",
    dispatch="dispatch",
    handoff="handoff",
    archive="handoff",
    vision="vision",
    concurrency="context",
    ladder="context",
    depth="context",
)


def module(name):
    return importlib.import_module("." + modules[name], __package__)


def jobs(name, cfg):
    m = module(name)
    return (
        m.jobs(cfg) if name in ("project", "vision", "dispatch") else m.jobs(name, cfg)
    )


def parse(response, start):
    calls = {}
    usage = {}
    answer = ""
    first = visible = finish = None
    reason_chars = 0
    done = False
    for line in response:
        if not line.startswith(b"data:"):
            continue
        body = line[5:].strip()
        if body == b"[DONE]":
            done = True
            break
        obj = json.loads(body)
        if "error" in obj:
            raise ValueError("stream error")
        usage = obj.get("usage") or usage
        for c in obj.get("choices", []):
            d = c.get("delta") or {}
            text = d.get("content") or c.get("text") or ""
            r = d.get("reasoning_content") or d.get("reasoning") or ""
            tools = d.get("tool_calls") or []
            t = time.monotonic() - start
            if first is None and (text or r or tools):
                first = t
            if visible is None and text:
                visible = t
            answer += text
            reason_chars += len(r)
            finish = c.get("finish_reason") or finish
            for e in tools:
                i = e.get("index", 0)
                a = calls.setdefault(
                    i,
                    dict(
                        id=f"call_{i}",
                        type="function",
                        function=dict(name="", arguments=""),
                    ),
                )
                if e.get("id"):
                    a["id"] = e["id"]
                for k in ["name", "arguments"]:
                    a["function"][k] += (e.get("function") or {}).get(k) or ""
    if not (finish or done) or finish == "error" or first is None:
        raise ValueError("empty or incomplete inference")
    elapsed = time.monotonic() - start
    n = usage.get("completion_tokens") or 0
    return dict(
        answer=answer,
        tool_calls=[calls[i] for i in sorted(calls)],
        usage=usage,
        first=first,
        visible=visible,
        elapsed=elapsed,
        finish=finish,
        reason_chars=reason_chars,
        stream_tps=(n - 1) / (elapsed - first) if n > 1 and elapsed > first else None,
    )


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def chat(cfg, payload):
    raw = "prompt" in payload
    data = {
        "temperature": 0,
        "max_tokens": 2048,
        **payload,
        "model": cfg.model,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if not raw and cfg.effort != "default":
        if cfg.effort in ("off", "on"):
            data.setdefault("chat_template_kwargs", {})["enable_thinking"] = (
                cfg.effort == "on"
            )
        else:
            data["reasoning_effort"] = cfg.effort
    headers = {"Content-Type": "application/json"}
    if key := os.getenv("BENCH_API_KEY"):
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(
        cfg.endpoint + ("/completions" if raw else "/chat/completions"),
        json.dumps(data).encode(),
        headers,
    )
    client = urllib.request.build_opener(Direct)
    start = time.monotonic()
    with client.open(req, timeout=cfg.timeout) as f:
        return parse(f, start)


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, ensure_ascii=False).encode()


def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(encode(dict(sha256=digest(obj), record=obj)))
    tmp.replace(path)


def load(path):
    d = json.loads(path.read_bytes())
    obj = d["record"]
    if digest(obj) != d["sha256"]:
        raise ValueError("corrupt " + path.name)
    return obj


def reports(out, plan, rows):
    groups = {}
    for r in rows:
        section = r['suite']
        if section == 'speed' and r['key'][2] in ('00-warm', '01-warmcode'):
            section = 'speed-warmup'
        key = (section, r["effort"])
        d = r["result"]
        p = d.get("passed")
        g = groups.setdefault(
            key,
            dict(
                suite=key[0],
                effort=key[1],
                jobs=0,
                correct=0,
                scored=0,
                errors=0,
                unscored=0,
                total_s=0.0,
            ),
        )
        g["jobs"] += 1
        g["total_s"] += r["seconds"]
        g["errors"] += int("error" in r)
        if type(p) == bool:
            g["correct"] += d.get("correct", int(p))
            g["scored"] += d.get("total", 1)
        elif "error" not in r:
            g["unscored"] += 1
    summary = list(groups.values())
    complete = len(rows) == len(plan["cases"]) and not any(x["errors"] for x in summary)
    report = dict(
        protocol=PROTOCOL,
        complete=complete,
        planned=len(plan["cases"]),
        total_s=sum(g["total_s"] for g in summary),
        sections=summary,
        rows=rows,
    )
    (out / "report.json").write_bytes(encode(report))
    if summary:
        with (out / "report.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(summary[0]))
            w.writeheader()
            w.writerows(summary)
        lines = [
            f"# {PROTOCOL} — {len(rows)}/{report['planned']} jobs, {report['total_s']:.2f}s; complete: {complete}",
            "",
            " | ".join(summary[0]),
            " | ".join(["---"] * len(summary[0])),
        ]
        for g in summary:
            lines.append(
                " | ".join(
                    f"{v:.3f}" if isinstance(v, float) else str(v) for v in g.values()
                )
            )
        (out / "report.md").write_text("\n".join(lines) + "\n")
    return 0 if complete else 1


def execute(out, plan, work):
    path = out / "plan.json"
    if work is None:
        plan = load(path)
    elif path.exists():
        if load(path) != plan:
            raise ValueError("run settings or cases changed; use a new --out")
    else:
        save(path, plan)
    rows = []
    try:
        for i, key in enumerate(plan["cases"]):
            file = out / f"{i:06}.json"
            row = None
            if file.exists():
                row = load(file)
                if row["key"] != key or row["plan"] != digest(plan):
                    raise ValueError("case mismatch")
            if work is not None and (row is None or "error" in row):
                t = time.monotonic()
                row = dict(key=key, suite=key[0], effort=key[1], plan=digest(plan))
                try:
                    d = work[i]()
                    if "passed" not in d:
                        raise ValueError("missing grade")
                    encode(d)
                    row["result"] = d
                    if (d.get('details') or {}).get('infrastructure') or (
                        key[0] in ('depth','concurrency') and d.get('errors')
                    ):
                        row['error'] = 'infrastructure'
                    if d.get('guard_tripped'):
                        row['error'] = 'memory guard'
                    elif key[0] == 'depth' and d.get('admitted') != d.get('clients'):
                        row['error'] = 'unverified admission'
                except Exception as e:
                    row.update(
                        error=type(e).__name__ + str(getattr(e, "code", "")),
                        result={"passed": None},
                    )
                    print("ERROR", str(e)[:220], file=sys.stderr)
                row["seconds"] = time.monotonic() - t
                save(file, row)
                print(
                    *key, row["result"]["passed"], round(row["seconds"], 3), flush=True
                )
            if row is not None:
                rows.append(row)
                if work is not None and row.get('error') == 'memory guard':
                    break
    except KeyboardInterrupt:
        reports(out, plan, rows)
        raise
    return reports(out, plan, rows)


def ints(s):
    values = tuple(map(int, s.split(",")))
    if min(values) < 1 or len(values) != len(set(values)):
        raise ValueError("expected distinct positive numbers")
    return values


def hash_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["run", "prepare", "verify", "list", "plan"])
    p.add_argument("--suite", default="smoke")
    p.add_argument("--endpoint")
    p.add_argument("--model")
    p.add_argument("--data", type=Path, default=Path(".bench-data"))
    p.add_argument("--out", type=Path, default=Path("runs/latest"))
    p.add_argument("--efforts", default="default")
    p.add_argument("--depths", type=ints, default=(65536,))
    p.add_argument("--widths", type=ints, default=(1, 2, 4, 8))
    p.add_argument("--context", type=int, default=65536)
    p.add_argument("--pid", type=int)
    p.add_argument("--gpu", type=int, default=0)
    p.add_argument("--tokenizer")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--limit", type=int)
    p.add_argument("--revision", default="unspecified")
    a = p.parse_args()
    out = a.out
    if a.action == "list":
        print(*modules)
        return 0
    if a.action == "verify":
        with (out / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return execute(out, None, None)
    suites = (
        [k for k in modules if k not in ("depth", "archive")]
        if a.suite == "full"
        else a.suite.split(",")
    )
    if not set(suites) <= modules.keys():
        p.error("unknown suite: use ./bench list")
    if a.action == "prepare":
        a.data.mkdir(parents=True, exist_ok=True)
        for m in dict.fromkeys(map(module, suites)):
            if hasattr(m, "prepare"):
                m.prepare(a.data)
        return 0
    if not a.endpoint or not a.model:
        p.error("specify --endpoint and --model")
    a.endpoint = a.endpoint.rstrip("/")
    u = urllib.parse.urlsplit(a.endpoint)
    if (
        u.scheme not in ("http", "https")
        or not u.hostname
        or u.username is not None
        or u.query
        or u.fragment
    ):
        p.error("provide API base without credentials or query")
    if (
        max(a.widths) > 64
        or a.context < 1024
        or a.timeout <= 0
        or (a.limit is not None and a.limit < 1)
    ):
        p.error("invalid limits")
    efforts = a.efforts.split(",")
    if not set(efforts) <= set("default off on low medium high xhigh max".split()):
        p.error("unknown effort")
    cases = []
    work = []
    for name in suites:
        for effort in efforts:
            cfg = SimpleNamespace(**vars(a), effort=effort)
            cfg.chat = lambda payload, c=cfg: chat(c, payload)
            before = len(work)
            for label, fn in itertools.islice(jobs(name, cfg), a.limit):
                cases.append([name, effort, str(label)])
                work.append(fn)
            if before == len(work):
                raise ValueError("empty section: " + name)
            print(name, effort, len(work) - before, flush=True)
    if len({tuple(k) for k in cases}) != len(cases):
        p.error("duplicate jobs")
    if a.action == "plan":
        return 0
    settings = {
        k: v
        for k, v in vars(a).items()
        if k not in ("action", "out", "data", "endpoint", "tokenizer")
    }
    settings.update(
        endpoint_hash=digest(a.endpoint),
        tokenizer_hash=hash_file(Path(a.tokenizer))
        if a.tokenizer and Path(a.tokenizer).is_file()
        else digest(a.tokenizer),
        data_hash=digest(
            {
                str(f.relative_to(a.data)): hash_file(f)
                for f in a.data.rglob("*")
                if f.is_file() and not f.is_symlink()
            }
        )
        if set(suites)
        & {"knowledge", "coding", "integrity", "operations", "inventory", "ladder"}
        else None,
        python=platform.python_version(),
        system=platform.system(),
        arch=platform.machine(),
    )
    root = Path(__file__).parent
    code = digest(
        {
            str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in root.rglob("*.py")
        }
    )
    plan = json.loads(
        encode(dict(protocol=PROTOCOL, code=code, settings=settings, cases=cases))
    )
    out.mkdir(exist_ok=True, parents=True)
    with (out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return execute(out, plan, work)
