"""Admit each K4 reservation against the accepted full-panel timing prefix."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re

from benchmark_actions import digest_file, read_panel
from live_policy_timing import (
    JOINT_N, JOINT_POLICIES, JOINT_RATE, JOINT_STEADY_PLAN, OFFICIAL_COUNTS,
    THERMAL_BOUNDED_DUTY, THERMAL_CLOUD_AWARE_DUTY, THERMAL_PILOT_DUTY,
    joint_history, joint_wave_cases, validate_official_panel,
)
from plot_frontiers import joint_workload_sha256


BLOCK = 32


@dataclass
class Prefix:
    root: Path
    plan: dict
    rows: list
    attempts: int


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def accepted_prefix(benchmark, namespace, dataset, panel, endpoint, thermal):
    root = benchmark / namespace
    if root.is_symlink():
        raise ValueError(f'{namespace}: a timing namespace must not be a symlink')
    if not root.exists():
        return None
    plan_path = root / 'joint_plan.json'
    plan = read(plan_path)
    if plan.get('thermal_guard') != thermal:
        raise ValueError(f'{namespace}: frozen thermal configuration differs from the requested profile')
    public, gold, panel_identity = panel
    public = [row for row in public if row['dataset'] == dataset]
    source = validate_official_panel(benchmark, dataset, public, gold)
    order = [{'id': row['id'], 'report': row['report'], 'policy_order': list(arms)}
             for row, arms in joint_wave_cases(public, BLOCK)]
    transport = plan['transport_relocation']
    if (plan['schema'] != JOINT_STEADY_PLAN or plan['dataset'] != dataset
            or plan['joint_workers'] != 4 or plan['joint_steady_block'] != BLOCK
            or plan['panel'] != panel_identity or plan['official_source'] != source
            or plan['case_order'] != order or tuple(plan['policies']) != JOINT_POLICIES
            or plan['gate_n'] != JOINT_N or plan['gate_rate'] != JOINT_RATE
            or plan['endpoint'] != endpoint or transport['live_endpoint'] != endpoint
            or transport['archived_endpoint'] != 'http://127.0.0.1:18157/v1'):
        raise ValueError(f'{namespace}: expected the frozen four-slot official workload')
    plan_hash = digest_file(plan_path)
    rows, attempts = joint_history(root / 'shards', plan, plan_hash)
    n = len(rows)
    if read(root / 'progress.json') != {
        'planned_questions': OFFICIAL_COUNTS[dataset], 'complete_paired_questions': n,
        'attempts': attempts, 'next_offset': n, 'joint_plan_sha256': plan_hash,
    }:
        raise ValueError(f'{namespace}: published progress differs from the reconciled prefix')
    return Prefix(root, plan, rows, attempts)


def bind_block(prefix, attempt, start, count, receipt):
    if attempt < 0 or start < 0 or count < 1:
        raise ValueError('Reservation has no accepted block at the requested offset')
    shard = prefix.root / 'shards' / f'{attempt:05d}'
    contract = read(shard / 'run.json')
    identity = (receipt / 'container.id').read_text(encoding='utf-8').strip()
    profile = digest_file(receipt / 'serving_profile.json')
    with (shard / 'outcomes.jsonl').open(encoding='utf-8') as stream:
        rows = [json.loads(line) for line in stream]
    if (not re.fullmatch(r'[a-f0-9]{64}', identity) or contract['transport_container_id'] != identity
            or profile != prefix.plan['transport_relocation']['live_serving_sha256']
            or contract['case_offset'] != start or len(contract['case_order']) != count
            or len(rows) != count or rows != prefix.rows[start:start + count]):
        raise ValueError(f'{receipt}: reservation does not own the exact accepted block at {start}')


def require_restored(receipt):
    if (receipt / 'restore.status').read_text(encoding='utf-8').strip() != 'ready':
        raise ValueError(f'{receipt}: original serving did not restore')


def verify_pilot(prefix, receipt):
    if prefix is None or len(prefix.rows) < BLOCK:
        raise ValueError('The isolated TAT-QA thermal pilot has not accepted its first 32 cases')
    require_restored(receipt)
    control = receipt.parent / 'joint_preference_control_calibration_v1'
    if (prefix.plan['serving_sha256'] != digest_file(control / 'serving_profile.json')
            or prefix.plan['gate_sha256'] != digest_file(control / 'train_gate.json')):
        raise ValueError('The pilot must use the frozen control serving and gate')
    bind_block(prefix, 0, 0, BLOCK, receipt)
    arms = prefix.rows[0]['arm_batches'].values()
    thermal = prefix.plan['thermal_guard']
    if thermal['schema'] in (THERMAL_BOUNDED_DUTY['schema'], THERMAL_CLOUD_AWARE_DUTY['schema']):
        waits = (group for arm in arms for group in arm['thermal_groups'])
        minima = (thermal['cooldown_seconds'], thermal['unsafe_cooldown_seconds'])
    else:
        waits = iter(arms)
        minima = (thermal['cooldown_seconds'],)
    if not any(wait['thermal_cooldown_seconds'] in minima
               and wait['thermal_wait_seconds'] >= wait['thermal_cooldown_seconds'] for wait in waits):
        raise ValueError('The accepted pilot did not record its required cooldown')


def verify_advance(prefix, expected, receipt):
    if prefix is None or len(prefix.rows) != expected or expected <= 0:
        raise ValueError(f'Expected exactly {expected} accepted cases after the reservation')
    require_restored(receipt)
    count = expected % BLOCK or BLOCK
    if (receipt / 'block_01').exists() or (receipt / 'block_02').exists():
        if count != BLOCK:
            raise ValueError('Two-block reservations require two full blocks')
        bind_block(prefix, prefix.attempts - 2, expected - 2 * BLOCK, BLOCK, receipt / 'block_01')
        receipt = receipt / 'block_02'
    bind_block(prefix, prefix.attempts - 1, expected - count, count, receipt)


def namespace_name(value):
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', value):
        raise argparse.ArgumentTypeError('expected one directory name')
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--benchmark', type=Path, required=True)
    for name in ('finqa', 'tatqa', 'pilot-namespace'):
        parser.add_argument(f'--{name}', type=namespace_name, required=True)
    for name in ('pilot-receipt', 'thermal-guard', 'reference-profile', 'gate'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--thermal-bounded-admission', action='store_true')
    parser.add_argument('--thermal-cloud-aware-admission', action='store_true')
    command = parser.add_subparsers(dest='command', required=True)
    command.add_parser('next')
    check = command.add_parser('check')
    check.add_argument('--dataset', choices=OFFICIAL_COUNTS, required=True)
    check.add_argument('--expected-offset', type=int, required=True)
    check.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    if args.finqa in (args.tatqa, args.pilot_namespace) or not 1024 <= args.port <= 65535 or args.port == 18157:
        parser.error('use distinct dataset namespaces and a private non-reference port')
    if args.thermal_cloud_aware_admission and not args.thermal_bounded_admission:
        parser.error('--thermal-cloud-aware-admission requires --thermal-bounded-admission')
    try:
        benchmark = args.benchmark.resolve(strict=True)
        panel = read_panel(benchmark / 'panel/eval', None)
        endpoint = f'http://127.0.0.1:{args.port}/v1'
        duty = THERMAL_BOUNDED_DUTY if args.thermal_bounded_admission else THERMAL_PILOT_DUTY
        if args.thermal_cloud_aware_admission:
            duty = THERMAL_CLOUD_AWARE_DUTY
        thermal = {**duty, 'script_sha256': digest_file(args.thermal_guard)}
        pilot = accepted_prefix(benchmark, args.pilot_namespace, 'tatqa', panel, endpoint, thermal)
        verify_pilot(pilot, args.pilot_receipt)
        targets = {
            'finqa': accepted_prefix(benchmark, args.finqa, 'finqa', panel, endpoint, thermal),
            'tatqa': pilot if args.tatqa == args.pilot_namespace else
            accepted_prefix(benchmark, args.tatqa, 'tatqa', panel, endpoint, thermal),
        }
        expected = (digest_file(args.reference_profile), digest_file(args.gate))
        if any((prefix.plan['serving_sha256'], prefix.plan['gate_sha256']) != expected
               for prefix in targets.values() if prefix is not None):
            raise ValueError('An official timing prefix belongs to a different selected adapter or gate')
        workloads = {joint_workload_sha256(prefix.plan) for prefix in targets.values() if prefix is not None}
        if len(workloads) > 1:
            raise ValueError('The two official timing prefixes have different shared workloads')
        if args.command == 'check':
            verify_advance(targets[args.dataset], args.expected_offset, args.receipt)
            return
        offsets = {name: len(prefix.rows) if prefix else 0 for name, prefix in targets.items()}
        remaining = [name for name, offset in offsets.items() if offset < OFFICIAL_COUNTS[name]]
        if not remaining:
            print('complete')
        else:
            dataset = min(remaining, key=offsets.__getitem__)
            offset = offsets[dataset]
            count = OFFICIAL_COUNTS[dataset] - offset
            print(dataset, offset, 2 * BLOCK if count >= 2 * BLOCK else min(count, BLOCK))
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise SystemExit(f'K4 resume check failed: {error}') from error


if __name__ == '__main__':
    main()
