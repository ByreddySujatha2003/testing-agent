import unittest
from unittest.mock import MagicMock

from qa_agent.catalog import Catalog
from qa_agent.report_flow import ReportFlow, request_report, requested_report
from qa_agent.report_runs import SEMIANNUAL_TYPES, generated_report_fields, run_report
from qa_agent.web import Handler


class SeparateSemiannualActionsTests(unittest.TestCase):
    def setUp(self):
        self.handler = Handler.__new__(Handler)
        self.session = MagicMock()
        self.session.browser_id = 'browser'
        self.session.client_action = None
        self.session.chat.catalog = Catalog()
        self.session.runner.environment.return_value = {'GRANTS_EMAIL': 'owner@example.com'}
        self.session.runner._origin.return_value = 'https://qa.example.test'
        self.session.runner.list_selectable_clients.return_value = {'outcome': 'passed', 'client_candidates': [{'name': 'Client'}]}
        self.session.runner.list_projects.return_value = {'outcome': 'passed', 'project_candidates': [{'name': 'Project'}]}
        self.status = {'baseline_submitted': True, **{kind.lower(): [{'type': kind, 'period': 'Apr 2027',
                       'year': '2027', 'submitted': False}] for kind in ('Technical', 'Financial')}}
        self.session.runner.report_options.return_value = {'outcome': 'passed', 'report_data': self.status}
        self.session.runner.run_report.return_value = 'run'
        self.session.chat.get_result.return_value = {'outcome': 'passed'}
        self.session.chat.command.return_value = 'Report completed.'
        self.flow = ReportFlow(self.handler, self.session)

    def choose(self, **payload):
        return self.flow.advance(self.session.client_action, payload)

    def open(self, suite_id):
        self.flow.start(suite_id)
        self.choose(client_names=['Client'])
        return self.choose(project_names=['Project'])

    def test_sidebar_and_reports_menu_show_two_separate_actions(self):
        catalog = self.session.chat.catalog
        visible = {suite['id'] for suite in catalog.list_checks()}
        self.assertTrue(set(SEMIANNUAL_TYPES) <= visible)
        self.assertNotIn('report.semiannual.create', visible)
        response = self.open(None)
        choices = response['client_action']['options']
        for suite_id in SEMIANNUAL_TYPES:
            self.assertIn(catalog.require(suite_id)['title'], choices)
        self.assertNotIn('Complete semiannual reports', choices)

    def test_each_action_goes_directly_to_its_own_periods_and_execution(self):
        for suite_id, kind in SEMIANNUAL_TYPES.items():
            with self.subTest(kind=kind):
                self.session.runner.run_report.reset_mock()
                response = self.open(suite_id)
                self.assertEqual(self.session.client_action['phase'], 'report-period')
                self.assertEqual([p['name'] for p in response['client_action']['projects']], [kind + ' — Apr 2027'])
                other = 'Financial' if kind == 'Technical' else 'Technical'
                self.choose(project_names=[other + ' — Apr 2027'])
                self.assertEqual(self.session.client_action['phase'], 'report-period')
                self.session.runner.run_report.assert_not_called()
                self.choose(project_names=[kind + ' — Apr 2027'])
                self.choose(message='Auto-generate values')
                args = self.session.runner.run_report.call_args.args
                self.assertEqual(args[:3], (suite_id, 'Client', 'Project'))
                self.assertEqual(args[4]['type'], kind)

    def test_submitted_technical_does_not_disable_the_financial_action(self):
        self.status['technical'][0]['submitted'] = True
        self.flow.start('report.technical.create')
        response = self.choose(client_names=['Client'])
        self.assertEqual(response['client_action']['projects'][0]['reason'], 'Technical report already submitted.')
        self.choose(project_names=['Project'])
        self.session.runner.run_report.assert_not_called()
        response = self.open('report.financial.create')
        self.assertEqual(self.session.client_action['phase'], 'report-period')
        self.assertEqual(response['client_action']['projects'][0]['name'], 'Financial — Apr 2027')

    def test_baseline_prerequisite_returns_to_the_original_report_type(self):
        self.status['baseline_submitted'] = False
        self.open('report.financial.create')
        self.assertEqual(self.session.client_action['phase'], 'report-baseline-needed')
        self.choose(message='Complete baseline first')
        self.status['baseline_submitted'] = True
        response = self.choose(message='Auto-generate values')
        self.assertEqual(self.session.client_action['suite_id'], 'report.financial.create')
        self.assertEqual(self.session.client_action['phase'], 'report-period')
        self.assertEqual(response['client_action']['projects'][0]['name'], 'Financial — Apr 2027')

    def test_new_titles_and_natural_requests_start_independent_selection(self):
        for suite_id, kind in SEMIANNUAL_TYPES.items():
            for message in (self.session.chat.catalog.require(suite_id)['title'], 'create a semi-annual ' + kind.lower() + ' report'):
                with self.subTest(message=message):
                    self.assertEqual(requested_report(self.session.chat.catalog, message), suite_id)
                    response = request_report(self.handler, self.session, {'message': message})
                    self.assertIn('clients', response['client_action'])
                    self.assertNotIn('project', self.session.client_action)

    def test_runner_rejects_a_period_from_the_other_report_type(self):
        runner = MagicMock()
        runner.catalog = Catalog()
        runner._client_name.side_effect = lambda value, *args: value
        for suite_id, kind in SEMIANNUAL_TYPES.items():
            runner._run.reset_mock()
            other = 'Financial' if kind == 'Technical' else 'Technical'
            with self.assertRaisesRegex(ValueError, 'this report type'):
                run_report(runner, suite_id, 'Client', 'Project', generated_report_fields(),
                           self.status[other.lower()][0], 'browser')
            runner._run.assert_not_called()
            run_report(runner, suite_id, 'Client', 'Project', generated_report_fields(),
                       self.status[kind.lower()][0], 'browser')
            self.assertEqual(runner._run.call_args.args[0]['id'], suite_id)
            self.assertEqual(runner._run.call_args.kwargs['report_fields']['type'], kind)
