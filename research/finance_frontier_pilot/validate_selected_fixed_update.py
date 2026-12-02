"""Validate selected fixed-update weights and their frozen K4 inputs before serving."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from benchmark_actions import digest_file, read_panel
from compact_consensus import api_usage, compact_prompt, compact_request
from compact_frontier import calibration_report


# Frozen TRAIN194 protocol and drain-checked collector used by the selection/measurement launcher.
SELECTION_PROTOCOL_SHA256 = '3e3ecfff11a7d48c392c1c2de8cf35d726d326c14e2338033c5a9231b99fafb8'
CALIBRATION_RUNNER_SHA256 = 'dfc9497b2fc29f091092e34a1566e898b46e08afda4a084db0388d57fa9b60fd'
TRAIN128_SUMMARY_SHA256 = 'a65ab4c921add62a7dfeed39303b273c4d67e5fbc640cbc235a76779ad7fd616'
ARCHIVE_BASE = 'http://127.0.0.1:18157/v1'
MODEL = 'oda-compact-joint'
SETTINGS = {'base': ARCHIVE_BASE, 'model': MODEL, 'n': [4], 'dataset': None, 'workers': 4, 'max_tokens': 80,
            'temperature': .6, 'single_temperature': 0.0, 'seed': 20261127, 'timeout': 120, 'planned': False,
            'without_logprobs': False, 'shared_request_cache': False, 'measure_exclusive_engine': True}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_json(path, expected):
    require(digest_file(path) == expected, f'Frozen artifact digest differs: {path.name}')
    return read(path)


def frozen_candidate(study, report, model):
    selection = report['adapter_selection']
    comparison = {key: value for key, value in report.items() if key != 'adapter_selection'}
    comparison_sha = sha256(json.dumps(comparison, sort_keys=True).encode()).hexdigest()
    arm = selection['selected_arm']
    require(selection['schema'] == 'joint-compact-fixed-update-selection-v1'
            and selection['matched_comparison_sha256'] == comparison_sha
            and arm in ('new', 'replay') and arm in selection['eligible_arms'],
            'Expected a promoted matched arm from the complete TRAIN194 selection report')

    fit = study / 'training/scale_4000_v1/fixed_update_extension_v1'
    protocol = checked_json(fit / 'ADAPTER_SELECTION_PROTOCOL.json', SELECTION_PROTOCOL_SHA256)
    manifest = checked_json(fit / 'manifest.json', protocol['matched_training_manifest_sha256'])
    protocol_binding = manifest['inputs']['train194_protocol']
    protocol_path = (study / protocol_binding['path']).resolve(strict=True)
    require(protocol_path.is_relative_to(study) and selection['selection_protocol_sha256'] == SELECTION_PROTOCOL_SHA256
            and selection['manifest_sha256'] == comparison['manifest_sha256'] == protocol['matched_training_manifest_sha256']
            and selection['evaluation_protocol_sha256'] == comparison['protocol_sha256']
            == protocol['evaluation_protocol_sha256'] == protocol_binding['sha256'] == digest_file(protocol_path)
            and manifest['schema'] == 'joint-compact-fixed-update-extension-v1',
            'The selection, training manifest and frozen TRAIN194 protocol differ')

    bindings = comparison['receipt_bindings']
    require(set(bindings) == {'new', 'replay'} and all(entry['native_posts'] == 388 for entry in bindings.values())
            and all(selection['receipt_bindings'][key] == entry for key, entry in bindings.items()),
            'The promoted arm must match the complete TRAIN194 comparison bindings')
    binding = bindings[arm]
    train = fit / arm / 'run'
    adapter = train / 'adapter_1000'
    plan = checked_json(train / 'PLAN.json', binding['training_plan_sha256'])
    result = checked_json(train / 'RESULT.json', binding['training_result_sha256'])
    require(adapter.resolve(strict=True) == adapter and Path(binding['adapter_directory']) == adapter
            and result['status'] == 'TRAINED_ODA_JOINT_COMPACT_FIXED_UPDATE'
            and result['plan_sha256'] == binding['training_plan_sha256']
            and result['arm'] == plan['arm'] == arm and result['optimizer_updates'] == plan['optimizer_updates'] == 250
            and result['http_model_requests'] == plan['http_model_requests'] == 0
            and result['examples'] == plan['examples'] == 1000 and plan['planned'] is False
            and Path(plan['model_path']).resolve() == model.resolve()
            and plan['manifest_sha256'] == comparison['manifest_sha256'] and plan['train194'] == manifest['train194'],
            'Promoted adapter path or verified training details differ')
    artifacts = binding['adapter_files']
    adapters = result['adapters']
    require(len(adapters) == 1 and adapters[0]['examples'] == 1000
            and adapters[0]['directory'] == str(adapter) and adapters[0]['artifacts'] == artifacts
            and set(artifacts) == {'adapter_config.json', 'adapter_model.safetensors'}
            and all((adapter / name).resolve(strict=True) == adapter / name
                    and digest_file(adapter / name) == digest for name, digest in artifacts.items()),
            'Promoted adapter weights differ from the selection binding')
    return train, adapter, binding


def verify_serving(profile, adapter, binding, model, image):
    mount = {'Source': str(adapter), 'Destination': '/adapters/joint', 'RW': False}
    weights = [row for row in profile['mounts'] if row['Destination'] == mount['Destination']]
    base_mounts = [row for row in profile['mounts'] if row['Destination'] != mount['Destination']]
    archive = profile['argv']
    engine = binding['matched_engine']
    selected = engine['argv'].copy()
    for argv in (archive, selected):
        require(argv.count('--host') == argv.count('--port') == 1 and argv[argv.index('--host') + 1] == '127.0.0.1',
                'Expected the recorded local serving host and port')
    require(archive[archive.index('--port') + 1] == '18157', 'TRAIN128 calibration must archive port 18157')
    selected[selected.index('--port') + 1] = '18157'
    require(weights == [mount] and base_mounts == engine['mounts']
            and {'Source': str(model), 'Destination': '/models/oda', 'RW': False} in base_mounts
            and archive == selected and profile['image'] == engine['image'] == image
            and profile['model'] == engine['model'] == MODEL
            and profile['adapter_files'] == binding['adapter_files']
            and profile['training_result_sha256'] == binding['training_result_sha256'],
            'Calibration serving profile differs from the selected checkpoint or engine')


def verify_native(calibration, public, identity, profile_sha, metric):
    directory = calibration / 'measurements'
    meta = read(directory / 'run.json')
    driver = Path(__file__).resolve().parent
    require(all(meta.get(key) == value for key, value in SETTINGS.items())
            and meta['panel_sha256'] == identity and meta['serving_profile_sha256'] == profile_sha
            and Path(meta['metric_dir']).resolve() == metric.resolve()
            and meta['runner_sha256'] == CALIBRATION_RUNNER_SHA256
            and meta['compiler_sha256'] == digest_file(driver / 'table_scope_replay.py')
            and meta['scorer_sha256'] == digest_file(driver / 'scoring.py')
            and (calibration / 'restore.status').read_text().strip() == 'ready',
            'Expected a complete TRAIN128 calibration with exclusive native accounting and restored service')

    inputs = {(row['dataset'], row['id']): (index, row) for index, row in enumerate(public)}
    seen, batches = set(), defaultdict(list)
    with (directory / 'cases.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            case = json.loads(line)
            key = case['dataset'], case['id']
            index, row = inputs[key]
            salt = sha256(f'{meta["run_salt"]}:{index}:4'.encode()).hexdigest()
            request = compact_request(compact_prompt(row), MODEL, n=4, max_tokens=80, temperature=.6,
                                      seed=20261127 + index * 8, cache_salt=salt)
            response = case['response']
            usage = api_usage(response)
            require(key not in seen and case['n'] == 4 and case['report'] == row['report']
                    and case['transport'] == 'vllm_chat_nonstream' and case['request'] == request
                    and response['model'] == MODEL and sorted(choice['index'] for choice in response['choices']) == [0, 1, 2, 3]
                    and usage is not None and usage == case['usage'],
                    'Calibration reply, request or usage differs from the frozen native plan')
            seen.add(key)
            batches[f'{key[0]}/n4'].append(usage)
    summary = read(directory / 'summary.json')
    require(seen == inputs.keys() and summary.keys() == batches.keys(),
            'Expected one four-sample reply per exact TRAIN128 question')
    for name, usages in batches.items():
        entry = summary[name]
        totals = {key: sum(usage[key] for usage in usages) for key in ('prompt_tokens', 'completion_tokens', 'total_tokens')}
        work = entry['engine_work']
        require(entry['questions'] == entry['known_api_usage'] == len(usages) and entry['api_tokens'] == totals
                and work['idle_before_after'] is True and work['completion_tokens_reconcile'] is True
                and work['counter_deltas']['generated_tokens'] == totals['completion_tokens']
                and work['counter_deltas']['requests_finished'] == 4 * len(usages),
                f'Native TRAIN128 counts do not reconcile for {name}')
    with (calibration / 'vllm.log').open(encoding='utf-8') as stream:
        posts = sum(line.rstrip().endswith('"POST /v1/chat/completions HTTP/1.1" 200 OK') for line in stream)
    require(posts == len(seen) == 128, 'Saved native server posts must reconcile to all 128 replies')


def validate(study, selection_path, selection_sha, calibration, gate_path, gate_sha, model, image, metric):
    study = study.resolve(strict=True)
    selection_path, calibration, gate_path = (path.resolve(strict=True) for path in (selection_path, calibration, gate_path))
    require(selection_path.is_relative_to(study) and gate_path.is_relative_to(study)
            and calibration.parent == study / 'serving', 'Selection, gate and calibration must belong to this study')
    report = checked_json(selection_path, selection_sha)
    train, adapter, binding = frozen_candidate(study, report, model)
    profile_path = calibration / 'serving_profile.json'
    profile = read(profile_path)
    verify_serving(profile, adapter, binding, model, image)

    panel = study / 'data/calibration'
    summary = panel.parent / 'summary.json'
    require(panel.resolve(strict=True) == panel and digest_file(summary) == TRAIN128_SUMMARY_SHA256,
            'Expected the study-owned panel and frozen TRAIN128 provenance summary')
    public, _, identity = read_panel(panel, None)
    require(Counter(row['dataset'] for row in public) == {'finqa': 32, 'tatqa': 96},
            'Expected the canonical 32 FinQA and 96 TAT-QA TRAIN calibration questions')
    profile_sha = digest_file(profile_path)
    verify_native(calibration, public, identity, profile_sha, metric)
    policy = checked_json(gate_path, gate_sha)
    settings = SimpleNamespace(train_summary=summary, local=calibration / 'measurements',
                               teacher=None, rates=[.2])
    require(policy == calibration_report(settings, public, identity),
            'Frozen K4 gate differs from the unlabelled n4/.2 TRAIN128 calibration')
    return train, adapter, profile_path, gate_path


if __name__ == '__main__':
    study, selection, selection_sha, calibration, gate, gate_sha, model, image, metric = sys.argv[1:]
    try:
        values = validate(Path(study), Path(selection), selection_sha, Path(calibration), Path(gate), gate_sha,
                          Path(model), image, Path(metric))
    except (KeyError, IndexError, TypeError, ValueError, OSError) as exc:
        raise SystemExit(f'Selected fixed-update preflight: {exc}') from exc
    print(*values, sep='\n')
