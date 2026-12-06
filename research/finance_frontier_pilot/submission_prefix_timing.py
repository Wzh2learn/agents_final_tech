"""Collect only the paper's original-weight prefix and the 26 direct 502 follow-ups."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import mean, median
from threading import Lock
from types import SimpleNamespace

from benchmark_actions import digest_file, freeze, read_panel
from live_compact_teacher import gate_profile
from live_policy_timing import (
    JOINT_N, JOINT_RATE, JOINT_SEED, THERMAL_CLOUD_AWARE_DUTY, bounded_steady_arm,
    grade_timed_route, measure_route, thermal_arm_guard, validate_official_panel,
)
import school_benchmark as school


PRIVATE = Path.home() / 'wzh/research_evidence'
STUDY = PRIVATE / 'finance_frontier_joint_compact_20261127_v1'
BENCHMARK = PRIVATE / 'finance_frontier_benchmark_20261120_v2'
METRIC = PRIVATE / 'agent_learning_20261030/tools/tatqa/870accc41953dcde885aabeb963d94aabdc0fbc3'
GUARD = Path.home() / 'wzh/thermal/gb10_thermal_guard.py'
PREFIX = {'finqa': 96, 'tatqa': 64}
HISTORICAL_CHARGE = 60_404_610
ORIGINAL_PROFILE = '13ef9f4e90d29fc150ad63dd7a5c5224b0039a8ac0f92567696693514473a409'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def accepted_inputs(public, gold, panel, provider_path):
    public_by_key = {(row['dataset'], row['id']): row for row in public}
    accepted, outage, old, plans = {}, [], {}, {}
    driver = Path(__file__).resolve().parent
    policy_keys = ('table_scope_replay.py', 'scoring.py')
    for dataset, n in PREFIX.items():
        root = BENCHMARK / f'joint_full_timing_{dataset}_k4_bounded_thermal_v3'
        plan = load(root / 'joint_plan.json')
        if (load(root / 'progress.json')['complete_paired_questions'] != n
                or plan['panel'] != panel or plan['joint_workers'] != 4
                or plan['gate_n'] != JOINT_N or plan['gate_rate'] != JOINT_RATE
                or plan['managed_profile_sha256'][school.campus.MODEL] != digest_file(provider_path)
                or any(plan['driver_sha256'][k] != digest_file(driver / k) for k in policy_keys)):
            raise ValueError(f'{dataset}: the accepted protocol differs from the paper probe')
        plans[dataset] = digest_file(root / 'joint_plan.json')
        validate_official_panel(BENCHMARK, dataset, [row for row in public if row['dataset'] == dataset], gold)
        ordered = [case['id'] for case in plan['case_order'][:n]]
        expected = set(ordered)
        for shard in sorted((root / 'shards').iterdir()):
            source, receipt = shard / 'outcomes.jsonl', shard / 'collection.json'
            if not source.is_file() or not receipt.is_file():
                continue
            counts = load(receipt)
            if counts['complete_paired_questions'] != counts['planned_questions']:
                continue
            for line in source.read_text(encoding='utf-8').splitlines():
                row = json.loads(line)
                key = dataset, row['id']
                if row['complete_pair'] and row['id'] in expected:
                    if key in old:
                        raise ValueError(f'{dataset}: duplicate accepted record')
                    old[key] = row['policies']
                    if dataset == 'tatqa':
                        direct = row['policies']['deepseek-direct']['calls'][school.campus.MODEL]
                        provider = load(shard / direct['path'])['metered_result']['provider']
                        if provider['http_status'] == 502:
                            outage.append(key)
        if not all((dataset, ident) in old for ident in ordered):
            raise ValueError(f'{dataset}: a row lacks an accepted eight-arm receipt')
        accepted[dataset] = [public_by_key[dataset, ident] for ident in ordered]
    if len(outage) != 26:
        raise ValueError('Expected exactly 26 TAT-QA direct DeepSeek HTTP 502s')
    failed = set(outage)
    return accepted, [row for row in accepted['tatqa'] if ('tatqa', row['id']) in failed], old, plans


def stats(items):
    measured = [item for item in items if item['status'] == 'complete']
    costs = [item['cost'] for item in measured]
    latencies = [item['wall_seconds'] for item in measured]
    return {
        'n': len(items), 'complete': len(measured),
        'correct': sum(item['result']['strict'] and item['result']['executable'] for item in measured),
        'known_tokens': sum(cost['known_tokens'] for cost in costs),
        'fully_metered': sum(cost['total_tokens'] is not None for cost in costs),
        'mean_seconds': mean(latencies) if latencies else None,
        'median_seconds': median(latencies) if latencies else None,
        'teacher_routes': sum(school.campus.MODEL in item['calls'] for item in measured),
    }


def closed_pairs(source, contract, accepted):
    """Reuse complete two-arm blocks only. Keep partial attempts in their original ledger."""
    if source is None:
        return []
    source = source.resolve()
    if not source.is_relative_to(STUDY / 'serving'):
        raise ValueError('Resume measurements must come from the private paper-timing directory')
    old = load(source / 'run.json')
    if any(old.get(field) != value for field, value in contract.items()):
        raise ValueError('The previous timing run used a different treatment or panel')
    rows = {}
    for line in (source / 'routes.jsonl').read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        key = row['dataset'], row['arm'], row['id']
        if key in rows:
            raise ValueError('Duplicate previous timing route')
        rows[key] = row
    paired = []
    for dataset, items in accepted.items():
        for offset in range(0, len(items), 32):
            block = offset // 32
            keys = [(dataset, arm, row['id']) for arm in ('n1', 'n4') for row in items[offset:offset+32]]
            if all((source / f'{dataset}_{block}_{arm}.json').is_file() for arm in ('n1', 'n4')) and all(
                    key in rows and rows[key]['status'] == 'complete' and rows[key]['block'] == block for key in keys):
                paired.extend({**rows[key], 'prior_receipts': str(source)} for key in keys)
    return paired


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--serving', type=Path, help='Omit for the standalone 26-request direct follow-up')
    parser.add_argument('--continue-from', type=Path, help='Resume from previously closed two-arm blocks')
    args = parser.parse_args()
    root = args.out.resolve()
    if not root.is_relative_to(STUDY / 'serving') or not (STUDY / 'serving/official_timing_queue_retired.json').is_file():
        parser.error('requires a new private output for the retired full queue')

    gate_path = STUDY / 'serving/queued_official_v1/train_gate.json'
    gate = load(gate_path)
    reference_path = STUDY / 'serving/official_v1/serving_profile.json'
    reference = load(reference_path)
    if digest_file(reference_path) != ORIGINAL_PROFILE:
        raise ValueError('The saved serving configuration is not the original 3,000-example profile')
    profiles = {n: gate_profile(gate, reference, ORIGINAL_PROFILE, n, JOINT_RATE) for n in (1, JOINT_N)}
    if args.serving and load(args.serving) != reference:
        raise ValueError('The live adapter, runtime, and settings must equal the original 3,000-example serving profile')
    provider_path = BENCHMARK / 'managed_profiles' / f'{school.campus.MODEL}.json'
    provider_profile = school.read_profile(provider_path, digest_file(provider_path))
    public, gold, panel = read_panel(BENCHMARK / 'panel/eval', None)
    accepted, outage, old, plans = accepted_inputs(public, gold, panel, provider_path)
    n_values = (1, JOINT_N) if args.serving else ()
    contract = {'prefix': PREFIX, 'accepted_plans': plans, 'original_serving': ORIGINAL_PROFILE,
                'gate': digest_file(gate_path), 'provider': digest_file(provider_path),
                'sampling': list(n_values), 'follow_up_only': not args.serving,
                'scheduled_direct_requests': 0 if args.serving else len(outage), 'workers': 4}
    reused = closed_pairs(args.continue_from, contract, accepted)
    if args.continue_from and (not args.serving or not reused):
        raise ValueError('A continuation requires live serving and at least one closed paired block')
    if args.check:
        print(json.dumps({**contract, 'direct_502': len(outage), 'reused_routes': len(reused)}))
        return
    root.mkdir(mode=0o700)
    run = root / 'run.json'
    max_work = 2700 if args.continue_from else THERMAL_CLOUD_AWARE_DUTY['max_work_seconds']
    freeze(run, {**contract, 'reused_routes': len(reused), 'thermal_elapsed_limit_seconds': max_work})
    run_digest = digest_file(run)
    seed = {row['id']: JOINT_SEED + 8 * i for i, row in enumerate(public)}
    base = 'http://127.0.0.1:18157/v1'
    config = SimpleNamespace(base=base, opencode=Path.home() / '.opencode/bin/opencode',
                             metric_dir=METRIC, compare_baselines=False, retry_bun_startup=False)
    lock = Lock()
    entries = {(row['dataset'], row['id'], row['arm']): row for row in reused}
    thermal = thermal_arm_guard(GUARD, root / 'thermal.jsonl',
                               {**THERMAL_CLOUD_AWARE_DUTY, 'max_work_seconds': max_work,
                                'script_sha256': digest_file(GUARD)})
    key = os.environ.get('BUPT_API_KEY')
    if not key:
        raise ValueError('The authorized campus key is missing from the model process environment')

    with closing(school.campus.BatchBudget(PRIVATE / '.finance_frontier_campus_budget')) as budget:
        freeze(budget.root / 'opening.json', {'project_cap': school.PROJECT_CAP,
                                              'historical_charged_tokens': HISTORICAL_CHARGE})
        opening_posts, opening_tokens = school.charged(budget.rows)
        budget.posts = opening_posts + (320 if args.serving else len(outage))
        budget.tokens = min(school.PROJECT_CAP - HISTORICAL_CHARGE, opening_tokens + 3_000_000)
        if not school.has_gateway_capacity(budget):
            raise RuntimeError('The research ledger cannot admit the measurement')

        def capture(rows, name, n, block):
            role = 'joint-compact' if args.serving else 'deepseek-direct'
            here = root / rows[0]['dataset'] / name
            identity = sha256(f'{run_digest}:{name}'.encode()).hexdigest()
            joint = (gate, profiles[n], SimpleNamespace(base=base, n=n, rate=JOINT_RATE, timeout=120,
                                                       rerank=n != 1), seed)

            def measure(row, mode, *, actor_slot, **timing):
                return measure_route(config, here, row, mode, {'solve': None},
                                     {school.campus.MODEL: provider_profile}, budget, key,
                                     identity, None, joint, **timing)

            check = (lambda: thermal(role)) if args.serving else (lambda: {'thermal_wait_seconds': 0})
            outcomes, batch_wall, boundary = bounded_steady_arm(
                pool, [(row, None) for row in rows], role, measure, 4, lock, check, 4,
            )
            for index, result in sorted(outcomes.items()):
                row = rows[index]
                receipt = grade_timed_route(config, row, gold, result)
                entries[row['dataset'], row['id'], name] = receipt
                stream.write(json.dumps({'dataset': row['dataset'], 'id': row['id'], 'arm': name,
                                         'block': block, **receipt}) + '\n')
            stream.flush()
            freeze(root / f'{rows[0]["dataset"]}_{block}_{name}.json',
                   {'batch_wall_seconds': batch_wall, 'thermal': boundary, 'requested_rows': len(rows),
                    **stats([item[0] for item in outcomes.values()])})
            if len(outcomes) != len(rows) or any(item[0]['status'] != 'complete' for item in outcomes.values()):
                raise RuntimeError(f'{name}: incomplete paired block {block}')
            print(f'{rows[0]["dataset"]} {block} {name}: {len(rows)} routes saved', flush=True)

        with ThreadPoolExecutor(max_workers=4) as pool, (root / 'routes.jsonl').open('x', encoding='utf-8') as stream:
            if args.serving:
                for row in reused:
                    stream.write(json.dumps(row) + '\n')
                stream.flush()
                for dataset, rows in accepted.items():
                    for offset in range(0, len(rows), 32):
                        block = offset // 32
                        for n in n_values if (block + (dataset == 'tatqa')) % 2 == 0 else n_values[::-1]:
                            selected = rows[offset:offset + 32]
                            if not all((dataset, row['id'], f'n{n}') in entries for row in selected):
                                capture(selected, f'n{n}', n, block)
            else:
                capture(outage, 'direct-502-followup', JOINT_N, 0)
        final_posts, final_tokens = school.charged(budget.rows)
    summary = {}
    for dataset, rows in accepted.items():
        for name in [f'n{n}' for n in n_values] if args.serving else ['direct-502-followup']:
            items = [entries[dataset, row['id'], name] for row in rows if (dataset, row['id'], name) in entries]
            if items:
                summary.setdefault(dataset, {})[name] = stats(items)
    if not args.serving:
        failures = {row['id'] for row in outage}
        combined = [entries['tatqa', row['id'], 'direct-502-followup']
                    if row['id'] in failures else old['tatqa', row['id']]['deepseek-direct']
                    for row in accepted['tatqa']]
        summary['tatqa']['stitched-direct'] = {**stats(combined), 'mean_seconds': None, 'median_seconds': None}
    freeze(root / 'SUMMARY.json', {'results': summary, 'new_posts': final_posts - opening_posts,
                                  'charged_tokens': final_tokens - opening_tokens})
    print(json.dumps(summary), flush=True)


if __name__ == '__main__':
    main()
