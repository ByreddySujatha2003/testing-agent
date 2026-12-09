import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from qa_agent.workspace import JAVA_OVERLAY, stage_checkout


@unittest.skipUnless(os.getenv('QA_PROFILE_INTEGRATION') == '1', 'optional Java/browser profile integration')
class ProfileUpdateTests(unittest.TestCase):
    def test_updated_phone_and_suffix_are_saved_and_identity_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            stage_checkout(Path(__file__).resolve().parents[2] / 'Grants-Automation-agent', target)
            (target / 'src/test/java/tests/ProfileUpdateTest.java').write_bytes((JAVA_OVERLAY / 'ProfileUpdateTest.java').read_bytes())
            env = dict(os.environ, GRANTS_URL='http://127.0.0.1')
            run = subprocess.run(['mvn', '-o', '-q', '-Dtest=tests.ProfileUpdateTest', 'test'], cwd=target,
                                 env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-6000:])
