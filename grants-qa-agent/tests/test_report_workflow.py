import unittest
from unittest.mock import MagicMock
from qa_agent.catalog import Catalog
from qa_agent.report_workflow import run_workflow
from qa_agent.progress import Progress

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.runner=MagicMock()
        self.runner.catalog=Catalog()
        self.runner.progress_context=Progress('operation-123',('https://qa.example.test','owner@example.com'))
        self.results={};self.calls=[];self.fail=None
        self.options={'baseline_submitted':True,'technical':[{'type':'Technical','year':'2027','period':'Apr 2027'}],
            'financial':[{'type':'Financial','year':'2027','period':'Apr 2027'}],
            'annual':[{'type':'Annual','year':'','period':'Final Annual Report','submitted':False}]}
        def execute(suite,client,project,fields,period,browser,saved,**kwargs):
            key=(suite,(period or {}).get('type'))
            self.calls.append((suite,client,project,saved))
            rid='run'+str(len(self.results))
            self.results[rid]={'run_id':rid,'outcome':'failed' if key==self.fail else 'passed',
                               'report_data':{'completed_steps':['Milestones']}}
            return rid
        self.runner.run_report.side_effect=execute
        def annual(suite,**kwargs):
            scope=kwargs['report_fields'];self.calls.append((suite['id'],scope['client'],scope['project'],[]))
            rid='run'+str(len(self.results));self.results[rid]={'run_id':rid,'outcome':'passed'};return rid
        self.runner._run.side_effect=annual
        self.runner.get_run_result.side_effect=lambda rid:self.results[rid]

    def test_all_reports_use_selected_scope_and_never_create_records(self):
        result=run_workflow(self.runner,'Client 2071','Project 1022',{},'browser',options=self.options)
        self.assertIsNone(result['failure'])
        self.assertEqual(len(self.calls),5)
        self.assertTrue(all(c[1:3]==('Client 2071','Project 1022') for c in self.calls))
        self.runner.create_project.assert_not_called();self.runner.create_named_client.assert_not_called()
        messages=self.runner.progress_context.snapshot()['events']
        milestones=[e['message'] for e in messages if e['kind']=='milestone']
        self.assertEqual(len(milestones),4)
        self.assertIn('Apr 2027',milestones[1]);self.assertIn('submitted',milestones[-1])

    def test_retry_skips_passed_reports_and_resumes_failed_section(self):
        self.fail=('report.semiannual.create','Technical')
        first=run_workflow(self.runner,'Client 2071','Project 1022',{},'browser',options=self.options)
        self.assertEqual(first['failure']['outcome'],'failed')
        self.assertEqual(first['resume']['completed'],['baseline'])
        self.assertEqual(len([e for e in self.runner.progress_context.snapshot()['events'] if e['kind']=='milestone']),1)
        self.calls.clear();self.fail=None
        second=run_workflow(self.runner,'Client 2071','Project 1022',{},'browser',first['resume'],self.options)
        self.assertIsNone(second['failure'])
        self.assertEqual(self.calls[0],('report.semiannual.create','Client 2071','Project 1022',['Milestones']))
        self.assertFalse(any(c[0]=='report.baseline.create' for c in self.calls))

    def test_submitted_annual_is_downloaded_without_refilling_draft(self):
        self.options['annual'][0]['submitted']=True
        run_workflow(self.runner,'Client 2071','Project 1022',{},'browser',options=self.options)
        self.assertFalse(any(c[0]=='report.annual.draft' for c in self.calls))
        self.assertEqual(self.calls[-1][0],'report.annual.submit.selected')

if __name__=='__main__':unittest.main()
