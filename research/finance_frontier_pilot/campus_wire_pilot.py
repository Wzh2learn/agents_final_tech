"""Measure the whole-call and source-bound campus locks on matched TRAIN questions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock
from time import monotonic

from benchmark_actions import deliver, digest_file, freeze, grade_case, read_panel
from run_pilot import paired_prompt, write_json
from scoring import _metric_type, public_execution
import school_benchmark as school
from table_scope_replay import public_contract


BENCHMARK = 'finance_frontier_benchmark_20261120_v2'
PANEL = Path('analysis/semantic_pair_extension_v1/panel')
METRIC = Path('agent_learning_20261030/tools/tatqa/870accc41953dcde885aabeb963d94aabdc0fbc3')
MODEL = school.campus.QWEN_MODEL
PROFILE_SHA256 = '4d1a4bcd775d9d2dfe2c4f271d85ea149600128c075ae0d98296630332e14ce8'
MAX_POSTS, TOKEN_CAP = 16, 500_000
ORDERS = ((0, 'whole_call'), (0, 'wire_only'), (1, 'wire_only'), (1, 'whole_call'))


def select_groups(rows):
    groups = [[], []]
    for dataset in ('finqa', 'tatqa'):
        ordered = sorted((r for r in rows if r['dataset'] == dataset), key=lambda r: (
            sha256(f'campus-wire-pilot-v1|{dataset}|{r["id"]}'.encode()).digest(), r['id']))
        selected, reports = [], set()
        for row in ordered:
            if row['report'] not in reports:
                selected.append(row)
                reports.add(row['report'])
            if len(selected) == 4:
                break
        if len(selected) != 4:
            raise ValueError(f'Need four distinct TRAIN reports in {dataset}')
        for index, group in enumerate(groups):
            group.extend(selected[index * 2:index * 2 + 2])
    return groups


def prepare(args, private):
    study = args.study.resolve(strict=True)
    panel = (study / PANEL).resolve(strict=True)
    output = args.run_dir.resolve()
    analysis = (private / BENCHMARK / 'analysis').resolve()
    serving = (study / 'serving').resolve()
    if (not study.is_relative_to(private) or not panel.is_relative_to(study)
            or output in (analysis, serving) or not (output.is_relative_to(analysis) or output.is_relative_to(serving))):
        raise ValueError('Use the private TRAIN panel and a distinct private analysis or serving run directory')
    if output.exists() and any(path.name != 'plan.json' for path in output.iterdir()):
        raise ValueError('The output contains a prior attempt or unrelated files')
    metric = (args.metric_dir or private / METRIC).resolve(strict=True)
    if not metric.is_relative_to(private):
        raise ValueError('The TAT-QA metric must be inside the private research evidence workspace')
    _metric_type(metric)
    opencode = args.opencode.resolve(strict=True)
    if not os.access(opencode, os.X_OK):
        raise ValueError('The archived OpenCode entry must be executable')
    profile_path = private / BENCHMARK / 'managed_profiles' / f'{MODEL}.json'
    profile, gateway = school.read_profile(profile_path, PROFILE_SHA256)
    if gateway['model_id'] != MODEL:
        raise ValueError('The managed Qwen profile is inconsistent')
    rows, gold, identity = read_panel(panel, None)
    groups = select_groups(rows)
    plan = {
        'schema': 'finance-campus-wire-cross-over-train-v1',
        'panel': str(panel), 'panel_files': identity, 'model': MODEL, 'profile_sha256': PROFILE_SHA256,
        'opencode_sha256': digest_file(opencode), 'opencode_path': str(opencode),
        'metric_sha256': {file.name: digest_file(file) for file in sorted(metric.glob('tatqa_*.py'))},
        'driver_sha256': {p.name: digest_file(p) for p in (
            Path(__file__), Path(school.__file__), Path(school.campus.__file__))},
        'historical_charged_tokens': school.RECORDED_PRIOR_CHARGE, 'max_posts': MAX_POSTS,
        'additional_charged_token_cap': TOKEN_CAP, 'workers': 4,
        'measurement': 'Fresh source admission through public compilation and execution. Scoring follows timing.',
        'prompt_contract': 'First Qwen qwen-first DSL prompt only, with no fallback or retry.',
        'pass_order': [{'group': group, 'mode': mode} for group, mode in ORDERS],
        'groups': [[{'dataset': r['dataset'], 'id': r['id'], 'report': r['report'],
                     'prompt_sha256': sha256(paired_prompt(r, 'dsl').encode()).hexdigest()} for r in group]
                   for group in groups],
    }
    return output, groups, gold, metric, opencode, profile, gateway, plan


def require_supervisor(private):
    guard = (Path.home() / 'wzh/thermal/gb10_thermal_guard.py').resolve(strict=True)
    hold = Path(os.environ.get('GB10_THERMAL_HOLD_FILE', ''))
    if not hold.is_absolute() or not hold.resolve().is_relative_to(private):
        raise RuntimeError('A private GB10 thermal supervisor hold file is required')
    pid = os.getppid()
    while pid > 1:
        proc = Path('/proc') / str(pid)
        argv = (proc / 'cmdline').read_bytes().split(b'\0')
        supervisor = argv[:argv.index(b'--')] if b'--' in argv else argv
        bound = [os.fsencode(guard), b'supervise', b'--hold-file', os.fsencode(hold)]
        if all(arg in supervisor for arg in bound):
            return guard, hold
        pid = next(int(line.split()[1]) for line in (proc / 'status').read_text().splitlines()
                   if line.startswith('PPid:'))
    raise RuntimeError('Execute under the existing GB10 thermal supervisor with its private hold file')


def sample_ready(guard, hold):
    if hold.exists() or hold.is_symlink():
        raise RuntimeError('GB10 thermal hold is active')
    reading = subprocess.run([sys.executable, '-B', str(guard), 'sample', '--nvidia-smi-telemetry'],
                             timeout=30, check=True, capture_output=True)
    if json.loads(reading.stdout)['status'] != 'READY':
        raise RuntimeError('GB10 is not ready for the next campus timing pass')


def measure(row, path, digest, opencode, kwargs, lock, started):
    prompt = paired_prompt(row, 'dsl')
    receipt = None
    try:
        if lock is None:
            receipt = school.fresh_managed_call(path, opencode, digest, prompt, **kwargs)
        else:
            with lock:
                if not school.has_gateway_capacity(kwargs['budget']):
                    raise school.campus.WireBudgetExhausted('batch hard cap before whole-call admission')
                receipt = school.fresh_managed_call(path, opencode, digest, prompt, **kwargs)
        reply = deliver(receipt)
        projected, submission, decision, _ = public_contract(
            row, reply, stopped=bool(reply) and receipt['finish'] == ['stop'])
        public_execution(projected, submission)
        return receipt, projected, {'submission': submission, 'decision': decision}, monotonic() - started, None
    except Exception as error:
        return receipt, None, None, monotonic() - started, type(error).__name__


def run_pass(root, slot, group_number, mode, rows, gold, metric, opencode, digest, kwargs, admission):
    budget = kwargs['budget']
    before = len(budget.rows)
    lock = Lock() if mode == 'whole_call' else None
    if lock is None:
        kwargs = {**kwargs, 'wire_admission': admission}
    pass_dir = root / 'passes' / f'{slot:02d}-{mode}'
    pass_dir.mkdir(parents=True, mode=0o700)
    start = monotonic()
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(measure, row, pass_dir / str(i), digest, opencode, kwargs, lock, monotonic())
                   for i, row in enumerate(rows)]
        results = [future.result() for future in futures]
    elapsed = monotonic() - start
    cases, bindings = [], set()
    for i, (row, (receipt, projected, selected, seconds, error)) in enumerate(zip(rows, results, strict=True)):
        key = row['dataset'], row['id']
        provider = None if receipt is None else receipt['provider']
        index = provider['index'] if provider else None
        prompt_hash = sha256(paired_prompt(row, 'dsl').encode()).hexdigest()
        if receipt is not None:
            source = pass_dir / str(i)
            binding = json.loads((source / 'request.json').read_text(encoding='utf-8'))
            archived = json.loads((source / 'provider_receipt.json').read_text(encoding='utf-8'))
            expected = dict(prompt_sha256=prompt_hash, run_contract=digest, actor='solve')
            if (binding != expected or archived['run_contract'] != digest or archived['metered_result'] != receipt
                    or archived['opencode_call_sha256'] != digest_file(source / 'call.json')
                    or (source / 'prompt.txt').read_text(encoding='utf-8') != paired_prompt(row, 'dsl') + '\n'):
                raise RuntimeError('Fresh call has an invalid source binding')
            if provider is not None:
                if not (before < index <= len(budget.rows)) or index in bindings or budget.rows[index - 1] != provider:
                    raise RuntimeError('Fresh call has an invalid or duplicate shared ledger binding')
                bindings.add(index)
            charged = [] if provider is None else [provider]
            if receipt['provider_posts'] != school.charged(charged)[0] or receipt['provider_posts'] > 1:
                raise RuntimeError('Fresh call has an invalid POST count')
        if selected is not None:
            selected = grade_case(row, gold[key], {'qwen': selected}, {'qwen': projected}, metric)['qwen']
        cases.append({
            'dataset': key[0], 'id': key[1], 'prompt_sha256': prompt_hash,
            'route_wall_seconds': seconds, 'error': error, 'ledger_index': index,
            'provider_receipt': str((pass_dir / str(i) / 'provider_receipt.json').relative_to(root))
            if receipt is not None else None,
            'http_status': provider.get('http_status') if provider else None,
            'provider_state': provider['state'] if provider else None,
            'provider_posts': receipt['provider_posts'] if receipt is not None else None,
            'usage': receipt['usage'] if receipt is not None else None,
            'exit_code': receipt['exit_code'] if receipt is not None else None,
            'finish': receipt['finish'] if receipt is not None else None,
            'error_count': len(receipt['errors']) if receipt is not None else None,
            'output_sha256': sha256(receipt['text'].encode()).hexdigest() if receipt is not None else None,
            'compiled': selected,
        })
    new_rows = budget.rows[before:]
    posts, debit = school.charged(new_rows)
    reconciled = budget.pending is None and bindings == {row['index'] for row in new_rows}
    details = {
        'group': group_number, 'mode': mode, 'pass_wall_seconds': elapsed, 'cases': cases,
        'new_posts': posts, 'new_gateway_debit': debit, 'ledger_reconciled': reconciled,
        'unbound_ledger_indices': sorted({row['index'] for row in new_rows} - bindings),
        'unknown_usage_calls': sum(row['state'] == 'unknown' for row in new_rows),
        'delivered_rows': sum(c['http_status'] == 200 and c['exit_code'] == 0 and c['error_count'] == 0 for c in cases),
        'strict_executable_rows': sum(bool(c['compiled'] and c['compiled']['strict'] and c['compiled']['executable'])
                                      for c in cases),
        'complete': reconciled and all(c['error'] is None for c in cases),
    }
    write_json(pass_dir / 'result.json', details)
    return details


def execute(private, prepared):
    root, groups, gold, metric, opencode, profile, gateway, plan = prepared
    guard, hold = require_supervisor(private)
    sample_ready(guard, hold)
    key = os.environ.get('BUPT_API_KEY')
    if not key:
        raise RuntimeError('BUPT_API_KEY must be available in the authorized process environment')
    plan_path = root / 'plan.json'
    if not plan_path.is_file() or json.loads(plan_path.read_text(encoding='utf-8')) != plan:
        raise ValueError('Freeze the exact pilot plan with --check before executing')
    ledger = private / '.finance_frontier_campus_budget'
    opening = {'project_cap': school.PROJECT_CAP, 'historical_charged_tokens': school.RECORDED_PRIOR_CHARGE}
    if (ledger.resolve(strict=True) != ledger or not (ledger / 'gateway_ledger.json').is_file()
            or json.loads((ledger / 'opening.json').read_text(encoding='utf-8')) != opening):
        raise ValueError('The existing canonical campus ledger and reconciled opening charge are required')
    digest = digest_file(plan_path)
    with (root / 'run-started.json').open('x', encoding='utf-8') as mark:
        json.dump({'plan_sha256': digest}, mark)
    budget = school.campus.BatchBudget(ledger)
    try:
        before = len(budget.rows)
        posts, tokens = school.charged(budget.rows)
        budget.posts = posts + MAX_POSTS
        budget.tokens = min(school.PROJECT_CAP - school.RECORDED_PRIOR_CHARGE, tokens + TOKEN_CAP)
        admission = school.campus.WireAdmission(budget)
        kwargs = dict(key=key, budget=budget, profile=profile, gateway=gateway)
        passes, started, failure = [], monotonic(), None

        def save_summary():
            new_posts, debit = school.charged(budget.rows[before:])
            totals = {
                mode: {key: sum(p[key] for p in passes if p['mode'] == mode)
                       for key in ('pass_wall_seconds', 'new_posts', 'new_gateway_debit',
                                   'delivered_rows', 'strict_executable_rows')}
                for mode in ('whole_call', 'wire_only')
            }
            ok = (len(passes) == len(ORDERS) and failure is None and new_posts <= MAX_POSTS
                  and debit <= TOKEN_CAP and budget.pending is None)
            write_json(root / 'summary.json', {
                'plan_sha256': digest, 'passes': passes, 'totals_by_mode': totals,
                'collection_wall_seconds': monotonic() - started, 'new_posts': new_posts,
                'new_gateway_debit': debit, 'complete': ok, 'failure': failure,
            })
            return ok

        try:
            for slot, (group, mode) in enumerate(ORDERS):
                sample_ready(guard, hold)
                details = run_pass(root, slot, group, mode, groups[group], gold, metric, opencode,
                                   digest, kwargs, admission)
                passes.append(details)
                if not details['complete']:
                    failure = 'unreconciled_or_incomplete_pass'
                elif details['delivered_rows'] == 0:
                    failure = 'no_deliveries_in_pass'
                save_summary()
                if failure is not None:
                    break
        except Exception as error:
            failure = type(error).__name__
            raise
        finally:
            ok = save_summary()
        if not ok:
            raise RuntimeError('The paired campus run did not complete with a fully reconciled budget')
    finally:
        budget.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Freeze exact inputs without opening the campus ledger')
    parser.add_argument('--study', type=Path, required=True)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--metric-dir', type=Path)
    parser.add_argument('--opencode', type=Path, default=Path.home() / '.opencode/bin/opencode')
    args = parser.parse_args()
    private = (Path.home() / 'wzh/research_evidence').resolve()
    if sys.platform != 'linux' or not private.is_dir():
        parser.error('Use the GB10 private research workspace')
    prepared = prepare(args, private)
    if args.check:
        prepared[0].mkdir(mode=0o700, parents=True, exist_ok=True)
        freeze(prepared[0] / 'plan.json', prepared[-1])
        print('Frozen 8 TRAIN questions and 16 maximum POSTs; no campus ledger opened')
    else:
        execute(private, prepared)


if __name__ == '__main__':
    main()
