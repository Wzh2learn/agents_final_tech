"""Regrade the two fixed native n=4 temperatures on the frozen TRAIN112 panel."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import mean, median

import compact_consensus as native
import scoring
import table_scope_replay
from benchmark_actions import digest_file, load_lines, read_panel
from compact_frontier import local_choice_index
from diagnose import paired_effect


TEMPERATURES = (0.60, 0.30)
COUNTS = {'finqa': 16, 'tatqa': 96}
SETTINGS = {'n': 4, 'max_tokens': 80, 'seed': 20261127, 'workers': 1, 'model': 'oda-compact-joint',
            'planned': False, 'shared_request_cache': False, 'without_logprobs': False,
            'measure_exclusive_engine': True}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def load_arm(directory, meta, temperature, public, gold):
    archived = load_lines(directory / 'cases.jsonl')
    if len(archived) != len(public):
        raise ValueError('Native arm does not cover TRAIN112')
    groups = defaultdict(list)
    results = []
    metric_dir = Path(meta['metric_dir'])
    for index, (row, case) in enumerate(zip(public, archived, strict=True)):
        key = row['dataset'], row['id']
        salt = sha256(f"{meta['run_salt']}:{index}:4".encode()).hexdigest()
        request = native.compact_request(native.compact_prompt(row), meta['model'], n=4,
                                         max_tokens=meta['max_tokens'], temperature=temperature,
                                         seed=meta['seed'] + 8 * index, cache_salt=salt)
        if (case['transport'] != 'vllm_chat_nonstream' or case['n'] != 4 or case['report'] != row['report']
                or (case['dataset'], case['id']) != key or case['request'] != request
                or case['response']['model'] != meta['model']):
            raise ValueError(f'Native identity or request differs at row {index}')
        decision = native.evaluate_choices(row, case['response'], 4)
        graded = native.grade_choices(row, decision, gold[key], metric_dir)
        if decision != case['decision'] or graded != case['score']:
            raise ValueError(f'Native candidate execution or scoring differs at row {index}')
        votes = {tuple(sample['vote_key']) for sample in decision['samples'] if sample['status'] == 'executed'}
        selected = local_choice_index(decision, rerank=True)
        labels = graded['correct_by_index']
        usage, work = case['usage'], case['engine_work']
        wall = case['model_wall_seconds'], case['route_wall_seconds']
        if (usage != native.api_usage(case['response']) or not all(isfinite(value) and value >= 0 for value in wall)
                or wall[0] > wall[1]
                or (work is not None and native.engine_work(work['before'], work['after'], usage) != work)):
            raise ValueError(f'Native usage, engine counters or wall receipt differs at row {index}')
        groups[row['dataset']].append(case)
        results.append({'correct': selected is not None and labels[selected], 'any_correct': any(labels),
                        'unanimous_wrong': decision['vote_support'] == 4 and not any(labels),
                        'distinct_votes': len(votes)})
    summaries = {f'{dataset}/n4': native.summarize(cases) for dataset, cases in groups.items()}
    if read_json(directory / 'summary.json') != summaries:
        raise ValueError('Native arm summary differs from the complete case receipts')
    costs = {}
    for dataset, cases in groups.items():
        summary = summaries[f'{dataset}/n4']
        costs[dataset] = {key: summary[key] for key in ('known_api_usage', 'known_engine_work', 'api_tokens',
                                                         'engine_compute_tokens', 'engine_prefill_tokens',
                                                         'total_route_wall_seconds', 'p50_route_wall_seconds',
                                                         'p95_route_wall_seconds')}
        costs[dataset]['mean_model_wall_seconds'] = mean(case['model_wall_seconds'] for case in cases)
        costs[dataset]['p50_model_wall_seconds'] = median(case['model_wall_seconds'] for case in cases)
        costs[dataset]['mean_route_wall_seconds'] = summary['total_route_wall_seconds'] / len(cases)
        costs[dataset]['unknown_api_usage'] = len(cases) - summary['known_api_usage']
        costs[dataset]['unknown_engine_work'] = len(cases) - summary['known_engine_work']
    return results, costs


def paired_slice(pairs):
    examples = [(report, {'baseline': old, 'candidate': new}) for report, old, new in pairs]
    draws = 10000
    accuracy, coverage = (paired_effect(examples, (('candidate', metric), ('baseline', metric)), draws)
                          for metric in ('correct', 'any_correct'))
    arms = {}
    for side, name in enumerate(('t0.60', 't0.30'), start=1):
        rows = [pair[side] for pair in pairs]
        arms[name] = {key: sum(row[key] for row in rows)
                      for key in ('correct', 'any_correct', 'unanimous_wrong', 'distinct_votes')}
        arms[name]['distinct_executed_vote_keys_per_case_histogram'] = dict(sorted(
            Counter(row['distinct_votes'] for row in rows).items()))
    return {'questions': accuracy['n'], 'report_clusters': accuracy['reports'], 'arms': arms,
            'recovered': accuracy['gains'], 'harmed': accuracy['losses'], 'accuracy_delta_pp': accuracy['net_pp'],
            'coverage_delta_pp': coverage['net_pp'], 'accuracy_interval_95_pp': accuracy['paired_cluster_percentile_95_pp'],
            'coverage_interval_95_pp': coverage['paired_cluster_percentile_95_pp'], 'bootstrap_draws': draws}


def compare(protocol_path, run):
    protocol = read_json(protocol_path)
    if ((run / 'restore.status').read_text(encoding='utf-8').strip() != 'ready'
            or protocol['serving_temperature_arms'] != list(TEMPERATURES) or protocol['settings'] != SETTINGS
            or protocol['model_request_budget'] != 224 or protocol['campus_model_request_budget'] != 0
            or protocol['panel_counts'] != COUNTS or protocol['panel_groups'] != 112):
        raise ValueError('Expected restored service and the fixed TRAIN112 temperature protocol')
    public, gold, identity = read_panel(Path(protocol['panel']), None)
    if (identity != protocol['panel_sha256'] or Counter(row['dataset'] for row in public) != COUNTS
            or len({(row['dataset'], row['report']) for row in public}) != protocol['panel_groups']):
        raise ValueError('TRAIN112 panel hashes, sizes or independent reports differ')
    profile_path = run / 'serving_profile.json'
    profile = read_json(profile_path)
    if (profile['model'] != SETTINGS['model']
            or profile['training_result_sha256'] != protocol['adapter_training_result_sha256']):
        raise ValueError('Serving profile does not bind the frozen control checkpoint')
    sources = {field: digest_file(Path(module.__file__)) for field, module in
               (('runner_sha256', native), ('compiler_sha256', table_scope_replay), ('scorer_sha256', scoring))}
    if sources['runner_sha256'] != protocol['analysis_entry_sha256']:
        raise ValueError('Use the exact frozen native runner and scorer checkout')
    expected = {**SETTINGS, **sources, 'n': [SETTINGS['n']], 'panel_sha256': identity,
                'serving_profile_sha256': digest_file(profile_path), 'dataset': None}
    arms = [run / f't{temperature:.2f}' for temperature in TEMPERATURES]
    records = [read_json(directory / 'run.json') for directory in arms]
    for directory, meta, temperature in zip(arms, records, TEMPERATURES, strict=True):
        if (any(meta[key] != value for key, value in expected.items()) or meta['temperature'] != temperature
                or Path(meta['panel']).resolve() != Path(protocol['panel']).resolve()
                or Path(meta['serving_profile']).resolve() != profile_path.resolve()
                or Path(meta['output']).resolve() != directory.resolve()):
            raise ValueError('Native arm settings disagree with the frozen protocol')
    varying = {'temperature', 'run_salt', 'output'}
    comparable = [{key: value for key, value in meta.items() if key not in varying} for meta in records]
    if comparable[0] != comparable[1] or records[0]['run_salt'] == records[1]['run_salt']:
        raise ValueError('Only temperature, separate output and no-cross-arm cache salt may vary')
    (old, old_cost), (new, new_cost) = [load_arm(directory, meta, temperature, public, gold)
                                       for directory, meta, temperature in zip(arms, records, TEMPERATURES, strict=True)]
    groups = defaultdict(list)
    for row, baseline, candidate in zip(public, old, new, strict=True):
        groups[row['dataset']].append((row['report'], baseline, candidate))
    report = {}
    for dataset, pairs in groups.items():
        report[dataset] = paired_slice(pairs)
        for name, cost in (('t0.60', old_cost), ('t0.30', new_cost)):
            report[dataset]['arms'][name].update(cost[dataset])
    return {'protocol_sha256': digest_file(protocol_path), 'serving_profile_sha256': expected['serving_profile_sha256'],
            'panel_sha256': identity, 'model_requests': 2 * len(public), 'dataset_results': report,
            'interval_method': 'Paired report-cluster percentile bootstrap, marginal 95% intervals',
            'wall_scope': 'Native per-call model and full local route wall; excludes cooldown, loading and restoration'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--protocol', type=Path, required=True)
    parser.add_argument('--run', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(compare(args.protocol, args.run), indent=2, allow_nan=False, sort_keys=True))


if __name__ == '__main__':
    main()
