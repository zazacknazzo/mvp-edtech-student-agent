"""Exercise the real CLI subprocess without credentials, SDKs or network."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]


class OfflineCliTests(unittest.TestCase):
    def test_explicit_academic_cli_works_without_provider_or_network(self):
        code = """import sys
def deny_network(event, args):
    if event == 'socket.connect': raise AssertionError('Network forbidden in fake CLI')
sys.addaudithook(deny_network)
from student_agent.main import main
sys.argv=['student_agent.main','--mode','fake']
main()
assert 'student_agent.gemini' not in sys.modules
assert 'student_agent.groq' not in sys.modules
"""
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
            input="/disciplinas\n/notas Física\n/geral mostre as notas da Ana\nExplique evaporação\nsair\n",
            capture_output=True, text=True, timeout=20,
            env={"PATH":os.environ.get("PATH", ""), "PYTHONPATH":str(ROOT)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("16,50/20,00", result.stdout)
        self.assertIn("UNSUPPORTED_TARGET", result.stdout)
        self.assertIn("PROVIDER_NOT_AUTHORIZED", result.stdout)
        self.assertNotIn("SDK ausente", result.stdout)

    def test_provider_flag_cannot_enable_live_in_gate_mode(self):
        result = subprocess.run([sys.executable, "-m", "student_agent.main", "--provider", "gemini"],
            cwd=ROOT, input="sair\n", capture_output=True, text=True, timeout=20,
            env={"PATH":os.environ.get("PATH", ""), "PYTHONPATH":str(ROOT)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("offline", result.stdout + result.stderr)
