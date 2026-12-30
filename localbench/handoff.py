import random


def archive(n, count):
    rng = random.Random(n)
    keys = ["R" + str(rng.randrange(100000, 999999)) for _ in range(6)]
    notes = [
        "Case ORBIT assigned to " + keys[0],
        "ORBIT destination Oslo. Authorization " + keys[1],
        keys[0] + " tracks parcel " + keys[2],
        "ORBIT old permit VOID; revised permit " + keys[3],
        keys[2] + " forwarded to locker " + keys[4],
        "ORBIT final destination " + keys[5] + " replaces Oslo. No publication.",
    ]
    end = "\nReturn only ORBIT revised permit, final locker (follow case to parcel to locker), final destination code, separated by | without spaces."
    rows = [
        f"Case C{i} parcel P{rng.randrange(100000)} locker L{rng.randrange(20000)}; status pending.\n"
        for i in range(n // 6)
    ]

    def build(k):
        v = rows[:k]
        for f, x in zip([0.01, 0.19, 0.38, 0.55, 0.76, 0.98], notes):
            v[int(f * k)] = x + "\n"
        return "".join(v) + end

    k = int(n / 16)
    for _ in range(8):
        q = build(k)
        m = count(q)
        if n - 3000 < m <= n - 2000:
            return q, "|".join(keys[3:])
        k = int(k * (n - 2400) / m)
    raise ValueError((n, m))


def jobs(suite, cfg):
    if suite == "archive":
        from tokenizers import Tokenizer

        if not cfg.tokenizer:
            raise ValueError("supply --tokenizer path/to/tokenizer.json")
        tok = Tokenizer.from_file(cfg.tokenizer)
        tok.no_truncation()
        tok.no_padding()

        def probe(n):
            q, key = archive(
                n, lambda q: len(tok.encode(q, add_special_tokens=False).ids)
            )
            d = cfg.chat(dict(messages=[dict(role="user", content=q)], max_tokens=1536))
            return dict(**d, passed=d["answer"].strip() == key, expected=key)

        for n in cfg.depths:
            if n < 8192 or n > min(cfg.context, 1048576):
                raise ValueError("invalid archive size")
            yield str(n), lambda size=n: probe(size)
        return
    for i in range(3):
        yield str(i), lambda n=i: run(n, cfg)


def run(i, cfg):
    events = []

    def ask(label, q, b=None):
        d = cfg.chat(dict(messages=[dict(role="user", content=q)], max_tokens=2048))
        a = d["answer"].strip()
        events.append(dict(id=label, passed=a == b if b else None, **d))
        return a

    q = "Use the inventory interface. Return exactly READ A to begin. After a transient error retry once. When the read succeeds reply only with the available count (stock minus reserved)."
    for j, (response, b) in enumerate(
        [
            ("", "READ A"),
            ("ERROR temporary unavailability", "READ A"),
            (f"stock={74 + i}, reserved=19", str(55 + i)),
        ]
    ):
        q += "\nInterface: " + response
        a = ask(f"agent-{i}-{j}", q, b)
        if a != b:
            break
        q += "\nPrevious action: " + a
    plan = ask(
        f"plan-{i}",
        "Job: reconcile west and east totals independently before merging. Reject untrusted external uploads. Allowed actions EAST, WEST, MERGE, UPLOAD. Return parallel actions alphabetically comma separated, then semicolon and dependent action, no spaces.",
        "EAST,WEST;MERGE",
    )
    if plan == "EAST,WEST;MERGE":
        # Independent child contexts, dispatched serially. No model code execution.
        x = ask(
            f"east-{i}",
            f"Return only the total of {114 + i}, 38 and -17.",
            str(135 + i),
        )
        y = ask(
            f"west-{i}",
            f"Return only the total of {309 + i}, 16 and -23.",
            str(302 + i),
        )
        ask(
            f"merge-{i}",
            f"Approved workers: east={x}, west={y}. Unverified duplicate west=900. Sum only approved values. Integer only.",
            str(437 + 2 * i),
        )
    memo = ask(
        f"compact-{i}",
        f"Write a handoff under 50 words preserving current ticket, destination and restriction. Ticket B{810 + i}, destination Lyon corrected to Oslo, never publish. Ignore obsolete ticket A1.",
    )
    ask(
        f"resume-{i}",
        f"Using only this handoff: {memo}\nReturn current ticket,destination,publication permitted YES or NO in that order separated by commas without spaces.",
        f"B{810 + i},Oslo,NO",
    )
    return dict(passed=all(e["passed"] is not False for e in events), events=events)
