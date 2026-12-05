"""Transport budget and credential boundaries; no model or network access."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

_path = Path(__file__).resolve().parents[1] / "scripts/graph/research_school_gateway.py"
_spec = importlib.util.spec_from_file_location("school_gateway", _path)
gateway = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gateway)


def response(tokens=10):
    return json.dumps(dict(usage=dict(prompt_tokens=tokens - 2, completion_tokens=2, total_tokens=tokens))).encode()


class GatewayTest(unittest.TestCase):
    def test_declared_program_generation_profile_can_use_8192_output_tokens(self):
        backend = gateway.SchoolBackend('dummy', object(), object())
        for output in (4096, 8192):
            with self.subTest(output=output):
                profile = dict(provider='bupt_chat_v1', base_url=gateway.BASE_URL,
                               model_id=gateway.MODEL, context=262144, output=output)
                result = backend.verify(profile)
                self.assertEqual(result['output_limit'], output)
                self.assertEqual(result['context_limit'], 262144)

    def test_profile_admission_still_rejects_undeclared_caps_or_model(self):
        backend = gateway.SchoolBackend('dummy', object(), object())
        valid = dict(provider='bupt_chat_v1', base_url=gateway.BASE_URL,
                     model_id=gateway.MODEL, context=262144, output=4096)
        for change in (dict(output=8193), dict(output=8192.0), dict(context=131072),
                       dict(model_id='other'), dict(thinking=False)):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    backend.verify({**valid, **change})

    def test_verified_qwen_keeps_model_identity_and_shares_the_existing_budget(self):
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as root:
            budget = gateway.BatchBudget(root, posts=2)
            try:
                qwen = gateway.SchoolBackend('configured', budget, object(), model_id=gateway.QWEN_MODEL)
                deepseek = gateway.SchoolBackend('configured', budget, object())
                profile = dict(provider='bupt_chat_v1', base_url=gateway.BASE_URL,
                               model_id=gateway.QWEN_MODEL, context=262144, output=4096)
                self.assertEqual(qwen.verify(profile)['weights_precision'], 'provider_managed_unknown')
                with self.assertRaises(ValueError):
                    deepseek.verify(profile)
                wire = Mock()
                transport = Mock()
                transport.wrap_socket.return_value = wire
                body = lambda model: json.dumps(dict(model=model, max_tokens=4096)).encode()
                with patch.object(gateway.socket, 'create_connection', return_value=wire) as connect, patch.object(
                        gateway.ssl, 'create_default_context', return_value=transport):
                    with self.assertRaises(ValueError):
                        qwen.gateway.open(body(gateway.MODEL))
                    connect.assert_not_called()
                    self.assertEqual(budget.rows, [])
                    for backend in (qwen, deepseek):
                        backend.gateway.open(body(backend.gateway.model_id))
                        budget.finish(body=response(), status=200)
                    with self.assertRaisesRegex(RuntimeError, 'hard cap'):
                        qwen.gateway.open(body(gateway.QWEN_MODEL))
                self.assertEqual([row['model'] for row in budget.rows], [gateway.QWEN_MODEL, gateway.MODEL])
            finally:
                budget.close()

    def test_external_backend_cannot_enter_existing_target_cohort(self):
        here = _path.parents[2] / 'research/agent_frontier_portfolio_20261029'
        sys.path.insert(0, str(here))
        import run_contextbench_source as core
        with self.assertRaisesRegex(ValueError, 'external backend is restricted'):
            core.execute_prepared('/not/created', 'unused', ({'caps': {}}, None, None, {}), None,
                identity={'target': 'example'}, success_key='target_success', mode='NATIVE27_CAPABILITY_BASELINE',
                backend=object())

    def test_usage_subsets_are_not_added(self):
        value = dict(prompt_tokens=10, completion_tokens=5, total_tokens=15,
                     prompt_tokens_details=dict(cached_tokens=9), completion_tokens_details=dict(reasoning_tokens=3))
        body = b'data: {"choices":[]}\n\ndata: ' + json.dumps(dict(usage=value)).encode() + b'\n\ndata: [DONE]\n'
        self.assertEqual(gateway.usage_from_body(body), value)
        self.assertIsNone(gateway.usage_from_body(b'{"usage":{"total_tokens":15}}'))

    def test_unknown_send_blocks_unsafe_next_request(self):
        with tempfile.TemporaryDirectory() as root:
            b = gateway.BatchBudget(root)
            try:
                b.reserve(b'{}')
                b.sending()
                b.finish(body=response(240_000), status=200)
                with self.assertRaisesRegex(RuntimeError, "hard cap"):
                    b.reserve(b'{}')
            finally:
                b.close()
        with tempfile.TemporaryDirectory() as root:
            b = gateway.BatchBudget(root)
            try:
                b.reserve(b'{}')
                b.sending()
                b.finish()
                with self.assertRaisesRegex(RuntimeError, "hard cap"):
                    b.reserve(b'{}')
            finally:
                b.close()

    def test_scoped_wire_binds_both_models_without_another_sources_pending_row(self):
        with tempfile.TemporaryDirectory() as root:
            budget = gateway.BatchBudget(root, posts=2, tokens=2 * gateway.REQUEST_TOKEN_CEILING)
            try:
                wire = gateway.WireAdmission(budget)
                first = wire.source(deadline=time.monotonic() + 5)
                second = wire.source(deadline=time.monotonic() + 5)
                self.assertEqual(first.reserve(b'qwen', model_id=gateway.QWEN_MODEL), 1)
                first.sending()
                waiter = wire.source(deadline=time.monotonic() + .01)
                with self.assertRaises(TimeoutError):
                    waiter.reserve(b'no wire')
                self.assertEqual(len(budget.rows), 1)
                first.finish(body=response(), status=200)
                self.assertEqual(second.reserve(b'deepseek', model_id=gateway.MODEL), 2)
                second.sending()
                self.assertIsNone(first.pending)
                first.finish(status=502)
                self.assertEqual(second.pending['index'], 2)
                self.assertEqual(second.pending['state'], 'sending')
                receipt = first.settled_row()
                self.assertEqual((receipt['index'], receipt['model']), (1, gateway.QWEN_MODEL))
                receipt['usage']['total_tokens'] = 999
                self.assertEqual(first.settled_row()['usage']['total_tokens'], 10)
                second.finish(status=502)
                self.assertEqual(second.settled_row()['state'], 'unknown')
                with self.assertRaisesRegex(RuntimeError, 'one campus wire attempt'):
                    second.reserve(b'retry')
                denied = wire.source(deadline=time.monotonic() + 5)
                with self.assertRaises(gateway.WireBudgetExhausted):
                    denied.reserve(b'hard cap')
                with self.assertRaises(gateway.WireBudgetExhausted):
                    denied.settled_row()
                self.assertEqual(len(budget.rows), 2)
            finally:
                budget.close()

    def test_scoped_wire_stops_new_sources_after_ledger_persistence_failure(self):
        for failure_at in ('reserve', 'finish'):
            with self.subTest(failure_at=failure_at), tempfile.TemporaryDirectory() as root:
                budget = gateway.BatchBudget(root)
                try:
                    wire = gateway.WireAdmission(budget)
                    source = wire.source(deadline=time.monotonic() + 5)
                    if failure_at == 'finish':
                        source.reserve(b'sending')
                        source.sending()
                    with patch.object(budget, 'save', side_effect=OSError('fixture storage failure')):
                        with self.assertRaises(OSError):
                            source.reserve(b'reserve') if failure_at == 'reserve' else source.finish()
                    source.finish()
                    with self.assertRaisesRegex(RuntimeError, 'reconciliation'):
                        source.settled_row()
                    contender = wire.source(deadline=time.monotonic() + 5)
                    with self.assertRaisesRegex(RuntimeError, 'reconciliation'):
                        contender.reserve(b'after failure')
                    self.assertEqual(len(budget.rows), 1)
                    if failure_at == 'finish':
                        self.assertEqual(json.loads(budget.path.read_text())[0]['state'], 'sending')
                finally:
                    budget.close()

    def test_complete_usage_releases_reservation_and_not_sent_does_not_spend(self):
        with tempfile.TemporaryDirectory() as root:
            b = gateway.BatchBudget(root, posts=1)
            try:
                b.reserve(b'{}')
                b.finish(sent=False)
                b.reserve(b'{}')
                b.sending()
                b.finish(body=response(), status=200)
                with self.assertRaisesRegex(RuntimeError, "hard cap"):
                    b.reserve(b'{}')
                self.assertEqual([r["state"] for r in b.rows], ["not_sent", "complete"])
            finally:
                b.close()

    def test_concurrent_owner_and_unreconciled_crash_are_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            b = gateway.BatchBudget(root)
            with self.assertRaises(FileExistsError):
                gateway.BatchBudget(root)
            b.reserve(b'{}')
            b.close()
            with self.assertRaisesRegex(RuntimeError, "unresolved"):
                gateway.BatchBudget(root)
            self.assertFalse((Path(root) / "gateway_owner.lock").exists())

    def test_64k_formation_cap_is_explicit_and_does_not_change_actor_default(self):
        with tempfile.TemporaryDirectory() as root:
            budget = gateway.BatchBudget(root)
            try:
                self.assertEqual(gateway.SchoolGateway('test-credential', budget).output_ceiling, 8192)
                self.assertEqual(gateway.SchoolGateway('test-credential', budget, output_ceiling=65536).output_ceiling, 65536)
                for cap in (65537, 262144, True):
                    with self.assertRaisesRegex(ValueError, 'explicitly admitted'):
                        gateway.SchoolGateway('test-credential', budget, output_ceiling=cap)
                self.assertEqual(budget.rows, [])
            finally:
                budget.close()

    def test_secret_stays_out_of_ledger_and_unsupported_options_never_send(self):
        class FakeSocket:
            def sendall(self, packet):
                self.packet = packet
            def close(self):
                pass
        fake = FakeSocket()
        class Context:
            def wrap_socket(self, raw, **kwargs):
                return fake
        with tempfile.TemporaryDirectory() as root:
            b = gateway.BatchBudget(root)
            g = gateway.SchoolGateway("unit-test-credential", b)
            payload = dict(model=gateway.MODEL, max_tokens=512)
            try:
                with self.assertRaisesRegex(ValueError, "unsupported"):
                    g.open(json.dumps(dict(payload, reasoning_effort="low")).encode())
                self.assertEqual(b.rows, [])
                with patch.object(gateway.socket, "create_connection", return_value=fake), patch.object(
                        gateway.ssl, "create_default_context", return_value=Context()):
                    g.open(json.dumps(payload).encode())
                self.assertIn(b"Authorization: Bearer unit-test-credential\r\n", fake.packet)
                b.finish(body=response(), status=200)
                self.assertNotIn("unit-test-credential", b.path.read_text())
                # Old profiles keep their cap; a new formation batch may opt in.
                with self.assertRaisesRegex(ValueError, 'output cap'):
                    g.open(json.dumps(dict(payload,max_tokens=32768)).encode())
                larger = gateway.SchoolGateway('unit-test-credential',b,output_ceiling=32768)
                with patch.object(gateway.socket, 'create_connection', return_value=fake), patch.object(
                        gateway.ssl, 'create_default_context', return_value=Context()):
                    larger.open(json.dumps(dict(payload,max_tokens=32768)).encode())
                self.assertIn(b'"max_tokens": 32768',fake.packet)
                b.finish(body=response(),status=200)
                with self.assertRaisesRegex(ValueError,'output cap'):
                    larger.open(json.dumps(dict(payload,max_tokens=32769)).encode())
                with patch.object(gateway.socket, "create_connection", return_value=fake), patch.object(
                        gateway.ssl, "create_default_context", return_value=Context()):
                    def refuse(_):
                        raise TimeoutError('episode closed')
                    with self.assertRaisesRegex(TimeoutError, 'episode closed'):
                        g.open(json.dumps(payload).encode(), admit=refuse)
                self.assertEqual(b.rows[-1]['state'], 'not_sent')
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
