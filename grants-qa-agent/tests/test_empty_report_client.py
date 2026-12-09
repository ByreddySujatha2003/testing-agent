import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from qa_agent.catalog import Catalog
from qa_agent.runner import Runner
from qa_agent.web import Handler, WebApp

OPTIONS = ['Create project for this client', 'Switch client', 'Cancel']
PROJECT_OPTIONS = {'first_year': 2025, 'last_year': 2028,
                   'statuses': [{'label': 'Awarded', 'value': 'AWARDED'}]}


class EmptyReportClientTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        self.app = WebApp(Catalog(), Runner(Catalog(), {'GRANTS_URL': 'https://qa.example.test',
            'GRANTS_EMAIL': 'owner@example.test', 'GRANTS_PASSWORD': 'synthetic-password'}, Path(directory.name)))
        self.session, _ = self.app.browser_session(None)
        self.addCleanup(self.session.sign_out)
        self.session.use_default()
        self.runner = self.session.runner
        self.worker = self.runner.browser_session
        self.runner.list_selectable_clients = MagicMock(return_value={'outcome': 'passed', 'client_candidates': [
            {'name': 'Empty Client', 'project_count': None}, {'name': 'Other Client', 'project_count': 1}]})
        self.runner.list_projects = MagicMock(side_effect=lambda client, _: {'outcome': 'passed',
            'project_candidates': [] if client == 'Empty Client' else [{'name': 'Other Project'}]})
        self.runner.project_form_options = MagicMock(return_value={'outcome': 'passed', 'project_options': PROJECT_OPTIONS})
        self.runner.report_options = MagicMock(return_value={'outcome': 'passed', 'report_data': {'baseline_submitted': False}})
        self.runner.create_project = MagicMock(return_value='project-run')
        self.runner.run_report = MagicMock()
        self.runner.create_named_client = MagicMock()
        self.runner.generated_project_fields = MagicMock(return_value={'name': 'New Project'})
        self.session.chat.get_result = MagicMock(return_value={'outcome': 'passed', 'project_name': 'New Project'})
        self.session.chat.command = MagicMock(return_value='Project created.')
        self.handler = Handler.__new__(Handler)
        self.handler.path = '/api/chat'

    def send(self, message='', **payload):
        return self.handler._handle_turn(self.session, {'message': message, **payload})

    def empty(self, suite='report.baseline.create'):
        self.send('/run ' + suite)
        return self.send('Choose clients', client_names=['Empty Client'], client_action=self.session.client_action['token'])

    def click(self, message):
        return self.send(message, client_action=self.session.client_action['token'])

    def test_zero_project_clients_are_disabled_only_for_actions_requiring_projects(self):
        candidate = {'name': 'Empty Client', 'project_count': 0, 'can_rename': True, 'can_delete': True}
        for kind in ('reports', 'project-edit', 'project-delete'):
            option = self.handler._client_options([candidate], kind)[0]
            self.assertEqual(option['reason'], 'This client has 0 projects.')
            self.assertTrue(option['no_projects'])
            self.assertEqual(bool(option.get('can_create_project')), kind == 'reports')
        for kind in ('project', 'edit', 'delete'):
            option = self.handler._client_options([candidate], kind)[0]
            self.assertEqual(option['reason'], '')
            self.assertNotIn('no_projects', option)

    def test_known_empty_client_has_a_scoped_create_shortcut_without_selecting_for_reports(self):
        self.runner.list_selectable_clients.return_value['client_candidates'][0]['project_count'] = 0
        response = self.send('/run report.technical.create')
        option = response['client_action']['clients'][0]
        self.assertTrue(option['reason'])
        self.assertTrue(option['can_create_project'])
        self.send('Choose clients', client_names=['Empty Client'])
        self.assertEqual(self.session.client_action['phase'], 'report-client')
        self.runner.list_projects.assert_not_called()
        self.runner.create_project.assert_not_called()
        self.send('Create project for this client', client_names=['Empty Client'],
                  client_action=self.session.client_action['token'])
        self.assertEqual(self.session.client_action['selected'], ['Empty Client'])
        self.assertEqual(self.session.client_action['report_return']['suite_id'], 'report.technical.create')
        self.runner.project_form_options.assert_called_once_with('Empty Client', self.session.browser_id)
        self.runner.create_project.assert_not_called()

    def test_empty_client_has_three_choices_without_creating_anything(self):
        response = self.empty()
        self.assertIn('No projects for this client: Empty Client.', response['reply'])
        self.assertEqual(list(response['client_action']['options']), OPTIONS)
        self.assertNotIn('clients', response['client_action'])
        self.assertNotIn('projects', response['client_action'])
        self.assertEqual(self.session.client_action['client'], 'Empty Client')
        self.runner.project_form_options.assert_not_called()
        self.runner.create_project.assert_not_called()
        self.runner.run_report.assert_not_called()

    def test_switch_client_refreshes_the_original_report_client_selection(self):
        self.empty('report.technical.create')
        response = self.click('Switch client')
        self.assertEqual(self.session.client_action['phase'], 'report-client')
        self.assertEqual(self.session.client_action['suite_id'], 'report.technical.create')
        self.assertNotIn('client', self.session.client_action)
        self.assertEqual(self.runner.list_selectable_clients.call_count, 2)
        self.assertEqual([item['name'] for item in response['client_action']['clients']], ['Empty Client', 'Other Client'])
        self.send('Choose clients', client_names=['Other Client'])
        self.assertEqual(self.session.client_action['client'], 'Other Client')
        self.runner.list_projects.assert_called_with('Other Client', self.session.browser_id)
        self.runner.create_project.assert_not_called()

    def test_cancel_ends_report_choices_and_keeps_the_private_browser(self):
        self.empty()
        response = self.click('Cancel')
        self.assertIn('canceled', response['reply'])
        self.assertIsNone(self.session.client_action)
        self.assertIsNone(self.runner.report_session)
        self.assertIs(self.runner.browser_session, self.worker)
        self.assertFalse(self.worker.closed)
        self.runner.create_project.assert_not_called()

    def test_create_auto_uses_this_client_and_resumes_the_same_report(self):
        self.empty('report.technical.create')
        response = self.click('Create project for this client')
        self.runner.project_form_options.assert_called_once_with('Empty Client', self.session.browser_id)
        self.assertEqual(list(response['client_action']['options']), ['Auto-generate values', 'Enter my details', 'Cancel'])
        self.assertEqual(self.session.client_action['selected'], ['Empty Client'])
        self.runner.create_project.assert_not_called()
        response = self.click('Auto-generate values')
        self.runner.create_project.assert_called_once_with('Empty Client', {'name': 'New Project'}, PROJECT_OPTIONS,
                                                         self.session.browser_id, auto_dates=True)
        self.assertTrue(response['project_created'])
        self.assertEqual(self.session.client_action['suite_id'], 'report.technical.create')
        self.assertEqual(self.session.client_action['client'], 'Empty Client')
        self.assertEqual(self.session.client_action['project'], 'New Project')
        self.assertEqual(self.session.client_action['phase'], 'report-baseline-needed')
        self.assertIn('Complete baseline first', response['client_action']['options'])
        self.assertIs(self.runner.browser_session, self.worker)
        self.runner.run_report.assert_not_called()
        self.runner.create_named_client.assert_not_called()

    def test_manual_project_form_cannot_change_the_selected_client(self):
        self.empty()
        self.click('Create project for this client')
        response = self.click('Enter my details')
        self.assertEqual(response['project_form']['client'], 'Empty Client')
        token = response['project_form']['token']
        with self.assertRaises(ValueError):
            self.handler._submit_project_form(self.session, {'form_id': 'stale', 'name': 'New Project'})
        fields = {'form_id': token, 'name': 'New Project', 'client': 'Other Client'}
        response = self.handler._submit_project_form(self.session, fields)
        self.assertEqual(self.runner.create_project.call_args.args[0], 'Empty Client')
        self.assertFalse(self.runner.create_project.call_args.kwargs['auto_dates'])
        self.assertTrue(response['project_created'])
        self.assertEqual(self.session.client_action['phase'], 'report-details')
        self.assertEqual(self.session.client_action['project'], 'New Project')

    def test_cancel_project_creation_returns_to_the_same_empty_client(self):
        self.empty()
        self.click('Create project for this client')
        self.click('Enter my details')
        response = self.click('Cancel')
        self.assertTrue(response['project_canceled'])
        self.assertEqual(list(response['client_action']['options']), OPTIONS)
        self.assertEqual(self.session.client_action['client'], 'Empty Client')
        self.assertEqual(self.session.client_action['suite_id'], 'report.baseline.create')
        self.runner.create_project.assert_not_called()

    def test_create_failure_and_stale_choices_do_not_escape_the_selected_scope(self):
        self.empty()
        stale = self.session.client_action['token']
        self.runner.project_form_options.return_value = {'outcome': 'blocked', 'detail': 'Create Project is unavailable.'}
        response = self.click('Create project for this client')
        self.assertIn('unavailable', response['reply'])
        self.assertEqual(list(response['client_action']['options']), OPTIONS)
        self.assertEqual(self.session.client_action['client'], 'Empty Client')
        self.click('Switch client')
        with self.assertRaisesRegex(ValueError, 'latest report choices'):
            self.send('Create project for this client', client_action=stale)
        self.runner.project_form_options.assert_called_once()
        self.runner.create_project.assert_not_called()


from test_multiuser import ServerFixture


@unittest.skipUnless(os.getenv('QA_WEB_INTEGRATION') == '1', 'optional Chrome interface integration')
class EmptyReportClientBrowserTests(ServerFixture, unittest.TestCase):
    def test_empty_client_buttons_create_switch_and_cancel_preserve_scope(self):
        from playwright.sync_api import sync_playwright, expect
        projects = {'Empty Client': [], 'Unknown Client': [], 'Other Client': [{'name': 'Existing Project', 'baseline_submitted': False}]}
        created = []
        def execute(runner, suite, selector, target, sample_target=None, client_fields=None, project_fields=None, report_fields=None):
            if suite['id'] == 'auth.setup': return self.authenticate(runner, suite)
            if suite['id'] == 'client.list.selectable':
                data = [{'name': name, 'project_count': None if name == 'Unknown Client' else len(rows), 'can_delete': True, 'can_rename': True}
                        for name, rows in projects.items()]
            elif suite['id'] == 'project.list.selectable': data = projects[project_fields['client']]
            elif suite['id'] == 'project.form.options':
                self.assertEqual(project_fields['client'], 'Empty Client')
                data = PROJECT_OPTIONS
            elif suite['id'] == 'project.create.named':
                self.assertEqual(project_fields['client'], 'Empty Client')
                created.append(dict(project_fields));projects['Empty Client'].append({'name': project_fields['name']})
                data = []
            elif suite['id'] == 'report.options.read':
                if report_fields['client'] == 'Empty Client':
                    self.assertEqual(report_fields['project'], created[-1]['name'])
                else:
                    self.assertEqual(report_fields['client'], 'Other Client')
                    self.assertEqual(report_fields['project'], 'Existing Project')
                data = {'baseline_submitted': False}
            else: raise AssertionError('Unexpected application action: ' + suite['id'])
            (target / 'run-data.json').write_text(json.dumps(data))
            return {'outcome': 'passed', 'stage': 'complete', 'detail': 'Fixture action completed.'}
        with patch.object(Runner, '_execute', autospec=True, side_effect=execute), sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                page = browser.new_page(http_credentials={'username': 'tester', 'password': 'synthetic-share-password'})
                errors = [];page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(self.origin)
                page.locator('#auth-button').click();page.locator('#use-default').click()
                expect(page.locator('#auth-status')).to_have_text('Configured')
                page.locator('details[data-area="Reports"] > summary').click()
                baseline = page.locator('[data-suite-id="report.baseline.create"]')
                def open_picker():
                    baseline.click()
                    expect(page.locator('input[name="client_name"][value="Empty Client"]')).to_be_disabled()
                    expect(page.locator('.client-picker-row small')).to_have_text('This client has 0 projects.')
                    expect(page.get_by_role('button', name='Create project for Empty Client', exact=True)).to_be_visible()
                    expect(page.get_by_role('radio', name='Other Client', exact=True)).to_be_enabled()
                def empty_client():
                    open_picker()
                    page.get_by_role('radio', name='Unknown Client', exact=True).check()
                    page.get_by_role('button', name='Continue', exact=True).last.click()
                    expect(page.locator('.message.agent').last).to_contain_text('No projects for this client: Unknown Client.')
                    for option in OPTIONS: expect(page.get_by_role('button', name=option, exact=True)).to_be_visible()
                empty_client()
                session = next(iter(self.app.sessions.values()));worker = session.runner.browser_session
                page.get_by_role('button', name='Switch client', exact=True).click()
                page.get_by_role('radio', name='Other Client', exact=True).check()
                page.get_by_role('button', name='Continue', exact=True).last.click()
                expect(page.get_by_role('radio', name='Existing Project', exact=True)).to_be_visible()
                empty_client()
                page.get_by_role('button', name='Cancel', exact=True).click()
                expect(page.locator('.message.agent').last).to_contain_text('Report action canceled.')
                expect(page.locator('#auth-status')).to_have_text('Configured')
                open_picker()
                page.get_by_role('button', name='Create project for Empty Client', exact=True).click()
                page.get_by_role('button', name='Enter my details', exact=True).click()
                expect(page.locator('.project-create-form .project-client')).to_have_text('Empty Client')
                page.locator('.project-create-form .cancel-project-create').click()
                expect(page.locator('.project-create-form')).to_have_count(0)
                expect(page.get_by_role('button', name='Switch client', exact=True)).to_be_visible()
                page.get_by_role('button', name='Create project for this client', exact=True).click()
                page.get_by_role('button', name='Auto-generate values', exact=True).click()
                expect(page.locator('.message.agent').last).to_contain_text('Auto-generate values for the report')
                self.assertEqual(len(created), 1)
                self.assertEqual(session.client_action['client'], 'Empty Client')
                self.assertEqual(session.client_action['project'], created[0]['name'])
                self.assertEqual(session.client_action['suite_id'], 'report.baseline.create')
                self.assertIs(session.runner.browser_session, worker)
                baseline.click()
                expect(page.locator('input[name="client_name"][value="Empty Client"]')).to_be_enabled()
                expect(page.get_by_role('button', name='Create project for Empty Client', exact=True)).to_have_count(0)
                self.assertEqual(errors, [])
            finally: browser.close()
