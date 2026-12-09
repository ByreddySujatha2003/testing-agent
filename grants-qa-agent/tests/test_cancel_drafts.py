import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from qa_agent.workspace import JAVA_OVERLAY, stage_checkout


@unittest.skipUnless(os.getenv('QA_CANCEL_INTEGRATION') == '1', 'optional Java/browser cancellation integration')
class CancelDraftTests(unittest.TestCase):
    def test_client_and_project_cancel_discard_values_and_do_not_create_records(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            stage_checkout(Path(__file__).resolve().parents[2] / 'Grants-Automation-agent', target)
            for name in ('CancelDraftTest.java', 'ProfileUpdateTest.java'):
                (target / 'src/test/java/tests' / name).write_bytes((JAVA_OVERLAY / name).read_bytes())
            env = dict(os.environ, GRANTS_URL='http://127.0.0.1')
            run = subprocess.run(['mvn', '-o', '-q', '-Dtest=tests.CancelDraftTest,tests.ProfileUpdateTest', 'test'],
                                 cwd=target, env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-7000:])
