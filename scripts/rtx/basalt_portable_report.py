import json, math, statistics, sys
from pathlib import Path

root = Path(sys.argv[1])
print('# Basalt Glimmer — portable concurrency versus one-slot queue\n')
print('Repository protocol: `c93455d3a554cdb1dbbdfcb47e7e62cfb4a26723`. Basalt Glimmer NVFP4, int8 KV, 65,536 context. Only the configured running-request limit changes within each GPU. Ubuntu CPython 3.12.3 (not the documented reference patch). Output rates include reasoning where metered. Raw responses remain on the benchmark hosts.\n')
for host in ('rtx5090', 'rtx5000'):
    print(f'## {host}\n')
    data = {}
    for slots in (1, 20):
        p = root / host / f'slots-{slots}' / 'concurrency' / 'report.json'
        if not p.exists(): continue
        report = json.loads(p.read_text())
        assert report['planned'] == 15 and len(report['rows']) == 15
        data[slots] = [x['result'] for x in report['rows']]
    if len(data) != 2:
        print('One or both server configurations are not finished.\n')
        continue
    print('| Offered | Correct queue / batch | Queue median wave | Batch median wave | Correct requests/s queue → batch | p95 first visible queue → batch | Output tok/s queue → batch |')
    print('| ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
    for w in (1,2,4,8,16):
        trials = [[r for r in data[n] if r.get('width') == w] for n in (1,20)]
        assert all(len(rs)==3 for rs in trials)
        sig = lambda rs: sorted((r['repeat'], tuple(q['key'] for q in r['requests'])) for r in rs)
        assert sig(trials[0]) == sig(trials[1])
        answers, walls, rates, p95, tps = [], [], [], [], []
        for rs in trials:
            qs = [q for r in rs for q in r['requests']]
            valid = [q for q in qs if q['passed'] and q.get('finish') == 'stop' and q.get('visible') is not None and not q.get('error')]
            s = sum(r['elapsed_s'] for r in rs)
            visible = sorted(q['visible'] for q in valid)
            counts = [q.get('usage',{}).get('completion_tokens') for q in qs]
            answers.append(f'{len(valid)}/{len(qs)}'); walls.append(statistics.median(r['elapsed_s'] for r in rs)); rates.append(len(valid)/s)
            p95.append(f'{visible[math.ceil(.95*len(visible))-1]:.3f} s' if visible else '—')
            tps.append(f'{sum(counts)/s:.2f}' if all(isinstance(c,int) for c in counts) else '—')
        print(f'| {w} | {answers[0]} / {answers[1]} | {walls[0]:.3f} s | {walls[1]:.3f} s | {rates[0]:.2f} → {rates[1]:.2f} | {p95[0]} → {p95[1]} | {tps[0]} → {tps[1]} |')
    print('\nWave time includes client queueing. Correct requests/s uses all wave wall time, including failures, and requires exact visible IDs and normal stops. The comparison measures offered load, not scheduler occupancy.\n')
    p = root / host / 'slots-20' / 'battery' / 'report.json'
    if p.exists():
        b=json.loads(p.read_text()); print(f"Portable battery: {sum(x['result'].get('passed') is True for x in b['rows'])}/{b['planned']} checks passed.")
    if host != 'rtx5000':
        print()
