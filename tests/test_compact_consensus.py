from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import current_thread, main_thread
import unittest
from unittest.mock import patch
from urllib.request import Request


PILOT = Path(__file__).resolve().parents[1] / 'research' / 'finance_frontier_pilot'
sys.path.insert(0, str(PILOT))
try:
    import compact_consensus as compact
    from live_compact_teacher import teacher_selection
    from scoring import public_execution
    from table_scope_replay import public_contract
finally:
    sys.path.remove(str(PILOT))


ROW = {
    'id': 'private-id', 'dataset': 'finqa', 'report': 'private-report',
    'question': 'What are sales?', 'table': [['Metric', '2020'], ['Sales', '12']],
    'pre_text': [], 'post_text': [],
}


def choice(index, number, *, scale='none', finish='stop'):
    return {'index': index, 'finish_reason': finish,
            'message': {'role': 'assistant', 'content': f'Final program: add({number}, const_0)\nFinal scale: {scale}'},
            'logprobs': {'content': [{'logprob': -0.2}, {'logprob': -0.5}]}}


def metric_sample(prompt, generation, *, cache=0, finished=0):
    return f'''# TYPE vllm:prompt_tokens_by_source_total counter
vllm:prompt_tokens_by_source_total{{model_name="student",source="local_compute"}} {prompt}
vllm:prompt_tokens_by_source_total{{model_name="student",source="local_cache_hit"}} {cache}
vllm:generation_tokens_total{{model_name="student"}} {generation}
vllm:request_success_total{{finished_reason="stop",model_name="student"}} {finished}
vllm:num_requests_running{{model_name="student"}} 0
vllm:num_requests_waiting{{model_name="student"}} 0
'''


class CompactConsensusTest(unittest.TestCase):
    def test_input_and_scale_instructions_are_shared(self):
        other = {**ROW, 'dataset': 'tatqa', 'gold': {'answer': 'private-reference'}}
        self.assertEqual(compact.compact_prompt(ROW), compact.compact_prompt(other))
        prompt = compact.compact_prompt(other)
        self.assertNotIn('private-', prompt)
        self.assertIn('Final scale:', prompt)
        self.assertIn('Plan:', compact.compact_prompt(other, planned=True))

    def test_report_prefix_changes_only_field_order_and_groups_exact_public_context(self):
        same_report = {**ROW, 'id': 'second', 'report': 'other-private-key', 'question': 'How much was sold?'}
        other_text = {**ROW, 'post_text': ['Additional detail.']}
        other_dataset = {**ROW, 'dataset': 'tatqa'}
        prompt = compact.compact_prompt(ROW, planned=True, report_prefix_layout=True)
        original = compact.compact_prompt(ROW, planned=True)
        before, after = original.split('\n\n', 1), prompt.split('\n\n', 1)
        self.assertEqual(before[0], after[0])
        self.assertEqual(json.loads(before[1]), json.loads(after[1]))
        self.assertEqual(list(json.loads(after[1])), ['table', 'pre_text', 'post_text', 'question'])
        self.assertEqual(prompt.split('"question":')[0],
                         compact.compact_prompt(same_report, planned=True, report_prefix_layout=True)
                         .split('"question":')[0])
        ordered = compact._collection_rows([ROW, other_text, other_dataset, same_report], True)
        self.assertEqual([index for index, _ in ordered], [0, 3, 1, 2])

    def test_native_execution_changes_the_choice_by_majority(self):
        result = compact.evaluate_choices(ROW, {'choices': [choice(3, 12), choice(0, 9), choice(2, 12), choice(1, 12)]}, 4)
        self.assertEqual(result['selected_index'], 1)
        self.assertEqual(result['first_executable_index'], 0)
        self.assertEqual(result['vote_share'], 0.75)
        self.assertEqual(result['selected_min_token_logprob'], -0.5)
        self.assertEqual(compact.grade_choices(ROW, result, {'exe_ans': 12}, None),
                         {'strict_executable': True, 'first_sample_strict_executable': False,
                          'correct_by_index': [False, True, True, True]})

    def test_disclosed_scale_controls_only_fallback_compilation(self):
        scoped = 'Final program: table_value("Sales", "2020")'
        legacy_row, legacy, stage, _ = public_contract(ROW, scoped, stopped=True)
        self.assertEqual(stage, 'table_scope')
        self.assertEqual(public_execution(legacy_row, legacy)['terminal_execution_answer'], 12)

        cases = ((scoped, False), (scoped + '\nScale: none', True), ('Final program: add(12, const_0)', True))
        for reply, expected_execution in cases:
            with self.subTest(reply=reply):
                response = choice(0, 12)
                response['message']['content'] = reply
                local = compact.evaluate_choices(ROW, {'choices': [response]}, 1)
                self.assertEqual(local['executed_n'], int(expected_execution))
                receipt = {'text': reply, 'exit_code': 0, 'errors': [], 'finish': ['stop']}
                _, _, teacher_executable = teacher_selection(ROW, receipt)
                self.assertEqual(teacher_executable, expected_execution)

    def test_scale_and_incomplete_samples_do_not_create_spurious_consensus(self):
        row = {**ROW, 'dataset': 'tatqa'}
        choices = [choice(0, 9), choice(1, 12, scale='percent'), choice(2, '0.12'), choice(3, 12, scale='percent', finish='length')]
        result = compact.evaluate_choices(row, {'choices': choices}, 4)
        self.assertEqual(result['executed_n'], 3)
        self.assertEqual(result['vote_share'], 0.25)
        self.assertEqual(result['selected_index'], 0)
        self.assertIsNone(result['majority_index'])
        self.assertEqual(result['samples'][3]['status'], 'not_delivered')
        self.assertEqual(result['samples'][1]['vote_key'][0], result['samples'][2]['vote_key'][0])
        self.assertNotEqual(result['samples'][1]['vote_key'][1], result['samples'][2]['vote_key'][1])

    def test_missing_or_duplicate_choice_index_raises(self):
        with self.assertRaisesRegex(ValueError, 'index'):
            compact.evaluate_choices(ROW, {'choices': [choice(0, 12), choice(0, 12), choice(1, 12), choice(2, 12)]}, 4)

    def test_one_native_post_reports_logical_and_measured_engine_tokens(self):
        before = metric_sample(100, 32, cache=124, finished=2)
        after = metric_sample(205, 84, cache=424, finished=6)
        usage = {'prompt_tokens': 108, 'completion_tokens': 52, 'total_tokens': 160}
        response = {'model': 'student', 'choices': [choice(i, 12) for i in range(4)], 'usage': usage}
        with patch.object(compact, 'urlopen', side_effect=[BytesIO(before.encode()), BytesIO(json.dumps(response).encode()),
                                                           BytesIO(after.encode())]) as request:
            result = compact.call_compact(ROW, base='http://127.0.0.1:8000/v1', model='student', n=4,
                                          max_tokens=80, temperature=0.6, seed=17, cache_salt='isolated',
                                          measure_engine=True)
        self.assertEqual(request.call_count, 3)
        for call in (request.call_args_list[0], request.call_args_list[2]):
            self.assertEqual(call.args[0], 'http://127.0.0.1:8000/metrics')
        (post,) = request.call_args_list[1].args
        self.assertIsInstance(post, Request)
        self.assertEqual(post.method, 'POST')
        self.assertEqual(json.loads(post.data)['n'], 4)
        self.assertEqual(json.loads(post.data)['cache_salt'], 'isolated')
        self.assertEqual(result['usage']['prompt_tokens'], 108)
        self.assertEqual(result['engine_work']['locally_computed_prefill_tokens'], 105)
        self.assertEqual(result['engine_work']['locally_computed_tokens'], 157)
        self.assertEqual(result['engine_work']['counter_deltas']['prompt_local_cache_hit_tokens'], 300)

    def test_contaminated_engine_delta_is_preserved_without_a_prefill_estimate(self):
        before = compact.metrics_snapshot(metric_sample(100, 32))
        after = compact.metrics_snapshot(metric_sample(205, 84))
        result = compact.engine_work(before, after, {'completion_tokens': 50})
        self.assertEqual(result['counter_deltas']['prompt_local_compute_tokens'], 105)
        self.assertIsNone(result['locally_computed_prefill_tokens'])
        self.assertFalse(result['completion_tokens_reconcile'])

    def test_parallel_collection_reconciles_engine_work_only_at_batch_level(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'public.jsonl').write_text(
                ''.join(json.dumps({**ROW, 'id': str(i)}) + '\n' for i in range(2)),
                encoding='utf-8',
            )
            (root / 'references.jsonl').write_text(
                ''.join(json.dumps({'dataset': 'finqa', 'id': str(i), 'gold': {'exe_ans': 12}}) + '\n'
                        for i in range(2)),
                encoding='utf-8',
            )
            (root / 'serving.json').write_text('{}', encoding='utf-8')
            args = ['compact_consensus', '--panel', directory, '--output', str(root / 'output'),
                    '--model', 'student', '--base', 'http://127.0.0.1:8000/v1',
                    '--serving-profile', str(root / 'serving.json'), '--n', '4', '--workers', '2',
                    '--measure-exclusive-engine']
            before, after = metric_sample(100, 32), metric_sample(316, 136, cache=644)
            usage = {'prompt_tokens': 108, 'completion_tokens': 52, 'total_tokens': 160}
            response = {'model': 'student', 'choices': [choice(i, 12) for i in range(4)], 'usage': usage}
            initialized = False
            load_executor = compact.finqa.executor

            def load():
                nonlocal initialized
                if not initialized:
                    self.assertIs(current_thread(), main_thread())
                    initialized = True
                return load_executor()

            def fetch(request, **_):
                if isinstance(request, Request):
                    self.assertTrue(initialized)
                    return BytesIO(json.dumps(response).encode())
                return next(snapshots)

            snapshots = iter([BytesIO(before.encode()), BytesIO(after.encode())])
            with (patch.object(sys, 'argv', args),
                  patch.object(compact, 'urlopen', side_effect=fetch),
                  patch.object(compact.finqa, 'executor', side_effect=load)):
                compact.main()
            summary = json.loads((root / 'output' / 'summary.json').read_text())['finqa/n4']
            self.assertEqual(summary['strict_executable'], 2)
            self.assertEqual(summary['known_engine_work'], 0)
            self.assertEqual(summary['engine_work']['locally_computed_prefill_tokens'], 216)
            self.assertEqual(summary['engine_work']['locally_computed_tokens'], 320)

    def test_report_prefix_cli_preserves_original_seeds_and_freezes_namespace(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            records = [ROW, {**ROW, 'id': 'second', 'pre_text': ['Another report.']},
                       {**ROW, 'id': 'third', 'question': 'What is the total?'}]
            for filename, values in (
                ('public.jsonl', records),
                ('references.jsonl', [{'dataset': 'finqa', 'id': row['id'], 'gold': {'exe_ans': 12}} for row in records]),
            ):
                (root / filename).write_text(''.join(json.dumps(row) + '\n' for row in values), encoding='utf-8')
            (root / 'serving.json').write_text('{}', encoding='utf-8')
            args = ['compact_consensus', '--panel', directory, '--model', 'student',
                    '--base', 'http://127.0.0.1:8000/v1', '--serving-profile', str(root / 'serving.json'),
                    '--n', '1', '4', '--seed', '17']

            def fetch(request, **_):
                n = json.loads(request.data)['n']
                return BytesIO(json.dumps({'model': 'student', 'choices': [choice(i, 12) for i in range(n)]}).encode())

            def run(output, *flags):
                with patch.object(sys, 'argv', [*args, '--output', str(root / output), *flags]):
                    compact.main()
                path = root / output
                return (json.loads((path / 'run.json').read_text(encoding='utf-8')),
                        [json.loads(line) for line in (path / 'cases.jsonl').read_text(encoding='utf-8').splitlines()])

            with patch.object(compact, 'urlopen', side_effect=fetch) as requests:
                legacy_run, legacy = run('legacy')
                shared_run, shared = run('shared', '--shared-request-cache')
                prefix_run, prefix = run('prefix', '--report-prefix-layout')
                parallel_run, parallel = run('parallel', '--report-prefix-layout', '--workers', '2')
                for output, error, message in (
                    ('legacy', ValueError, 'layout differs'), ('prefix', FileExistsError, 'fresh run namespace'),
                ):
                    with self.assertRaisesRegex(error, message):
                        run(output, '--report-prefix-layout')
                with patch.object(sys, 'stderr', StringIO()) as stderr, self.assertRaises(SystemExit) as conflict:
                    run('both', '--shared-request-cache', '--report-prefix-layout')
                self.assertEqual(conflict.exception.code, 2)
                self.assertIn('not allowed with argument', stderr.getvalue())
                self.assertEqual(requests.call_count, 24)

            self.assertNotIn('report_prefix_layout', legacy_run)
            self.assertNotIn('report_prefix_layout', shared_run)
            self.assertEqual(prefix_run['report_prefix_layout'], compact.REPORT_PREFIX_LAYOUT)
            self.assertEqual(parallel_run['report_prefix_layout'], compact.REPORT_PREFIX_LAYOUT)
            self.assertFalse(legacy_run['shared_request_cache'])
            self.assertTrue(prefix_run['shared_request_cache'])
            self.assertTrue(all('cache_salt' not in row['request'] for row in shared))
            self.assertTrue(all('panel_index' not in row for row in legacy + shared))
            self.assertEqual([row['request']['messages'] for row in shared], [row['request']['messages'] for row in legacy])
            self.assertEqual([(row['panel_index'], row['n']) for row in prefix],
                             [(0, 1), (0, 4), (2, 1), (2, 4), (1, 4), (1, 1)])
            self.assertEqual([(row['panel_index'], row['n']) for row in parallel],
                             [(0, 1), (2, 1), (1, 1), (0, 4), (2, 4), (1, 4)])
            seeds = {(row['id'], row['n']): row['request']['seed'] for row in legacy}
            for cases in (prefix, parallel):
                salt_groups = {index: {row['request']['cache_salt'] for row in cases if row['panel_index'] == index}
                               for index in range(3)}
                self.assertTrue(all(len(salts) == 1 for salts in salt_groups.values()))
                self.assertEqual(salt_groups[0], salt_groups[2])
                self.assertEqual(salt_groups[0], salt_groups[1])
                self.assertEqual({(row['id'], row['n']): row['request']['seed'] for row in cases}, seeds)
            self.assertNotEqual(prefix[0]['request']['cache_salt'], parallel[0]['request']['cache_salt'])
