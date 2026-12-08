import time
import unittest
from unittest.mock import MagicMock, patch
from qa_agent.progress import Progress
from qa_agent.catalog import Catalog
from qa_agent.report_flow import ReportFlow, request_report, requested_report, submit_report_form
from qa_agent.report_runs import generated_report_fields, run_report, validated_report_fields
from qa_agent.web import Handler

class ReportFlowTests(unittest.TestCase):
    def setUp(self):
        self.h = Handler.__new__(Handler)
        self.s = MagicMock()
        self.s.browser_id = 'browser-one'
        self.s.client_action = None
        self.s.chat.catalog = Catalog()
        self.s.runner.environment.return_value = {'GRANTS_EMAIL':'owner@example.com'}
        self.s.runner._origin.return_value = 'https://qa.example.test'
        self.s.runner.list_selectable_clients.return_value = {'outcome':'passed','client_candidates':[{'name':'Client 2071','project_count':1}]}
        self.s.runner.list_projects.return_value = {'outcome':'passed','project_candidates':[{'name':'Project 1022'}]}
        self.period = {'type':'Technical','year':'2027','period':'Apr 2027','key':'Technical|2027|Apr 2027'}
        self.s.runner.report_options.return_value = {'outcome':'passed','report_data':{'baseline_submitted':True,'technical':[self.period]}}
        self.s.runner.run_report.return_value = 'saved-run'
        self.s.chat.get_result.return_value = {'outcome':'passed'}
        self.s.chat.command.return_value = 'Passed · report on Client 2071 / Project 1022'
        self.flow = ReportFlow(self.h,self.s)

    def choose(self, **payload):
        return self.flow.advance(self.s.client_action,payload)

    def open_project(self, suite='report.semiannual.create'):
        if suite == 'report.baseline.create':
            self.s.runner.report_options.return_value['report_data']['baseline_submitted'] = False
        self.flow.start(suite)
        self.choose(client_names=['Client 2071'])
        return self.choose(project_names=['Project 1022'])

    def test_report_labels_use_deterministic_routing(self):
        for suite in ('report.baseline.create','report.semiannual.create','report.annual.draft','report.details.verify','report.upload.attachment'):
            title=self.s.chat.catalog.require(suite)['title']
            self.assertEqual(requested_report(self.s.chat.catalog,title),suite)
        self.assertIsNone(requested_report(self.s.chat.catalog,'do not create baseline'))

    def test_selected_scope_and_period_reach_auto_generated_execution(self):
        self.open_project()
        self.choose(message='technical')
        self.choose(project_names=['Technical — Apr 2027'])
        self.choose(message='Auto-generate values')
        args=self.s.runner.run_report.call_args.args
        self.assertEqual(args[:3],('report.semiannual.create','Client 2071','Project 1022'))
        self.assertEqual(args[4:6],(self.period,'browser-one'))
        self.assertIn('email',args[3])
        self.s.runner.create_project.assert_not_called()
        self.s.runner.create_named_client.assert_not_called()

    def test_report_picker_starts_one_report_browser_without_separate_auth_run(self):
        self.s.runner.has_saved_auth.side_effect=[False,True]
        self.flow.start('report.flow.full')
        self.s.sign_in.assert_not_called()
        self.s.runner.begin_report_session.assert_called_once_with("browser-one")
        self.assertEqual(self.s.client_action['phase'],'report-client')
        self.s.runner.create_named_client.assert_not_called()

    def test_workflow_asks_for_existing_client_then_project_before_running(self):
        reply=self.flow.start('report.flow.full')
        self.assertEqual(self.s.client_action['phase'],'report-client')
        self.s.runner.run_report.assert_not_called()
        self.choose(client_names=['Client 2071'])
        self.assertEqual(self.s.client_action['phase'],'report-project')
        self.choose(project_names=['Project 1022'])
        self.assertEqual(self.s.client_action['phase'],'report-details')
        with patch('qa_agent.report_flow.run_workflow',return_value={'runs':[],'failure':None,'labels':['Baseline completed.'],'resume':{}}) as run:
            self.choose(message='Auto-generate values')
            self.assertEqual(run.call_args.args[1:3],('Client 2071','Project 1022'))
        self.s.runner.create_named_client.assert_not_called()
        self.s.runner.create_project.assert_not_called()
        self.assertEqual(self.s.chat.catalog.require('report.flow.full')['title'],'Grants reporting workflow')

    def test_final_workflow_response_replaces_its_milestones_only_after_success(self):
        self.open_project('report.flow.full')
        labels = ['Baseline report completed and downloaded.',
                  'Semiannual technical report for Apr 2027 completed and downloaded.',
                  'Semiannual financial report for Apr 2027 completed and downloaded.',
                  'Annual report for Final Annual Report completed, submitted, and downloaded.']
        failed = {'runs': [], 'failure': {'detail': 'Download not ready.'},
                  'labels': labels[:1], 'resume': {'completed': ['baseline'], 'sections': {}}}
        passed = {'runs': [], 'failure': None, 'labels': labels, 'resume': {}}
        self.s.runner.progress_context = Progress('first-operation', ())
        with patch('qa_agent.report_flow.run_workflow', side_effect=[failed, passed]):
            first = self.choose(message='Auto-generate values')
            scope = first['report_workflow_id']
            self.assertNotIn('report_workflow_completed', first)
            self.assertEqual(self.s.runner.progress_context.snapshot()['report_workflow_id'], scope)
            self.s.runner.progress_context = Progress('retry-operation', ())
            final = self.choose(message='Retry failed step')
        self.assertTrue(final['report_workflow_completed'])
        self.assertEqual(final['report_workflow_id'], scope)
        self.assertEqual(self.s.runner.progress_context.snapshot()['report_workflow_id'], scope)
        self.assertEqual(final['reply'], 'Grants reporting workflow completed for Client 2071 → Project 1022.\n' + '\n'.join(labels))

    def test_missing_baseline_keeps_project_and_offers_prerequisite(self):
        self.s.runner.report_options.return_value['report_data']['baseline_submitted']=False
        result=self.open_project()
        self.assertIn('Complete baseline first',result['client_action']['options'])
        self.choose(message='Complete baseline first')
        self.assertEqual(self.s.client_action['suite_id'],'report.baseline.create')
        self.assertEqual(self.s.client_action['after_baseline'],'report.semiannual.create')
        self.assertEqual(self.s.client_action['project'],'Project 1022')

    def test_retry_resumes_failed_section_on_same_project(self):
        self.open_project()
        self.choose(message='Technical')
        self.choose(project_names=['Technical — Apr 2027'])
        self.s.chat.get_result.return_value={'outcome':'failed','report_data':{'active_step':'Certification','completed_steps':['Milestones','Network']}}
        self.choose(message='Auto-generate values')
        self.assertEqual(self.s.client_action['phase'],'report-retry')
        self.choose(message='Retry failed step')
        self.assertEqual(self.s.runner.run_report.call_args.args[1:3],('Client 2071','Project 1022'))
        self.assertEqual(self.s.runner.run_report.call_args.args[-1],['Milestones','Network'])
        self.s.runner.create_project.assert_not_called()
        self.s.runner.create_named_client.assert_not_called()

    def test_submission_after_selection_disables_the_baseline_instead_of_retrying(self):
        self.open_project('report.baseline.create')
        self.s.chat.get_result.return_value = {'outcome': 'blocked', 'stage': 'submitted'}
        self.s.runner.report_options.return_value['report_data']['baseline_submitted'] = True
        response = self.choose(message='Auto-generate values')
        self.assertEqual(self.s.client_action['phase'], 'report-project')
        self.assertEqual(response['client_action']['projects'][0]['reason'], 'Baseline already submitted.')

    def test_reports_only_offer_auto_generate_and_reject_old_manual_forms(self):
        for suite in ('report.baseline.create', 'report.flow.full', 'report.upload.attachment'):
            response = self.open_project(suite)
            self.assertEqual(list(response['client_action']['options']), ['Auto-generate values', 'Cancel'])
            for old_choice in ('Enter my details', 'Choose my workbook'):
                response = self.choose(message=old_choice)
                self.assertNotIn('report_form', response)
                self.assertEqual(list(response['client_action']['options']), ['Auto-generate values', 'Cancel'])
            with self.assertRaisesRegex(ValueError, 'auto-generated'):
                submit_report_form(self.h, self.s, {'form_id': self.s.client_action['token'], 'name_title': 'Manual'})
        self.s.runner.run_report.assert_not_called()

    def test_cancel_closes_report_browser(self):
        self.open_project('report.baseline.create')
        self.choose(message='Cancel')
        self.s.runner.end_report_session.assert_called_once()
        self.assertIsNone(self.s.client_action)

    def test_new_report_from_sidebar_starts_with_all_clients_again(self):
        self.open_project('report.baseline.create')
        self.s.client_action['phase'] = 'report-done'
        response = request_report(self.h, self.s, {'message': 'Complete a baseline report'})
        self.assertEqual(self.s.runner.begin_report_session.call_count, 2)
        self.assertNotIn('client', self.s.client_action)
        self.assertNotIn('project', self.s.client_action)
        self.assertEqual(self.s.client_action['phase'], 'report-client')
        self.assertIn('clients', response['client_action'])
        self.assertNotIn('projects', response['client_action'])

    def test_submitted_baseline_project_remains_available_for_full_workflow(self):
        self.s.runner.list_projects.return_value['project_candidates'][0].update(baseline_submitted=True, can_edit=False)
        self.flow.start('report.flow.full')
        response = self.choose(client_names=['Client 2071'])
        self.assertEqual(response['client_action']['projects'][0]['reason'], '')
        self.choose(project_names=['Project 1022'])
        self.assertEqual(self.s.client_action['phase'], 'report-details')

    def test_expired_action_and_unknown_project_cannot_execute(self):
        self.open_project()
        self.s.client_action['expires']=time.monotonic()-1
        with self.assertRaises(ValueError): self.choose(message='Technical')
        self.s.runner.run_report.assert_not_called()
        self.s.client_action=None
        self.flow.start('report.baseline.create')
        self.choose(client_names=[{}])
        self.assertEqual(self.s.client_action['phase'],'report-client')

    def test_existing_attachment_is_preserved(self):
        self.s.runner.report_options.return_value['report_data']['has_attachment']=True
        response=self.open_project('report.upload.attachment')
        self.assertIn('already has',response['reply'])
        self.s.runner.run_report.assert_not_called()

    def test_fields_and_resume_values_are_validated_before_run(self):
        fields=generated_report_fields()
        self.assertEqual(validated_report_fields(fields)['email'],'report@example.com')
        fields['email']='report@example.test'
        with self.assertRaises(ValueError): validated_report_fields(fields)
        runner=MagicMock()
        runner._client_name.side_effect=lambda value,*args:value
        with self.assertRaises(ValueError): run_report(runner,'report.baseline.create','Client','Project',generated_report_fields(),None,'browser',[{}])
        runner._run.assert_not_called()

if __name__=='__main__':unittest.main()
