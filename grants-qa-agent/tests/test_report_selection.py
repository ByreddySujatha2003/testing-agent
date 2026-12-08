import time
import unittest
from unittest.mock import MagicMock
from qa_agent.catalog import Catalog
from qa_agent.report_flow import ReportFlow, request_report
from qa_agent.web import Handler

class SubmittedReportChoiceTests(unittest.TestCase):
    def setUp(self):
        self.s=MagicMock();self.s.browser_id='browser';self.s.client_action=None
        self.s.chat.catalog=Catalog()
        self.s.runner.environment.return_value={'GRANTS_EMAIL':'owner@example.com'}
        self.s.runner._origin.return_value='https://qa.example.test'
        self.s.runner.list_selectable_clients.return_value={'outcome':'passed','client_candidates':[{'name':'Client'}]}
        self.s.runner.list_projects.return_value={'outcome':'passed','project_candidates':[{'name':'Project','baseline_submitted':True}]}
        self.flow=ReportFlow(Handler.__new__(Handler),self.s)
        self.technical={'type':'Technical','year':'2027','period':'Apr 2027','submitted':True}
        self.financial={'type':'Financial','year':'2027','period':'Apr 2027','submitted':True}
        self.annual={'type':'Annual','year':'','period':'Final Annual Report','submitted':True}
        self.status={'baseline_submitted':True,'technical':[self.technical],'financial':[self.financial],'annual':[self.annual]}
        self.s.runner.report_options.return_value={'outcome':'passed','report_data':self.status}

    def choose(self,**payload):return self.flow.advance(self.s.client_action,payload)
    def projects(self,suite):
        self.flow.start(suite)
        return self.choose(client_names=['Client'])

    def test_baseline_submitted_projects_are_visible_disabled_and_cannot_be_forged(self):
        response=self.projects('report.baseline.create')
        self.assertEqual(response['client_action']['projects'],[{'name':'Project','reason':'Baseline already submitted.'}])
        self.choose(project_names=['Project'])
        self.s.runner.run_report.assert_not_called();self.s.runner.report_options.assert_not_called()
        self.assertEqual(self.s.runner.begin_report_session.call_count,1)

    def test_all_submitted_semiannual_or_annual_reports_disable_the_project(self):
        for suite,reason in [('report.semiannual.create','Semiannual technical and financial reports already submitted.'),('report.annual.draft','Annual report already submitted.')]:
            response=self.projects(suite)
            self.assertEqual(response['client_action']['projects'][0]['reason'],reason)
            self.choose(project_names=['Project'])
            self.s.runner.run_report.assert_not_called()

    def test_submitted_technical_and_financial_periods_are_disabled_independently(self):
        for kind in ['Technical','Financial']:
            with self.subTest(kind=kind):
                selected=self.technical if kind=='Technical' else self.financial
                self.status[kind.lower()]=[selected,dict(selected,period='Oct 2027',submitted=False)]
                response=self.projects('report.semiannual.create')
                self.assertEqual(response['client_action']['projects'][0]['reason'],'')
                self.choose(project_names=['Project']);self.choose(message=kind)
                response=self.choose(project_names=[kind+' — Apr 2027'])
                self.assertEqual(response['client_action']['projects'][0]['reason'],kind+' report already submitted.')
                self.s.runner.run_report.assert_not_called()
                self.choose(project_names=[kind+' — Oct 2027'])
                self.assertEqual(self.s.client_action['phase'],'report-details')

    def test_mixed_annual_periods_allow_only_unsubmitted_choices(self):
        self.status['annual']=[self.annual,dict(self.annual,period='Apr 2027',submitted=False)]
        response=self.projects('report.annual.draft')
        self.assertEqual(response['client_action']['projects'][0]['reason'],'')
        response=self.choose(project_names=['Project'])
        self.assertEqual(response['client_action']['projects'][0]['reason'],'Annual report already submitted.')
        self.choose(project_names=['Annual — Final Annual Report'])
        self.s.runner.run_report.assert_not_called()
        self.choose(project_names=['Annual — Apr 2027'])
        self.assertEqual(self.s.client_action['phase'],'report-details')

    def test_changed_status_after_project_selection_is_rechecked(self):
        self.s.runner.list_projects.return_value['project_candidates'][0]['baseline_submitted']=False
        self.projects('report.baseline.create')
        response=self.choose(project_names=['Project'])
        self.assertEqual(response['client_action']['projects'][0]['reason'],'Baseline already submitted.')
        self.s.runner.run_report.assert_not_called()

    def test_full_workflow_and_read_only_checks_keep_submitted_projects_available(self):
        for suite in ['report.flow.full','report.details.verify','report.upload.attachment']:
            response=self.projects(suite)
            self.assertEqual(response['client_action']['projects'][0]['reason'],'')

if __name__=='__main__':unittest.main()
