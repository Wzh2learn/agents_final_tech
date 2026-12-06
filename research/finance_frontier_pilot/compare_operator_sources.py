"""Regrade the sealed operator-matched TRAIN194 pair with the existing native scorer."""

from argparse import ArgumentParser, Namespace
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
from types import ModuleType


OLD_REVISION = 'b1494cfda747118f6de216be419a582564c2aaa5'
WORKER_REVISION = '679dbdd49255c2069609a38c2accc85a18457a83'
DRIVER = Path('research/finance_frontier_pilot')
METRICS = (
    'greedy_strict',
    'rerank_strict',
    'any_strict_candidate',
    'any_candidate_under_scale_bound',
    'unanimous_outside_scale_bound',
)


def git_source(repo, revision, name):
    return subprocess.check_output(
        ['git', '-C', str(repo), 'show', f'{revision}:{DRIVER.as_posix()}/{name}']
    )


def native_scorer(repo):
    path = repo / DRIVER / 'compare_fixed_update.py'
    sys.path[:0] = [str(path.parent), str(repo), str(repo / 'src')]
    scorer = ModuleType('frozen_train194_scorer')
    scorer.__file__ = str(path)
    exec(compile(git_source(repo, OLD_REVISION, path.name), str(path), 'exec'), scorer.__dict__)
    return scorer


def source_plans(worker, study):
    path = worker / DRIVER / 'run_source_diversity_train.py'
    if path.read_bytes() != git_source(worker, WORKER_REVISION, path.name):
        raise ValueError('Source training verifier differs from the pinned worker')
    spec = spec_from_file_location('source_operator_verifier', path)
    verifier = module_from_spec(spec)
    spec.loader.exec_module(verifier)
    plans, _, _ = verifier.check(study)
    return verifier, plans


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('study', type=Path)
    parser.add_argument('--archive-self-check', action='store_true')
    args = parser.parse_args()
    study = args.study.resolve(strict=True)
    projects = Path.home() / 'wzh/projects'
    archive = projects / 'agents_final_tech_fixed_update_serving_v1'
    worker = projects / 'agents_final_tech_source_diversity_v1'
    grade = native_scorer(archive)
    extension = study / 'training/scale_4000_v1/fixed_update_extension_v1'
    settings = grade.read(extension / 'manifest.json')['train194']['settings']
    policy_file = extension / 'ADAPTER_SELECTION_PROTOCOL.json'
    policy = grade.read(policy_file)
    protocol = study / 'analysis/semantic_joint_preference_run_v1/EVAL_PROTOCOL.json'
    grade.require(grade.digest_file(policy_file) == grade.SELECTION_SHA256
                  and grade.digest_file(protocol) == policy['evaluation_protocol_sha256'],
                  'The TRAIN194 selection or evaluation protocol differs')
    frozen = grade.read(protocol)['panels']['train194']
    public, gold, identity = grade.read_panel(Path(frozen['panel']), None)
    grade.require(len(public) == 194 and identity == frozen['sha256'], 'TRAIN194 inputs differ')
    groups = frozen['group_ids']
    comparison_groups = {
        **groups,
        'tatqa/table_text': [
            key for key in groups['all194'] if key[0] == 'tatqa' and gold[tuple(key)]['answer_from'] == 'table-text'
        ],
    }
    anchor = Namespace(incumbent=study / 'serving/joint_preference_control_eval_v1/measurements',
                       incumbent_report=protocol.with_name('TRAIN194_REPORT.json'))
    incumbent, binding, baseline_counts = grade.incumbent_measurements(
        anchor, policy, settings, identity, public, gold, groups)
    engine = grade.comparable_engine(binding)
    data = {}
    if args.archive_self_check:
        names = ('new', 'replay')
        old = grade.read(extension / 'ADAPTER_SELECTION_RESULT.json')['adapter_selection']
        runner = sha256(git_source(archive, OLD_REVISION, 'compact_consensus.py')).hexdigest()
    else:
        verifier, plans = source_plans(worker, study)
        names = verifier.ARMS
        runner = sha256(git_source(worker, WORKER_REVISION, 'compact_consensus.py')).hexdigest()
    for arm in names:
        if args.archive_self_check:
            run = study / f'serving/fixed_update_{arm}_train194_v1'
            grade.require(runner == old['receipt_bindings'][arm]['runner_sha256'],
                          f'{arm}: archive collector revision differs')
        else:
            run = study / f'serving/source_operator_{arm}_eval_v1'
            expected = {'arm': arm, 'panel': identity, 'questions': len(public),
                        'local_generation_http_200': 2 * len(public), 'samplings': [1, 4]}
            grade.require(grade.read(run / 'source_diversity_eval.json') == expected,
                          f'{arm}: missing the sealed source evaluation receipt')
            training = study / verifier.FIT / arm / 'run'
            adapter = verifier.verified_adapter(training, arm, plans[arm])
            profile = grade.read(run / 'serving_profile.json')
            grade.verify_adapter(arm, profile, adapter)
            grade.require(profile['training_result_sha256'] == grade.digest_file(training / 'RESULT.json'),
                          f'{arm}: serving used a different training result')
        scores, trace, usage = grade.native_measurements(
            arm, run / 'measurements', settings, identity, public, gold,
            incumbent_runner=runner, selection=True)
        grade.require(grade.comparable_engine(trace) == engine,
                      f'{arm}: serving configuration differs from the incumbent')
        data[arm] = (scores, trace, grade.selection_counts(groups, scores, usage))
        if args.archive_self_check:
            expected = old['receipt_bindings'][arm]
            grade.require(all(trace[k] == expected[k] for k in ('cases_sha256', 'run_sha256', 'native_posts'))
                          and data[arm][2] == old['counts'][arm], f'{arm}: archived counts or receipts differ')
    left, right = names
    strict_gains_beyond_scale = {}
    for name, keys in comparison_groups.items():
        strict_gains_beyond_scale[name] = {}
        for arm, other in ((left, right), (right, left)):
            scores, opponent = data[arm][0], data[other][0]
            strict_gains_beyond_scale[name][arm] = sum(
                scores[tuple(key)]['any_strict_candidate']
                and not opponent[tuple(key)]['any_candidate_under_scale_bound']
                for key in keys
            )
    print(json.dumps({
        'scope': 'archived verifier check' if args.archive_self_check else 'operator-matched TRAIN194',
        'counts': {'control': baseline_counts, **{arm: data[arm][2] for arm in names}},
        'source_pair': grade.summarize(comparison_groups, public, data[left][0], data[right][0],
                                       names=names, metrics=METRICS),
        'strict_candidate_gains_beyond_other_arm_scale_bound': strict_gains_beyond_scale,
        'vs_control': {
            arm: grade.summarize(comparison_groups, public, data[arm][0], incumbent,
                                 names=(arm, 'control'), metrics=METRICS)
            for arm in names
        },
        'receipts': {'control': binding, **{arm: data[arm][1] for arm in names}},
    }, indent=2))


if __name__ == '__main__':
    main()
