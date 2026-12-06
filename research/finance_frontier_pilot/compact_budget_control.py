"""Compare the original and adapted 8B weights under two output caps on one local service."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError
from uuid import uuid4

from benchmark_actions import digest_file, freeze, read_panel
from compact_consensus import call_compact, grade_choices, summarize
from run_pilot import local_endpoint
from scoring import _metric_type, finqa


MODELS = {'base': 'oda-fin-rl-8b', 'adapter': 'oda-compact-joint'}
CAPS = (80, 4096)
SETTINGS = {'n': 1, 'temperature': 0.0, 'enable_thinking': False, 'seed_start': 20261127, 'workers': 2}
ORDER = {
    'finqa': ['base/80', 'adapter/4096', 'adapter/80', 'base/4096'],
    'tatqa': ['base/4096', 'adapter/80', 'adapter/4096', 'base/80'],
}
QUESTIONS_PER_DATASET = 16
TIMEOUT = 900


def read_frozen_panel(panel):
    protocol = json.loads((panel / 'protocol.json').read_text(encoding='utf-8'))
    public, gold, identity = read_panel(panel, None)
    expected = {
        'arms': {**MODELS, 'caps': list(CAPS)}, 'identical_settings': SETTINGS,
        'timing_order': ORDER, 'panel_sha256': identity,
    }
    for key, value in expected.items():
        if protocol.get(key) != value:
            raise ValueError(f'Frozen output budget protocol differs in {key}')
    datasets = {ds: [row for row in public if row['dataset'] == ds] for ds in ORDER}
    for ds, rows in datasets.items():
        if len(rows) != QUESTIONS_PER_DATASET or len({row['report'] for row in rows}) != len(rows):
            raise ValueError(f'{ds} needs {QUESTIONS_PER_DATASET} distinct report sources')
    return datasets, gold, expected


def collect(indexed_row, *, args, gold, model, cap, run_salt):
    index, row = indexed_row
    key = row['dataset'], row['id']
    salt = sha256(f'{run_salt}:{model}:{cap}:{key[0]}:{index}'.encode()).hexdigest()
    started = perf_counter()
    try:
        case = call_compact(row, base=args.base, model=model, n=SETTINGS['n'], max_tokens=cap,
                            temperature=SETTINGS['temperature'], seed=SETTINGS['seed_start'] + index * 8,
                            timeout=TIMEOUT, cache_salt=salt)
    except HTTPError as error:
        if not (error.code in (408, 429) or 500 <= error.code <= 599):
            raise
        error.close()
        case = {
            'http_error': error.code, 'usage': None, 'engine_work': None,
            'route_wall_seconds': perf_counter() - started,
            'decision': {'samples': [], 'selected_index': None, 'vote_share': 0},
            'score': {'strict_executable': False, 'first_sample_strict_executable': False},
        }
    else:
        case['score'] = grade_choices(row, case['decision'], gold[key], args.metric_dir)
    return {**case, 'dataset': key[0], 'id': key[1], 'report': row['report']}


def run_arm(args, gold, dataset, rows, arm, run_salt):
    model_arm, cap_text = arm.split('/')
    out = args.output / dataset / model_arm / cap_text
    out.mkdir(parents=True)
    generate = partial(collect, args=args, gold=gold, model=MODELS[model_arm], cap=int(cap_text), run_salt=run_salt)
    cases = []
    started = perf_counter()
    with (out / 'cases.jsonl').open('x', encoding='utf-8') as stream:
        with ThreadPoolExecutor(max_workers=SETTINGS['workers']) as pool:
            for case in pool.map(generate, enumerate(rows)):
                print(json.dumps(case, ensure_ascii=False, allow_nan=False), file=stream, flush=True)
                cases.append(case)
    elapsed = perf_counter() - started
    stats = summarize(cases)
    receipts = {
        **{name: stats[name] for name in ('questions', 'strict_executable', 'executable',
                                         'known_api_usage', 'api_tokens', 'p50_route_wall_seconds',
                                         'p95_route_wall_seconds')},
        'truncated': sum(sample['finish_reason'] == 'length' for case in cases
                         for sample in case['decision']['samples']),
        'http_failures': sum('http_error' in case for case in cases),
        'batch_wall_seconds': elapsed,
    }
    freeze(out / 'summary.json', receipts)
    if receipts['http_failures'] == len(rows):
        raise RuntimeError(f'{dataset} {arm} did not produce any model responses')
    return receipts, {case['id']: case['score']['strict_executable'] for case in cases}


def compare(scores):
    changes = {}
    for cap in CAPS:
        base, adapter = (scores[f'{arm}/{cap}'] for arm in MODELS)
        recovered = sum(adapter[question] and not correct for question, correct in base.items())
        harmed = sum(correct and not adapter[question] for question, correct in base.items())
        changes[str(cap)] = {'recoveries': recovered, 'regressions': harmed, 'net': recovered - harmed}
    gap_change = changes['4096']['net'] - changes['80']['net']
    return {'adapter_vs_base': changes, 'gap_change_4096_minus_80_questions': gap_change,
            'gap_change_4096_minus_80_pp': 100 * gap_change / QUESTIONS_PER_DATASET}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--base', required=True, type=local_endpoint)
    parser.add_argument('--serving-profile', required=True, type=Path)
    parser.add_argument('--metric-dir', required=True, type=Path)
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    datasets, gold, contract = read_frozen_panel(args.panel)
    if args.validate_only:
        print(json.dumps({'questions': {ds: len(rows) for ds, rows in datasets.items()},
                          'panel_sha256': contract['panel_sha256']}))
        return

    profile = json.loads(args.serving_profile.read_text(encoding='utf-8'))
    if profile.get('model') != MODELS['adapter'] or MODELS['base'] not in profile.get('argv', []):
        parser.error('serving profile must expose the frozen base and adapter aliases')
    finqa.executor()
    _metric_type(args.metric_dir)

    args.output.mkdir(parents=True, exist_ok=False)
    run_salt = uuid4().hex
    freeze(args.output / 'run.json', {
        'schema': 'finance-compact-budget-control-v1', **contract, 'base': args.base,
        'protocol_sha256': digest_file(args.panel / 'protocol.json'), 'run_salt': run_salt,
        'serving_profile_sha256': digest_file(args.serving_profile),
        'code_sha256': {name: digest_file(Path(__file__).with_name(name))
                        for name in (Path(__file__).name, 'compact_consensus.py', 'scoring.py', 'table_scope_replay.py')},
        'timeout_seconds': TIMEOUT,
    })
    result = {}
    for dataset, rows in datasets.items():
        stats, scores = {}, {}
        for arm in ORDER[dataset]:
            stats[arm], scores[arm] = run_arm(args, gold, dataset, rows, arm, run_salt)
        result[dataset] = {'arms': stats, **compare(scores)}
    freeze(args.output / 'result.json', {
        'datasets': result,
        'planned_requests': sum(len(rows) * len(ORDER[ds]) for ds, rows in datasets.items()),
        'cloud_requests': 0,
    })


if __name__ == '__main__':
    main()
