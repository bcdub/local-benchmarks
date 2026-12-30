"""Render the RTX benchmark checkpoint as a standalone Markdown file."""
import argparse
import json
from pathlib import Path

GPU = {'rtx5090': 'RTX 5090', 'rtx5000': 'RTX PRO 5000'}
MODEL = {'qwen': 'Qwen4', 'glimmer': 'Glimmer 1.5'}


def elapsed(seconds):
    return '—' if seconds is None else f'{seconds:.2f} s'


def quality(candidate):
    scored = candidate.get('strict_quality')
    count = candidate.get('quality_rows_archived')
    if scored is not None:
        return f'{scored}/184 strict'
    return f'{count}/184 recorded; not ranked' if count else 'Pending'


def retrieval(candidate, depth):
    row = candidate.get('retrieval', {}).get(depth)
    if row is None:
        return 'Not measured or not scored'
    stamp = elapsed(row.get('wall_s'))
    if row.get('correct') is True and row.get('finish') == 'stop':
        return f'Correct · {stamp}'
    if row.get('finish') == 'length' and row.get('visible_answer') is False:
        return f'No visible answer at cap · {stamp}'
    return f'Not passed · {stamp}'


def render(report):
    cells = report['comparisons']
    lines = ['# RTX benchmark checkpoint', '',
             'See [deployment recommendations](rtx-part13-2026-12-30-recommendations.md) and '
             '[environment notes](rtx-part13-2026-12-30-environment.md).', '',
             '## Matched local quality and short batches', '',
             '| GPU | Model | Basalt quality | Strata quality | Basalt 20-client batch | Strata 20-client batch |',
             '| --- | --- | --- | --- | --- | --- |']
    for c in cells:
        b, s = (c['engines'][n] for n in ('basalt', 'strata'))
        batch = [elapsed(e.get('short_20_wall_s')) if e.get('short_20_correct') == e.get('short_20_cases') == 80 else '—' for e in (b, s)]
        lines.append(f'| {GPU[c["gpu"]]} | {MODEL[c["model"]]} | {quality(b)} | {quality(s)} | {batch[0]} | {batch[1]} |')
    lines += ['', 'Short-batch wall times count all 80 completed answers at 20 offered clients, including queueing. '
              'Scores rank only complete matching fixtures.', '', '## Long-context retrieval', '',
              '| GPU | Model | Context | Basalt | Strata |', '| --- | --- | --- | --- | --- |']
    for c in cells:
        b, s = (c['engines'][n] for n in ('basalt', 'strata'))
        for depth in ('128000', '400000', '800000'):
            lines.append(f'| {GPU[c["gpu"]]} | {MODEL[c["model"]]} | {int(depth)//1000}K | {retrieval(b, depth)} | {retrieval(s, depth)} |')
    lines += ['', 'The table shows the original matched retrieval runs. A separate higher-cap diagnostic is not used to rank them.', '',
              '## Thinkingless Q4_K_M', '', '| GPU | Local quality | 1-client short batch |', '| --- | --- | --- |']
    for c in cells:
        if c['model'] != 'glimmer':
            continue
        q4 = c.get('thinkingless_q4') or {}
        short = q4.get('short_1_client') or {}
        batch = elapsed(short.get('wall_s')) if short.get('correct') == short.get('cases') == 80 else '—'
        lines.append(f'| {GPU[c["gpu"]]} | {quality(q4)} | {batch} |')
    lines += ['', 'This is the separate llama.cpp 8K candidate, not an engine-only or long-context comparison. '
              'See the [testing queue](rtx-testing-queue.md).', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    args.out.write_text(render(json.loads(args.report.read_text())), encoding='utf-8')


if __name__ == '__main__':
    main()
