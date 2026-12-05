import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


LAUNCHER = Path(__file__).resolve().parents[1] / 'research/finance_frontier_pilot/run_joint_compact_gb10.sh'


def bash_path():
    if os.name == 'nt':
        git = shutil.which('git')
        if git:
            bash = Path(git).resolve().parents[1] / 'bin/bash.exe'
            if bash.is_file():
                return str(bash)
        return None
    return shutil.which('bash')


def shell_path(path):
    if os.name == 'nt':
        return '/' + path.drive[0].lower() + path.as_posix()[2:]
    return str(path)


@unittest.skipUnless(bash_path(), 'requires Bash')
class PairedOperandPortTest(unittest.TestCase):
    def run_launcher(self, port, *flags):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            study = home / 'wzh/research_evidence/study'
            study.mkdir(parents=True)
            panel = home / 'panel'
            panel.mkdir()
            # Leave panel input files absent to stop before training, GPU or service checks.
            interpreter = home / 'wzh/projects/agents_final_tech/venv/bin/python'
            interpreter.parent.mkdir(parents=True)
            interpreter.write_text('#!/usr/bin/env bash\nexec "$TEST_PYTHON" "$@"\n', encoding='utf-8', newline='\n')
            interpreter.chmod(0o700)
            launcher = home / 'launcher.sh'
            launcher.write_text(LAUNCHER.read_text(encoding='utf-8'), encoding='utf-8', newline='\n')
            env = {**os.environ, 'HOME': shell_path(home), 'TEST_PYTHON': shell_path(Path(sys.executable)),
                   'FINANCE_PAIRED_LOOPBACK_PORT': str(port), 'FINANCE_TIMING_LOOPBACK_PORT': ''}
            return subprocess.run([bash_path(), '-x', shell_path(launcher), shell_path(study), shell_path(panel),
                                   'paired_test', *flags], env=env, capture_output=True, text=True,
                                  encoding='utf-8', errors='replace', timeout=15)

    def test_private_port_is_selected_for_paired_collection(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        result = self.run_launcher(port, '--paired-operand-hints', 'hints.jsonl')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f'+ base=http://127.0.0.1:{port}/v1', result.stderr)
        self.assertIn('/panel/public.jsonl', result.stderr)

    def test_refuses_unrelated_mode_invalid_port_and_endpoint_override(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        for value, flags in ((port, ('--n', '4')),
                             (18157, ('--paired-operand-hints=hints.jsonl',)),
                             (65536, ('--paired-operand-hints=hints.jsonl',)),
                             (port, ('--paired-operand-hints=hints.jsonl', '--b=http://127.0.0.1:18157/v1'))):
            with self.subTest(port=value, flags=flags):
                result = self.run_launcher(value, *flags)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertNotIn('+ base=', result.stderr)

    def test_refuses_occupied_private_port(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            result = self.run_launcher(listener.getsockname()[1], '--paired-operand-hints=hints.jsonl')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('OSError', result.stderr)
        self.assertNotIn('+ base=', result.stderr)
