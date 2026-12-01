"""Compare the two matched-update arms on the locked TRAIN194 panel."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

from benchmark_actions import digest_file, read_panel
from compact_candidate_coverage import candidate_coverage
from compact_consensus import compact_prompt, compact_request, evaluate_choices, grade_choices
from compact_frontier import local_choice_index
from diagnose import paired_effect


def read(path):
    return json.loads(path.read_bytes())


def require(condition, description):
    if not condition:
        raise ValueError(description)


def bound_measurements(arm, directory, manifest_path, settings, identity, public, gold):
    meta = read(directory / 'run.json')
    summary = read(directory / 'summary.json')
    require(meta['panel_sha256'] == identity and all(meta.get(k) == v for k, v in settings.items()),
            f'{arm}: evaluation does not match the locked native settings')
    for key, filename in (('compiler_sha256', 'table_scope_replay.py'), ('scorer_sha256', 'scoring.py'),
                          ('runner_sha256', 'compact_consensus.py')):
        require(meta[key] == digest_file(Path(__file__).with_name(filename)), f'{arm}: {filename} differs')

    profile_path = directory.parent / 'serving_profile.json'
    profile = read(profile_path)
    training_result = manifest_path.parent / arm / 'run/RESULT.json'
    trained = read(training_result)
    require(meta['serving_profile_sha256'] == digest_file(profile_path)
            and profile['training_result_sha256'] == digest_file(training_result)
            and trained['arm'] == arm and trained['status'] == 'TRAINED_ODA_JOINT_COMPACT_FIXED_UPDATE'
            and trained['optimizer_updates'] == 250 and trained['http_model_requests'] == 0
            and trained['examples'] == 1000
            and read(training_result.with_name('PLAN.json'))['manifest_sha256'] == digest_file(manifest_path),
            f'{arm}: expected the verified training and serving receipts for this arm')
    adapters = trained['adapters']
    require(len(adapters) == 1 and adapters[0]['artifacts'] == profile['adapter_files'],
            f'{arm}: serving used different adapter weights')
    require((directory.parent / 'restore.status').read_text().strip() == 'ready',
            f'{arm}: run did not record the original service restored')

    metrics = Path(meta['metric_dir'])
    inputs = {(row['dataset'], row['id']): (index, row) for index, row in enumerate(public)}
    scores, seen = {}, set()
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
    return scores, binding


def summarize(groups, public, new, replay):
    reports = {(row['dataset'], row['id']): row['report'] for row in public}
    require({tuple(k) for k in groups['all194']} == reports.keys() and len(groups['all194']) == 194
            and len(groups['hard98']) == 98, 'Evaluation protocol does not have the locked TRAIN194 groups')
    statistics = {}
    for name, keys in groups.items():
        ids = [tuple(key) for key in keys]
        require(ids and len(ids) == len(set(ids)) and set(ids) <= reports.keys(), f'Invalid group {name}')
        pairs = [(reports[key], {'new': new[key], 'replay': replay[key]}) for key in ids]
        statistics[name] = {
            metric: {**paired_effect(pairs, (('new', metric), ('replay', metric)), 4000),
                     'new': sum(new[key][metric] for key in ids),
                     'replay': sum(replay[key][metric] for key in ids)}
            for metric in new[ids[0]]
        }
    return statistics


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ('manifest', 'protocol', 'new', 'replay'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    args = parser.parse_args()
    manifest = read(args.manifest)
    require(manifest['schema'] == 'joint-compact-fixed-update-extension-v1', 'Unexpected matching manifest')
    holdout = manifest['train194']
    panel, groups = Path(holdout['public_path']).parent, read(args.protocol)['panels']['train194']
    public, gold, identity = read_panel(panel, None)
    require(len(public) == holdout['n'] == 194 and identity == holdout['bound_hashes'] == groups['sha256'],
            'Expected the same TRAIN194 panel in the matching manifest and evaluation protocol')
    evaluated = {arm: bound_measurements(arm, getattr(args, arm), args.manifest, holdout['settings'],
                                        identity, public, gold) for arm in ('new', 'replay')}
    new, new_binding = evaluated['new']
    replay, replay_binding = evaluated['replay']
    require(new_binding['matched_engine'] == replay_binding['matched_engine']
            and new_binding['metric_dir'] == replay_binding['metric_dir'],
            'The matched training arms used different inference engines or grading implementations')
    print(json.dumps({'scope': 'matched-update TRAIN194, native n=1 and n=4',
                      'scale_bound': 'Gold-assisted legal scale replacement, holding each program and projection fixed',
                      'manifest_sha256': digest_file(args.manifest),
                      'protocol_sha256': digest_file(args.protocol),
                      'receipt_bindings': {arm: binding for arm, (_, binding) in evaluated.items()},
                      'paired_metrics': summarize(groups['group_ids'], public, new, replay)}, indent=2))


if __name__ == '__main__':
    main()
