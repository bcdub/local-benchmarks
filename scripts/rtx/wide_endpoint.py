import argparse, collections, concurrent.futures as cf, hashlib, json, pathlib as P, random, re, threading, time, urllib.request as ur, urllib.error
W = P.Path(__file__).resolve().parent
RNG = random.Random(417)
BASE = 'http://127.0.0.1:8015'
MID = None
LOCK = threading.Lock()

def request(path, p=None, timeout=1800):
    req = ur.Request(BASE + path, None if p is None else json.dumps(p).encode(), {'Content-Type': 'application/json'})
    return ur.urlopen(req, timeout=timeout)

def complete(prompt, max_tokens=4096, stream=False, effort='high', tools=None):
    p = {'model': MID, 'messages': [{'role': 'user', 'content': prompt}], 'max_tokens': max_tokens,
         'stream': stream, 'temperature': 0, 'seed': 417,
         'reasoning_effort': {'off': 'low'}.get(effort, effort)}
    if tools:
        p['tools'] = tools
    if stream:
        p['stream_options'] = {'include_usage': True}
    start = time.monotonic(); first = None; final = None; last = None; usage = {}; finish = None; msg = {}; ident = None
    try:
        with request('/v1/chat/completions', p) as f:
            if not stream:
                obj = json.load(f); ch = obj['choices'][0]; msg = ch['message']; usage = obj.get('usage', {}); finish = ch.get('finish_reason'); ident = obj.get('id')
            else:
                for line in f:
                    if not line.startswith(b'data: '): continue
                    raw = line[6:].strip()
                    if raw == b'[DONE]': break
                    obj = json.loads(raw); ident = obj.get('id', ident)
                    if obj.get('usage'): usage = obj['usage']
                    if not obj.get('choices'): continue
                    ch = obj['choices'][0]; d = ch.get('delta', {}); n = time.monotonic()
                    if ch.get('finish_reason'): finish = ch['finish_reason']
                    for k in ('content', 'reasoning_content', 'reasoning'):
                        if d.get(k):
                            if first is None: first = n
                            if k == 'content' and final is None: final = n
                            last = n; msg[k] = msg.get(k, '') + d[k]
    except Exception as e:
        return {'seconds': time.monotonic() - start, 'error': repr(e), 'usage': {}, 'response': {}, 'finish': None}
    end = time.monotonic(); ct = usage.get('completion_tokens')
    return {'seconds': end - start, 'ttft': None if first is None else first - start,
            'first_answer': None if final is None else final - start,
            'stream_decode_tps': (ct - 1) / (last - first) if ct and first and last and last > first else None,
            'usage': usage, 'finish': finish, 'response': msg, 'id': ident}

def val(r): return (r.get('response', {}).get('content') or '').strip()

def num(x):
    from decimal import Decimal
    try: return Decimal(x.replace(',', '').strip().rstrip('.'))
    except Exception: return None

def json_answer(t):
    try: return json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', t, flags=re.I))
    except ValueError: return None

def cases():
    out = []
    def add(group, idx, q, a, check, tools=None): out.append((group, idx, q, a, check, tools))
    lines = (W / 'gsm.jsonl').read_text().splitlines()
    for i in sorted(RNG.sample(range(len(lines)), 50)):
        x = json.loads(lines[i]); a = x['answer'].split('####')[-1].strip()
        add('GSM8K', i, x['question'] + '\nPut only the final number in your final answer.', a, lambda r, a=a: num(val(r)) == num(a))
    for f, group in [('bbh', 'BBH logical deduction'), ('date', 'BBH dates'), ('bool', 'BBH Boolean')]:
        data = json.loads((W / (f + '.json')).read_text())['examples']
        for i in sorted(RNG.sample(range(len(data)), 25)):
            x = data[i]; a = x['target']
            add(group, i, x['input'] + '\nGive only the requested answer or option letter in your final answer.', a,
                lambda r, a=a: val(r).strip('(). ').lower() == a.strip('(). ').lower())
    supported = {'punctuation:no_comma', 'detectable_format:json_format', 'keywords:existence', 'keywords:forbidden_words',
                 'startend:quotation', 'change_case:english_lowercase', 'change_case:english_capital'}
    def instruction(t, tag, k):
        if tag == 'punctuation:no_comma': return ',' not in t
        if tag == 'detectable_format:json_format': return json_answer(t) is not None
        if tag == 'keywords:existence': return all(re.search(r'\b' + re.escape(w) + r'\b', t, re.I) for w in k['keywords'])
        if tag == 'keywords:forbidden_words': return all(not re.search(r'\b' + re.escape(w) + r'\b', t, re.I) for w in k['forbidden_words'])
        if tag == 'startend:quotation': return t.startswith('"') and t.endswith('"')
        if tag == 'change_case:english_lowercase': return t.islower()
        if tag == 'change_case:english_capital': return t.isupper()
    rows = [json.loads(l) for l in (W / 'ife.jsonl').read_text().splitlines()]
    picks = [x for x in rows if set(x['instruction_id_list']) <= supported and 'http' not in x['prompt']
             and all(t not in x['prompt'].lower() for t in ('terrorist', 'weapon', 'hacker', 'malware'))]
    for x in RNG.sample(picks, min(25, len(picks))):
        a = list(zip(x['instruction_id_list'], x['kwargs']))
        add('IFEval subset custom grader', x['key'], x['prompt'], a,
            lambda r, a=a: bool(val(r)) and all(instruction(val(r), i, k or {}) for i, k in a))
    for i in range(12):
        arr = [RNG.randrange(-9, 10) for _ in range(12)]; chunk = i % 4 + 2
        q = f'Python 3: xs={arr}; n={chunk}; y=[sum(xs[i:i+n]) for i in range(0,len(xs),n)]; z={{str(i): v for i,v in enumerate(y) if v % 2==0}}. Return only the JSON object z.'
        ans = {str(j): v for j, v in enumerate(sum(arr[k:k+chunk]) for k in range(0, len(arr), chunk)) if v % 2 == 0}
        add('Python code tracing', i, q, ans, lambda r, a=ans: json_answer(val(r)) == a)
    for i in range(12):
        city = ['Seattle', 'Austin', 'Berlin', 'Osaka', 'Dublin', 'Portland'][i % 6]; days = i % 5 + 1
        ts = [{'type': 'function', 'function': {'name': 'get_weather', 'description': 'Look up a city weather forecast', 'parameters': {'type': 'object', 'properties': {'city': {'type': 'string'}, 'days': {'type': 'integer'}}, 'required': ['city', 'days'], 'additionalProperties': False}}},
              {'type': 'function', 'function': {'name': 'get_time', 'description': 'Look up current local time for a city', 'parameters': {'type': 'object', 'properties': {'city': {'type': 'string'}}, 'required': ['city']}}}]
        a = {'city': city, 'days': days}
        def tool(r, a=a):
            t = r.get('response', {}).get('tool_calls') or []
            return len(t) == 1 and t[0]['function']['name'] == 'get_weather' and json_answer(t[0]['function']['arguments']) == a
        add('Tool selection and arguments', i, f'Use the weather tool for the next {days} day(s) in {city}.', a, tool, ts)
    for i in range(10):
        items = [{'id': f'Z{i}{j}', 'cents': RNG.randrange(100, 500), 'status': RNG.choice(['paid', 'pending', 'canceled'])} for j in range(12)]
        a = {'paid_ids': [x['id'] for x in reversed(items) if x['status'] == 'paid'], 'total_cents': sum(x['cents'] for x in items if x['status'] == 'paid')}
        add('Structured extraction', i, f'Records: {json.dumps(items)}. Return only JSON with paid_ids in reverse input order and total_cents for paid records.', a,
            lambda r, a=a: json_answer(val(r)) == a)
    return out

def filler(seed, approx):
    r = random.Random(seed)
    words = 'audit schema record balance ledger archive notice model batch service import index field group value vector sample table detail entry module region contract budget source check result test report network context'.split()
    return ' '.join(r.choices(words, k=approx))

def main():
    global BASE, MID
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=BASE)
    ap.add_argument('--out', required=True)
    ap.add_argument('--max-context', type=int, default=65536)
    ap.add_argument('--quality-max-tokens', type=int, default=4096)
    ap.add_argument('--skip-quality', action='store_true')
    ap.add_argument('--skip-prefill', action='store_true')
    ap.add_argument('--skip-concurrency', action='store_true')
    a = ap.parse_args()
    BASE = a.base.rstrip('/')
    out = P.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    with request('/v1/models', timeout=30) as f:
        MID = json.load(f)['data'][0]['id']
    print('model', MID, 'base', BASE, flush=True)
    def rec(name, d):
        with LOCK, (out / (name + '.jsonl')).open('a') as f: f.write(json.dumps(d) + '\n')
    if not a.skip_quality:
        for group, i, q, ans, check, tools in cases():
            rr = {'group': group, 'case': i, 'prompt': q, 'expected': ans, 'tools': tools}
            try:
                rr.update(complete(q, a.quality_max_tokens, False, 'high', tools)); rr['correct'] = bool(check(rr))
            except Exception as e:
                rr['error'] = repr(e)
            rec('quality', rr)
            print('Quality', group, i, flush=True)
    if not a.skip_prefill:
        for n in (512, 2048, 8192, 32768, 65536, 131072):
            if n > a.max_context: continue
            for rep in range(2 if n >= 65536 else 3):
                seed = 500000 + n + rep; code = f'K{seed}END'; text = filler(seed, n); idx = len(text) * (rep + 1) // 4
                q = f'Batch reference {seed}. Find the exact text following secret-key and output just that text.\n' + text[:idx] + '\nsecret-key ' + code + '\n' + text[idx:]
                row = {'design': 'unique-cold-needle', 'target_context': n, 'rep': rep, 'filler_seed': seed,
                       'prompt_sha256': hashlib.sha256(q.encode()).hexdigest(), 'expected': code}
                try:
                    row.update(complete(q, 32, True, 'off')); row['correct'] = val(row) == code
                except Exception as e:
                    row['error'] = repr(e)
                rec('prefill', row)
                print('Prefill', n, rep, flush=True)
    if not a.skip_concurrency:
        for n in (1, 2, 4, 8, 16):
            for rep in range(4):
                mixed = rep == 3; bar = threading.Barrier(n)
                def job(i):
                    seed = n * 1000 + rep * 100 + i; approx = (16384 if i == 0 else 2048) if mixed else 512
                    q = f'Workload {seed}. Here is background filler: {filler(seed, approx)}\nIgnore the filler. Write a numbered list of 400 distinct short tips for organizing a personal recipe collection. Keep listing until the response budget stops you.'
                    row = {'concurrency': n, 'rep': rep, 'client': i, 'design': 'mixed' if mixed else 'homogeneous',
                           'target_context': approx, 'seed': seed, 'prompt_sha256': hashlib.sha256(q.encode()).hexdigest()}
                    bar.wait(); start = time.monotonic()
                    try:
                        row.update(complete(q, 256, True, 'off'))
                    except Exception as e:
                        row['error'] = repr(e)
                    row['start_monotonic'] = start; row['end_monotonic'] = time.monotonic(); rec('concurrency', row)
                with cf.ThreadPoolExecutor(max_workers=n) as ex: list(ex.map(job, range(n)))
                print('Concurrency', n, rep, flush=True)
    # summarize
    s = {'model': MID, 'base': BASE, 'max_context': a.max_context}
    q = [json.loads(l) for l in (out / 'quality.jsonl').read_text().splitlines()] if (out / 'quality.jsonl').exists() else []
    if q:
        by = collections.defaultdict(list)
        for r in q: by[r['group']].append(r)
        s['quality'] = {'total': len(q), 'correct': sum(bool(r.get('correct')) for r in q),
                        'by_group': {k: {'n': len(v), 'correct': sum(bool(r.get('correct')) for r in v)} for k, v in by.items()}}
    p = [json.loads(l) for l in (out / 'prefill.jsonl').read_text().splitlines()] if (out / 'prefill.jsonl').exists() else []
    if p:
        by = collections.defaultdict(list)
        for r in p: by[r['target_context']].append(r)
        s['prefill'] = {str(k): {'n': len(v), 'correct': sum(bool(r.get('correct')) for r in v),
                                 'median_ttft': sorted([r['ttft'] for r in v if r.get('ttft') is not None])[len(v)//2] if any(r.get('ttft') is not None for r in v) else None}
                        for k, v in by.items()}
    c = [json.loads(l) for l in (out / 'concurrency.jsonl').read_text().splitlines()] if (out / 'concurrency.jsonl').exists() else []
    if c:
        by = collections.defaultdict(list)
        for r in c: by[r['concurrency']].append(r)
        s['concurrency'] = {}
        for n, v in by.items():
            wall = max(r['end_monotonic'] for r in v) - min(r['start_monotonic'] for r in v)
            toks = sum(r.get('usage', {}).get('completion_tokens', 0) for r in v)
            s['concurrency'][str(n)] = {'requests': len(v), 'output_tokens': toks, 'wall_s': round(wall, 2),
                                        'aggregate_tps': round(toks / wall, 2) if wall else None,
                                        'errors': sum(bool(r.get('error')) for r in v)}
    (out / 'summary.json').write_text(json.dumps(s, indent=2))
    print(json.dumps(s, indent=2))

if __name__ == '__main__':
    main()
