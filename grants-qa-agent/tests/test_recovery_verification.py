import io
import json
import threading
import unittest
from unittest.mock import MagicMock

from qa_agent.recovery import RecoveryRun, begin_recovery, snapshot


class VerificationRaceTests(unittest.TestCase):
    def job(self):
        job = RecoveryRun.__new__(RecoveryRun)
        job.lock = threading.RLock()
        job.phase = 'otp'
        job.message = 'Enter OTP'
        job.email = 'owner@example.com'
        job.can_request = False
        job.otp_sent = True
        job.new_password = None
        job.validation_messages = []
        job.applied = False
        job.process = MagicMock()
        job.process.stdin = io.StringIO()
        return job

    def test_readiness_from_before_submission_cannot_restore_the_otp_prompt(self):
        job = self.job()
        job.send({'action': 'otp', 'otp': '123456'})
        states = []

        def events():
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'otp', 'message': '', 'otp_sent': True, 'verification_id': 0}) + '\n'
            states.append(job.phase)
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'password', 'message': 'OTP verified.', 'verification_id': 1}) + '\n'
            states.append(job.phase)
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'otp', 'message': 'Stale readiness', 'otp_sent': True, 'verification_id': 0}) + '\n'
            states.append(job.phase)
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'done', 'message': 'Done', 'verification_id': 1}) + '\n'

        job.process.stdout = events()
        job._read()
        self.assertEqual(states, ['working', 'password', 'password'])
        self.assertTrue(job.otp_verified)
        self.assertEqual(len(job.process.stdin.getvalue().splitlines()), 1)

    def test_only_a_matching_rejected_attempt_allows_another_code(self):
        job = self.job()
        job.send({'action': 'otp', 'otp': '123456'})

        def events():
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'otp', 'message': 'Invalid or expired OTP.', 'otp_sent': True, 'verification_id': 1}) + '\n'
            self.assertEqual(job.phase, 'otp')
            self.assertEqual(job.message, 'Invalid or expired OTP.')
            job.send({'action': 'otp', 'otp': '234567'})
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'otp', 'message': 'Old attempt', 'otp_sent': True, 'verification_id': 1}) + '\n'
            self.assertEqual(job.phase, 'working')
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'password', 'message': 'Verified', 'verification_id': 2}) + '\n'
            self.assertEqual(job.phase, 'password')
            yield 'QA_RECOVERY_EVENT ' + json.dumps({'phase': 'done', 'message': 'Done', 'verification_id': 2}) + '\n'

        job.process.stdout = events()
        job._read()
        commands = [json.loads(line) for line in job.process.stdin.getvalue().splitlines()]
        self.assertEqual([item['verification_id'] for item in commands], [1, 2])

    def test_reopening_verified_recovery_resumes_password_entry_without_reverification(self):
        job = self.job()
        job.phase = 'password'
        job.otp_sent = False
        job.otp_verified = True
        session = MagicMock()
        session.runner.environment.return_value = {'GRANTS_EMAIL': job.email}
        session.recovery = job
        state = begin_recovery(session)['recovery']
        self.assertEqual(state['phase'], 'password')
        self.assertFalse(session.recovery_request_only)
        for _ in range(3):
            self.assertEqual(snapshot(session)['phase'], 'password')
        self.assertEqual(job.process.stdin.getvalue(), '')
