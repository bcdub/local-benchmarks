"""Summarize the RTX Part 13-style runs without promoting partial runs to winners."""
import argparse
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODELS = ('qwen', 'glimmer')
HOSTS = ('rtx5090', 'rtx5000')
ENGINES = ('basalt', 'strata')


def summarize(root, date):
    cells = []
    for host in HOSTS:
        for model in MODELS:
            path = pathlib.Path('results') / f'{host}-{model}-part13-style-{date}' / 'snapshot.json'
            rows = json.loads((root / path).read_text()).get('candidate_metrics', {}) if (root / path).is_file() else {}
            c = {'gpu': host, 'model': model, 'source': str(path) if rows else None, 'engines': {}, 'leaders': {}}
            scores = {}
            for engine in ENGINES:
                relevant = [(k, v) for k, v in rows.items() if k.split('/')[-1].split('-')[1] == engine]
                current = [kv for kv in relevant if kv[1].get('short') or kv[1].get('quality_rows')]
                if not current:
                    c['engines'][engine] = {'state': 'unmeasured' if not relevant else 'no completed generation', 'attempts': [k for k, _ in relevant]}
                    continue
                run, data = max(current, key=lambda x: ((x[1].get('suite_status') or {}).get('suite_exit') == 0, x[1].get('quality_rows') or 0, len(x[1].get('short', [])), len(x[1].get('retrieval', []))))
                quality = data.get('wide_suite') or {}
                quality_complete = data.get('quality_phase_verified') is True and data.get('quality_rows') == 184
                complete = quality_complete and quality.get('total') == 184 and (data.get('suite_status') or {}).get('suite_exit') == 0
                sample = next((x for x in data.get('short', []) if x.get('clients') == 20 and x.get('cases') == 80), {})
                needles = {x['target']: x for x in data.get('retrieval', []) if x.get('validated_length') is True}
                parsed = {'run': run, 'state': 'complete' if complete else ('quality phase complete' if quality_complete else 'in progress or incomplete'),
                          'quality_rows_archived': data.get('quality_rows', 0),
                          'strict_quality': data.get('quality_correct') if quality_complete else None,
                          'quality_fixture_sha256': data.get('quality_fixture_sha256') if quality_complete else None,
                          'outer_bold_ignored': data.get('quality_with_outer_bold_ignored') if quality_complete else None,
                          'quality_request_errors': data.get('quality_errors') if quality_complete else None,
                          'tool_only_correct': (data.get('tool_no_answer_text') or {}).get('correct') if quality_complete else None,
                          'short_20_correct': sample.get('correct'), 'short_20_cases': sample.get('cases'),
                          'short_20_wall_s': sample.get('wall_s'), 'short_20_output_tps': sample.get('aggregate_tps'),
                          'short_20_p95_ttft': sample.get('p95_ttft'),
                          'wide_16_work_validation': (data.get('wide_concurrency_validation') or {}).get('16'),
                          'retrieval': {n: {k: x.get(k) for k in ('correct', 'prompt_tokens', 'wall_s', 'output_cap', 'finish', 'visible_answer', 'reasoning_tokens')} for n, x in needles.items()}}
                c['engines'][engine] = parsed
                scores[engine] = parsed
            def leaders(label, values, minimize=False):
                if len(values) == len(ENGINES) and all(v is not None for v in values.values()):
                    target = (min if minimize else max)(values.values())
                    c['leaders'][label] = sorted(k for k, v in values.items() if v == target)
            fixture_hashes = {v['quality_fixture_sha256'] for v in scores.values()}
            c['quality_fixtures_match'] = len(scores) == len(ENGINES) and len(fixture_hashes) == 1 and None not in fixture_hashes
            if c['quality_fixtures_match']:
                leaders('strict_wide_quality', {e: v['strict_quality'] for e, v in scores.items()})
                leaders('tool_calls_without_extra_answer', {e: v['tool_only_correct'] for e, v in scores.items()})
            if all(v['short_20_correct'] == 80 for v in scores.values()):
                leaders('fastest_20_client_short_batch', {e: v['short_20_wall_s'] for e, v in scores.items()}, True)
            for depth in (128000, 400000, 800000):
                probes = {e: v['retrieval'].get(depth) or {} for e, v in scores.items()}
                caps = {p.get('output_cap') for p in probes.values()}
                if len(caps) == 1 and None not in caps and all(p.get('correct') is True and p.get('finish') == 'stop' and p.get('visible_answer') is True for p in probes.values()):
                    leaders(f'fastest_correct_retrieval_{depth}', {e: p['wall_s'] for e, p in probes.items()}, True)
            c['head_to_head_quality_complete'] = 'strict_wide_quality' in c['leaders']
            if model == 'glimmer':
                q4 = rows.get('part13-thinkingless-q4/glimmer-llamacpp-8192')
                if q4:
                    complete_quality = q4.get('quality_phase_verified') is True and q4.get('quality_rows') == 184
                    fixture = q4.get('quality_fixture_sha256') if complete_quality else None
                    c['thinkingless_q4'] = {
                        'engine': 'llama.cpp', 'context': 8192,
                        'status': q4.get('probe_status'), 'quality_rows_archived': q4.get('quality_rows', 0),
                        'strict_quality': q4.get('quality_correct') if complete_quality else None,
                        'quality_request_errors': q4.get('quality_errors'),
                        'quality_fixture_sha256': fixture,
                        'quality_fixture_matches': sorted(e for e,v in c['engines'].items() if fixture and v.get('quality_fixture_sha256') == fixture),
                        'tool_exact_arguments': q4.get('tool_exact_arguments') if complete_quality else None,
                        'tool_no_answer_text': q4.get('tool_no_answer_text') if complete_quality else None,
                        'short_1_client': next((v for v in q4.get('short', []) if v.get('clients') == 1), None),
                        'scope': 'Separate short and quality comparison. Different checkpoint and engine; no long-context speed ranking.'
                    }
            cells.append(c)
    return {'date': date, 'all_four_quality_comparisons_complete': all(x['head_to_head_quality_complete'] for x in cells),
            'method': 'Winners are workload-specific. Quality requires the full 184-case suite on both engines. Speed rankings require correct results on both. Basalt and Strata use different weight packs.', 'comparisons': cells}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date', required=True, help='date suffix on the benchmark manifests')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    report = summarize(ROOT, args.date)
    text = json.dumps(report, indent=2, ensure_ascii=False) + '\n'
    if args.write:
        target = ROOT / 'reports' / f'rtx-part13-{args.date}.json'
        target.parent.mkdir(exist_ok=True)
        target.write_text(text)
        print(target)
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
