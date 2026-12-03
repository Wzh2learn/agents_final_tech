"""Compare one and four samples on frozen TRAIN panels using one teacher pool."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from benchmark_actions import digest_file, read_panel
from benchmark_panels import TRAIN, identity_keys
import compact_consensus as native
from compact_frontier import compare, frozen_cutoff, local_cases, read


PANELS = {'fit128': ('calibration', 128), 'holdout112': ('hard_pool', 112)}
PROTOCOL_SHA = '0a4ce227d92d4fda01c6a34de33ea9b130422e84fda5f669232374059067a636'
RATE = 0.2
BOOTSTRAP_DRAWS = 4000


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def case_key(row):
    return row['dataset'], row['id']


def frozen_inputs(study):
    area = study / 'analysis/train_full_teacher_v1'
    combined = study / 'data/greedy_gate_train240_v1'
    panel_binding = read(combined / 'source_binding.json')
    protocol_file = area / 'utility_protocol.json'
    require(digest_file(protocol_file) == PROTOCOL_SHA, 'The TRAIN utility protocol changed')
    protocol = read(protocol_file)
    provenance = read(study / 'data/summary.json')
    require(all(provenance['provenance'][dataset]['split'] == 'train'
                and provenance['provenance'][dataset]['sha256'] == TRAIN[dataset][2]
                for dataset in TRAIN), 'Expected source-registered official TRAIN partitions')

    rows, controls, profiles, origins = {}, {}, {}, {}
    for name, (folder, count) in PANELS.items():
        panel = study / 'data' / folder
        public, _, identity = read_panel(panel, None)
        binding = panel_binding['sources'][name]
        require(len(public) == count == binding['count'] and identity == binding['identity']
                and Path(binding['path']).resolve() == panel
                and all(provenance['outputs'][f'{folder}/{k}']['sha256'] == v for k, v in identity.items()),
                f'{name}: input binding differs from the frozen partition')
        archive = protocol['local_receipts'][name]
        directory = study / archive['relative']
        require(all(digest_file(directory / filename) == checksum for filename, checksum in archive['files'].items()),
                f'{name}: frozen control receipts changed')
        arms, profiles[name] = local_cases(directory, public, identity, rerank=True)
        require(set(arms) == {4}, f'{name}: expected exactly four-sample control receipts')
        rows[name], controls[name] = public, arms[4]
        origins[name] = {origin for row in public for origin in identity_keys(row)}

    public, gold, identity = read_panel(combined, None)
    require(not (origins['fit128'] & origins['holdout112']) and not (controls['fit128'].keys() & controls['holdout112'].keys())
            and public == rows['fit128'] + rows['holdout112']
            and all((combined / k).read_bytes() == b''.join((study / 'data' / folder / k).read_bytes()
                                                           for folder, _ in PANELS.values())
                    for k in identity)
            and identity == panel_binding['panel'], 'Combined panel differs from the correct disjoint TRAIN partitions')
    profile = profiles['fit128']
    require(profile == profiles['holdout112'], 'The two four-sample controls have different inference settings')
    gate_binding = protocol['incumbent_gate']
    gate_file = study / gate_binding['relative']
    require(digest_file(gate_file) == gate_binding['sha256'] and gate_binding['nominal_route_rate'] == RATE,
            'The incumbent four-sample gate changed')
    gate = read(gate_file)
    require(gate['profile'] == profile, 'The incumbent gate was fitted on a different control profile')
    cutoff = gate['arms']['n4']['pooled_cutoffs']['0.2']['risk_cutoff']

    live = area / 'live'
    plan_file, outcome_file = live / 'plan.json', live / 'outcomes.json'
    plan, outcome, report = read(plan_file), read(outcome_file), read(live / 'report.json')
    outcome_hash = digest_file(outcome_file)
    teacher = {case_key(row): row for row in outcome['rows']}
    require(report['complete'] is True and len(public) == len(teacher) == len(outcome['rows'])
            == plan['registered_rows'] == report['known_teacher_receipts']
            and outcome_hash == panel_binding['teacher_outcomes_sha256'] == report['outcomes_sha256']
            and digest_file(plan_file) == report['plan_sha256'] == outcome['plan_sha256']
            and plan['source_risk_plan_sha256'] == digest_file(study / protocol['teacher']['same_as'])
            and plan['model'] == protocol['teacher']['model']
            and teacher.keys() == gold.keys(), 'Expected the bound complete same-question teacher pool')
    for row in public:
        item = teacher[case_key(row)]
        require(item['report'] == row['report']
                and item['prompt_sha256'] == sha256(native.compact_prompt(row).encode()).hexdigest()
                and item['teacher_model'] == plan['model'] and item['profile_sha256'] == plan['profile_sha256']
                and item['meter_state'] == 'complete' and type(item['teacher_known_tokens']) is int
                and item['teacher_usage']['total_tokens'] == item['teacher_known_tokens'] > 0
                and type(item['teacher_executable']) is bool and type(item['teacher_strict_correct']) is bool
                and (not item['teacher_strict_correct'] or item['teacher_executable']),
                'Teacher reply differs from the public prompt, reported score, or recorded usage')
    return combined, public, gold, identity, rows, controls, profile, cutoff, teacher, outcome_hash


def greedy_cases(run, panel, public, gold, identity, profile):
    directory = run / 'measurements'
    meta = read(directory / 'run.json')
    require(Path(meta['panel']).resolve() == panel and meta['n'] == [1]
            and meta['dataset'] is None and meta['workers'] == 1 and meta['single_temperature'] == 0
            and meta['measure_exclusive_engine'] is True and meta['seed'] == 20261127,
            'The greedy run differs from the fixed request configuration')
    require(digest_file(run / 'serving_profile.json') == profile['serving_profile_sha256']
            and digest_file(Path(meta['serving_profile'])) == profile['serving_profile_sha256']
            and meta['runner_sha256'] == digest_file(Path(native.__file__)),
            'The greedy run uses a different adapter profile or collector')
    groups, actual_profile = local_cases(directory, public, identity)
    require(actual_profile == profile, 'Greedy and four-sample serving profiles differ')
    with (directory / 'cases.jsonl').open(encoding='utf-8') as stream:
        for index, (row, line) in enumerate(zip(public, stream, strict=True)):
            case = json.loads(line)
            salt = sha256(f"{meta['run_salt']}:{index}:1".encode()).hexdigest()
            request = native.compact_request(native.compact_prompt(row), meta['model'], n=1, max_tokens=80,
                                             temperature=0, seed=meta['seed'] + 8 * index, cache_salt=salt)
            require(case_key(case) == case_key(row) and case['request'] == request
                    and case['response']['model'] == meta['model'], 'Unexpected greedy request or response')
            decision = native.evaluate_choices(row, case['response'], 1)
            score = native.grade_choices(row, decision, gold[case_key(row)], Path(meta['metric_dir']))
            usage = native.api_usage(case['response'])
            require(decision == case['decision'] and score == case['score'] and usage is not None
                    and usage == case['usage'], 'Greedy score or token accounting fails raw receipt replay')
    summary = read(directory / 'summary.json')
    require(sum(row['questions'] for row in summary.values()) == len(public),
            'Greedy collection summary does not account for all planned requests')
    return groups[1]


def at_cutoff(rows, cutoff):
    return {key for key, row in rows.items() if cutoff is not None and row['risk'] <= tuple(cutoff)}


def score_route(rows, chosen, teacher):
    local = {key: row['correct'] for key, row in rows.items()}
    final = {key: teacher[key]['teacher_strict_correct'] if key in chosen and teacher[key]['teacher_executable']
             else correct for key, correct in local.items()}
    local_tokens = sum(row['local_api_tokens'] for row in rows.values())
    teacher_tokens = sum(teacher[key]['teacher_known_tokens'] for key in chosen)
    return {
        'cases': len(rows), 'routed': len(chosen), 'local_correct': sum(local.values()), 'correct': sum(final.values()),
        'recoveries': sum(final[key] and not local[key] for key in final),
        'harms': sum(local[key] and not final[key] for key in final),
        'local_tokens': local_tokens, 'teacher_tokens': teacher_tokens, 'total_tokens': local_tokens + teacher_tokens,
    }, final


def comparison(rows, greedy, control, choose_greedy, choose_control, teacher):
    reports = {case_key(row): row['report'] for row in rows}
    first, f1 = score_route({key: greedy[key] for key in reports}, choose_greedy, teacher)
    fourth, f4 = score_route(control, choose_control, teacher)
    return {'one_sample': first, 'four_samples': fourth, 'paired_one_minus_four': compare(f1, f4, reports, BOOTSTRAP_DRAWS)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study', type=Path)
    parser.add_argument('run', type=Path, nargs='?')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if args.check == (args.run is not None):
        parser.error('Use STUDY RUN for scoring or STUDY --check for input verification')
    panel, public, gold, identity, rows, control, profile, four_cutoff, teacher, outcome_hash = frozen_inputs(args.study.resolve())
    result = {'bindings': {'panel': identity, 'four_sample_profile_sha256': profile['serving_profile_sha256'],
                          'teacher_outcomes_sha256': outcome_hash, 'teacher_cases': len(teacher)}}
    if not args.check:
        greedy = greedy_cases(args.run.resolve(), panel, public, gold, identity, profile)
        one_gate = frozen_cutoff({key: greedy[key] for key in control['fit128']}, RATE, None)
        one_cutoff = one_gate['risk_cutoff']
        result['gate_rules'] = {'one_sample_fit128': one_gate, 'incumbent_four_sample_cutoff': four_cutoff}
        result['scope'] = ('Same question-only teacher trajectories and same weights. Local worker counts differ '
                           'on fit128, and local and teacher timings come from separate runs.')
        for label, name in (('calibration128', 'fit128'), ('holdout112', 'holdout112')):
            greedy_rows = {key: greedy[key] for key in control[name]}
            chosen_four = at_cutoff(control[name], four_cutoff)
            result[label] = comparison(rows[name], greedy, control[name], at_cutoff(greedy_rows, one_cutoff),
                                       chosen_four, teacher)
        held = {case_key(row): index for index, row in enumerate(rows['holdout112'])}
        ordered = sorted(held, key=lambda key: (greedy[key]['risk'], held[key]))
        chosen_one = set(ordered[:len(chosen_four)])
        result['holdout112_equal_calls'] = comparison(rows['holdout112'], greedy, control['holdout112'],
                                                      chosen_one, chosen_four, teacher)
        result['holdout112_equal_calls']['one_sample_tie_rule'] = 'pooled risk ascending, then frozen public row order'
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
