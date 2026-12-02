"""Compare matched updates and optionally apply the frozen TRAIN194 selection screen."""

from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from benchmark_actions import digest_file, read_panel
from compact_candidate_coverage import candidate_coverage
from compact_consensus import api_usage, compact_prompt, compact_request, evaluate_choices, grade_choices
from compact_frontier import local_choice_index
from diagnose import paired_effect


SELECTION_SHA256 = '3e3ecfff11a7d48c392c1c2de8cf35d726d326c14e2338033c5a9231b99fafb8'
# The incumbent predates bounded engine drains. Generation and scoring are rechecked below.
INCUMBENT_RUNNER_SHA256 = 'd18b67618a65d9fa9cc1a7c73f677eb60ca26faa687b6b8f1e0333451c066e2a'
SELECTION_METRICS = ('greedy_strict', 'rerank_strict', 'any_strict_candidate')
MATCHED_ARMS = ('new', 'replay')


def read(path):
    return json.loads(path.read_bytes())


def require(condition, description):
    if not condition:
        raise ValueError(description)


def native_measurements(arm, directory, settings, identity, public, gold, *, incumbent_runner=None, selection=False):
    meta = read(directory / 'run.json')
    summary = read(directory / 'summary.json')
    require(meta['panel_sha256'] == identity and all(meta.get(k) == v for k, v in settings.items()),
            f'{arm}: evaluation does not match the locked native settings')
    for key, filename in (('compiler_sha256', 'table_scope_replay.py'), ('scorer_sha256', 'scoring.py'),
                          ('runner_sha256', 'compact_consensus.py')):
        expected = incumbent_runner if key == 'runner_sha256' and incumbent_runner else digest_file(
            Path(__file__).with_name(filename))
        require(meta[key] == expected, f'{arm}: {filename} differs')

    profile_path = directory.parent / 'serving_profile.json'
    profile = read(profile_path)
    require(meta['serving_profile_sha256'] == digest_file(profile_path), f'{arm}: serving profile differs')
    require((directory.parent / 'restore.status').read_text().strip() == 'ready',
            f'{arm}: run did not record the original service restored')

    metrics = Path(meta['metric_dir'])
    inputs = {(row['dataset'], row['id']): (index, row) for index, row in enumerate(public)}
    scores, seen, usage_by_id, batches = {}, set(), {}, defaultdict(list)
    with (directory / 'cases.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            case = json.loads(line)
            key = (case['dataset'], case['id'])
            index, row = inputs[key]
            n = case['n']
            require(n in settings['n'] and (key, n) not in seen and row['report'] == case['report'],
                    f'{arm}: unexpected or repeated native receipt for {key}')
            seen.add((key, n))
            salt = sha256(f'{meta["run_salt"]}:{index}:{n}'.encode()).hexdigest()
            request = compact_request(compact_prompt(row), settings['model'], n=n, max_tokens=settings['max_tokens'],
                                      temperature=settings['temperature'] if n > 1 else settings['single_temperature'],
                                      seed=settings['seed'] + index * 8, cache_salt=salt)
            require(case['transport'] == 'vllm_chat_nonstream' and case['request'] == request
                    and case['response']['model'] == settings['model'],
                    f'{arm}: request, model or native transport differs for {key}')
            decision = evaluate_choices(row, case['response'], n)
            grade = grade_choices(row, decision, gold[key], metrics)
            require(decision == case['decision'] and grade == case['score'],
                    f'{arm}: archived decision or native score differs for {key}')
            if selection:
                usage = api_usage(case['response'])
                require(usage is not None and usage == case['usage'], f'{arm}: usage differs for {key}, n={n}')
                batches[f'{key[0]}/n{n}'].append(usage)
                if n == 4:
                    usage_by_id[key] = usage['total_tokens']
            metrics_for_case = scores.setdefault(key, {})
            if n == 1:
                metrics_for_case['greedy_strict'] = grade['strict_executable']
            else:
                coverage = candidate_coverage(row, decision, gold[key], metrics)
                selected = local_choice_index(decision, rerank=True)
                metrics_for_case.update({
                    'majority_strict': grade['strict_executable'],
                    'rerank_strict': selected is not None and grade['correct_by_index'][selected],
                    'any_strict_candidate': bool(coverage['strict_correct_indices']),
                    'any_candidate_under_scale_bound': bool(coverage['upper_bound_correct_indices']),
                    'unanimous_outside_scale_bound': coverage['unanimous_outside_scale_bound'],
                })
    require(seen == {(key, n) for key in inputs for n in settings['n']} and scores.keys() == inputs.keys()
            and sum(part['questions'] for part in summary.values()) == len(seen), f'{arm}: incomplete native receipts')
    base_mounts = [mount for mount in profile['mounts'] if mount['Destination'] != '/adapters/joint']
    binding = {'matched_engine': {**{k: profile[k] for k in ('model', 'image', 'argv')}, 'mounts': base_mounts},
               'metric_dir': str(metrics), 'cases_sha256': digest_file(directory / 'cases.jsonl'),
               'profile_sha256': digest_file(profile_path)}
    if selection:
        verify_native_batches(arm, directory, summary, batches, len(seen))
        binding.update(run_sha256=digest_file(directory / 'run.json'),
                       summary_sha256=digest_file(directory / 'summary.json'), runner_sha256=meta['runner_sha256'],
                       server_log_sha256=digest_file(directory.parent / 'vllm.log'), native_posts=len(seen),
                       endpoint=meta['base'], timeout=meta['timeout'])
    return scores, binding, usage_by_id


def verify_native_batches(arm, directory, summary, batches, receipt_count):
    require(summary.keys() == batches.keys(), f'{arm}: native batch groups differ')
    for name, usages in batches.items():
        row, n = summary[name], int(name.rsplit('/n', 1)[1])
        totals = {field: sum(usage[field] for usage in usages)
                  for field in ('prompt_tokens', 'completion_tokens', 'total_tokens')}
        work = row['engine_work']
        require(row['questions'] == row['known_api_usage'] == len(usages) and row['api_tokens'] == totals
                and work['idle_before_after'] is True and work['completion_tokens_reconcile'] is True
                and work['counter_deltas']['generated_tokens'] == totals['completion_tokens']
                and work['counter_deltas']['requests_finished'] == n * len(usages),
                f'{arm}: native batch request or token counts differ for {name}')
    marker = '"POST /v1/chat/completions HTTP/1.1" 200 OK'
    with (directory.parent / 'vllm.log').open(encoding='utf-8') as stream:
        posts = sum(line.rstrip().endswith(marker) for line in stream)
    require(posts == receipt_count, f'{arm}: saved native server posts differ from the exact receipts')


def bound_measurements(arm, directory, manifest_path, settings, identity, public, gold, *, selection=False):
    profile = read(directory.parent / 'serving_profile.json')
    training_result = manifest_path.parent / arm / 'run/RESULT.json'
    trained = read(training_result)
    training_plan = training_result.with_name('PLAN.json')
    require(profile['training_result_sha256'] == digest_file(training_result)
            and trained['arm'] == arm and trained['status'] == 'TRAINED_ODA_JOINT_COMPACT_FIXED_UPDATE'
            and trained['optimizer_updates'] == 250 and trained['http_model_requests'] == 0
            and trained['examples'] == 1000 and read(training_plan)['manifest_sha256'] == digest_file(manifest_path),
            f'{arm}: expected the verified training and serving receipts for this arm')
    adapters = trained['adapters']
    require(len(adapters) == 1 and adapters[0]['artifacts'] == profile['adapter_files'],
            f'{arm}: serving used different adapter weights')
    scores, binding, usage = native_measurements(arm, directory, settings, identity, public, gold, selection=selection)
    if selection:
        require(trained['plan_sha256'] == digest_file(training_plan), f'{arm}: training plan differs from result')
        adapter = Path(adapters[0]['directory'])
        verify_adapter(arm, profile, adapter)
        binding.update(training_result_sha256=profile['training_result_sha256'],
                       training_plan_sha256=trained['plan_sha256'], adapter_directory=str(adapter),
                       adapter_files=profile['adapter_files'])
        return scores, binding, usage
    return scores, binding


def verify_adapter(arm, profile, adapter):
    mounts = [row for row in profile['mounts'] if row['Destination'] == '/adapters/joint']
    actual = {name: digest_file(adapter / name) for name in ('adapter_config.json', 'adapter_model.safetensors')}
    require(mounts == [{'Source': str(adapter), 'Destination': '/adapters/joint', 'RW': False}]
            and profile['adapter_files'] == actual, f'{arm}: mounted adapter identity differs')


def summarize(groups, public, new, replay, *, names=('new', 'replay'), metrics=None):
    reports = {(row['dataset'], row['id']): row['report'] for row in public}
    require({tuple(k) for k in groups['all194']} == reports.keys() and len(groups['all194']) == 194
            and len(groups['hard98']) == 98, 'Evaluation protocol does not have the locked TRAIN194 groups')
    statistics = {}
    left, right = names
    for name, keys in groups.items():
        ids = [tuple(key) for key in keys]
        require(ids and len(ids) == len(set(ids)) and set(ids) <= reports.keys(), f'Invalid group {name}')
        pairs = [(reports[key], {left: new[key], right: replay[key]}) for key in ids]
        statistics[name] = {
            metric: {**paired_effect(pairs, ((left, metric), (right, metric)), 4000),
                     left: sum(new[key][metric] for key in ids), right: sum(replay[key][metric] for key in ids)}
            for metric in metrics or new[ids[0]]
        }
    return statistics


def selection_counts(groups, scores, usage):
    result = {}
    for name, keys in groups.items():
        ids = [tuple(key) for key in keys]
        result[name] = {'n': len(ids), 'n1': sum(scores[key]['greedy_strict'] for key in ids),
                        'n4': sum(scores[key]['rerank_strict'] for key in ids),
                        'n4_logical_tokens': sum(usage[key] for key in ids)}
    return result


def incumbent_measurements(args, selection, settings, identity, public, gold, groups):
    report, directory = read(args.incumbent_report), args.incumbent
    anchor = report['arm_identity']['control']
    require(digest_file(args.incumbent_report) == selection['incumbent_report_sha256']
            and report['protocol_sha256'] == selection['evaluation_protocol_sha256'] and report['panel'] == 'train194'
            and digest_file(directory / 'cases.jsonl') == anchor['cases_sha256'] == selection['incumbent_cases_sha256'],
            'The incumbent report and native cases must match the frozen selection protocol')
    scores, binding, usage = native_measurements('control', directory, settings, identity, public, gold,
                                                  incumbent_runner=INCUMBENT_RUNNER_SHA256, selection=True)
    profile = read(directory.parent / 'serving_profile.json')
    adapter = Path(anchor['adapter_directory'])
    verify_adapter('control', profile, adapter)
    require(binding['profile_sha256'] == anchor['serving_profile_sha256'] and binding['run_sha256'] == anchor['run_sha256']
            and profile['training_result_sha256'] == anchor['training_result_sha256'] == digest_file(adapter.parent / 'RESULT.json')
            and digest_file(adapter.parent / 'PLAN.json') == anchor['training_plan_sha256']
            and profile['adapter_files'] == anchor['adapter_files'], 'Frozen incumbent model ledgers differ')
    counts = selection_counts(groups, scores, usage)
    require(all(counts[name] == expected for name, expected in selection['incumbent'].items()),
            'Native incumbent counts or logical usage differ from the frozen screen')
    binding.update({key: anchor[key] for key in ('training_result_sha256', 'training_plan_sha256',
                                                 'adapter_directory', 'adapter_files')})
    binding['source_report_sha256'] = selection['incumbent_report_sha256']
    return scores, binding, counts


def comparable_engine(binding):
    engine = binding['matched_engine']
    argv = engine['argv'].copy()
    require(argv.count('--host') == argv.count('--port') == 1 and argv[argv.index('--host') + 1] == '127.0.0.1',
            'Expected the recorded local serving host and port')
    port_index = argv.index('--port') + 1
    port = argv[port_index]
    require(port.isdigit() and binding['endpoint'] == f'http://127.0.0.1:{port}/v1',
            'Native endpoint differs from the actual serving profile')
    argv[port_index] = '<private-loopback-port>'
    return {**engine, 'argv': argv}, binding['metric_dir'], binding['timeout']


def select_arm(counts):
    control = counts['control']
    eligible = [arm for arm in MATCHED_ARMS if counts[arm]['hard98']['n4'] > control['hard98']['n4']
                and all(counts[arm][group]['n4'] >= control[group]['n4']
                        for group in ('routine96/finqa', 'routine96/tatqa', 'all194'))]

    def rank(arm):
        return (counts[arm]['hard98']['n4'], counts[arm]['all194']['n4'], -counts[arm]['all194']['n4_logical_tokens'])

    if not eligible:
        return 'control', eligible, []
    best = max(map(rank, eligible))
    tied = [arm for arm in eligible if rank(arm) == best]
    return tied[0], eligible, tied if len(tied) > 1 else []


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ('manifest', 'protocol'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    for name in ('new', 'replay', 'selection-protocol', 'incumbent-report', 'incumbent'):
        parser.add_argument(f'--{name}', type=Path)
    parser.add_argument('--incumbent-only', action='store_true', help='Regrade the frozen control without selecting')
    args = parser.parse_args()
    has_selection = args.selection_protocol is not None
    if (has_selection != bool(args.incumbent_report) or has_selection != bool(args.incumbent)
            or (args.incumbent_only and (not has_selection or args.new or args.replay))
            or (not args.incumbent_only and (not args.new or not args.replay))):
        parser.error('Require --new and --replay for comparison, and all three selection inputs together. '
                     '--incumbent-only uses just the selection inputs with the manifest and evaluation protocol.')
    manifest = read(args.manifest)
    require(manifest['schema'] == 'joint-compact-fixed-update-extension-v1', 'Unexpected matching manifest')
    holdout = manifest['train194']
    panel, groups = Path(holdout['public_path']).parent, read(args.protocol)['panels']['train194']
    public, gold, identity = read_panel(panel, None)
    require(len(public) == holdout['n'] == 194 and identity == holdout['bound_hashes'] == groups['sha256'],
            'Expected the same TRAIN194 panel in the matching manifest and evaluation protocol')
    group_ids = groups['group_ids']
    if has_selection:
        selection_sha = digest_file(args.selection_protocol)
        require(selection_sha == SELECTION_SHA256, 'Unexpected frozen adapter selection protocol')
        selection = read(args.selection_protocol)
        require(selection['evaluation_protocol_sha256'] == digest_file(args.protocol)
                and selection['matched_training_manifest_sha256'] == digest_file(args.manifest)
                and Path(groups['panel']).resolve() == panel.resolve()
                and len(group_ids['all194']) == 194 and {tuple(key) for key in group_ids['all194']} == gold.keys()
                and len(group_ids['hard98']) == 98 and group_ids['hard98'] == group_ids['hard98/tatqa'],
                'Selection must use the exact frozen TRAIN194 manifest, protocol and hard TAT-QA group')
        incumbent, incumbent_binding, incumbent_counts = incumbent_measurements(
            args, selection, holdout['settings'], identity, public, gold, group_ids)
        bindings = {'control': incumbent_binding}
        counts = {'control': incumbent_counts}
        if args.incumbent_only:
            print(json.dumps({'scope': 'Frozen TRAIN194 incumbent verification',
                              'selection_protocol_sha256': selection_sha, 'receipt_bindings': bindings,
                              'counts': counts}, indent=2))
            return
    evaluated = {arm: bound_measurements(arm, getattr(args, arm), args.manifest, holdout['settings'],
                                        identity, public, gold, selection=has_selection) for arm in MATCHED_ARMS}
    new, new_binding = evaluated['new'][:2]
    replay, replay_binding = evaluated['replay'][:2]
    require(new_binding['matched_engine'] == replay_binding['matched_engine']
            and new_binding['metric_dir'] == replay_binding['metric_dir'],
            'The matched training arms used different inference engines or grading implementations')
    comparison = {'scope': 'matched-update TRAIN194, native n=1 and n=4',
                  'scale_bound': 'Gold-assisted legal scale replacement, holding each program and projection fixed',
                  'manifest_sha256': digest_file(args.manifest), 'protocol_sha256': digest_file(args.protocol),
                  'receipt_bindings': {arm: entry[1] for arm, entry in evaluated.items()},
                  'paired_metrics': summarize(group_ids, public, new, replay)}
    if has_selection:
        paired = {}
        for arm, (scores, binding, usage) in evaluated.items():
            require(comparable_engine(binding) == comparable_engine(incumbent_binding),
                    f'{arm}: serving engine, scoring directory or request timeout differs from the incumbent')
            bindings[arm] = binding
            counts[arm] = selection_counts(group_ids, scores, usage)
            paired[arm] = summarize(group_ids, public, scores, incumbent, names=(arm, 'control'), metrics=SELECTION_METRICS)
        selected, eligible, tied = select_arm(counts)
        comparison['adapter_selection'] = {
            'schema': 'joint-compact-fixed-update-selection-v1', 'selected_arm': selected,
            'selection_protocol_sha256': selection_sha, 'manifest_sha256': comparison['manifest_sha256'],
            'evaluation_protocol_sha256': comparison['protocol_sha256'],
            'matched_comparison_sha256': sha256(json.dumps(comparison, sort_keys=True).encode()).hexdigest(),
            'receipt_bindings': bindings, 'eligible_arms': eligible, 'exact_rank_tie': tied,
            'tie_resolution': 'Use the fixed new, replay declaration order after all three ranking criteria tie.',
            'counts': counts, 'paired_vs_control': paired,
        }
    print(json.dumps(comparison, indent=2))


if __name__ == '__main__':
    main()
