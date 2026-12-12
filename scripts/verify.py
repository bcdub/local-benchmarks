"""Verify archived case counts and regenerate the comparison index offline."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load(path):
    return json.loads(path.read_text())

def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write', action='store_true', help='Regenerate RESULTS.json')
    args = cli.parse_args()
    index = {'schema_version': 1, 'runs': []}
    for file in sorted((ROOT / 'results').glob('*/run.json')):
        base = file.parent
        meta = load(file)
        data = {}
        for name, spec in meta['artifacts'].items():
            path = base / spec['path']
            if path.suffix == '.jsonl':
                value = jsonl(path)
            elif path.suffix == '.json':
                value = load(path)
            else:
                raise ValueError(f'Unsupported artifact: {path}')
            if 'count' in spec:
                observed = value[spec['count_key']] if 'count_key' in spec else value
                if len(observed) != spec['count']:
                    raise ValueError(f'{path}: expected {spec["count"]} rows, got {len(observed)}')
            if spec.get('index'):
                data[name] = value[spec['index_key']] if 'index_key' in spec else value
        index['runs'].append({**meta, 'directory': str(base.relative_to(ROOT)), 'metrics': data})
    if not index['runs'] or len({run['id'] for run in index['runs']}) != len(index['runs']):
        raise ValueError('No run manifests or duplicate run IDs')
    target = ROOT / 'RESULTS.json'
    expected = json.dumps(index, indent=2, ensure_ascii=False) + '\n'
    if args.write:
        target.write_text(expected)
    elif target.read_text() != expected:
        raise SystemExit('RESULTS.json is stale: run python3 scripts/verify.py --write')
    print(f'Validated {len(index["runs"])} run manifests and their indexed artifacts')

if __name__ == '__main__':
    main()
