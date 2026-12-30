"""Summarize the portable Basalt high-concurrency sweep without exposing raw responses."""
import json
import math
import statistics as stats
import sys
from pathlib import Path

WIDTHS = (8, 12, 16, 20, 24, 32, 40, 48, 64)
CAPS = (20, 32, 48)


def rows(report, width):
    waves = [x['result'] for x in report['rows'] if x['result'].get('width') == width]
    if len(waves) != 3 or {x['repeat'] for x in waves} != {0, 1, 2}:
        return None
    requests = [q for w in waves for q in w['requests']]
    if len(requests) != 3 * width or len({q['key'] for q in requests}) != len(requests):
        raise ValueError('Unexpected request count or duplicate fixture keys')
    good = [q for q in requests if q.get('passed') and q.get('finish') == 'stop' and not q.get('error') and q.get('visible') is not None]
    visible = sorted(q['visible'] for q in good)
    times = [w['elapsed_s'] for w in waves]
    counts = [q.get('usage', {}).get('completion_tokens') for q in requests]
    prefill = []
    for w in waves:
        usage = [q.get('usage', {}) for q in w['requests']]
        pairs = [(u.get('prompt_tokens'), (u.get('prompt_tokens_details') or {}).get('cached_tokens')) for u in usage]
        first = [q.get('first') for q in w['requests']]
        if all(isinstance(n,int) and isinstance(c,int) and 0 <= c <= n for n,c in pairs) and all(isinstance(t,(int,float)) and t>0 for t in first):
            n = sum(x-y for x,y in pairs)
            prefill.append((n/max(first), n/w['elapsed_s']))
    return dict(n=len(requests), ok=len(good), wall=stats.median(times), rate=len(good)/sum(times), p95=visible[math.ceil(.95*len(visible))-1] if visible else math.inf, tps=sum(counts)/sum(times) if all(isinstance(x, int) for x in counts) else None, prefill=tuple(stats.median(x) for x in zip(*prefill)) if len(prefill)==3 else None, sig=sorted((w['repeat'], tuple(q['key'] for q in w['requests'])) for w in waves))


def render(root, model='glimmer'):
    label = {'glimmer': 'Glimmer', 'qwen': 'Qwen4'}[model]
    settings = 'NVFP4, int8 KV, 65,536 configured context' + (', RAM-backed PLE' if model == 'qwen' else '')
    lines = [f'# Basalt {label}: high-concurrency sweep', '', f'Portable repository revision `c93455d3a554cdb1dbbdfcb47e7e62cfb4a26723`. {label} {settings}; short record-ID requests with a 512-token max output. Three waves per point. These are offered client counts on a short-prompt fixture, not long-context or actual scheduler occupancy. Raw responses are not published.', '']
    for host in ('rtx5090', 'rtx5000'):
        lines.extend([f'## {host}', '', '| Running limit | Offered clients | Correct | Median wave (s) | Correct/s | p95 first answer (s) | Metered output tok/s |', '| ---: | ---: | ---: | ---: | ---: | ---: | ---: |'])
        options, notes, signatures = [], [], {}
        for cap in CAPS:
            p = root / host / f'slots-{cap}' / 'concurrency/report.json'
            if not p.exists():
                status = p.parents[1] / 'status.json'
                notes.append(f'- Running limit {cap}: {json.loads(status.read_text()).get("outcome", "no completed report") if status.exists() else "no completed report"}.')
                continue
            report = json.loads(p.read_text())
            assert report['planned'] == 3 * len(WIDTHS)
            for width in WIDTHS:
                r = rows(report, width)
                if r is None:
                    notes.append(f'- Running limit {cap}, {width} offered clients: incomplete trial.')
                    continue
                if signatures.setdefault(width, r['sig']) != r['sig']:
                    raise ValueError('Unmatched request fixtures across running limits')
                if r['ok'] == r['n']:
                    options.append((cap, width, r))
                p95 = f'{r["p95"]:.3f}' if math.isfinite(r['p95']) else '—'
                tps = f'{r["tps"]:.2f}' if r['tps'] is not None else '—'
                lines.append(f'| {cap} | {width} | {r["ok"]}/{r["n"]} | {r["wall"]:.3f} | {r["rate"]:.3f} | {p95} | {tps} |')
        lines.extend(['', *notes, ''] if notes else [''])
        if options:
            peak = max(options, key=lambda x:x[2]['rate'])
            near = min((x for x in options if x[2]['rate'] >= .95*peak[2]['rate']), key=lambda x:(x[1], x[2]['p95'], x[0]))
            for label,(cap,width,r) in [('Highest measured goodput',peak),('Smallest offered load within 95% of peak',near)]:
                p_rate = r['prefill']
                suffix = f' Uncached input: {p_rate[0]:.1f} tok/s to the last first streamed token; {p_rate[1]:.1f} tok/s over the entire wave.' if p_rate else ''
                lines.append(f'- **{label}:** {width} offered, running limit {cap}, {r["rate"]:.3f} correct requests/s, p95 first answer {r["p95"]:.3f} s.{suffix}')
            lines.append('')
            lines.append('Input rates above use API-metered prompt tokens minus reported cache hits, with median rates across barrier-synchronized waves. The last-first-token boundary includes queueing and overlapping decode; it is not isolated prefill kernel time.')
            lines.append('')
        else:
            lines.extend(['No fully correct point was measured.', ''])
        phase = root / host / 'phase-rates.json'
        lines.extend(['### Prefill and decode', ''])
        if not phase.is_file():
            lines.extend(['Phase measurements unavailable. No rates inferred from the main sweep.', ''])
            continue
        d = json.loads(phase.read_text())
        lines.extend([f'Additional three-wave sample at running limit {d["running_limit"]}. Medians across waves. Prefill excludes cached prompt tokens; decode includes reasoning where metered.', '',
                      '| Offered clients | Correct | Native prefill/request tok/s | Native decode/request tok/s | Aggregate prefill to last first token | Aggregate decode first-to-last | Aggregate input/output over entire wave |',
                      '| ---: | ---: | ---: | ---: | ---: | ---: | ---: |'])
        for w, trials in d['widths'].items():
            assert len(trials)==3
            def med(k):
                vals = [t.get(k) for t in trials]
                return f'{stats.median(vals):.1f}' if all(v is not None for v in vals) else '—'
            pr, de = med('native_prefill_per_request_tps'), med('native_decode_per_request_tps')
            ap, ad = med('aggregate_uncached_input_to_last_first_tps'), med('aggregate_output_first_to_last_tps')
            wi, wo = med('aggregate_uncached_input_per_wave_s'), med('aggregate_output_per_wave_s')
            lines.append(f'| {w} | {sum(t["correct"] for t in trials)}/{3*int(w)} | {pr} | {de} | {ap} | {ad} | {wi} / {wo} |')
        lines.extend(['', 'Native rates are per request, not summed across requests. Aggregate windows use measured client timestamps and can overlap: the prefill window includes queueing, and the decode window can include later requests’ prefill. Whole-wave rates include both phases. A dash means native or client telemetry was unavailable.', ''])
    return '\n'.join(lines).rstrip()+'\n'


if __name__ == '__main__':
    Path(sys.argv[2]).write_text(render(Path(sys.argv[1]), *sys.argv[3:]), encoding='utf-8')
