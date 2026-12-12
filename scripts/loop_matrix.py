"""Five-mode, single-pack local Sushi benchmark. Never executes model output."""
import itertools
import json
import random
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HOME = Path.home()
SUSHI = HOME / '.local/bin/sushi'
MODEL = HOME / '.sushi/models/beamster/DeepSeek-V4.1-Flash-1017-Sushi-STQ-2.7bpw'
OUT = HOME / '.sushi/benchmarks/loop-comparison'
MODES = [('stock', ['--no-loop']), *[(f'{d}-pass-cd-{w}', ['--loop', '--loop-depth', str(d), '--loopcd-omega', str(w)]) for d in (2, 3) for w in (0, 0.3)]]
SEED = 417
BUDGET = 8192


def tasks():
    jobs = [(2, 8, 7), (3, 7, 6), (4, 12, 11), (5, 13, 15), (7, 10, 8), (10, 15, 9), (11, 14, 7), (14, 18, 12), (16, 20, 8)]
    profit = max(sum(j[2] for j in subset) for n in range(len(jobs)+1) for subset in itertools.combinations(jobs, n) if all(a[1] <= b[0] for a,b in zip(sorted(subset), sorted(subset)[1:])))
    grid = [[3, 8, 5, 7, 4], [6, 2, 9, 4, 3], [8, 3, 2, 9, 7], [7, 4, 6, 5, 4], [5, 8, 7, 3, 6]]
    costs = []
    for down in itertools.combinations(range(8), 4):
        r = c = 0
        vals = [grid[0][0]]
        for i in range(8):
            r += i in down
            c += i not in down
            vals.append(grid[r][c])
        costs.append(sum(vals) - max(vals[1:-1]))
    count = sum(sum(p[:3]) > sum(p[3:]) and all((a+b)%3 for a,b in zip(p,p[1:])) and p.index(2) < p.index(5) for p in itertools.permutations(range(1,7)))
    return [
        ('scheduler', f'Each tuple is (start, end, profit) for a job: {jobs}. A single machine can run any subset without overlap; an end equal to another start is allowed. What is the maximum profit?', {'profit': profit}),
        ('grid coupon', f'Grid of cell costs: {grid}. Go from top left to bottom right using only right/down. Pay every visited cell including endpoints, but waive the cost of exactly one nonendpoint cell. What is the minimum total?', {'cost': min(costs)}),
        ('permutation count', 'How many permutations of 1 through 6 have the first three entries summing to more than the last three, no two neighbors summing to a multiple of three, and 2 to the left of 5?', {'count': count}),
        ('Python closure trace', 'What does out contain after this Python 3 code?\n```python\nf=[]\nfor i in range(4):\n    f.append(lambda j=i: i*j)\ni=5\nout=[g() for g in f]\nout += [g(2) for g in f[:2]]\n```', {'out': [0,5,10,15,10,10]}),
        ('state trace', 'Capacity-3 LRU cache starts empty. A hit or put makes its key most recent; inserting a missing key at capacity evicts the least recent. Trace: put A, put B, put C, get A, put D, get C, put E, get D, put B. Give final keys least to most recent and keys in their eviction order.', {'final': ['E','D','B'], 'evicted': ['B','A','C']}),
        ('structured extraction', 'Extract unique confirmed IDs, sorted by increasing deadline, omitting superseded entries. Dates are ISO. Records: A19 confirmed 2026-12-18; B21 tentative 2026-12-01; X03 confirmed 2026-12-05; A19 superseded by A20; A20 confirmed 2026-12-08; X03 confirmed 2026-12-05; R7 canceled 2026-12-04.', {'ids': ['X03','A20']}),
    ]


def score(content, answer):
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', (content or '').strip(), flags=re.I)
    try:
        actual = json.loads(text)
    except (ValueError, TypeError):
        return False
    return json.dumps(actual, sort_keys=True) == json.dumps(answer, sort_keys=True)


def http(base, route, payload=None, timeout=5):
    req = urllib.request.Request(base + route, data=None if payload is None else json.dumps(payload).encode(), headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.load(res)


def completion(base, model, prompt, max_tokens=BUDGET):
    started = time.monotonic()
    result = http(base, '/v1/chat/completions', {'model':model, 'messages':[{'role':'user','content':prompt}], 'temperature':0, 'seed':SEED, 'reasoning_effort':'high', 'max_tokens':max_tokens, 'stream':False}, timeout=360)
    return result, round(time.monotonic()-started, 3)


def run():
    if not (MODEL / '.sushi-pull.json').is_file() or (MODEL / '.pull-incomplete').exists():
        raise RuntimeError('Pack is not sealed and ready')
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / time.strftime('%Y%m%d-%H%M%S')
    dest.mkdir()
    rng = random.Random(SEED)
    modes = MODES.copy()
    rng.shuffle(modes)
    suite = tasks()
    rows = []
    with (dest/'cases.jsonl').open('w') as cases:
        def record(row):
            rows.append(row)
            cases.write(json.dumps(row) + '\n')
            cases.flush()
        for name, flags in modes:
            with socket.socket() as s:
                s.bind(('127.0.0.1', 0))
                port = s.getsockname()[1]
            base = f'http://127.0.0.1:{port}'
            with (dest/f'{name}.log').open('w') as log:
                argv = [str(SUSHI),'serve','--model',str(MODEL),'--host','127.0.0.1','--port',str(port),'--ctx-size','16384','--max-concurrent','1',*flags]
                print(f'BENCHMARK ARM: {name}', flush=True)
                server = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT)
                try:
                    deadline = time.monotonic()+360
                    while True:
                        if server.poll() is not None or time.monotonic()>deadline:
                            raise RuntimeError(f'Could not start {name}; see {log.name}')
                        try:
                            ids = [m['id'] for m in http(base,'/v1/models')['data'] if '2.7bpw' in m['id'].lower()]
                            if ids:
                                break
                        except (OSError, ValueError, KeyError):
                            pass
                        time.sleep(2)
                    model = ids[0]
                    completion(base, model, 'What is 7 times 8? Answer briefly.', 128)
                    for label, question, answer in suite:
                        prompt = question + '\nGive only a JSON object with these keys: ' + ', '.join(answer) + '. No prose in the final answer.'
                        row = {'mode':name, 'task':label, 'prompt':prompt, 'expected':answer}
                        try:
                            result, seconds = completion(base, model, prompt)
                            choice = result['choices'][0]
                            message = choice['message']
                            row.update(seconds=seconds, pass_=score(message.get('content'), answer), finish_reason=choice.get('finish_reason'), usage=result.get('usage'), response=message)
                        except Exception as e:
                            row.update(error=repr(e))
                        record(row)
                except Exception as e:
                    record({'mode':name, 'error':repr(e)})
                finally:
                    if server.poll() is None:
                        server.terminate()
                        try:
                            server.wait(timeout=30)
                        except subprocess.TimeoutExpired:
                            server.kill()
                            server.wait()
    import statistics
    summary = {'cases_per_mode':len(suite), 'max_tokens':BUDGET, 'seed':SEED, 'modes':{}}
    for name, flags in MODES:
        subset = [r for r in rows if r['mode']==name]
        completed = [r for r in subset if 'seconds' in r]
        correct = [r for r in completed if r['pass_']]
        def median(sample, f):
            vals = [x for r in sample if (x := f(r)) is not None]
            return statistics.median(vals) if vals else None
        summary['modes'][name] = {'flags':flags, 'correct':len(correct), 'completed':len(completed), 'errors':sum('error' in r for r in subset), 'token_limit_hits':sum(r['finish_reason']=='length' for r in completed), 'median_seconds':median(completed, lambda r:r['seconds']), 'median_correct_seconds':median(correct, lambda r:r['seconds']), 'median_completion_tokens':median(completed, lambda r:(r['usage'] or {}).get('completion_tokens'))}
    (dest/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(f'BENCHMARK RESULTS: {dest}/summary.json', flush=True)
    print(json.dumps(summary), flush=True)
    return all(m['completed']==len(suite) for m in summary['modes'].values())


if __name__=='__main__':
    if '--self-test' in sys.argv:
        assert len(MODES)==5 and len(tasks())==6
        for _, _, expected in tasks():
            assert score(json.dumps(expected),expected)
            assert score('```json\n'+json.dumps(expected)+'\n```',expected)
            assert not score('{}', expected)
        print('Self-test passed:', [(name, answer) for name, _, answer in tasks()])
    else:
        sys.exit(0 if run() else 1)
