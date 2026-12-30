questions = [
    (
        "A store discounts $120 by 25%, then adds 8% tax. Return only the final number, without units.",
        str(round(120 * 0.75 * 1.08, 2)),
    ),
    (
        "What does Python print? x=[1,2,3]; y=x; x=x+[4]; print(len(y)) Return only the integer.",
        "3",
    ),
    (
        "Mia arrived before Max, and Jo arrived after Max. Return only the middle name in arrival order.",
        "Max",
    ),
    ("Which element has atomic number 74? Return only its chemical symbol.", "W"),
    (
        "Translate the French word mercredi into English. Return only the word.",
        "Wednesday",
    ),
    (
        "Return only the sorted, unique integers from 8, 2, 5, 2, 11, 8, separated by commas without spaces.",
        "2,5,8,11",
    ),
]
import itertools
import json
from fractions import Fraction
from math import comb

cases = [("baseline", q, a) for q, a in questions]


def add(k, q, a):
    cases.append((k, q, str(a)))


add(
    "math",
    "A bag has 7 red and 5 blue marbles. Draw three without replacement. Probability both colors appear? Return only a reduced fraction a/b.",
    Fraction(comb(7, 2) * 5 + comb(5, 2) * 7, comb(12, 3)),
)
add(
    "math",
    "Find the smallest positive integer x satisfying 37x = 1 mod 101. Output only the integer.",
    pow(37, -1, 101),
)
seq = [
    "".join(p)
    for p in itertools.permutations("ABCDE")
    if p.index("A") + 2 == p.index("B")
    and p.index("C") + 1 == p.index("D")
    and p.index("A") < p.index("C")
]
assert len(seq) == 1
add(
    "logic",
    "Schedule A B C D E exactly once. B is two positions after A, D is immediately after C, and A is before C. Output only the five letters in order without spaces.",
    seq[0],
)
add(
    "logic",
    "Tasks A and B take 4 and 6 hours and start together. C takes 7 hours after A. D takes 3 hours after both A and B. E takes 2 hours after both C and D. Unlimited workers. Minimum total hours? Integer only.",
    max(4 + 7, max(4, 6) + 3) + 2,
)
fs = [lambda x, i=i: x + i for i in range(4)]
add(
    "code",
    "Python 3: fs=[lambda x,i=i:x+i for i in range(4)]; print(sum(f(j) for j,f in enumerate(fs[::-1]))) Return only stdout.",
    sum(f(j) for j, f in enumerate(fs[::-1])),
)
a = [[1]] * 3
a[0] += [2]
a[1] = [9]
a[2].append(3)
add(
    "code",
    "Python 3: a=[[1]]*3; a[0]+=[2]; a[1]=[9]; a[2].append(3); print(sum(map(sum,a))) Return only stdout.",
    sum(map(sum, a)),
)
add(
    "format",
    "From x=14, y=9, z=14, retain keys with even values sorted ascending by key. Output compact JSON only, no spaces, with fields keys (array of names) then sum (total retained value).",
    json.dumps(dict(keys=["x", "z"], sum=28), separators=(",", ":")),
)
add(
    "format",
    "Keep the first occurrence of each word ignoring case, reverse the resulting list and uppercase it. Input: Lime pear LIME Plum PEAR kiwi. Return only the words joined by | without spaces.",
    "KIWI|PLUM|PEAR|LIME",
)
add(
    "evidence",
    "Use only this note: Bay 2 had 16 chairs on Monday. Three left Tuesday. No data for Wednesday. How many chairs were there at close Wednesday? Output an integer or UNKNOWN if not determined.",
    "UNKNOWN",
)
add(
    "evidence",
    "Use only these entries. Revisions supersede earlier values by ID: A=9, B=6, C=13, B=4, A=2, C=deleted. Return only the sum of active values.",
    2 + 4,
)
rows = [f"ID{i:04d}={((i * 1237 + 71) % 99991):05d}" for i in range(600)]
for j in (279, 538):
    add(
        "retrieval",
        f"Return only the five digits for ID{j:04d}, preserving leading zeros.\n"
        + "\n".join(rows),
        rows[j].split("=")[1],
    )


def jobs(name, cfg):
    if name != "speed":
        for i, (kind, q, a) in enumerate(cases[: 6 if name == "smoke" else 18]):

            def grade(prompt=q, expected=a):
                d = cfg.chat(
                    dict(
                        messages=[dict(role="user", content=prompt)],
                        max_tokens=512 if name == "smoke" else 2048,
                    )
                )
                return dict(
                    **d, passed=d["answer"].strip() == expected, expected=expected
                )

            yield f"{i:02}-{kind}", grade
        return
    import hashlib
    import heapq
    import inspect

    s = inspect.getsource(heapq)
    if (
        hashlib.sha256(s[:20029].encode()).hexdigest()
        != "d6272e8dc838562ea3bd0ddd88df1bec082de98c9dd71906cff35e3dc3eeff8f"
    ):
        raise ValueError("speed requires reference CPython 3.12 heapq source")
    for i, k in enumerate(
        ["warm", "warmcode"]
        + ["weather", "python", "think", "longweather", "codechat", "structured"] * 3
    ):
        q = (
            f"Trial {(i + 4) // 6}. "
            + "The station tracks wind direction and temperature each hour. " * 50
            + "Write a 500 word field report describing the weather."
        )
        if k == "warmcode":
            q = s[:16689] + "\n# Implement a priority queue\nclass PriorityQueue:\n"
        if k == "python":
            q = (
                s[:16644]
                + "\n# Implement a priority queue with update, remove, pop, and tests\nclass PriorityQueue:\n"
            )
        if k in ("think", "codechat"):
            q = (
                s[:20029]
                + "\nWrite a complete Python library implementing an indexed priority queue with stable ties, decrease-key, deletion, and extensive unit tests. Include type annotations and docstrings."
            )
        if k == "structured":
            q = (
                s[:16590]
                + "\n# Generate a complete unittest suite for heapq, covering all its functions.\nimport unittest\nclass TestHeapq(unittest.TestCase):\n    def test_heappush(self):\n"
            )
        body = (
            dict(prompt=q)
            if k in ("python", "structured", "warmcode")
            else dict(messages=[dict(role="user", content=q)])
        )
        body["max_tokens"] = 128 if i < 2 or k == "weather" else 384
        yield f"{i:02}-{k}", lambda p=body: dict(**cfg.chat(p), passed=None)
