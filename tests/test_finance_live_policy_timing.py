from collections import Counter
from contextlib import ExitStack, nullcontext
import json
from pathlib import Path
import sys
from threading import Barrier, Event, Lock
from types import SimpleNamespace

import pytest


@pytest.fixture
def timing(monkeypatch):
    source = Path(__file__).resolve().parents[1] / 'research' / 'finance_frontier_pilot'
    monkeypatch.syspath_prepend(str(source))
    import live_policy_timing

    return live_policy_timing


@pytest.fixture
def question():
    return {'dataset': 'finqa', 'id': 'train-item', 'report': 'train-report', 'question': 'What is the total?',
            'pre_text': [], 'post_text': [], 'table': [['Row', '2023'], ['Revenue', '3']]}


def call_receipt(reply, elapsed=1, tokens=12):
    return {'text': reply, 'elapsed_seconds': elapsed, 'usage': None if tokens is None else {'total': tokens},
            'finish': ['stop'], 'errors': [], 'exit_code': 0}


def test_fixed_policies_use_numeric_and_execution_gates(timing, question):
    qwen, deepseek = timing.MANAGED
    replies = {'low': 'invalid', 'free': 'Final answer: 3', qwen: 'invalid',
               deepseek: 'Final program: add(1, 2)'}
    calls = []

    def call(name, role, prompt):
        assert role == 'solve' and question['question'] in prompt
        calls.append(name)
        return call_receipt(replies[name])

    action, _ = timing.select_policy(question, 'contract', call)
    assert calls == ['low', 'free'] and action['selected_stage'] == 'free_oda'
    calls.clear()
    replies['free'] = 'missing'
    action, _ = timing.select_policy(question, 'contract', call)
    assert calls == ['low', 'free', qwen, deepseek] and action['selected_model'] == deepseek
    calls.clear()
    replies.update({qwen: 'Final program: add(1, 2)', deepseek: 'invalid'})
    action, _ = timing.select_policy(question, 'ds-first', call)
    assert calls == [deepseek, qwen] and action['selected_model'] == qwen
    calls.clear()
    action, _ = timing.select_policy(question, 'qwen-first', call)
    assert calls == [qwen] and action['selected_model'] == qwen
    calls.clear()
    replies.update({qwen: 'invalid', deepseek: 'Final program: add(1, 2)'})
    action, _ = timing.select_policy(question, 'qwen-first', call)
    assert calls == [qwen, deepseek] and action['selected_model'] == deepseek


def test_train_order_seed_balances_six_permutations(timing, question):
    rows = [dict(question, id=str(index)) for index in range(6)]
    cases = timing.frozen_cases(rows, 6)
    assert cases == timing.frozen_cases(list(reversed(rows)), 6)
    assert len({order for _, order in cases}) == 6


@pytest.mark.parametrize('dataset,count', [('finqa', 1147), ('tatqa', 718)])
def test_full_panel_requires_complete_official_request(timing, dataset, count):
    args = SimpleNamespace(dataset=dataset, cases=count, stage='eval', offset=0,
                           compare_baselines=True, compact_container='a' * 12)
    timing.validate_full_panel_request(args)
    for key, value in [('cases', count - 1), ('offset', 1), ('stage', 'fit'),
                       ('compare_baselines', False), ('compact_container', None)]:
        changed = SimpleNamespace(**{**vars(args), key: value})
        with pytest.raises(ValueError, match='full-panel'):
            timing.validate_full_panel_request(changed)


def test_stratified_panel_requires_24_official_paired_questions(timing):
    args = SimpleNamespace(dataset='tatqa', cases=24, stage='eval', offset=0,
                           compare_baselines=True, compact_container='a' * 12)
    timing.validate_stratified_panel_request(args)
    for key, value in [('cases', 23), ('offset', 1), ('stage', 'fit'),
                       ('compare_baselines', False), ('compact_container', None)]:
        changed = SimpleNamespace(**{**vars(args), key: value})
        with pytest.raises(ValueError, match='stratified-panel'):
            timing.validate_stratified_panel_request(changed)


@pytest.mark.parametrize('dataset', ['finqa', 'tatqa'])
def test_stratified_sample_is_stable_and_preserves_depth_and_length(timing, question, dataset):
    rows = [dict(question, dataset=dataset, id=str(i), pre_text=['x' * i]) for i in range(100)]
    references = {
        'finqa': ('program', ('add(1, 2)', 'add(1, 2), divide(#0, 2)')),
        'tatqa': ('derivation', ('(-1,200.5) − 93%', '(1,200.5 − 93) ÷ 2 × 100%')),
    }
    field, (single, multi) = references[dataset]
    gold = {(dataset, row['id']): {field: single if i < 36 else multi} for i, row in enumerate(rows)}
    if dataset == 'tatqa':
        gold[dataset, '98'] = {field: 'implicit arithmetic'}
        gold[dataset, '99'] = {field: ''}

    cases, sampling = timing.stratified_cases(rows, gold, dataset)
    assert timing.stratified_cases(list(reversed(rows)), gold, dataset) == (cases, sampling)
    assert len(cases) == len(sampling['stratum_by_id']) == sampling['sample_n'] == 24
    assert sampling['population_n'] == 100
    assert {row['id'] for row, _ in cases} == set(sampling['stratum_by_id'])
    strata = sampling['strata']
    assert {key: strata[key]['population_n'] for key in ('single-short', 'single-long')} == {
        'single-short': 18, 'single-long': 18}
    assert strata['multi-short']['population_n'] == strata['multi-long']['population_n'] == (
        31 if dataset == 'tatqa' else 32)
    if dataset == 'tatqa':
        assert strata['unknown-short'] == strata['unknown-long'] == {'population_n': 1, 'sample_n': 1}
    observed = Counter(sampling['stratum_by_id'].values())
    assert observed == {key: value['sample_n'] for key, value in strata.items()}
    assert all(observed.values())
    expected_policies = set(timing.MATCHED_POLICIES + timing.COMPACT_POLICIES)
    for position in range(len(expected_policies)):
        assert {order[position] for _, order in cases[:len(expected_policies)]} == expected_policies


@pytest.mark.parametrize('dataset,count', [('finqa', 1147), ('tatqa', 718)])
def test_full_panel_binds_selected_rows_and_references_to_official_source(timing, monkeypatch, tmp_path,
                                                                        dataset, count):
    import cohorts

    source = {'path': str(tmp_path / 'official.json'), 'sha256': 'official'}
    (tmp_path / 'panel').mkdir()
    (tmp_path / 'panel' / 'manifest.json').write_text(
        json.dumps({'datasets': {dataset: {'eval': source}}}), encoding='utf-8')
    official = [({'dataset': dataset, 'id': str(i), 'question': f'question {i}'},
                 {'answer': i, 'question': 'not a reference field'}, 'arithmetic') for i in range(count)]
    monkeypatch.setattr(cohorts, 'read_source', lambda actual, path: (official, source))
    public = [row for row, _, _ in official]
    gold = {(dataset, row['id']): {'answer': reference['answer']} for row, reference, _ in official}
    assert timing.validate_official_panel(tmp_path, dataset, public, gold) == source
    with pytest.raises(ValueError, match='official source'):
        timing.validate_official_panel(tmp_path, dataset, public[:-1], gold)
    altered = list(public)
    altered[0] = {**altered[0], 'question': 'a changed prompt'}
    with pytest.raises(ValueError, match='official source'):
        timing.validate_official_panel(tmp_path, dataset, altered, gold)
    altered_gold = dict(gold)
    altered_gold[dataset, public[0]['id']] = {'answer': -1}
    with pytest.raises(ValueError, match='official source'):
        timing.validate_official_panel(tmp_path, dataset, public, altered_gold)
    with pytest.raises(ValueError, match='official source'):
        timing.validate_official_panel(tmp_path, dataset, [public[0], *public[1:-1], public[0]], gold)


@pytest.mark.parametrize('full_panel', [False, True])
def test_v4_alone_selects_expanded_timing_profile(timing, monkeypatch, tmp_path, full_panel):
    class ProfileReached(Exception):
        pass

    calls = []
    def profile(*args, **kwargs):
        calls.append((args, kwargs))
        raise ProfileReached

    monkeypatch.setitem(sys.modules, 'compact_eval',
                        SimpleNamespace(BASE='http://127.0.0.1:18157/v1', timed_compact_profile=profile))
    serve = tmp_path / 'oda_serving_profile.json'
    serve.write_text(json.dumps({'model': timing.ODA, 'checkpoint': timing.ODA_CHECKPOINT}), encoding='utf-8')
    args = SimpleNamespace(dataset='finqa', stage='eval', cases=1147, offset=0, compare_baselines=True,
                           compact_container='a' * 12, full_panel=full_panel, serving_profile=serve,
                           base='http://127.0.0.1:18157/v1')
    if full_panel:
        monkeypatch.setattr(timing, 'read_panel', lambda *_: (['panel'], {'gold': 1}, {'sha': 'digest'}))
        monkeypatch.setattr(timing, 'validate_official_panel', lambda *args: {'sha256': 'official'})
    with pytest.raises(ProfileReached):
        timing.run(args, tmp_path, tmp_path / 'ledger')
    assert calls == [((tmp_path, 'a' * 12, 'finqa'), {'expanded': True} if full_panel else {})]


@pytest.mark.parametrize('stratified', [False, True])
def test_official_timing_contract_declares_planned_panel_and_eleven_policies(timing, monkeypatch, tmp_path,
                                                                            question, stratified):
    serve = tmp_path / 'oda_serving_profile.json'
    serve.write_text(json.dumps({'model': timing.ODA, 'checkpoint': timing.ODA_CHECKPOINT}), encoding='utf-8')
    args = SimpleNamespace(dataset='finqa', stage='eval', cases=24 if stratified else 1147, offset=0,
                           compare_baselines=True, compact_container='a' * 12, full_panel=not stratified,
                           stratified_panel=stratified, serving_profile=serve,
                           base='http://127.0.0.1:18157/v1', qwen_api_profile=None, deepseek_api_profile=None,
                           prior_charged_tokens=0, max_posts=1, token_cap=100, namespace='full',
                           opencode=tmp_path / 'opencode', metric_dir=None)
    rows = [dict(question, id=str(i), pre_text=['x' * (i % 20)]) for i in range(1147)]
    gold = {('finqa', row['id']): {'program': 'add(1, 2)' if i % 2 else 'add(1, 2), divide(#0, 2)'}
            for i, row in enumerate(rows)}
    monkeypatch.setattr(timing, 'read_panel', lambda *_: (rows, gold, {'public.jsonl': 'panel'}))
    monkeypatch.setattr(timing, 'validate_official_panel', lambda *args: {'sha256': 'official'})
    monkeypatch.setattr(timing, 'digest_file', lambda *_: 'digest')
    monkeypatch.setenv('BUPT_API_KEY', 'test-only')
    monkeypatch.setitem(sys.modules, 'compact_eval', SimpleNamespace(
        BASE=args.base, timed_compact_profile=lambda *a, **kw: {
            'base_checkpoint': timing.ODA_CHECKPOINT, 'model': 'compact', 'checkpoint': 'adapter'}))
    monkeypatch.setitem(sys.modules, 'live_local_baselines', SimpleNamespace(
        load_local_baselines=lambda *a: ({'car': None, 'budgetverify': None}, {})))
    monkeypatch.setitem(sys.modules, 'live_author_cascade', SimpleNamespace(
        load_isolated_author_cascade=lambda *a: nullcontext((None, {}))))
    budget = SimpleNamespace(rows=[], close=lambda: None)
    monkeypatch.setattr(timing.school.campus, 'BatchBudget', lambda *_: budget)
    monkeypatch.setattr(timing.school, 'charged', lambda *_: (0, 0))
    monkeypatch.setattr(timing.school, 'has_gateway_capacity', lambda *_: True)
    monkeypatch.setattr(timing.school, 'read_profile', lambda path, _: ({}, {'model_id': path.stem}))
    monkeypatch.setattr(timing, 'OpenCode', lambda *a, **kw: SimpleNamespace(initialize_session_store=lambda: None))
    monkeypatch.setattr(timing, 'wait_service', lambda *a: None)
    collected = []
    monkeypatch.setattr(timing, 'collect_cases', lambda args, root, cases, *rest: collected.extend(cases))
    ledger = tmp_path / 'ledger'
    ledger.mkdir()
    timing.run(args, tmp_path, ledger)
    contract = json.loads((tmp_path / 'full' / 'run.json').read_text(encoding='utf-8'))
    assert contract['schema'] == ('finance-live-policy-timing-stratified-v1' if stratified
                                  else 'finance-live-policy-timing-v4')
    assert contract['full_official_panel'] is (not stratified) and contract['case_offset'] == 0
    assert contract['official_source'] == {'sha256': 'official'}
    assert len(contract['case_order']) == len(collected) == args.cases
    assert all(set(order) == set(timing.MATCHED_POLICIES + timing.COMPACT_POLICIES)
               for _, order in collected)
    if stratified:
        selected, sampling = timing.stratified_cases(rows, gold, 'finqa')
        assert contract['stratified_sampling'] == sampling
        assert selected == collected
    else:
        assert 'collection.json' in contract['full_panel_completion']


def test_matched_block_balances_positions_and_keeps_shard_order(timing, question):
    policies = timing.MATCHED_POLICIES
    n = len(policies)
    assert n == 9 and {'qwen-first', 'ds-first'} <= set(policies)
    rows = [dict(question, id=str(index)) for index in range(2 * n)]
    all_cases = timing.frozen_cases(rows, len(rows), policies)
    for position in range(n):
        assert {order[position] for _, order in all_cases[:n]} == set(policies)
    adjacent = Counter(pair for _, sequence in all_cases for pair in zip(sequence, sequence[1:]))
    assert len(adjacent) == n * (n - 1)
    assert set(adjacent.values()) == {2}
    assert timing.frozen_cases(rows, n, policies, offset=n) == all_cases[n:]


def test_direct_compiled_uses_only_the_named_model(timing, question):
    calls = []

    def call(name, role, prompt):
        calls.append((name, role))
        return call_receipt('Final program: add(1, 2)')

    selected, _ = timing.select_policy(question, 'qwen-direct', call)
    assert calls == [(timing.MANAGED[0], 'solve')]
    assert selected['selected_model'] == timing.MANAGED[0]
    assert selected['calls'] == [timing.MANAGED[0]]


def test_compact_dispatch_escalates_only_nonexecution(timing, question):
    calls = []
    replies = {'compact': 'Final program: add(1, 2)', timing.MANAGED[1]: 'invalid',
               timing.MANAGED[0]: 'Final program: add(1, 2)'}

    def call(name, role, prompt):
        calls.append((name, role))
        return call_receipt(replies[name])

    result, _ = timing.select_compact_policy(question, 'compact-fallback', call, 'compact-model')
    assert calls == [('compact', 'compact_fallback')]
    assert result['selected_model'] == 'compact-model' and result['calls'] == ['compact']
    replies['compact'] = 'not a program'
    calls.clear()
    result, _ = timing.select_compact_policy(question, 'compact-direct', call, 'compact-model')
    assert calls == [('compact', 'compact_direct')] and result['calls'] == ['compact']
    calls.clear()
    result, _ = timing.select_compact_policy(question, 'compact-fallback', call, 'compact-model')
    assert calls == [('compact', 'compact_fallback'), (timing.MANAGED[1], 'solve'),
                     (timing.MANAGED[0], 'solve')]
    assert result['selected_model'] == timing.MANAGED[0]
    assert result['calls'] == ['compact', timing.MANAGED[1], timing.MANAGED[0]]


def test_comparator_time_includes_probe_and_repair_roles(timing, question, monkeypatch, tmp_path):
    clock = [0.0]
    dispatched = []

    def local(actor, prompt, target, run_digest):
        dispatched.append(actor)
        clock[0] += 2
        return call_receipt('Final program: add(1, 2)', elapsed=1)

    def selector(row, call):
        for role in ('solve', 'probe', 'repair'):
            call(role, role, 'fixture prompt')
        return {'submission': {'arm': 'dsl', 'program': 'add(1, 2)', 'scale': '', 'answer': None,
                               'parse_mode': 'declared'}, 'calls': ['solve', 'probe', 'repair']}, row

    monkeypatch.setattr(timing, 'recorded_call', local)
    monkeypatch.setattr(timing, 'monotonic', lambda: clock[0])
    selectors = {'car': selector}
    roles = {role: role for role in ('solve', 'probe', 'repair')}
    args = SimpleNamespace(metric_dir=None)
    budget = SimpleNamespace(rows=[])
    timing.collect_cases(args, tmp_path, [(question, ('car',))], {('finqa', question['id']): {'exe_ans': 3}},
                         roles, {}, budget, 'fixture', 'digest', selectors)

    assert dispatched == ['solve', 'probe', 'repair']
    summary = json.loads((tmp_path / 'collection.json').read_text(encoding='utf-8'))
    car = summary['complete_pair_policies']['car']
    assert (car['mean_wall_seconds'], car['cost']['summed_call_seconds'], car['strict_and_executable']) == (6, 3, 1)


def test_wall_counts_fresh_routes_and_excludes_grading(timing, question, monkeypatch, tmp_path):
    qwen, deepseek = timing.MANAGED
    clock = [0.0]
    seen = set()
    actual_grading = timing.grade_case
    budget = SimpleNamespace(rows=[])
    args = SimpleNamespace(opencode=Path('fixture-opencode'), metric_dir=None)

    def local(_actor, _prompt, target, _digest):
        assert target not in seen
        seen.add(target)
        clock[0] += 1
        return call_receipt('Final program: add(1, 2)')

    def campus(target, _opencode, _digest, _prompt, *, key, budget, profile, gateway):
        assert target not in seen and gateway['model_id'] == deepseek and key == 'fixture'
        seen.add(target)
        clock[0] += 5
        budget.rows.append({'state': 'complete', 'usage': {'total_tokens': 40}})
        return {**call_receipt('Final program: add(1, 2)', elapsed=4, tokens=40), 'provider_posts': 1}

    def grade(*args, **kwargs):
        clock[0] += 100
        return actual_grading(*args, **kwargs)

    monkeypatch.setattr(timing, 'recorded_call', local)
    monkeypatch.setattr(timing.school, 'has_gateway_capacity', lambda _: True, raising=False)
    monkeypatch.setattr(timing.school, 'fresh_managed_call', campus, raising=False)
    monkeypatch.setattr(timing, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(timing, 'grade_case', grade)
    profiles = {model: ({}, {'model_id': model}) for model in (qwen, deepseek)}
    timing.collect_cases(args, tmp_path, [(question, timing.POLICIES)],
                         {('finqa', question['id']): {'exe_ans': 3}}, {'solve': None},
                         profiles, budget, 'fixture', 'digest')
    outcome = json.loads((tmp_path / 'outcomes.jsonl').read_text(encoding='utf-8'))
    assert outcome['complete_pair']
    policies = outcome['policies']
    assert [policies[name]['wall_seconds'] for name in timing.POLICIES] == [1, 1, 5]
    assert policies['ds-first']['cost']['summed_call_seconds'] == 4
    assert all(item['result']['strict'] for item in policies.values())
    summary = json.loads((tmp_path / 'collection.json').read_text(encoding='utf-8'))
    assert summary['campus_debit_including_unknown'] == 40 and summary['collection_wall_seconds'] == 307
    assert summary['complete_pair_policies']['ds-first']['median_wall_seconds'] == 5
    assert summary['complete_pair_policies']['ds-first']['p90_wall_seconds'] == 5
    assert summary['all_attempt_cost']['known_tokens'] == 64
    assert summary['strict_wall_frontier'] == ['contract', 'oda-local']
    assert summary['strict_and_executable_wall_frontier'] == ['contract', 'oda-local']
    paired = summary['paired_online_wall']['comparisons']['ds-first']
    assert (paired['strict']['n'], paired['strict']['mean_online_wall_seconds_delta']) == (1, -4)
    assert paired['strict']['strict_delta_pp'] == paired['strict_and_executable']['strict_and_executable_delta_pp'] == 0


def test_budget_stop_preserves_costs_and_excludes_incomplete_pair(timing, question, monkeypatch, tmp_path):
    args = SimpleNamespace(opencode=Path('fixture-opencode'), metric_dir=None)
    budget = SimpleNamespace(rows=[])
    profiles = {model: ({}, {}) for model in timing.MANAGED}
    monkeypatch.setattr(timing, 'recorded_call', lambda *_: call_receipt('invalid', tokens=None))
    monkeypatch.setattr(timing.school, 'has_gateway_capacity', lambda _: False)

    timing.collect_cases(args, tmp_path, [(question, timing.POLICIES)],
                         {('finqa', question['id']): {'exe_ans': 3}}, {'solve': None},
                         profiles, budget, 'fixture', 'digest')
    outcome = json.loads((tmp_path / 'outcomes.jsonl').read_text(encoding='utf-8'))
    assert not outcome['complete_pair']
    assert outcome['policies']['contract']['status'] == 'incomplete_budget'
    summary = json.loads((tmp_path / 'collection.json').read_text(encoding='utf-8'))
    assert summary['complete_paired_questions'] == 0 and summary['stop_reason'] == 'gateway_budget'
    assert summary['all_attempt_cost']['calls'] == summary['all_attempt_cost']['unknown_usage_calls'] == 4
    assert summary['all_attempt_cost']['total_tokens'] is None
    assert all(not row['n'] for row in summary['complete_pair_policies'].values())
    paired = summary['paired_online_wall']['comparisons']['ds-first']['strict']
    assert paired['n'] == 0 and paired['mean_online_wall_seconds_delta'] is None


def test_full_panel_early_budget_stop_is_not_reported_as_completed(timing, question, monkeypatch, tmp_path):
    args = SimpleNamespace(opencode=Path('fixture-opencode'), metric_dir=None)
    budget = SimpleNamespace(rows=[])
    profiles = {model: ({}, {}) for model in timing.MANAGED}
    monkeypatch.setattr(timing.school, 'has_gateway_capacity', lambda _: False)

    def dispatch(row, call):
        call(timing.MANAGED[0], 'solve', 'fixture prompt')
        raise AssertionError('budget stop must interrupt before return')

    policies = timing.MATCHED_POLICIES + timing.COMPACT_POLICIES
    selectors = {name: dispatch for name in policies}
    rows = [dict(question, id=str(index)) for index in range(1147)]
    cases = timing.frozen_cases(rows, len(rows), policies)
    timing.collect_cases(args, tmp_path, cases, {}, {'solve': None}, profiles,
                         budget, 'fixture', 'digest', selectors)
    outcome = json.loads((tmp_path / 'outcomes.jsonl').read_text(encoding='utf-8'))
    summary = json.loads((tmp_path / 'collection.json').read_text(encoding='utf-8'))
    assert not outcome['complete_pair']
    assert summary['planned_questions'] == 1147 and summary['complete_paired_questions'] == 0
    assert summary['stop_reason'] == 'gateway_budget'
    assert set(summary['complete_pair_policies']) == set(policies)
    assert all(item['n'] == 0 for item in summary['complete_pair_policies'].values())


def test_joint_serving_accepts_shuffled_docker_mounts(timing, monkeypatch):
    argv = ['vllm', 'serve', '/models/base', '--dtype', 'bfloat16', '--max-model-len', '16384',
            '--max-num-seqs', '12', '--max-num-batched-tokens', '12288', '--served-model-name', 'base',
            '--reasoning-parser', 'qwen3', '--port', '18157']
    mounts = [{'Source': '/weights/adapter', 'Destination': '/adapters/joint', 'RW': False},
              {'Source': '/weights/base', 'Destination': '/models/base', 'RW': False}]
    profile = {'image': 'image', 'argv': argv, 'mounts': mounts}

    def docker(*args, **kwargs):
        return '\n'.join(json.dumps(value) for value in ('image', argv, mounts[::-1], True))

    monkeypatch.setattr(timing.subprocess, 'check_output', docker)
    timing.check_joint_serving(SimpleNamespace(compact_container='fixture'), profile, profile)
    changed = {**profile, 'mounts': [{**mounts[0], 'RW': True}, mounts[1]]}
    with pytest.raises(ValueError, match='frozen compact LoRA'):
        timing.check_joint_serving(SimpleNamespace(compact_container='fixture'), profile, changed)


def test_joint_wave_rotates_whole_blocks_and_keeps_remainder(timing, question):
    rows = [{**question, 'id': str(i)} for i in range(17)]
    wave = timing.joint_wave_cases(rows, 2)
    serial = timing.frozen_cases(rows, len(rows), timing.JOINT_POLICIES)
    assert [row for row, _ in wave] == [row for row, _ in serial]
    assert [order for _, order in wave[::2]] == [order for _, order in serial[:9]]
    assert all(wave[i][1] == wave[i + 1][1] for i in range(0, 16, 2))
    assert all({order[i] for _, order in wave[:16:2]} == set(timing.JOINT_POLICIES) for i in range(8))


def test_serialized_predictor_releases_lock_during_local_work(timing):
    from concurrent.futures import ThreadPoolExecutor

    both_inference = Barrier(2)
    visited = []

    def selector(row, call):
        visited.append(('prepare', row))
        result = call(row)
        visited.append(('finished', row))
        return result

    def local(row):
        both_inference.wait(timeout=5)
        return row

    select = timing.serialized_predictor(selector)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(select, 'first', local)
        second = pool.submit(select, 'second', local)
        assert first.result() == 'first' and second.result() == 'second'
    assert {operation for operation, _ in visited[:2]} == {'prepare'}


def test_wave_gateway_budget_keeps_atomic_prefix_and_all_attempts(timing, question, monkeypatch, tmp_path):
    args = SimpleNamespace(opencode=Path('fixture-opencode'), metric_dir=None, joint_workers=2)
    rows = [{**question, 'id': str(index), 'report': f'r{index}'} for index in range(5)]
    order = timing.JOINT_POLICIES
    cases = [(row, order) for row in rows]
    gold = {('finqa', row['id']): {'exe_ans': 3} for row in rows}
    plan = {'dataset': 'finqa', 'joint_workers': 2, 'case_order': [
        {'id': row['id'], 'policy_order': list(order), 'report': row['report']} for row in rows]}
    root = tmp_path / '00000'
    root.mkdir()
    timing.freeze(root / 'run.json', {'schema': timing.JOINT_WAVE_SHARD, 'joint_plan_sha256': 'plan',
                  'joint_workers': 2, 'case_offset': 0, 'case_order': plan['case_order']})
    budget = SimpleNamespace(rows=[])
    teacher = timing.MANAGED[1]
    sync_local = Barrier(2)

    def save(target, name):
        target.mkdir(parents=True)
        (target / name).write_text('{}', encoding='utf-8')
        return call_receipt('Final program: add(3, const_0)', tokens=12)

    def local(_, prompt, target, __):
        if target.parent.name == order[0]:
            sync_local.wait(timeout=5)
        return save(target, 'call.json')

    def managed(target, *args, **kwargs):
        budget.rows.append({'state': 'complete', 'usage': {'total_tokens': 12}})
        return save(target, 'provider_receipt.json')

    def selector(name):
        def choose(row, call):
            receipt = call(name, 'solve', row['id'])
            from scoring import parse_dsl
            return {'submission': parse_dsl(receipt['text']), 'calls': [name]}, row
        return choose

    monkeypatch.setattr(timing, 'recorded_call', local)
    monkeypatch.setattr(timing.school, 'fresh_managed_call', managed)
    monkeypatch.setattr(timing.school, 'has_gateway_capacity', lambda b: len(b.rows) < 3)
    selectors = {arm: selector(teacher if arm == order[1] else 'low') for arm in order}
    timing.collect_cases(args, root, cases, gold, {'solve': None}, {teacher: ({}, {})}, budget, 'test', 'run', selectors)
    attempts = [json.loads(line) for line in (root / 'outcomes.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [entry['complete_pair'] for entry in attempts] == [True, True, False, False]
    assert [entry['id'] for entry in attempts] == ['0', '1', '2', '3']
    assert attempts[0]['arm_batches'][order[0]]['local_call_cost']['calls'] == 2
    assert attempts[2]['arm_batches'][order[1]]['campus_call_cost']['calls'] == 1
    assert all(entry['policies'][order[0]]['status'] == 'complete' for entry in attempts)
    summary = json.loads((root / 'collection.json').read_text(encoding='utf-8'))
    assert summary['complete_paired_questions'] == 2 and summary['stop_reason'] == 'gateway_budget'
    assert summary['all_attempt_cost']['calls'] == 19 and summary['campus_posts'] == 3
    accepted, tries = timing.joint_history(tmp_path, plan, 'plan')
    assert [entry['id'] for entry in accepted] == ['0', '1'] and tries == 1

    # A crash during publication cannot commit a lone row from a two-row block.
    (root / 'outcomes.jsonl').write_text(json.dumps(attempts[0]) + '\n', encoding='utf-8')
    assert timing.joint_history(tmp_path, plan, 'plan') == ([], 1)


def test_wave_reports_final_remainder_separately(timing, question, monkeypatch, tmp_path):
    rows = [{**question, 'id': str(i)} for i in range(3)]
    args = SimpleNamespace(metric_dir=None, joint_workers=2, opencode=Path('fixture-opencode'), base='http://local/v1')
    prepared, dispatched = set(), {}

    def initialize(actor):
        prepared.add(actor.env['XDG_DATA_HOME'])

    def recorded(actor, prompt, target, __):
        store = actor.env['XDG_DATA_HOME']
        assert store in prepared and len(prepared) == 4
        dispatched[prompt, target.name] = store
        return call_receipt('Final program: add(3, const_0)', tokens=12)

    def select(row, call):
        from scoring import parse_dsl
        call('low', 'solve', row['id'])
        receipt = call('verification', 'verify', row['id'])
        return {'submission': parse_dsl(receipt['text']), 'calls': ['low', 'verification']}, row

    monkeypatch.setattr(timing.OpenCode, 'initialize_session_store', initialize)
    monkeypatch.setattr(timing, 'recorded_call', recorded)
    actor_slots = tuple(timing.initialized_actors(tmp_path / f'slot-{slot}', args, ('solve', 'verify'))
                        for slot in range(2))
    cases = [(row, ('local',)) for row in rows]
    timing.collect_cases(args, tmp_path, cases, {('finqa', row['id']): {'exe_ans': 3} for row in rows},
                         actor_slots[0], {}, SimpleNamespace(rows=[]), 'fixture', 'run', {'local': select},
                         joint_offset=4, actor_slots=actor_slots)
    assert dispatched == {(str(index), name): actor_slots[index % 2][role].env['XDG_DATA_HOME']
                          for index in range(3) for name, role in (('low', 'solve'), ('verification', 'verify'))}
    outcomes = [json.loads(line) for line in (tmp_path / 'outcomes.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [(row['block_index'], row['block_size'], row['block_slot']) for row in outcomes] == [(2, 2, 0), (2, 2, 1), (3, 1, 0)]
    summary = json.loads((tmp_path / 'collection.json').read_text(encoding='utf-8'))
    assert summary['complete_paired_questions'] == 3
    strata = summary['block_size_strata']
    assert {size: item['questions'] for size, item in strata.items()} == {'1': 1, '2': 2}
    assert strata['1']['arms']['local']['local_call_cost']['known_tokens'] == 24
    assert strata['2']['arms']['local']['local_call_cost']['known_tokens'] == 48


@pytest.mark.parametrize(('exit_code', 'stderr', 'failure_type'), [
    (1, 'Unexpected error: database is locked', 'TimingLocalStorageLocked'),
    (-5, 'Bun panic: segmentation fault', 'TimingLocalActorCrash'),
])
def test_wave_startup_failure_is_an_incomplete_attempt_without_retry(
    timing, question, monkeypatch, tmp_path, exit_code, stderr, failure_type,
):
    args = SimpleNamespace(metric_dir=None, joint_workers=2, compare_baselines=True, base='unused')
    rows = [{**question, 'id': str(index)} for index in range(3)]
    order = ('model-length', 'model-stop', 'startup', 'later')
    calls, health_checks = [], []

    def recorded(_, prompt, target, __):
        policy = target.parent.name
        calls.append((policy, prompt))
        target.mkdir(parents=True)
        receipt = call_receipt('invalid', tokens=12)
        if policy == 'model-length':
            receipt['finish'] = ['length']
        elif policy == 'model-stop' and prompt == '0':
            receipt = call_receipt('Final program: add(1, 2)', tokens=None)
        elif policy == 'startup' and prompt == '0':
            receipt.update(exit_code=exit_code, finish=[], usage=None, text='')
            (target / 'raw.jsonl').write_bytes(b'')
            (target / 'stderr.txt').write_text(stderr, encoding='utf-8')
        (target / 'call.json').write_text(json.dumps(receipt), encoding='utf-8')
        return receipt

    def select(row, call):
        from scoring import parse_dsl

        receipt = call('low', 'solve', row['id'])
        return {'submission': parse_dsl(timing.deliver(receipt)), 'calls': ['low']}, row

    monkeypatch.setattr(timing, 'recorded_call', recorded)
    monkeypatch.setattr(timing, 'wait_service', lambda *args: health_checks.append(args))
    with pytest.raises(RuntimeError, match='timing wave failed'):
        timing.collect_cases(args, tmp_path, [(row, order) for row in rows],
                             {('finqa', row['id']): {'exe_ans': 3} for row in rows}, {'solve': None}, {},
                             SimpleNamespace(rows=[]), 'fixture', 'run', {policy: select for policy in order})

    assert Counter(calls) == Counter((policy, row['id']) for policy in order[:3] for row in rows[:2])
    attempts = [json.loads(line) for line in (tmp_path / 'outcomes.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [attempt['complete_pair'] for attempt in attempts] == [False, False]
    assert all(attempt['policies']['model-length']['status'] == 'complete' for attempt in attempts)
    assert all(attempt['policies']['model-stop']['status'] == 'complete' for attempt in attempts)
    assert attempts[0]['policies']['model-stop']['result']['strict']
    assert not attempts[1]['policies']['model-stop']['result']['strict']
    assert not health_checks
    failed = attempts[0]['policies']['startup']
    assert (failed['status'], failed['failure_type']) == ('incomplete_error', failure_type)
    receipt = tmp_path / failed['calls']['low']['path']
    assert receipt.is_file() and (receipt.parent / 'raw.jsonl').stat().st_size == 0
    assert json.loads(receipt.read_bytes())['exit_code'] == exit_code
    assert (receipt.parent / 'stderr.txt').read_text(encoding='utf-8') == stderr
    summary = json.loads((tmp_path / 'collection.json').read_text(encoding='utf-8'))
    assert summary['stop_reason'] == 'route_error' and summary['complete_paired_questions'] == 0
    assert summary['all_attempt_cost']['calls'] == 6 and summary['all_attempt_cost']['unknown_usage_calls'] == 2


@pytest.mark.parametrize(('initial_code', 'short_wait_status', 'waits'), [
    (0, 'READY', [300]),
    (1, 'COOLING', [300]),
    (2, 'READY', [900]),
    (0, 'HOT', [300, 900]),
    (0, 'UNKNOWN', [300, 900]),
])
def test_short_thermal_gate_uses_full_wait_on_unsafe_samples(timing, monkeypatch, tmp_path,
                                                           initial_code, short_wait_status, waits):
    script = tmp_path / 'guard.py'
    script.write_text('guard', encoding='utf-8')
    log = tmp_path / 'thermal.jsonl'
    calls = []

    def run(command, **_):
        args = command[2:]
        calls.append(args)
        if args[0] == 'sample':
            statuses = {0: 'READY', 1: 'COOLING', 2: 'HOT'}
            return timing.subprocess.CompletedProcess(command, initial_code,
                                                       stdout=(json.dumps({'status': statuses[initial_code]}) + '\n').encode())
        seconds = int(args[args.index('--seconds') + 1])
        status = short_wait_status if seconds == 300 else 'READY'
        with log.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'status': status}) + '\n' + json.dumps({'status': 'READY'}) + '\n')
        return timing.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(timing.subprocess, 'run', run)
    profile = {**timing.THERMAL_DUTY, 'schema': 'gb10-pre-arm-thermal-pilot-v1', 'cooldown_seconds': 300,
               'unsafe_cooldown_seconds': 900, 'script_sha256': timing.digest_file(script)}
    receipt = timing.thermal_arm_guard(script, log, profile)()

    assert calls[0] == ['sample', '--nvidia-smi-telemetry']
    assert [int(args[args.index('--seconds') + 1]) for args in calls[1:]] == waits
    assert all(args[args.index('--stable-seconds') + 1] == '180' for args in calls[1:])
    assert receipt['thermal_cooldown_seconds'] == waits[-1]


@pytest.mark.parametrize(('policy', 'sample_code', 'sample_status', 'expected_wait'), [
    ('deepseek-direct', 0, 'READY', None),
    ('ds-first', 0, 'READY', None),
    ('qwen-first', 0, 'READY', None),
    ('joint-compact', 0, 'READY', 300),
    ('author-cascade', 0, 'READY', 300),
    ('ds-first', 1, 'COOLING', 300),
    ('ds-first', 2, 'HOT', 900),
    ('ds-first', 0, 'COOLING', 300),
])
def test_cloud_aware_gate_waives_only_ready_cloud_interval(timing, monkeypatch, tmp_path,
                                                         policy, sample_code, sample_status, expected_wait):
    script = tmp_path / 'guard.py'
    script.write_text('guard', encoding='utf-8')
    log = tmp_path / 'thermal.jsonl'
    waits = []
    clock = 0
    samples = iter([(0, 'READY'), (sample_code, sample_status), (0, 'READY')])

    def run(command, **_):
        args = command[2:]
        if args[0] == 'sample':
            code, status = next(samples)
            return timing.subprocess.CompletedProcess(command, code,
                                                       stdout=(json.dumps({'status': status}) + '\n').encode())
        seconds = int(args[args.index('--seconds') + 1])
        assert args[args.index('--stable-seconds') + 1] == '180'
        waits.append(seconds)
        with log.open('a', encoding='utf-8') as stream:
            stream.write('{"status":"READY"}\n')
        return timing.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(timing.subprocess, 'run', run)
    monkeypatch.setattr(timing, 'monotonic', lambda: clock)
    profile = {**timing.THERMAL_CLOUD_AWARE_DUTY, 'script_sha256': timing.digest_file(script)}
    gate = timing.thermal_arm_guard(script, log, profile)
    initial = gate('deepseek-direct')
    assert initial['thermal_cooldown_reason'] == 'initial' and not initial['elapsed_cooldown_skipped']
    clock += profile['max_work_seconds']
    receipt = gate(policy)
    assert receipt['thermal_cooldown_seconds'] == expected_wait
    assert receipt['elapsed_cooldown_skipped'] == (expected_wait is None)
    if expected_wait is None:
        assert receipt['thermal_cooldown_reason'] is None
        assert gate('joint-compact')['thermal_cooldown_reason'] == 'interval'
        assert waits == [300, 300]  # The cloud waiver did not reset the local interval.
    else:
        assert waits == [300, expected_wait]


def test_short_thermal_plan_is_frozen_to_the_isolated_workload(timing, question, monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, 'fcntl', SimpleNamespace(LOCK_EX=1, LOCK_NB=2, flock=lambda *_: None))
    args = SimpleNamespace(namespace='timed', cases=32, offset=0)
    cases = [(dict(question, id=str(index)), timing.JOINT_POLICIES) for index in range(32)]
    plan = {'schema': timing.JOINT_STEADY_PLAN, 'joint_workers': 4, 'joint_steady_block': 32,
            'actor_store_scope': timing.ISOLATED_ACTOR_STORE, 'local_selection': 'confidence-rerank-v1',
            'transport_relocation': {'live_endpoint': 'http://127.0.0.1:18158/v1'},
            'case_order': [{'id': row['id'], 'report': row['report'], 'policy_order': list(order)} for row, order in cases]}
    plan.update(thermal_guard={**timing.THERMAL_DUTY, 'script_sha256': 'a' * 64})
    pilot = {**plan, 'thermal_guard': {**timing.THERMAL_PILOT_DUTY, 'script_sha256': 'a' * 64}}
    bounded = {**plan, 'thermal_guard': {**timing.THERMAL_BOUNDED_DUTY, 'script_sha256': 'a' * 64}}
    cloud_aware = {**plan, 'thermal_guard': {**timing.THERMAL_CLOUD_AWARE_DUTY, 'script_sha256': 'a' * 64}}
    assert timing.joint_block_width(pilot) == 32
    assert timing.joint_block_width(bounded) == 32
    assert timing.joint_block_width(cloud_aware) == 32
    for changed in ({'joint_workers': 6}, {'transport_relocation': None}):
        with pytest.raises(ValueError, match='frozen rolling thermal protocol'):
            timing.joint_block_width({**pilot, **changed})
        with pytest.raises(ValueError, match='frozen rolling thermal protocol'):
            timing.joint_block_width({**bounded, **changed})
        with pytest.raises(ValueError, match='frozen rolling thermal protocol'):
            timing.joint_block_width({**cloud_aware, **changed})
    with pytest.raises(ValueError, match='frozen rolling thermal protocol'):
        timing.joint_block_width({**cloud_aware, 'thermal_guard': {
            **cloud_aware['thermal_guard'], 'elapsed_cooldown_exempt_policies': ['joint-compact']}})
    with ExitStack() as resources:
        timing.joint_shard(args, tmp_path, resources, plan, cases)
    with ExitStack() as resources, pytest.raises(ValueError, match='Frozen request differs'):
        timing.joint_shard(args, tmp_path, resources, pilot, cases)
    with ExitStack() as resources, pytest.raises(ValueError, match='Frozen request differs'):
        timing.joint_shard(args, tmp_path, resources, bounded, cases)
    with ExitStack() as resources, pytest.raises(ValueError, match='Frozen request differs'):
        timing.joint_shard(args, tmp_path, resources, cloud_aware, cases)


def test_cloud_aware_receipts_only_accept_cloud_waivers(timing):
    group = {'rows': 4, 'thermal_wait_seconds': 1, 'thermal_cooldown_reason': None,
             'thermal_cooldown_seconds': None, 'elapsed_cooldown_skipped': True}
    batch = {**group, 'thermal_groups': [group]}
    profile = timing.THERMAL_CLOUD_AWARE_DUTY
    timing.validate_thermal_batch(batch, profile, 4, policy='deepseek-direct')
    with pytest.raises(ValueError, match='cloud'):
        timing.validate_thermal_batch(batch, profile, 4, policy='joint-compact')
    with pytest.raises(ValueError, match='cloud'):
        timing.validate_thermal_batch({**batch, 'elapsed_cooldown_skipped': False}, profile, 4, policy='qwen-first')
    with pytest.raises(ValueError, match='cloud'):
        timing.validate_thermal_batch({**batch, 'thermal_groups': [
            {**group, 'thermal_cooldown_reason': 'interval', 'thermal_cooldown_seconds': 300}
        ]}, profile, 4, policy='ds-first')


@pytest.mark.parametrize('fail_after_first_group', [False, True])
@pytest.mark.parametrize('cloud_aware', [False, True])
def test_bounded_arm_drains_between_thermal_checks(timing, question, monkeypatch, fail_after_first_group, cloud_aware):
    policy = 'deepseek-direct'
    rows = [({**question, 'id': str(index)}, (policy,)) for index in range(6)]
    finished, slots, guards = [], {}, []
    clock = 0
    cost = timing.action_cost([])

    def guard(*args):
        nonlocal clock
        assert args == ((policy,) if cloud_aware else ())
        guards.append(sorted(finished))
        clock += 301
        if len(guards) == 2 and fail_after_first_group:
            raise RuntimeError('thermal hold')
        receipt = {'thermal_wait_seconds': 301,
                   'thermal_cooldown_reason': 'initial' if len(guards) == 1 else 'interval',
                   'thermal_cooldown_seconds': 300}
        if cloud_aware:
            receipt['elapsed_cooldown_skipped'] = False
        return receipt

    def measure(row, policy, *, admitted, campus_lock, actor_slot):
        index = int(row['id'])
        assert actor_slot == index % 4
        assert admitted == (301 if index < 4 else 602)
        slots[index] = actor_slot
        finished.append(index)
        return {'status': 'complete', 'local_call_cost': cost, 'campus_call_cost': cost}, None, None

    monkeypatch.setattr(timing, 'monotonic', lambda: clock)
    monkeypatch.setattr(timing, 'grade_timed_route', lambda args, row, gold, item: item[0])
    reports = list(timing.wave_reports(SimpleNamespace(), rows, {}, measure, 4, 0, steady_block=32,
                                       thermal_check=guard, thermal_batch_rows=4, thermal_cloud_aware=cloud_aware))
    assert guards == [[], [0, 1, 2, 3]]
    assert len(reports) == 6
    batch = reports[0][0]['arm_batches'][policy]
    assert batch['thermal_wait_seconds'] == 602
    assert batch['wall_seconds'] == 0
    if fail_after_first_group:
        assert set(slots) == set(range(4))
        assert all(not row['complete_pair'] and reason == 'thermal_guard' for row, reason in reports)
        assert [group['rows'] for group in batch['thermal_groups']] == [4]
        assert batch['thermal_guard_error'] == 'RuntimeError'
    else:
        assert set(slots) == set(range(6))
        assert all(row['complete_pair'] and reason is None for row, reason in reports)
        assert [group['rows'] for group in batch['thermal_groups']] == [4, 2]
        profile = timing.THERMAL_CLOUD_AWARE_DUTY if cloud_aware else timing.THERMAL_BOUNDED_DUTY
        timing.validate_thermal_batch(batch, profile, 6, policy=policy)
        for changed in (
            {'thermal_groups': batch['thermal_groups'][:1]},
            {'thermal_wait_seconds': 301},
            {'thermal_groups': [batch['thermal_groups'][0], {**batch['thermal_groups'][1], 'rows': True}]},
            {'thermal_groups': [batch['thermal_groups'][0], {**batch['thermal_groups'][1], 'thermal_cooldown_seconds': 1}]},
        ):
            with pytest.raises(ValueError, match='thermal'):
                timing.validate_thermal_batch({**batch, **changed}, profile, 6, policy=policy)


@pytest.mark.parametrize('window_count', [0, 3, 5])
def test_cooldown_groups_prioritize_long_cloud_routes_only_during_overlap(timing, window_count):
    from cooldown_cloud_schedule import bounded_interleaved_arms

    order = ('deepseek-direct', 'joint-compact', 'ds-first', 'author-cascade', 'qwen-first', 'car-compiled')
    cloud = {'qwen-first', 'ds-first', 'deepseek-direct'}
    launches, overlapped = [], []
    pool, lock = object(), object()
    receipt = {'thermal_wait_seconds': 0}

    def steady_arm(actor_pool, rows, policy, measure, workers, campus_lock):
        assert actor_pool is pool and workers == 4 and campus_lock is lock
        launches.append((policy, rows[0]))
        record = {'status': 'complete', 'local_call_cost': {'calls': int(policy not in cloud)}}
        return {index: (record.copy(), None, None) for index in range(len(rows))}

    def guard(policy, *, during_cooldown=None):
        if during_cooldown is not None and len(overlapped) < window_count:
            overlap = during_cooldown(receipt)
            overlapped.append((overlap['cloud_policy'], overlap['cloud_group_offset']))
            return {**receipt, 'cloud_overlap': overlap}
        return receipt

    result = bounded_interleaved_arms(pool, list(range(8)), order, None, 4, lock, guard, 4,
                                      steady_arm=steady_arm, cloud_policies=cloud)
    priority = [(policy, offset) for policy in ('qwen-first', 'ds-first', 'deepseek-direct') for offset in (0, 4)]
    fifo = [(policy, offset) for policy in order if policy in cloud for offset in (0, 4)]
    drained = [group for group in fifo if group not in overlapped]
    assert overlapped == priority[:window_count]
    assert [group for group in launches if group[0] in cloud] == overlapped + drained
    assert launches[-len(drained):] == drained
    assert list(result) == list(order)
    for measured, _, boundary in result.values():
        assert list(measured) == list(range(8))
        assert [group['group_offset'] for group in boundary['thermal_groups']] == [0, 4]


def test_joint_shard_preserves_legacy_plan_and_rejects_wave_mixing(timing, question, monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, 'fcntl', SimpleNamespace(LOCK_EX=1, LOCK_NB=2, flock=lambda *_: None))
    ns = tmp_path / 'timed'
    ns.mkdir()
    plan_path = ns / 'joint_plan.json'
    old = next(iter(timing.LEGACY_SERIAL_DRIVERS))
    serial = {'schema': 'finance-live-joint-timing-plan-v1', 'dataset': 'finqa',
              'driver_sha256': {'live_policy_timing.py': old, 'scoring.py': 'same'},
              'case_order': [{'id': question['id'], 'report': question['report'],
                              'policy_order': list(timing.JOINT_POLICIES)}]}
    timing.freeze(plan_path, serial)
    plan_hash = timing.digest_file(plan_path)
    candidate = {**serial, 'driver_sha256': {**serial['driver_sha256'], 'live_policy_timing.py': 'current'}}
    args = SimpleNamespace(namespace='timed', cases=1, offset=None)
    cases = [(question, timing.JOINT_POLICIES)]
    with ExitStack() as resources:
        _, todo, next_offset, returned = timing.joint_shard(args, tmp_path, resources, candidate, cases)
    assert todo == cases and next_offset == 0 and returned == plan_hash == timing.digest_file(plan_path)
    with ExitStack() as resources, pytest.raises(ValueError, match='Frozen request differs'):
        timing.joint_shard(args, tmp_path, resources, {**candidate, 'schema': timing.JOINT_WAVE_PLAN,
                                                    'joint_workers': 2}, cases)
    assert timing.digest_file(plan_path) == plan_hash


def test_isolated_wave_cannot_resume_a_shared_store_plan(timing, question, monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, 'fcntl', SimpleNamespace(LOCK_EX=1, LOCK_NB=2, flock=lambda *_: None))
    args = SimpleNamespace(namespace='timed', cases=2, offset=None)
    rows = [dict(question, id=str(index)) for index in range(2)]
    cases = [(row, timing.JOINT_POLICIES) for row in rows]
    plan = {'schema': timing.JOINT_WAVE_PLAN, 'dataset': 'finqa', 'joint_workers': 2,
            'case_order': [{'id': row['id'], 'policy_order': list(order), 'report': row['report']}
                           for row, order in cases]}
    isolated = {**plan, 'actor_store_scope': timing.ISOLATED_ACTOR_STORE}
    with ExitStack() as resources:
        shard, _, _, digest = timing.joint_shard(args, tmp_path, resources, plan, cases)
    with ExitStack() as resources, pytest.raises(ValueError, match='Frozen request differs'):
        timing.joint_shard(args, tmp_path, resources, isolated, cases)
    timing.freeze(shard / 'run.json', {'schema': timing.JOINT_WAVE_SHARD, 'joint_plan_sha256': digest,
                  'joint_workers': 2, 'case_offset': 0, 'case_order': plan['case_order']})
    with pytest.raises(ValueError, match='frozen actor stores'):
        timing.joint_history(shard.parent, isolated, digest)


@pytest.mark.parametrize('workers', [4, 6, 8])
def test_steady_refills_freed_slot_while_other_routes_run(timing, question, workers):
    from concurrent.futures import ThreadPoolExecutor

    block = [({**question, 'id': str(i)}, ('one-arm',)) for i in range(2 * workers)]
    initial = Barrier(workers)
    refilled = Event()
    active, seen = {}, {}
    checks = Lock()

    def measure(row, policy, *, admitted, campus_lock, actor_slot):
        index = int(row['id'])
        with checks:
            assert actor_slot not in active
            active[actor_slot] = index
            seen[index] = actor_slot
        if index < workers:
            initial.wait(timeout=5)
        if index < workers - 1:
            assert refilled.wait(timeout=5)
        elif index == workers:
            with checks:
                assert active == {**{i: i for i in range(workers - 1)}, workers - 1: workers}
            refilled.set()
        with checks:
            del active[actor_slot]
        return {'status': 'complete'}, None, None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        measured = timing.steady_arm(pool, block, 'one-arm', measure, workers, Lock())
    assert set(measured) == set(range(2 * workers))
    assert all(record[0]['status'] == 'complete' for record in measured.values())
    assert seen[workers] == seen[workers - 1] == measured[workers][0]['actor_slot'] and not active


@pytest.mark.parametrize('workers', [4, 6, 8])
def test_steady_drains_but_does_not_admit_after_a_failed_route(timing, question, monkeypatch, workers):
    from concurrent.futures import ThreadPoolExecutor

    block = [({**question, 'id': str(i)}, ('one-arm',)) for i in range(workers + 2)]
    initial = Barrier(workers)
    release = Event()
    real_wait = timing.wait
    called, finished = [], []

    def observe_failure(futures, **kwargs):
        done, pending = real_wait(futures, **kwargs)
        if any(future.result()[0]['status'] == 'incomplete_budget' for future in done):
            release.set()
        return done, pending

    def measure(row, policy, **kwargs):
        index = int(row['id'])
        called.append(index)
        initial.wait(timeout=5)
        if index:
            assert release.wait(timeout=5)
        finished.append(index)
        return {'status': 'complete' if index else 'incomplete_budget'}, None, None

    monkeypatch.setattr(timing, 'wait', observe_failure)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        measured = timing.steady_arm(pool, block, 'one-arm', measure, workers, Lock())
    assert set(measured) == set(called) == set(finished) == set(range(workers))
    assert measured[0][0]['status'] == 'incomplete_budget'


@pytest.mark.parametrize('workers', [4, 6, 8])
def test_steady_history_resumes_only_after_full_32_blocks_and_accepts_real_tail(timing, question, monkeypatch, tmp_path, workers):
    monkeypatch.setattr(timing, 'BOOTSTRAP_DRAWS', 20)
    monkeypatch.setitem(sys.modules, 'fcntl', SimpleNamespace(LOCK_EX=1, LOCK_NB=2, flock=lambda *_: None))
    rows = [{**question, 'id': str(index), 'report': f'r{index}'} for index in range(35)]
    cases = timing.joint_wave_cases(rows, 32)
    order = [{'id': row['id'], 'report': row['report'], 'policy_order': list(arms)} for row, arms in cases]
    mode = {'joint_workers': workers, 'joint_steady_block': 32, 'actor_store_scope': timing.ISOLATED_ACTOR_STORE,
            'local_selection': 'confidence-rerank-v1'}
    plan = {'schema': timing.JOINT_STEADY_PLAN, 'dataset': 'finqa', 'case_order': order, 'panel': 'fixture',
            'measurement': 'fixture', **mode}
    args = SimpleNamespace(metric_dir=None, joint_workers=workers, joint_steady_block=32,
                           namespace='timed', cases=35, offset=0)
    with ExitStack() as resources:
        shard, todo, start, plan_hash = timing.joint_shard(args, tmp_path, resources, plan, cases)
    assert todo == cases and start == 0
    timing.freeze(shard / 'run.json', {'schema': timing.JOINT_STEADY_SHARD, 'joint_plan_sha256': plan_hash,
                  'case_offset': 0, 'case_order': order, **mode})
    actors = tuple({'solve': slot} for slot in range(workers))

    def recorded(actor, prompt, target, contract):
        assert 0 <= actor < workers
        target.mkdir(parents=True)
        (target / 'call.json').write_text('{}', encoding='utf-8')
        return call_receipt('Final program: add(3, const_0)', tokens=12)

    def select(row, call):
        from scoring import parse_dsl
        result = call('solve', 'solve', row['id'])
        return {'submission': parse_dsl(result['text']), 'calls': ['solve']}, row

    monkeypatch.setattr(timing, 'recorded_call', recorded)
    from scoring import finqa

    finqa.executor()  # Real setup loads this while replaying the baseline calibration.
    gold = {('finqa', row['id']): {'exe_ans': 3} for row in rows}
    selectors = {arm: select for arm in timing.JOINT_POLICIES}
    timing.collect_cases(args, shard, cases, gold, actors[0], {}, SimpleNamespace(rows=[]), 'fixture', 'run',
                         selectors, actor_slots=actors)
    outcomes = shard / 'outcomes.jsonl'
    lines = outcomes.read_text(encoding='utf-8').splitlines(keepends=True)
    outcomes.write_text(''.join(lines[:31]), encoding='utf-8')
    assert timing.joint_history(shard.parent, plan, plan_hash) == ([], 1)
    outcomes.write_text(''.join(lines[:33]), encoding='utf-8')
    accepted, attempts = timing.joint_history(shard.parent, plan, plan_hash)
    assert attempts == 1 and [row['id'] for row in accepted] == [case['id'] for case in order[:32]]
    assert {row['policies']['joint-compact']['actor_slot'] for row in accepted} == set(range(workers))
    args.offset = 32
    with ExitStack() as resources, pytest.raises(ValueError, match='Frozen request differs'):
        timing.joint_shard(args, tmp_path, resources, {**plan, 'joint_workers': 8 if workers == 4 else 4}, cases)
    with ExitStack() as resources:
        tail, todo, start, pinned = timing.joint_shard(args, tmp_path, resources, plan, cases)
    assert todo == cases[32:] and start == 32 and pinned == plan_hash
    timing.freeze(tail / 'run.json', {'schema': timing.JOINT_STEADY_SHARD, 'joint_plan_sha256': plan_hash,
                  'case_offset': start, 'case_order': order[start:], **mode})
    timing.collect_cases(args, tail, todo, gold, actors[0], {}, SimpleNamespace(rows=[]), 'fixture', 'run',
                         selectors, joint_offset=start, actor_slots=actors)
    timing.publish_joint_progress(shard.parent.parent, plan, plan_hash)
    collection = json.loads((shard.parent.parent / 'collection.json').read_text(encoding='utf-8'))
    assert collection['schema'] == timing.JOINT_STEADY_FULL and collection['joint_steady_block'] == 32
    assert {size: cohort['questions'] for size, cohort in collection['block_size_strata'].items()} == {'3': 3, '32': 32}
    assert collection['complete_paired_questions'] == 35
