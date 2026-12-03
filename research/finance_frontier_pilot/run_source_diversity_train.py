"""Check, execute, or locate a sealed matched source-diversity training arm."""

import argparse
from collections import Counter
from hashlib import file_digest, sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys

from scoring import parse_dsl
from table_scope_replay import parse_call, split_items


ARMS = ('new_source', 'seen_source')
FIT = Path('training/source_diversity_operator_match_v1')
SELECTION = Path('analysis/source_diversity_operator_match_v1.json')
SERVING = Path('serving/joint_preference_control_calibration_v1/serving_profile.json')
WARM = Path('training/semantic_joint_preference_run_v1/control/run/adapter_0256')
DRIVER = Path('training/scale_4000_v1/fixed_update_extension_v1/train_matched.py')
TRAIN194 = Path('analysis/semantic_pair_extension_v1/panel')
EVAL_PROTOCOL = Path('analysis/semantic_joint_preference_run_v1/EVAL_PROTOCOL.json')
MANIFEST_SHA256 = 'a09546f40f86a1e3b86c9d960a073e36877d597c7a67a0b699a447e972d9cb45'
SELECTION_SHA256 = '5b68fa928b3d38aa9005751572ad300905ac96ba758a6ee42aef4e35ad932986'
SERVING_SHA256 = 'dd7d0e17b3be1a254ed188c5482e827525668a43837c264c266b88904de883fa'
DRIVER_SHA256 = 'b06d02d6d83ccc87181591b0980405d75a552f7f65996e9d5a6c560db48ae927'
EVAL_PROTOCOL_SHA256 = '4f70837ea0b089a0c552bf5579c95b1b09fbbfab1c3d60154dbe4be8115b0126'
COUNTS = {'finqa': 187, 'tatqa': 281}
STEPS, PER_STEP, MICROBATCHES, PADDED = 117, 4, 240, 503106
STATUS = 'TRAINED_ODA_JOINT_COMPACT_FIXED_UPDATE'
TOTAL_FIELDS = ('examples', 'optimizer_updates', 'sequence_tokens', 'supervised_tokens',
                'microbatches', 'padded_forward_tokens')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def read_bound(path, expected):
    require(path.resolve(strict=True) == path, f'Unexpected artifact location: {path}')
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == expected, f'Frozen artifact changed: {path.name}')
    return raw


def read_arm(root, arm, manifest, eos):
    def records(kind):
        name = f'{arm}_{kind}.jsonl'
        return [json.loads(line) for line in read_bound(root / name, manifest['files'][name]).splitlines()]

    targets, encoded = records('targets'), records('encoded')
    roster = [(row['dataset'], row['id']) for row in targets]
    require(Counter(dataset for dataset, _ in roster) == COUNTS
            and len(set(roster)) == len(roster)
            and roster == [(row['dataset'], row['id']) for row in encoded],
            f'{arm}: carrier IDs, order, or datasets differ')
    for row in encoded:
        ids, prefix = row['input_ids'], row['prefix']
        require(type(prefix) is int and 0 < prefix < len(ids) <= 16384 and ids[-1] == eos
                and all(type(token) is int and token >= 0 for token in ids),
                f'{arm}: invalid encoded sequence at {row["id"]}')
    return targets, encoded


def verify_pairs(targets, rows, selection):
    tatqa = {pair['new']: pair for pair in selection['pairs']}
    require(len(tatqa) == len(selection['pairs']) == COUNTS['tatqa'], 'Expected one pair per new TAT-QA source')
    exact = 0
    for index, (new, seen) in enumerate(zip(*targets, strict=True)):
        require(new['dataset'] == seen['dataset'], 'Paired datasets differ')
        if new['dataset'] == 'finqa':
            require(new == seen and rows[ARMS[0]][index] == rows[ARMS[1]][index],
                    'The shared FinQA replay differs between arms')
            continue
        pair = tatqa.pop(new['id'], None)
        require(pair is not None and seen['id'] == pair['seen'] and seen['source_group'] == pair['seen_group']
                and new['source_group'] != seen['source_group'] and new['depth'] == seen['depth'],
                'TAT-QA source match or depth differs')
        for item, key in ((new, 'new_ops'), (seen, 'seen_ops')):
            declaration = parse_dsl(item['target'])
            operators = [parse_call(step)[0] for step in split_items(declaration['program'])]
            require(len(operators) == pair['steps'] and operators == pair[key] and declaration['scale'] == pair['scale'],
                    f'TAT-QA target program or scale differs at {item["id"]}')
        exact += pair['new_ops'] == pair['seen_ops']
    require(not tatqa and exact == selection['exact_step_scale_operator_sequence'] == 279,
            'TAT-QA operator sequence match count differs')
    groups = [{row['source_group'] for row in arm if row['dataset'] == 'tatqa'} for arm in targets]
    require(all(len(group) == COUNTS['tatqa'] for group in groups) and groups[0].isdisjoint(groups[1]),
            'TAT-QA source groups overlap or repeat')


def verify_schedule(manifest, rows):
    seen, schedule = set(), []
    for update in manifest['updates']:
        batches = []
        for batch in update:
            indices, width = tuple(batch['slots']), batch['common_pad_tokens']
            require(1 <= len(indices) <= 2
                    and all(type(i) is int and 0 <= i < sum(COUNTS.values()) for i in indices)
                    and len(set(indices)) == len(indices) and seen.isdisjoint(indices),
                    'A shared microbatch has invalid or repeated slots')
            longest = max(len(arm[i]['input_ids']) for arm in rows.values() for i in indices)
            require(type(width) is int and width == longest and (len(indices) == 1 or width * 2 <= 4096),
                    'Shared padding width or microbatch budget differs')
            seen.update(indices)
            batches.append((indices, width))
        require(sum(len(indices) for indices, _ in batches) == PER_STEP,
                'The optimizer update consumes a different number of rows')
        schedule.append(tuple(batches))
    flat = [batch for update in schedule for batch in update]
    require(len(schedule) == STEPS and len(seen) == sum(COUNTS.values())
            and len(flat) == MICROBATCHES and sum(len(indices) * width for indices, width in flat) == PADDED,
            'The shared schedule totals differ')
    return tuple(schedule)


def check(study):
    root = study / FIT
    manifest = json.loads(read_bound(root / 'manifest.json', MANIFEST_SHA256))
    require(manifest['schema'] == 'joint-compact-source-operator-match-cpu-v1'
            and manifest['status'] == 'CPU_CARRIERS_AND_SHARED_BATCHES_VALIDATED'
            and manifest['counts'] == COUNTS and manifest['examples_per_update'] == PER_STEP
            and manifest['optimizer_updates_per_arm'] == STEPS and manifest['shared_microbatches'] == MICROBATCHES
            and manifest['padded_sequence_tokens_per_arm'] == PADDED and manifest['seed'] == 17
            and Path(manifest['selection']) == SELECTION and manifest['selection_sha256'] == SELECTION_SHA256
            and manifest['operator_match_pairs'] == 279 and Path(manifest['frozen_warm_serving_profile']) == SERVING
            and Path(manifest['warm_adapter']) == WARM
            and set(manifest['files']) == {f'{arm}_{kind}.jsonl' for arm in ARMS for kind in ('targets', 'encoded')},
            'The source-diversity CPU manifest does not match the frozen recipe')
    selection = json.loads(read_bound(study / SELECTION, SELECTION_SHA256))
    serving = json.loads(read_bound(study / SERVING, SERVING_SHA256))
    evaluation = json.loads(read_bound(study / EVAL_PROTOCOL, EVAL_PROTOCOL_SHA256))
    panel = evaluation['panels']['train194']
    panel_root = study / TRAIN194
    require(evaluation['scope'] == 'TRAIN only' and Path(panel['panel']) == panel_root
            and set(panel['sha256']) == {'public.jsonl', 'references.jsonl'}
            and all(digest(panel_root / name) == checksum for name, checksum in panel['sha256'].items()),
            'The TRAIN194 evaluation panel changed')
    adapter = study / WARM
    artifacts = manifest['warm_adapter_files']
    result = json.loads(read_bound(adapter.parent / 'RESULT.json', serving['training_result_sha256']))
    warm = json.loads(read_bound(adapter.parent / 'PLAN.json', result['plan_sha256']))
    lora = {'rank': 8, 'alpha': 16, 'dropout': 0.0, 'target_modules': ['q_proj', 'v_proj']}
    model = Path(warm['model_path'])
    mounts = {row['Destination']: (row['Source'], row['RW']) for row in serving['mounts']}
    require(serving['model'] == 'oda-compact-joint'
            and mounts['/adapters/joint'] == (str(adapter), False)
            and mounts['/models/oda'] == (str(model), False)
            and serving['adapter_files'] == artifacts
            and set(artifacts) == {'adapter_config.json', 'adapter_model.safetensors'}
            and result['status'] == 'TRAINED_ODA_JOINT_COMPACT_JOINT_PREFERENCE'
            and result['arm'] == warm['arm'] == 'control' and result['examples'] == 256
            and result['adapters'] == [{'examples': 256, 'directory': str(adapter), 'artifacts': artifacts}]
            and warm['seed'] == 17 and warm['planned'] is warm['thinking'] is False and warm['lora'] == lora,
            'The incumbent adapter differs from the frozen control serving and training receipts')
    require(all(digest(adapter / name) == checksum for name, checksum in artifacts.items())
            and all(digest(model / name) == checksum for name, checksum in warm['model_files'].items())
            and digest(study / DRIVER) == DRIVER_SHA256,
            'The incumbent adapter, base tokenizer, or reusable training driver changed')
    pairs = [read_arm(root, arm, manifest, warm['eos_token_id']) for arm in ARMS]
    rows = {arm: encoded for arm, (_, encoded) in zip(ARMS, pairs, strict=True)}
    verify_pairs([targets for targets, _ in pairs], rows, selection)
    schedule = verify_schedule(manifest, rows)
    plans = {}
    for arm, encoded in rows.items():
        sizes = [len(row['input_ids']) for row in encoded]
        supervised = sum(size - row['prefix'] for size, row in zip(sizes, encoded, strict=True))
        require(supervised == manifest['supervised_tokens'][arm], f'{arm}: supervised token count differs')
        plans[arm] = {
            'schema': 'oda-joint-compact-source-diversity-v1', 'arm': arm, 'planned': False, 'thinking': False,
            'examples': len(sizes), 'examples_per_update': PER_STEP, 'optimizer_updates': STEPS,
            'sequence_tokens': sum(sizes), 'supervised_tokens': supervised, 'microbatches': MICROBATCHES,
            'padded_forward_tokens': PADDED, 'max_sequence': max(sizes), 'pad_token_id': warm['pad_token_id'],
            'seed': warm['seed'], 'lora': lora,
            'optimizer': {'epochs': 1, 'peak_lr': 3e-5, 'schedule': '5% warmup, cosine to 20% peak'},
            'model_path': str(model), 'model_files': warm['model_files'], 'warm_adapter_path': str(adapter),
            'warm_adapter': artifacts, 'warm_training_result_sha256': serving['training_result_sha256'],
            'warm_serving_profile_sha256': SERVING_SHA256, 'manifest_sha256': MANIFEST_SHA256,
            'selection_sha256': SELECTION_SHA256, 'training_driver_sha256': DRIVER_SHA256,
            'train194_sha256': panel['sha256'],
            'targets_sha256': manifest['files'][f'{arm}_targets.jsonl'],
            'encoded_sha256': manifest['files'][f'{arm}_encoded.jsonl'], 'http_model_requests': 0,
            'optimizer_boundary_cooling': {'minimum_seconds': 900, 'stable_ready_seconds': 180},
        }
    return plans, rows, schedule


def verified_adapter(out, arm, plan):
    """Verify the sealed training arm against its independently reconstructed plan."""
    plan_path, result_path = out / 'PLAN.json', out / 'RESULT.json'
    require(plan_path.resolve(strict=True) == plan_path and result_path.resolve(strict=True) == result_path,
            'The training plan or result resolves outside its expected location')
    plan_bytes = plan_path.read_bytes()
    require(json.loads(plan_bytes) == plan, 'The saved plan differs from the frozen matched arm')
    result = json.loads(result_path.read_bytes())
    require(result['status'] == STATUS and result['arm'] == arm
            and result['plan_sha256'] == sha256(plan_bytes).hexdigest() and result['http_model_requests'] == 0
            and all(result[key] == plan[key] for key in TOTAL_FIELDS),
            'The training result differs from the frozen matched arm')
    saved = result['adapters']
    checkpoint = out / f'adapter_{plan["examples"]:04d}'
    require(len(saved) == 1 and saved[0]['examples'] == plan['examples']
            and Path(saved[0]['directory']) == checkpoint
            and set(saved[0]['artifacts']) == {'adapter_config.json', 'adapter_model.safetensors'}
            and all((checkpoint / name).resolve(strict=True) == checkpoint / name
                    and digest(checkpoint / name) == checksum for name, checksum in saved[0]['artifacts'].items()),
            'The final checkpoint differs from the training receipt')
    return checkpoint


def train(study, arm, plan, rows, updates):
    hold_value = os.environ.get('GB10_THERMAL_HOLD_FILE')
    require(os.environ.get('FINANCE_SOURCE_DIVERSITY_COORDINATOR') == '1' and hold_value,
            'Training requires the source-diversity coordinator and an enclosing thermal supervisor')
    hold_file = Path(hold_value)
    require(hold_file.is_absolute() and hold_file.parent.is_dir()
            and hold_file.resolve() == hold_file and hold_file.is_relative_to(study) and not hold_file.exists(),
            'The thermal supervisor hold path is invalid or already active')
    out = study / FIT / arm / 'run'
    require(out.resolve() == out and not out.exists(), 'The arm output already exists or has an unexpected location')
    path = study / DRIVER
    spec = spec_from_file_location('source_diversity_matched_driver', path)
    driver = module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(driver)
    runtime_paths = {
        driver.THERMAL_GUARD, driver.THERMAL_HELPER, path.parent / 'matched_batches.py',
        study / 'training/train_joint.py', study / 'training/planning_v1/train_plan.py',
        study / 'training/planning_v1/prepare.py', study / 'data/build_data.py',
        driver.REPO / 'scripts/graph/research_gpu_guard.py',
    }
    require(all(digest(dependency) == driver.PINS[dependency] for dependency in runtime_paths),
            'A reusable training or thermal runtime dependency changed')
    engine = driver.load_engine()
    out.mkdir(mode=0o700, parents=True)
    engine.base.write_json(out / 'PLAN.json', plan)
    driver.run_arm(engine, out, plan, rows, updates)
    verified_adapter(out, arm, plan)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study', type=Path)
    parser.add_argument('action', choices=('check', 'train', 'adapter'))
    parser.add_argument('arm', nargs='?', choices=ARMS)
    args = parser.parse_args()
    if (args.action == 'check') != (args.arm is None):
        parser.error('Specify one arm for train or adapter, or only STUDY check')
    try:
        study = args.study.resolve(strict=True)
        plans, rows, updates = check(study)
        if args.action == 'check':
            print(json.dumps({'status': 'CPU_CHECKED', 'manifest_sha256': MANIFEST_SHA256,
                              'arms': {arm: {key: plan[key] for key in TOTAL_FIELDS}
                                       for arm, plan in plans.items()}}, sort_keys=True))
        elif args.action == 'adapter':
            print(verified_adapter(study / FIT / args.arm / 'run', args.arm, plans[args.arm]))
        else:
            train(study, args.arm, plans[args.arm], rows[args.arm], updates)
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise SystemExit(f'Source-diversity training: {error}') from error


if __name__ == '__main__':
    main()
