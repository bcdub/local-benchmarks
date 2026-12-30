"""Measure Basalt native single-request phase rates and aggregate wave rates."""
import concurrent.futures as cf
import json
import statistics as st
import sys
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace


def select(root):
    candidates = []
    for p in root.glob('slots-*/concurrency/report.json'):
        groups = {}
        for row in json.loads(p.read_text())['rows']:
            wave = row['result']
            if 'width' in wave:
                groups.setdefault(wave['width'], []).append(wave)
        for width, waves in groups.items():
            if len(waves) != 3 or any(len(w['requests']) != width or not all(q.get('passed') and q.get('finish')=='stop' and not q.get('error') and q.get('visible') is not None for q in w['requests']) for w in waves):
                continue
            cap = int(p.parents[1].name.split('-')[1])
            candidates.append((3*width / sum(w['elapsed_s'] for w in waves), -width, -cap))
    _, w, c = max(candidates)
    print(-c, -w)


def measure(url, cap, peak_width, out, model='glimmer'):
    from localbench import runner
    from localbench.context import concurrency
    cfg = SimpleNamespace(endpoint=url, model=model, effort='default', timeout=240)
    def metrics():
        with urllib.request.urlopen(url.removesuffix('/v1')+'/metrics', timeout=5) as f:
            return json.load(f)
    report = {'running_limit': cap, 'widths': {}}
    for width in (1, peak_width):
        trials = []
        for rep in range(3):
            baseline = {r['id'] for r in metrics()['requests']}
            barrier = threading.Barrier(width)
            def sample(i):
                key = concurrency._key(width, rep+5, i)
                barrier.wait(timeout=30)
                t = time.monotonic()
                r = runner.chat(cfg, dict(messages=[{'role':'user','content':concurrency._prompt(key)}], max_tokens=512))
                end = time.monotonic()
                return t,end,r,r['answer'].strip()==key and r['finish']=='stop'
            start = time.monotonic()
            with cf.ThreadPoolExecutor(max_workers=width) as pool:
                rs = list(pool.map(sample, range(width)))
            wall = time.monotonic() - start
            for _ in range(10):
                m = metrics()
                native = [r for r in m['requests'] if r['id'] not in baseline]
                if len(native) == width: break
                time.sleep(.2)
            dec = [r['decode_tok_s'] for r in native if isinstance(r.get('decode_tok_s'),(int,float)) and r['decode_tok_s']>0]
            pr = [(r['prompt_tokens']-r['reused'])*1000/r['prompt_ms'] for r in native if isinstance(r.get('prompt_ms'),(int,float)) and r['prompt_ms']>0 and all(isinstance(r.get(k),int) for k in ('prompt_tokens','reused'))]
            usage = [r['usage'] for _,_,r,_ in rs]
            pairs = [(u.get('prompt_tokens'), (u.get('prompt_tokens_details') or {}).get('cached_tokens')) for u in usage]
            reads = [n-c for n,c in pairs if isinstance(n,int) and isinstance(c,int) and 0 <= c <= n]
            usable = len(reads)==width
            outs = [u.get('completion_tokens') for u in usage]
            firsts = [t+r['first'] for t,_,r,_ in rs]
            fully_metered = all(isinstance(n,int) for n in outs)
            decode_span = max(e for _,e,_,_ in rs)-min(firsts)
            prompt_span = max(firsts)-min(t for t,_,_,_ in rs)
            trials.append(dict(correct=sum(q for *_,q in rs), wave_s=wall, native_samples=len(native), native_prefill_per_request_tps=st.median(pr) if len(pr)==width else None, native_decode_per_request_tps=st.median(dec) if len(dec)==width else None, aggregate_uncached_input_per_wave_s=sum(reads)/wall if usable else None, aggregate_uncached_input_to_last_first_tps=sum(reads)/prompt_span if usable and prompt_span>0 else None, aggregate_output_per_wave_s=sum(outs)/wall if fully_metered else None, aggregate_output_first_to_last_tps=(sum(outs)-width)/decode_span if fully_metered and decode_span>0 else None))
        report['widths'][str(width)] = trials
    out.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    if sys.argv[1]=='select': select(Path(sys.argv[2]))
    else: measure(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),Path(sys.argv[5]),*sys.argv[6:])
