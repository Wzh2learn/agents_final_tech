"""Compare two native ODA serving profiles on the same frozen TRAIN requests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shlex
from time import monotonic
from urllib.request import urlopen

from benchmark_actions import deliver, digest_file, parse_car, read_panel, recorded_call
from run_pilot import OpenCode, local_endpoint, wait_service, write_json
from scoring import score
from table_scope_replay import public_contract


ROLES = {'low': 'solve', 'car_probe': 'probe'}
ACTOR_LIMIT_BYTES = 8 * 1024**3


def read_json(path):
    return json.loads(path.read_bytes())


def frozen_inputs(plan_path, panel, executable):
    plan = read_json(plan_path)
    profile = plan['profile']
    if plan['state'] != 'inputs_frozen_without_model_calls' or profile['model'] != 'oda-fin-rl-8b':
        raise ValueError('expected the frozen native ODA TRAIN canary')
    if (plan['workers'], plan['requests_per_arm'], len(plan['cases'])) != (4, 16, 8):
        raise ValueError('expected eight paired prompts in four-request groups')
    if profile['seed'] != 17 or digest_file(executable) != profile['opencode_sha256']:
        raise ValueError('OpenCode or its fixed seed differs from the archived requests')
    public, gold, identity = read_panel(panel, None)
    by_key = {(row['dataset'], row['id']): row for row in public}
    benchmark = panel.parents[1]
    if panel != benchmark / 'panel/fit' or len({row['report'] for row in plan['cases']}) != 8:
        raise ValueError('use the original separate TRAIN fit reports')
    prompt_rows = []
    for example in plan['cases']:
        key = example['dataset'], example['id']
        row = by_key[key]
        if row['report'] != example['report'] or example['calls'].keys() != ROLES.keys():
            raise ValueError('TRAIN report or call roles differ from the original panel')
        prompts = {}
        for name, role in ROLES.items():
            call = example['calls'][name]
            path = Path(call['prompt_file']).resolve(strict=True)
            receipt = Path(call['original_receipt']).resolve(strict=True)
            if path != receipt.with_name('prompt.txt') or not path.is_relative_to(benchmark):
                raise ValueError('prompt escaped the bound TRAIN archive')
            raw = path.read_bytes().removesuffix(b'\n')
            request = read_json(path.with_name('request.json'))
            if request['actor'] != role or sha256(raw).hexdigest() != request['prompt_sha256'] or (
                request['prompt_sha256'] != call['prompt_sha256']
            ):
                raise ValueError('archived prompt no longer matches its OpenCode request')
            prompts[name] = raw.decode('utf-8')
        prompt_rows.append((key, row, gold[key], prompts))
    return plan, prompt_rows, identity


def comparable_engine(profile, arm, candidate):
    argv = list(profile['argv'])
    if '--enforce-eager' not in argv:
        raise ValueError('both native canary profiles must retain eager execution')
    if arm == 'ngram':
        index = argv.index('--speculative-config')
        if json.loads(argv[index + 1]) != candidate:
            raise ValueError('the engine did not receive the frozen n-gram configuration')
        del argv[index:index + 2]
    elif '--speculative-config' in argv:
        raise ValueError('the eager arm already has speculation enabled')
    return {'image': profile['image'], 'argv': argv, 'mounts': profile['mounts']}


def outcome(task, name, reply, metric_dir):
    key, row, gold, _ = task
    text = deliver(reply)
    complete = not reply['errors'] and not reply['exit_code'] and bool(reply['finish']) and reply['usage'] is not None
    record = {'key': key, 'role': name, 'complete': complete, 'finish': reply['finish'], 'usage': reply['usage'],
              'text_sha256': sha256(text.encode('utf-8')).hexdigest(), 'seconds': reply['elapsed_seconds']}
    if name == 'low':
        projection, submission, _, _ = public_contract(row, text, stopped=reply['finish'] == ['stop'])
        result = score(projection, submission, gold=gold, metric_dir=metric_dir)
        record.update(executable=result['executable'], correct=bool(result['executable'] and result['strict']))
    else:
        record['judgments'] = parse_car(text, unwrap_answer=True)
    return record


def contain_actor(actor):
    wrapper = actor.root / 'run_bounded.sh'
    scope = ('systemd-run --user --scope --quiet --slice=app.slice '
             '--unit="jinrong-finance-decode-$$.scope" '
             f'-p MemoryMax={ACTOR_LIMIT_BYTES} -p MemorySwapMax=0')
    wrapper.write_text(f'#!/bin/sh\nexec {scope} -- {shlex.quote(str(actor.executable))} "$@"\n', encoding='utf-8')
    wrapper.chmod(0o700)
    runtime = f'/run/user/{os.getuid()}'
    actor.executable = wrapper
    actor.env.update(XDG_RUNTIME_DIR=runtime, DBUS_SESSION_BUS_ADDRESS=f'unix:path={runtime}/bus')


def collect(args, plan, tasks, identity):
    hold = os.environ.get('GB10_THERMAL_HOLD_FILE')
    if not hold or os.path.lexists(hold):
        raise ValueError('native decode canary needs the GB10 thermal supervisor')
    profile = plan['profile']
    engine = comparable_engine(read_json(args.serving_profile), args.arm, plan['candidate'])
    args.output.mkdir(mode=0o700)
    contract = args.output / 'protocol.json'
    write_json(contract, {'arm': args.arm, 'engine': engine, 'plan_sha256': digest_file(args.plan),
                          'panel': identity, 'actor_memory_max_bytes': ACTOR_LIMIT_BYTES})
    binding = digest_file(contract)
    wait_service(args.base, profile['model'], 60)
    actors = [{name: OpenCode(args.output / 'actors' / str(slot) / role, args.opencode, args.base,
                              profile['model'], profile['output'][role], profile['context'], profile['temperature'])
               for name, role in ROLES.items()} for slot in range(4)]
    for slot in actors:
        for actor in slot.values():
            actor.initialize_session_store()
            contain_actor(actor)
    metrics_url = args.base.removesuffix('/v1') + '/metrics'
    with urlopen(metrics_url, timeout=5) as response:
        (args.output / 'metrics_before.txt').write_bytes(response.read())
    groups = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for start in range(0, len(tasks), 4):
            subset = tasks[start:start + 4]
            for name in ROLES:
                if os.path.lexists(hold):
                    raise RuntimeError('thermal hold before the next canary group')
                begin = monotonic()
                futures = [pool.submit(recorded_call, actors[slot][name], task[3][name],
                                       args.output / 'calls' / str(start + slot) / name, binding)
                           for slot, task in enumerate(subset)]
                replies = [future.result() for future in futures]
                elapsed = monotonic() - begin
                records = [outcome(task, name, reply, args.metric_dir)
                           for task, reply in zip(subset, replies, strict=True)]
                groups.append({'wall_seconds': elapsed, 'replies': records})
                write_json(args.output / 'groups.json', groups)
    with urlopen(metrics_url, timeout=5) as response:
        (args.output / 'metrics_after.txt').write_bytes(response.read())


def compare(eager, ngram):
    control, candidate = (read_json(root / 'protocol.json') for root in (eager, ngram))
    if (control.pop('arm'), candidate.pop('arm')) != ('eager', 'ngram') or control != candidate:
        raise ValueError('the two configurations differ beyond the declared n-gram change')
    left, right = (read_json(root / 'groups.json') for root in (eager, ngram))
    if any(len(groups) != 4 or any(len(group['replies']) != 4 for group in groups) for groups in (left, right)):
        raise ValueError('both profiles require four complete request groups')
    paired = [(a, b) for group_a, group_b in zip(left, right, strict=True)
              for a, b in zip(group_a['replies'], group_b['replies'], strict=True)]
    if any((a['key'], a['role']) != (b['key'], b['role']) for a, b in paired):
        raise ValueError('the two configurations did not run the same four groups')
    report = {'complete_pairs': sum(a['complete'] and b['complete'] for a, b in paired), 'pairs': len(paired),
              'same_visible_reply': sum(a['text_sha256'] == b['text_sha256'] for a, b in paired),
              'same_finish': sum(a['finish'] == b['finish'] for a, b in paired)}
    if report['complete_pairs'] == len(paired):
        report.update(eager_wall_seconds=sum(g['wall_seconds'] for g in left),
                      ngram_wall_seconds=sum(g['wall_seconds'] for g in right),
                      eager_output_tokens=sum(a['usage']['output'] for a, _ in paired),
                      ngram_output_tokens=sum(b['usage']['output'] for _, b in paired),
                      low_recovered=sum(a['role'] == 'low' and not a['correct'] and b['correct'] for a, b in paired),
                      low_harmed=sum(a['role'] == 'low' and a['correct'] and not b['correct'] for a, b in paired))
        report['wall_speedup'] = report['eager_wall_seconds'] / report['ngram_wall_seconds']
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', nargs=2, type=Path, metavar=('EAGER', 'NGRAM'))
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--panel', type=Path)
    parser.add_argument('--opencode', type=Path, default=Path.home() / '.opencode/bin/opencode')
    parser.add_argument('--arm', choices=('eager', 'ngram'))
    parser.add_argument('--base', type=local_endpoint, default='http://127.0.0.1:18157/v1')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--metric-dir', type=Path)
    parser.add_argument('--serving-profile', type=Path)
    args = parser.parse_args()
    if args.compare:
        print(json.dumps(compare(*args.compare), indent=2))
        return
    if not args.panel or not args.plan:
        parser.error('--plan and --panel are required for preflight or collection')
    plan, tasks, identity = frozen_inputs(args.plan, args.panel.resolve(), args.opencode)
    if not args.arm:
        print(json.dumps({'verified_requests': len(tasks) * len(ROLES), 'model_calls': 0}))
        return
    if not all((args.output, args.serving_profile, args.metric_dir)):
        parser.error('collection requires --output, --serving-profile and --metric-dir')
    collect(args, plan, tasks, identity)


if __name__ == '__main__':
    main()
