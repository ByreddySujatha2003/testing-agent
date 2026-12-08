import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from qa_agent.catalog import Catalog
from qa_agent.results import read_report
from qa_agent.web import Handler


class ProjectEditabilityTests(unittest.TestCase):
    def setUp(self):
        self.handler = object.__new__(Handler)
        self.session = MagicMock()
        self.session.runner._origin.return_value = 'https://qa.example.test'
        self.session.runner.environment.return_value = {'GRANTS_EMAIL': 'qa@example.test'}
        self.action = {
            'kind': 'project-edit', 'phase': 'project-select', 'selected': ['Client 207'],
            'account': ('https://qa.example.test', 'qa@example.test'), 'expires': time.monotonic() + 100,
            'token': 'fixture-token',
            'projects': Handler._project_options([
                {'name': 'Project 1022', 'can_edit': False, 'baseline_submitted': True},
                {'name': 'Project 2022', 'can_edit': True, 'baseline_submitted': False},
            ]),
        }
        self.session.client_action = self.action

    def test_submitted_projects_stay_visible_and_disabled_with_the_baseline_reason(self):
        options = self.action['projects']
        self.assertEqual([item['name'] for item in options], ['Project 1022', 'Project 2022'])
        self.assertEqual(options[0]['reason'], 'Baseline submitted — cannot edit project.')
        self.assertEqual(options[1]['reason'], '')

    def test_baseline_submission_blocks_editing_even_if_an_edit_button_is_reported(self):
        option = Handler._project_options([{'name': 'Project', 'can_edit': True, 'baseline_submitted': True}])[0]
        self.assertEqual(option['reason'], 'Baseline submitted — cannot edit project.')

    def test_other_missing_edit_controls_are_not_mislabeled_as_submitted_baselines(self):
        option = Handler._project_options([{'name': 'Project', 'can_edit': False, 'baseline_submitted': False}])[0]
        self.assertEqual(option['reason'], 'Grants does not show an Edit button.')

    def test_forged_selection_cannot_open_the_editor_for_a_disabled_project(self):
        result = self.handler._choose_project_to_edit(self.session, self.action, ['Project 1022'])
        self.session.runner.project_edit_details.assert_not_called()
        self.assertEqual(result['client_action']['projects'], self.action['projects'])

    def test_a_baseline_submitted_after_listing_disables_that_project_on_recheck(self):
        self.action['projects'][1]['reason'] = ''
        self.session.runner.project_edit_details.return_value = {
            'outcome': 'blocked', 'stage': 'baseline', 'detail': 'Baseline submitted — cannot edit project.',
        }
        result = self.handler._choose_project_to_edit(self.session, self.action, ['Project 2022'])
        self.assertEqual(result['client_action']['projects'][1]['reason'], 'Baseline submitted — cannot edit project.')
        self.session.runner.update_project.assert_not_called()

    def test_a_baseline_submitted_after_opening_the_form_closes_it_and_shows_the_disabled_project(self):
        self.action.update(phase='project-edit-form', project='Project 2022', project_details={'values': {}})
        self.session.runner.update_project.return_value = 'a' * 32
        self.session.chat.get_result.return_value = {
            'outcome': 'blocked', 'stage': 'baseline', 'detail': 'Baseline submitted — cannot edit project.',
        }
        result = self.handler._submit_project_edit(self.session, {'form_id': 'fixture-token'})
        self.assertTrue(result['project_edit_closed'])
        self.assertEqual(result['client_action']['projects'][1]['reason'], 'Baseline submitted — cannot edit project.')
        self.assertNotIn('project_details', self.action)
        self.assertEqual(self.action['phase'], 'project-select')

    def test_the_java_baseline_guard_produces_a_clear_blocked_result(self):
        suite = Catalog().require('project.edit.details')
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / 'testng-results.xml'
            report.write_text('<testng-results><suite><test><class name="tests.ProjectTest">'
                              '<test-method name="updateSelectedProject" status="FAIL">'
                              '<exception class="java.lang.IllegalStateException">'
                              '<message>QA_PROJECT_BASELINE_SUBMITTED</message></exception>'
                              '</test-method></class></test></suite></testng-results>')
            result = read_report(report, suite, 1)
        self.assertEqual(result['outcome'], 'blocked')
        self.assertEqual(result['stage'], 'baseline')
        self.assertEqual(result['detail'], 'Baseline submitted — cannot edit project.')
