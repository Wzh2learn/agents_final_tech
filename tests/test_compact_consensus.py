from io import BytesIO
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

    def test_paired_operand_hints_hold_request_config_and_scorer_fixed(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            rows = [{**ROW, 'id': str(index)} for index in range(2)]
            (root / 'public.jsonl').write_text(
                ''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
            (root / 'references.jsonl').write_text(
                ''.join(json.dumps({'dataset': 'finqa', 'id': row['id'], 'gold': {'exe_ans': 12}}) + '\n'
                        for row in rows), encoding='utf-8')
            (root / 'serving.json').write_text('{}', encoding='utf-8')
            hints = root / 'hints.json'
            hints.write_text(json.dumps([
                {'dataset': 'finqa', 'id': '0', 'hints': ['table [1,1] value 12']},
                {'dataset': 'finqa', 'id': '1', 'hints': []},
            ]), encoding='utf-8')
            output = root / 'output'
            argv = ['compact_consensus', '--panel', directory, '--output', str(output),
                    '--model', 'student', '--base', 'http://127.0.0.1:8000/v1',
                    '--serving-profile', str(root / 'serving.json'), '--n', '4',
                    '--seed', '17', '--paired-operand-hints', str(hints)]
            response = {'model': 'student', 'choices': [choice(i, 12) for i in range(4)],
                        'usage': {'prompt_tokens': 108, 'completion_tokens': 52, 'total_tokens': 160}}

            def fetch(request, **_):
                self.assertEqual(request.method, 'POST')
                return BytesIO(json.dumps(response).encode())

            with patch.object(sys, 'argv', argv), patch.object(compact, 'urlopen', side_effect=fetch):
                with patch.object(compact, 'grade_choices', wraps=compact.grade_choices) as grade:
                    compact.main()
            cases = [json.loads(line) for line in (output / 'cases.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual([(c['id'], c['prompt_arm']) for c in cases],
                             [('0', 'original'), ('0', 'operand_hints'),
                              ('1', 'operand_hints'), ('1', 'original')])
            requests = [case['request'] for case in cases]
            self.assertEqual([r['seed'] for r in requests], [17, 17, 25, 25])
            self.assertEqual(len({r['cache_salt'] for r in requests}), 4)
            comparable = [{k: v for k, v in r.items() if k not in {'messages', 'cache_salt'}} for r in requests]
            self.assertEqual(comparable[0], comparable[1])
            self.assertEqual(comparable[2], comparable[3])
            messages = [r['messages'][-1]['content'] for r in requests]
            self.assertEqual(messages[0], compact.compact_prompt(rows[0]))
            self.assertIn('table [1,1] value 12', messages[1])
            self.assertEqual(messages[0].rsplit('\n\n', 1)[1], messages[1].rsplit('\n\n', 1)[1])
            self.assertEqual(messages[2], messages[3])
            self.assertEqual([call.args[0] for call in grade.call_args_list],
                             [rows[0], rows[0], rows[1], rows[1]])
            self.assertTrue(all(case['score']['strict_executable'] for case in cases))
            metadata = json.loads((output / 'run.json').read_text(encoding='utf-8'))
            self.assertEqual(metadata['paired_operand_hints_sha256'], compact.digest_file(hints))
            self.assertEqual(set(json.loads((output / 'summary.json').read_text(encoding='utf-8'))),
                             {'finqa/n4/original', 'finqa/n4/operand_hints'})

            resumed = root / 'resumed'
            resume_argv = argv.copy()
            resume_argv[resume_argv.index('--output') + 1] = str(resumed)
            with patch.object(sys, 'argv', [*resume_argv, '--paired-start', '1']):
                with patch.object(compact, 'urlopen', side_effect=fetch) as resumed_requests:
                    compact.main()
            self.assertEqual(resumed_requests.call_count, 2)
            resumed_cases = [json.loads(line) for line in
                             (resumed / 'cases.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual([(c['id'], c['prompt_arm']) for c in resumed_cases],
                             [('1', 'operand_hints'), ('1', 'original')])
            self.assertEqual([{k: v for k, v in c['request'].items() if k != 'cache_salt'} for c in resumed_cases],
                             [{k: v for k, v in r.items() if k != 'cache_salt'} for r in requests[2:]])
            self.assertTrue({c['request']['cache_salt'] for c in resumed_cases}.isdisjoint(
                {r['cache_salt'] for r in requests}))
            self.assertEqual(json.loads((resumed / 'run.json').read_text(encoding='utf-8'))['paired_start'], 1)

    def test_paired_operand_hints_reject_unbound_duplicate_and_oversized_items(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'hints.json'
            correct = {'dataset': ROW['dataset'], 'id': ROW['id'], 'hints': ['public value 12']}
            for entries, error in [
                ([], 'exactly match'),
                ([correct, correct], 'duplicate'),
                ([{**correct, 'id': 'unmatched'}], 'exactly match'),
                ([{**correct, 'hints': ['item'] * 4}], 'up to three'),
            ]:
                with self.subTest(entries=entries):
                    path.write_text(json.dumps(entries), encoding='utf-8')
                    with self.assertRaisesRegex(ValueError, error):
                        compact.load_paired_operand_hints(path, [ROW])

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
