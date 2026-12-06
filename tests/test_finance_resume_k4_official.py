import json
from pathlib import Path
import sys

import pytest


@pytest.fixture
def resume(monkeypatch):
    source = Path(__file__).resolve().parents[1] / 'research' / 'finance_frontier_pilot'
    monkeypatch.syspath_prepend(str(source))
    import resume_k4_official

    return resume_k4_official


@pytest.fixture
def cloud_prefix(resume, tmp_path, monkeypatch):
    root = tmp_path / 'cloud'
    (root / 'shards').mkdir(parents=True)
    endpoint = 'http://127.0.0.1:18160/v1'
    public = [{'id': 'a', 'report': 'r', 'dataset': 'tatqa'}]
    panel = (public, {}, 'panel-hash')
    source = 'official-source'
    monkeypatch.setattr(resume, 'validate_official_panel', lambda *args: source)
    from live_policy_timing import ISOLATED_ACTOR_STORE, JOINT_STEADY_SHARD

    thermal = {**resume.THERMAL_CLOUD_AWARE_DUTY, 'script_sha256': 'a' * 64}
    plan = {
        'schema': resume.JOINT_STEADY_PLAN, 'dataset': 'tatqa', 'joint_workers': 4,
        'joint_steady_block': resume.BLOCK, 'panel': panel[2], 'official_source': source,
        'case_order': [{'id': row['id'], 'report': row['report'], 'policy_order': list(arms)}
                       for row, arms in resume.joint_wave_cases(public, resume.BLOCK)],
        'policies': list(resume.JOINT_POLICIES), 'gate_n': resume.JOINT_N, 'gate_rate': resume.JOINT_RATE,
        'endpoint': endpoint, 'transport_relocation': {
            'live_endpoint': endpoint, 'archived_endpoint': 'http://127.0.0.1:18157/v1',
        },
        'thermal_guard': thermal, 'local_selection': 'confidence-rerank-v1',
        'actor_store_scope': ISOLATED_ACTOR_STORE,
    }
    plan_path = root / 'joint_plan.json'
    plan_path.write_text(json.dumps(plan), encoding='utf-8')
    plan_hash = resume.digest_file(plan_path)
    (root / 'progress.json').write_text(json.dumps({
        'planned_questions': resume.OFFICIAL_COUNTS['tatqa'], 'complete_paired_questions': 0,
        'attempts': 0, 'next_offset': 0, 'joint_plan_sha256': plan_hash,
    }), encoding='utf-8')
    return root, panel, endpoint, thermal, plan, plan_hash, JOINT_STEADY_SHARD


def test_resume_requires_the_exact_thermal_profile(resume, cloud_prefix):
    root, panel, endpoint, thermal, *_ = cloud_prefix
    assert resume.accepted_prefix(root.parent, root.name, 'tatqa', panel, endpoint, thermal).rows == []
    for requested in (
        {**resume.THERMAL_PILOT_DUTY, 'script_sha256': thermal['script_sha256']},
        {**resume.THERMAL_BOUNDED_DUTY, 'script_sha256': thermal['script_sha256']},
        {**thermal, 'script_sha256': 'b' * 64},
        {**thermal, 'elapsed_cooldown_exempt_policies': []},
    ):
        with pytest.raises(ValueError, match='frozen thermal configuration differs'):
            resume.accepted_prefix(root.parent, root.name, 'tatqa', panel, endpoint, requested)


def test_resume_rejects_a_mixed_shard_inside_the_cloud_prefix(resume, cloud_prefix):
    root, panel, endpoint, thermal, plan, plan_hash, shard_kind = cloud_prefix
    shard = root / 'shards' / '00000'
    shard.mkdir()
    (shard / 'run.json').write_text(json.dumps({
        'schema': shard_kind, 'joint_plan_sha256': plan_hash, 'case_offset': 0,
        'case_order': plan['case_order'], 'transport_relocation': plan['transport_relocation'],
        'joint_workers': 4, 'joint_steady_block': resume.BLOCK,
        'local_selection': plan['local_selection'], 'actor_store_scope': plan['actor_store_scope'],
        'thermal_guard': {**resume.THERMAL_BOUNDED_DUTY, 'script_sha256': thermal['script_sha256']},
    }), encoding='utf-8')
    with pytest.raises(ValueError, match='wave shard must use the frozen'):
        resume.accepted_prefix(root.parent, root.name, 'tatqa', panel, endpoint, thermal)


def test_cloud_admission_flag_requires_bounded_admission(resume, tmp_path, monkeypatch, capsys):
    argv = [str(resume.__file__), '--benchmark', str(tmp_path),
            '--finqa', 'finqa', '--tatqa', 'tatqa', '--pilot-namespace', 'pilot',
            '--pilot-receipt', str(tmp_path), '--thermal-guard', str(tmp_path),
            '--reference-profile', str(tmp_path), '--gate', str(tmp_path), '--port', '18214',
            '--thermal-cloud-aware-admission', 'next']
    monkeypatch.setattr(sys, 'argv', argv)
    with pytest.raises(SystemExit) as stop:
        resume.main()
    assert stop.value.code == 2
    assert '--thermal-cloud-aware-admission requires --thermal-bounded-admission' in capsys.readouterr().err


def test_cloud_pilot_requires_an_actual_cooldown(resume, tmp_path, monkeypatch):
    row = {'arm_batches': {'deepseek-direct': {'thermal_groups': [
        {'thermal_wait_seconds': 0, 'thermal_cooldown_seconds': 0, 'elapsed_cooldown_skipped': True},
    ]}}}
    prefix = resume.Prefix(tmp_path, {
        'thermal_guard': resume.THERMAL_CLOUD_AWARE_DUTY,
        'serving_sha256': 'serving_profile.json', 'gate_sha256': 'train_gate.json',
    }, [row] * resume.BLOCK, 1)
    (tmp_path / 'restore.status').write_text('ready\n', encoding='utf-8')
    monkeypatch.setattr(resume, 'digest_file', lambda path: path.name)
    monkeypatch.setattr(resume, 'bind_block', lambda *args: None)
    with pytest.raises(ValueError, match='did not record its required cooldown'):
        resume.verify_pilot(prefix, tmp_path)
    row['arm_batches']['car-compiled'] = {'thermal_groups': [
        {'thermal_wait_seconds': 301, 'thermal_cooldown_seconds': 300, 'elapsed_cooldown_skipped': False},
    ]}
    resume.verify_pilot(prefix, tmp_path)
