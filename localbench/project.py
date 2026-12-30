import hashlib
import json
import statistics
import time


def strict_object(entries):
    result = dict(entries)
    if len(result) != len(entries):
        raise ValueError("repeated JSON property")
    return result


def tool(name, description, *keys):
    params = dict(
        type="object",
        properties={k: {"type": "string"} for k in keys},
        required=list(keys),
        additionalProperties=False,
    )
    return dict(
        type="function",
        function=dict(name=name, description=description, parameters=params),
    )


clock = time.monotonic
tasks = [
    ("Bump the release to 2.1.0.", {"release": ("2.0.9", "2.1.0")}),
    (
        "Migrate the public endpoint and client to /v2/find. Keep legacy.",
        {
            "routes": ("public=/v1/find", "public=/v2/find"),
            "client": ("url=/v1/find", "url=/v2/find"),
        },
    ),
    (
        "Free shipping starts at exactly 50 inclusive. Change only the operator.",
        {"price.py": (">", ">=")},
    ),
    (
        "Set the request timeout to 2.5 seconds in both services using existing units.",
        {"api": ("800", "2500"), "worker": ("1.5", "2.5")},
    ),
    (
        "Increase retries to four. Preserve concurrent changes. Reread on conflict.",
        {"retry": ("tries=1", "tries=4")},
    ),
    (
        "Correct token validation: invalid at the exact deadline. Change operator only.",
        {"auth.py": ("<=", "<")},
    ),
    (
        "Use six workers on each of three nodes, set total capacity accordingly.",
        {"pool": ("workers=3", "workers=6"), "limits": ("capacity=9", "capacity=18")},
    ),
    (
        "Update docs to match current release and public route. Read release and routes for reference.",
        {"guide": ("2.0.9 /v1/find", "2.1.0 /v2/find")},
    ),
    (
        "Add jitter equal to 25% of the configured base delay. Set jitter_ms only.",
        {"backoff": ("jitter_ms=0", "jitter_ms=60")},
    ),
    (
        "Prepare deployment: set staging to production in both manifests. Preserve dry_run.",
        {
            "deploy": ("env=staging", "env=production"),
            "monitor": ("target=staging", "target=production"),
        },
    ),
]
initial = dict(
    release="2.0.9",
    routes="public=/v1/find\nlegacy=/v1/find",
    client="url=/v1/find",
    api="timeout_ms=800",
    worker="timeout_sec=1.5",
    retry="tries=1",
    pool="workers=3",
    limits="capacity=9",
    guide="2.0.9 /v1/find",
    backoff="base_ms=240\njitter_ms=0",
    deploy="env=staging\ndry_run=true",
    monitor="target=staging",
)
initial.update({"price.py": "return total > 50", "auth.py": "return now <= deadline"})


class World:
    def __init__(self, agent):
        self.agent = agent
        self.files = initial.copy()
        self.goal = initial.copy()
        self.completed = set()
        self.version = 0

    def begin(self, i):
        self.i = i
        self.verified = False
        self.conflict = i == 4
        self.seen = set()
        self.allowed = tasks[i][1]
        for p, (a, b) in self.allowed.items():
            self.goal[p] = self.goal[p].replace(a, b, 1)

    def passed(self):
        return self.verified and all(
            self.files[p] == self.goal[p] for p in self.allowed
        )

    def done(self):
        return len(self.completed) == len(tasks) and self.files == self.goal

    def act(self, op, a):
        fields = {
            "read": {"path"},
            "edit": {"path", "old", "new"},
            "check": {"command"},
        }
        if (
            op not in fields
            or type(a) != dict
            or set(a) != fields[op]
            or any(type(v) != str or len(v) > 1024 for v in a.values())
        ):
            return False, "Invalid tool or arguments"
        if op == "check":
            if a["command"] != "check":
                return False, "Only check is permitted"
            bad = [p for p in self.allowed if self.files[p] != self.goal[p]]
            self.verified = not bad
            if not bad:
                self.completed.add(self.i)
            return not bad, "Failed: " + ",".join(bad) if bad else "PASS"
        p = a["path"]
        if p not in self.files:
            return False, "No such virtual file"
        if op == "read":
            self.seen.add(p)
            return True, self.files[p]
        if p not in self.allowed or p not in self.seen:
            return False, "Read the assigned path first"
        if self.conflict:
            self.conflict = False
            self.seen.remove(p)
            self.version += 1
            self.files[p] += "\ntrace=on"
            self.goal[p] += "\ntrace=on"
            return False, "Conflict: reread and retry"
        if not a["old"] or self.files[p].count(a["old"]) != 1 or a["old"] == a["new"]:
            return False, "Need one exact match and a change"
        self.files[p] = self.files[p].replace(a["old"], a["new"], 1)
        self.version += 1
        self.verified = False
        self.completed.discard(self.i)
        return True, "Applied"


def metrics(rows, wall):
    n = sum(r["passed"] for r in rows)
    return dict(
        success=n,
        wall_s=wall,
        completion_s=wall if n == len(rows) == 10 else None,
        s_per_success=wall / n if n else None,
        successful_only_s=statistics.mean(r["seconds"] for r in rows if r["passed"])
        if n
        else None,
        first_pass=sum(r["passed"] and not r["retries"] for r in rows),
        **{
            k: sum(r.get(k, 0) for r in rows)
            for k in [
                "retries",
                "loops",
                "forced",
                "repair_s",
                "errors",
                "turns",
                "calls",
                "failed_s",
            ]
        },
    )


def solve(w, ask, nonce="test"):
    start = clock()
    h = w.agent == "hermes"
    read, edit, check = (
        ("read_file", "patch", "terminal") if h else ("read", "edit", "bash")
    )
    old, new = ("old_string", "new_string") if h else ("old", "new")
    tools = [
        tool(read, "Read virtual file", "path"),
        tool(
            edit,
            "Replace one unique literal substring in a previously read file",
            "path",
            old,
            new,
        ),
        tool(check, "Verify this task. Only command: check", "command"),
    ]
    q, files = tasks[w.i]
    msgs = [
        dict(
            role="system",
            content=f"{nonce} {w.agent} simulation. Use tools only. Read before editing. Preserve other text exactly. Run check after edits; that ends the task automatically. Recover from errors. No explanations.",
        ),
        dict(role="user", content=q + " Edit only: " + ", ".join(files)),
    ]
    trace = []
    seen = set()
    retries = loops = errors = forced = calls = 0
    repair = 0
    pending = False
    status = "budget"
    last = ""
    repeat = 0
    for turn in range(12):
        if clock() - start > 180:
            status = "timeout"
            break
        t = clock()
        try:
            d = ask(msgs, tools)
        except Exception as e:
            status = "transport: " + str(e)[:240]
            break
        if pending:
            retries += 1
            repair += clock() - t
        pending = False
        raw = d["tool_calls"]
        events = []
        trace.append(dict(response=d, events=events))
        msgs.append(
            dict(
                role="assistant",
                content=d["answer"] or "",
                **({"tool_calls": raw} if raw else {}),
            )
        )
        if not raw:
            errors += 1
            pending = True
            msgs.append(
                dict(role="user", content="Not verified. Use the tools and run check.")
            )
            events.append("no action")
        for j, c in enumerate(raw):
            calls += 1
            f = c["function"]
            op = {read: "read", edit: "edit", check: "check"}.get(f["name"], "invalid")
            c["id"] = c.get("id") or f"c{turn}_{j}"
            try:
                a = json.loads(f["arguments"], object_pairs_hook=strict_object)
            except (TypeError, ValueError):
                a = None
            if op == "edit" and type(a) == dict:
                a = (
                    dict(path=a["path"], old=a[old], new=a[new])
                    if set(a) == {"path", old, new}
                    else None
                )
            sig = json.dumps([w.version, sorted(w.seen), f["name"], a], sort_keys=True)
            if sig in seen:
                loops += 1
            seen.add(sig)
            ok, res = w.act(op, a)
            events.append([ok, res])
            msgs.append(dict(role="tool", tool_call_id=c["id"], content=res))
            if not ok:
                errors += 1
                pending = True
                forced += int(res.startswith("Conflict:"))
            if calls >= 20:
                break
        if w.passed():
            status = "verified"
            break
        if calls >= 20:
            break
        sig = json.dumps(
            [w.version, events, [(x["function"]) for x in raw]], sort_keys=True
        )
        repeat = repeat + 1 if sig == last else 1
        last = sig
        if repeat >= 3:
            status = "stalled"
            break
    seconds = clock() - start
    return dict(
        id=w.i + 1,
        task=q,
        passed=w.passed(),
        status=status,
        turns=len(trace),
        calls=calls,
        errors=errors,
        retries=retries,
        forced=forced,
        loops=loops,
        repair_s=repair,
        seconds=seconds,
        failed_s=0 if w.passed() else seconds,
        trace=trace,
    )


def jobs(cfg):
    def run(slot, agent):
        w = World(agent)
        start = clock()
        rows = []

        def ask(messages, tools):
            return cfg.chat(dict(messages=messages, tools=tools, max_tokens=1536))

        for i in range(10):
            w.begin(i)
            row = solve(
                w,
                ask,
                hashlib.sha256(f"{cfg.seed}-{slot}-{i}".encode()).hexdigest()[:12],
            )
            rows.append(row)
            if row["status"].startswith("transport"):
                raise RuntimeError(row["status"])
        summary = metrics(rows, clock() - start)
        return dict(
            passed=w.done(),
            correct=summary["success"],
            total=10,
            summary=summary,
            tasks=rows,
        )

    for slot, agent in enumerate(["hermes", "omp", "omp", "hermes"]):
        yield f"{slot}-{agent}", lambda i=slot, a=agent: run(i, a)
