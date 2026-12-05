"""Measure three ways to execute four samples on one exclusive local vLLM service."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter, sleep
from urllib.request import Request, urlopen
from uuid import uuid4

from benchmark_actions import digest_file, freeze, read_panel
from compact_consensus import (
    api_usage, compact_prompt, compact_request, engine_work, evaluate_choices,
    grade_choices, metrics_snapshot, summarize,
)
from run_pilot import local_endpoint
from scoring import _metric_type, finqa


ARMS = ('packed', 'cold_parallel', 'shared_serial')
SAMPLES = 4
TEMPERATURE = 0.6
MAX_TOKENS = 80
TIMEOUT = 120


def select_rows(rows, per_dataset, seed):
    chosen = []
    for dataset in ('finqa', 'tatqa'):
        ranked = sorted(
            (row for row in rows if row['dataset'] == dataset),
            key=lambda row: sha256(f'{seed}:{dataset}:{row["id"]}'.encode()).digest(),
        )
        if len(ranked) < per_dataset:
            raise ValueError(f'{dataset} has only {len(ranked)} eligible rows')
        chosen.append(ranked[:per_dataset])
    return [row for pair in zip(*chosen) for row in pair]


def requests_for(prompt, model, arm, seed, namespace):
    if arm == 'packed':
        return [compact_request(prompt, model, n=SAMPLES, max_tokens=MAX_TOKENS,
                                temperature=TEMPERATURE, seed=seed, cache_salt=namespace)]
    return [
        compact_request(prompt, model, n=1, max_tokens=MAX_TOKENS, temperature=TEMPERATURE,
                        seed=seed + index, cache_salt=(
                            f'{namespace}:{index}' if arm == 'cold_parallel' else namespace
                        ))
        for index in range(SAMPLES)
    ]


def post(base, payload):
    request = Request(base + '/chat/completions', data=json.dumps(payload).encode(),
                      headers={'Content-Type': 'application/json'}, method='POST')
    started = perf_counter()
    with urlopen(request, timeout=TIMEOUT) as stream:
        response = json.load(stream)
    elapsed = perf_counter() - started
    if not isinstance(response, dict) or response.get('model') != payload['model']:
        raise ValueError('vLLM response does not identify the pinned model')
    choices = response.get('choices')
    if not isinstance(choices, list) or len(choices) != payload['n']:
        raise ValueError('vLLM response has the wrong number of choices')
    if payload['n'] == 1 and choices[0].get('index') != 0:
        raise ValueError('Independent request did not return a choice at index zero')
    usage = api_usage(response)
    if usage is None:
        raise ValueError('vLLM response omitted token usage')
    return {'request': payload, 'response': response, 'usage': usage, 'http_seconds': elapsed}


def snapshot(base):
    with urlopen(base.removesuffix('/v1') + '/metrics', timeout=TIMEOUT) as stream:
        return metrics_snapshot(stream.read().decode('utf-8'))


def measured_work(before, base, usage):
    # Current vLLM may publish results after returning the response.
    for attempt in range(20):
        if attempt:
            sleep(0.1)
        work = engine_work(before, snapshot(base), usage)
        if (work['locally_computed_tokens'] is not None
                and work['counter_deltas'].get('requests_finished') == SAMPLES):
            return work
    return work


def collect(row, arm, base, model, seed, namespace):
    payloads = requests_for(compact_prompt(row), model, arm, seed, namespace)
    before = snapshot(base)
    if any(before.get(key) != 0 for key in ('running', 'waiting')):
        raise RuntimeError('Request control requires an idle, exclusive engine')

    started = perf_counter()
    if arm == 'cold_parallel':
        with ThreadPoolExecutor(max_workers=SAMPLES) as pool:
            receipts = list(pool.map(lambda payload: post(base, payload), payloads))
    else:
        receipts = [post(base, payload) for payload in payloads]

    if arm == 'packed':
        combined = receipts[0]['response']
    else:
        combined = {'choices': [{**receipt['response']['choices'][0], 'index': index}
                                for index, receipt in enumerate(receipts)]}
    decision = evaluate_choices(row, combined, SAMPLES)
    route_wall = perf_counter() - started

    usage = {key: sum(receipt['usage'][key] for receipt in receipts)
             for key in ('prompt_tokens', 'completion_tokens', 'total_tokens')}
    input_lengths = {receipt['usage']['prompt_tokens'] for receipt in receipts}
    if len(input_lengths) != 1:
        raise RuntimeError('Independent copies of the same prompt used differing input lengths')
    prompt_tokens = input_lengths.pop()
    work = measured_work(before, base, usage)
    deltas = work['counter_deltas']
    hits = deltas.get('prompt_local_cache_hit_tokens')
    computed = work['locally_computed_prefill_tokens']
    measurement_error = None
    if computed is None or deltas.get('requests_finished') != SAMPLES:
        measurement_error = 'Could not reconcile four finished engine branches and generated usage'
    elif (hits is None or deltas.get('prompt_external_kv_transfer_tokens') != 0
            or deltas.get('prompt_tokens') != SAMPLES * prompt_tokens
            or computed + hits != SAMPLES * prompt_tokens):
        measurement_error = 'Prefill counters do not account for four local prompts'
    elif ((arm == 'cold_parallel' and hits != 0)
            or (arm == 'shared_serial' and hits <= 0)):
        measurement_error = 'Observed cache hits did not match the intended cache condition'
    return {'arm': arm, 'id': row['id'], 'dataset': row['dataset'], 'report': row['report'],
            'posts': len(receipts), 'prompt_tokens_per_branch': prompt_tokens,
            'call_receipts': receipts, 'decision': decision, 'usage': usage,
            'route_wall_seconds': route_wall, 'engine_work': work,
            'measurement_error': measurement_error}


def program_identity(packed, arm):
    choices = zip(packed['decision']['samples'], arm['decision']['samples'])
    comparable = identical = 0
    for left, right in choices:
        a, b = left.get('submission'), right.get('submission')
        if not (a and b and a.get('program') and b.get('program')):
            continue
        comparable += 1
        identical += (a['program'], a['scale']) == (b['program'], b['scale'])
    return {'comparable_program_pairs': comparable, 'identical_program_pairs': identical,
            'program_identity_rate': identical / comparable if comparable else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--base', required=True, type=local_endpoint)
    parser.add_argument('--model', required=True)
    parser.add_argument('--serving-profile', required=True, type=Path)
    parser.add_argument('--metric-dir', required=True, type=Path)
    parser.add_argument('--per-dataset', type=int, default=8)
    parser.add_argument('--seed', type=int, default=20261127)
    args = parser.parse_args()
    if args.per_dataset < 1:
        parser.error('--per-dataset must be positive')

    public, gold, identity = read_panel(args.panel, None)
    rows = select_rows(public, args.per_dataset, args.seed)
    profile = json.loads(args.serving_profile.read_text(encoding='utf-8'))
    if profile.get('model') != args.model:
        parser.error('serving profile model does not match --model')
    finqa.executor()
    _metric_type(args.metric_dir)

    args.output.mkdir(parents=True, exist_ok=False)
    run_salt = uuid4().hex
    freeze(args.output / 'run.json', {
        'schema': 'finance-prefill-request-control-v1',
        'panel_sha256': identity,
        'serving_profile_sha256': digest_file(args.serving_profile),
        'runner_sha256': digest_file(Path(__file__)),
        'helper_sha256': {name: digest_file(Path(__file__).with_name(name))
                          for name in ('compact_consensus.py', 'table_scope_replay.py', 'scoring.py')},
        'model': args.model, 'base': args.base, 'per_dataset': args.per_dataset,
        'selected_ids': [[row['dataset'], row['id']] for row in rows],
        'temperature': TEMPERATURE, 'max_tokens': MAX_TOKENS, 'samples': SAMPLES,
        'arms': list(ARMS), 'seed': args.seed, 'run_salt': run_salt,
        'seed_contract': 'Independent seeds use the packed seed plus branch index, matching '
                         'the verified serving image. Batching can change generated programs.',
        'wall_contract': 'HTTP group start through execution-based selection. '
                         'Engine counter collection and reference scoring are separate.',
    })

    grouped = {dataset: {arm: [] for arm in ARMS} for dataset in ('finqa', 'tatqa')}
    with (args.output / 'cases.jsonl').open('x', encoding='utf-8') as stream:
        for index, row in enumerate(rows):
            offset = index % len(ARMS)
            cases = {}
            for arm in ARMS[offset:] + ARMS[:offset]:
                salt = sha256(f'{run_salt}:{index}:{arm}'.encode()).hexdigest()
                case = collect(row, arm, args.base, args.model, args.seed + index * 8, salt)
                key = row['dataset'], row['id']
                case['score'] = grade_choices(row, case['decision'], gold[key], args.metric_dir)
                cases[arm] = case
                print(json.dumps(case, ensure_ascii=False, allow_nan=False), file=stream, flush=True)
                if case['measurement_error']:
                    raise RuntimeError(f'{arm}: {case["measurement_error"]}')

            if len({case['prompt_tokens_per_branch'] for case in cases.values()}) != 1:
                raise RuntimeError('Matched arms used different logical prompt tokens')
            for arm, case in cases.items():
                comparison = program_identity(cases['packed'], case)
                comparison.update(id=row['id'], reference_arm='packed', compared_arm=arm)
                case['program_comparison'] = comparison
                grouped[row['dataset']][arm].append(case)

    summary = {}
    for dataset, arms in grouped.items():
        summary[dataset] = {}
        for arm, cases in arms.items():
            packed_correct = [case['score']['strict_executable'] for case in arms['packed']]
            correctness = [case['score']['strict_executable'] for case in cases]
            comparisons = [case['program_comparison'] for case in cases]
            comparable = sum(item['comparable_program_pairs'] for item in comparisons)
            identical = sum(item['identical_program_pairs'] for item in comparisons)
            summary[dataset][arm] = {
                **summarize(cases),
                'http_posts': sum(case['posts'] for case in cases),
                'engine_cache_hit_tokens': sum(case['engine_work']['counter_deltas'][
                    'prompt_local_cache_hit_tokens'] for case in cases),
                'paired_vs_packed': {
                    'recovered': sum(after and not before for before, after in zip(packed_correct, correctness)),
                    'regressed': sum(before and not after for before, after in zip(packed_correct, correctness)),
                    'comparable_program_pairs': comparable,
                    'identical_program_pairs': identical,
                    'program_identity_rate': identical / comparable if comparable else None,
                    'program_identity_by_item': comparisons,
                },
            }
    freeze(args.output / 'summary.json', summary)


if __name__ == '__main__':
    main()
