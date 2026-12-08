import time
import unittest
from unittest.mock import MagicMock
from qa_agent.catalog import Catalog
from qa_agent.report_browser import ReportBrowserSession
from qa_agent.report_flow import REPORT_ACTIONS, ReportFlow, request_report
from qa_agent.web import Handler


class ActionScopeTests(unittest.TestCase):
    def setUp(self):
        self.handler=Handler.__new__(Handler)
        self.session=MagicMock()
        self.session.browser_id='this-browser'
        self.session.client_choice={'old':'choice'}
        self.session.chat.catalog=Catalog()
        self.session.runner.environment.return_value={'GRANTS_EMAIL':'owner@example.com'}
        self.session.runner._origin.return_value='https://qa.example.test'
        self.session.runner.list_selectable_clients.return_value={'outcome':'passed','client_candidates':[
            {'name':'Client A'},{'name':'Client B'}]}
        self.session.runner.list_projects.return_value={'outcome':'passed','project_candidates':[
            {'name':'Project B','baseline_submitted':False}]}
        self.session.runner.report_options.return_value={'outcome':'passed','report_data':{'baseline_submitted':False}}
        self.old={
            'kind':'report','phase':'report-done','suite_id':'report.annual.draft',
            'token':'old-token','expires':time.monotonic()+600,
            'account':('https://qa.example.test','owner@example.com'),
            'client':'Client A','project':'Project A','projects':[{'name':'Project A','reason':''}],
            'clients':[{'name':'Client A','reason':''}], 'project_status':{'Project A':{'baseline_submitted':True}},
            'period':{'type':'Annual'},'periods':{'Old period':{}},'unavailable_periods':{'Old period'},
            'completed_steps':['Certification'],'workflow_resume':{'completed':['baseline']},
            'report_workflow_id':'old-workflow','fields':{'old':'values'},'after_baseline':'report.annual.draft',
        }
        self.session.client_action=self.old
        self.flow=ReportFlow(self.handler,self.session)

    def start(self, suite):
        return request_report(self.handler,self.session,{'message':'/run '+suite})

    def advance(self,**payload):
        return self.flow.advance(self.session.client_action,payload)

    def test_every_new_report_action_reloads_all_clients_from_any_prior_phase(self):
        for phase in ['report-client','report-project','report-action','report-baseline-needed',
                      'report-type','report-period','report-details','report-retry','report-done']:
            for suite in REPORT_ACTIONS:
                with self.subTest(phase=phase,suite=suite):
                    self.session.client_action=dict(self.old,phase=phase)
                    response=self.start(suite)
                    action=self.session.client_action
                    self.assertEqual(action['phase'],'report-client')
                    self.assertEqual(action['suite_id'],suite)
                    self.assertEqual([c['name'] for c in response['client_action']['clients']],['Client A','Client B'])
                    self.assertNotIn('projects',response['client_action'])
                    for stale in ['client','project','projects','project_status','period','periods','unavailable_periods',
                                  'completed_steps','workflow_resume','report_workflow_id','fields','after_baseline']:
                        self.assertNotIn(stale,action)
                    self.assertIsNone(self.session.client_choice)
        self.session.runner.list_projects.assert_not_called()
        self.session.runner.report_options.assert_not_called()
        self.session.runner.run_report.assert_not_called()

    def test_new_sidebar_action_is_not_blocked_by_an_expired_previous_action(self):
        self.old.update(expires=0,account=('old-origin','old-account'))
        response=self.start('report.baseline.create')
        self.assertIn('clients',response['client_action'])
        self.assertEqual(self.session.client_action['phase'],'report-client')

    def test_repeated_baseline_action_requires_new_client_and_project_answers(self):
        self.old['suite_id']='report.baseline.create'
        self.start('report.baseline.create')
        self.advance(project_names=['Project A'])
        self.assertEqual(self.session.client_action['phase'],'report-client')
        self.advance(client_names=['Client B'])
        self.assertEqual(self.session.runner.list_projects.call_args.args,('Client B','this-browser'))
        self.advance(project_names=['Project A'])
        self.assertEqual(self.session.client_action['phase'],'report-project')
        self.session.runner.run_report.assert_not_called()
        self.advance(project_names=['Project B'])
        self.assertEqual(self.session.client_action['client'],'Client B')
        self.assertEqual(self.session.client_action['project'],'Project B')
        self.assertEqual(self.session.client_action['phase'],'report-details')
        self.assertTrue(all(call.args[:2]==('Client B','Project B') for call in self.session.runner.report_options.call_args_list))
        self.session.runner.run_report.assert_not_called()

    def test_choose_another_project_restarts_client_and_project_selection(self):
        response=self.advance(message='Choose another project')
        self.assertIn('clients',response['client_action'])
        self.assertEqual(self.session.client_action['phase'],'report-client')
        self.assertEqual(self.session.client_action['suite_id'],'report.annual.draft')
        self.assertNotIn('project',self.session.client_action)

    def remaining_reports(self, **status):
        current={'baseline_submitted':True, **{kind:[{'type':kind.title(),'period':'Apr 2027',
                  'year':'2027','submitted':False}] for kind in ('technical','financial','annual')}}
        current.update(status)
        self.session.runner.report_options.return_value={'outcome':'passed','report_data':current}
        return self.advance(message='Choose another report',client_action=self.session.client_action['token'])

    def test_choose_another_report_keeps_project_and_clears_previous_report_state(self):
        response=self.remaining_reports()
        action=self.session.client_action
        self.assertEqual(action['phase'],'report-action')
        self.assertEqual((action['client'],action['project']),('Client A','Project A'))
        self.assertEqual(response['client_action']['options'],
                         ('Technical report','Financial report','Annual report','Choose another project','Cancel'))
        self.assertIn('Client A → Project A',response['reply'])
        self.assertNotIn('clients',response['client_action'])
        self.assertNotIn('projects',response['client_action'])
        for stale in ('period','periods','unavailable_periods','completed_steps','workflow_resume',
                      'report_workflow_id','fields','after_baseline','project_status'):
            self.assertNotIn(stale,action)
        self.assertNotEqual(action['token'],'old-token')
        self.session.runner.report_options.assert_called_once_with('Client A','Project A','this-browser')
        self.session.runner.list_selectable_clients.assert_not_called()
        self.session.runner.list_projects.assert_not_called()
        self.session.runner.begin_report_session.assert_not_called()

    def test_followup_technical_and_financial_go_straight_to_this_projects_periods(self):
        for kind in ('Technical','Financial','Annual'):
            with self.subTest(kind=kind):
                self.session.client_action=dict(self.old)
                self.remaining_reports()
                response=request_report(self.handler,self.session,{
                    'message':kind+' report','client_action':self.session.client_action['token']})
                self.assertEqual(self.session.client_action['phase'],'report-period')
                self.assertEqual(response['client_action']['projects'][0]['name'],kind+' — Apr 2027')
                self.advance(project_names=[kind+' — Apr 2027'])
                self.assertEqual(self.session.client_action['phase'],'report-details')
                self.session.runner.run_report.return_value='followup-run'
                self.session.chat.get_result.return_value={'outcome':'passed'}
                self.session.chat.command.return_value='Report completed.'
                self.advance(message='Auto-generate values')
                args=self.session.runner.run_report.call_args.args
                self.assertEqual(args[1:3],('Client A','Project A'))
                self.assertEqual(args[4]['type'],kind)
                self.assertEqual(args[-1],[])
                self.assertNotIn('old',args[3])
        self.session.runner.list_selectable_clients.assert_not_called()
        self.session.runner.list_projects.assert_not_called()

    def test_followup_menu_omits_submitted_types_and_updates_after_each_report(self):
        response=self.remaining_reports(technical=[{'submitted':True}],annual=[{'submitted':True}])
        self.assertEqual(response['client_action']['options'],('Financial report','Choose another project','Cancel'))
        response=self.remaining_reports(technical=[{'submitted':True}],financial=[{'submitted':True}],annual=[{'submitted':True}])
        self.assertIn('no remaining reports',response['reply'])
        self.assertEqual(response['client_action']['options'],('Choose another project','Cancel'))
        self.assertEqual(self.session.client_action['project'],'Project A')
        self.session.runner.run_report.assert_not_called()

    def test_remaining_periods_keep_a_type_available_until_all_are_submitted(self):
        response=self.remaining_reports(technical=[{'submitted':True},{'submitted':False}])
        self.assertIn('Technical report',response['client_action']['options'])

    def test_submitted_status_is_rechecked_when_a_followup_type_is_chosen(self):
        self.remaining_reports()
        self.session.runner.report_options.return_value['report_data']['technical']=[{'submitted':True}]
        response=self.advance(message='Technical report')
        self.assertNotIn('Technical report',response['client_action']['options'])
        self.assertIn('Financial report',response['client_action']['options'])
        self.assertIn('No remaining technical',response['reply'])
        self.assertEqual(self.session.client_action['project'],'Project A')
        self.session.runner.run_report.assert_not_called()

    def test_followup_status_failure_and_retry_keep_the_same_project(self):
        self.session.runner.report_options.return_value={'outcome':'blocked','detail':'Cannot load report status.'}
        response=self.advance(message='Choose another report')
        self.assertEqual(self.session.client_action['phase'],'report-menu-unavailable')
        self.assertNotIn('clients',response['client_action'])
        self.assertIn('Client A → Project A',response['reply'])
        self.remaining_reports()
        self.session.runner.report_options.return_value={'outcome':'blocked','detail':'Cannot load report status.'}
        self.advance(message='Technical report')
        self.assertEqual(self.session.client_action['phase'],'report-menu-unavailable')
        self.assertEqual(self.session.client_action['project'],'Project A')
        self.session.runner.list_selectable_clients.assert_not_called()

    def test_sidebar_selection_from_followup_menu_starts_fresh_and_rejects_old_buttons(self):
        self.remaining_reports()
        token=self.session.client_action['token']
        response=self.start('report.semiannual.create')
        self.assertIn('clients',response['client_action'])
        self.assertNotIn('project_continuation',self.session.client_action)
        self.assertNotIn('project',self.session.client_action)
        with self.assertRaisesRegex(ValueError,'latest report choices'):
            request_report(self.handler,self.session,{'message':'Technical report','client_action':token})
        self.session.runner.run_report.assert_not_called()

    def test_report_menu_answer_uses_the_client_and_project_just_explicitly_selected(self):
        request_report(self.handler,self.session,{'message':'Reports'})
        self.advance(client_names=['Client B']);self.advance(project_names=['Project B'])
        self.assertEqual(self.session.client_action['phase'],'report-action')
        token=self.session.client_action['token']
        response=request_report(self.handler,self.session,{'message':'Complete a baseline report','client_action':token})
        self.assertEqual(self.session.client_action['phase'],'report-details')
        self.assertEqual(self.session.client_action['client'],'Client B')
        self.assertEqual(self.session.client_action['project'],'Project B')
        self.session.runner.list_selectable_clients.assert_called_once()

    def test_stale_action_buttons_cannot_restore_previous_selections(self):
        self.start('report.baseline.create')
        with self.assertRaisesRegex(ValueError,'latest report choices'):
            request_report(self.handler,self.session,{'message':'Complete a baseline report','client_action':'old-token'})
        self.session.runner.run_report.assert_not_called()


class ReportBrowserReuseTests(unittest.TestCase):
    def test_reuse_requires_same_browser_and_unchanged_account_credentials(self):
        settings={'GRANTS_URL':'https://qa.example.test','GRANTS_EMAIL':'owner@example.com','GRANTS_PASSWORD':'selected-password'}
        browser=ReportBrowserSession(MagicMock(),'browser-one')
        browser.process=MagicMock();browser.process.poll.return_value=None
        browser._fingerprint=browser._credential_key(settings)
        try:
            self.assertTrue(browser.can_reuse('browser-one',settings))
            self.assertFalse(browser.can_reuse('browser-two',settings))
            for key in settings:
                self.assertFalse(browser.can_reuse('browser-one',settings|{key:'different'}))
            browser.process.poll.return_value=0
            self.assertFalse(browser.can_reuse('browser-one',settings))
            browser.process=None;browser.closed=True
            self.assertFalse(browser.can_reuse('browser-one',settings))
        finally:
            browser.process=None;browser.close()

# Optional UI regression uses simulated Grants data; no remote records are touched.
import json
import os
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch
from qa_agent.runner import Runner
from qa_agent.model_client import ModelClient
from qa_agent.web import WebApp, make_server

@unittest.skipUnless(os.getenv('QA_WEB_INTEGRATION')=='1','optional Chrome UI integration')
class ActionScopeBrowserTests(unittest.TestCase):
    def test_followup_keeps_project_but_sidebar_reasks_and_removes_old_forms(self):
        from playwright.sync_api import sync_playwright,expect
        with tempfile.TemporaryDirectory() as folder:
            app=WebApp(Catalog(),Runner(Catalog(),{
                'GRANTS_URL':'https://qa.example.test','GRANTS_EMAIL':'owner@example.com',
                'GRANTS_PASSWORD':'fixture-password'},Path(folder)),ModelClient({}))
            executions=[]
            statuses={project:{'baseline_submitted':False,**{kind:[{
                'type':kind.title(),'year':'2027','period':'Apr 2027','submitted':False}]
                for kind in ('technical','financial','annual')}} for project in ('Project A','Project B')}
            def execute(runner,suite,selector,target,*args):
                executions.append(suite['id'])
                if suite['id']=='auth.setup':
                    return {'outcome':'passed','stage':'complete','detail':'Signed in to Grants fixture.'}
                if suite['id']=='client.list.selectable':
                    data=[{'name':'Client A','can_rename':True,'can_delete':True,'project_count':1},
                          {'name':'Client B','can_rename':True,'can_delete':True,'project_count':1}]
                elif suite['id']=='project.list.selectable':
                    client=args[2]['client']
                    project='Project '+client[-1]
                    data=[{'name':project,'baseline_submitted':statuses[project]['baseline_submitted'],'can_edit':True}]
                elif suite['id']=='report.options.read':
                    data=statuses[args[3]['project']]
                elif suite['id'] in {'report.baseline.create','report.technical.create','report.financial.create','report.semiannual.create'}:
                    scope=args[3]
                    self.assertEqual((scope['client'],scope['project']),('Client A','Project A'))
                    if suite['id']=='report.baseline.create':
                        statuses['Project A']['baseline_submitted']=True
                    else:
                        self.assertEqual(scope['type'],'Technical')
                        self.assertEqual(scope['period'],'Apr 2027')
                        statuses['Project A']['technical'][0]['submitted']=True
                    data={'active_step':'Report downloaded','completed_steps':[]}
                else:raise AssertionError('Unexpected application action: '+suite['id'])
                (target/'run-data.json').write_text(json.dumps(data))
                return {'outcome':'passed','stage':'complete','detail':'Loaded fixture choices.'}
            with patch.object(Runner,'_execute',autospec=True,side_effect=execute):
                server=make_server(0,app=app,env={})
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(channel='chrome',headless=True)
                        page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                        page.goto(f'http://127.0.0.1:{server.server_port}')
                        expect(page.locator('#provider')).to_have_text('Gemma · Configured')
                        page.locator('#auth-button').click();page.locator('#use-default').click()
                        expect(page.locator('#auth-status')).to_have_text('Configured account')
                        page.locator('details[data-area="Reports"] > summary').click()
                        for kind in ('technical','financial'):
                            expect(page.get_by_role('button',name='Complete semiannual '+kind+' report',exact=True)).to_be_visible()
                        expect(page.get_by_role('button',name='Complete semiannual reports',exact=True)).to_have_count(0)
                        baseline=page.locator('button.suite').filter(has_text='Complete a baseline report')
                        baseline.click()
                        expect(page.get_by_role('radio',name='Client A',exact=True)).to_be_visible()
                        page.get_by_role('radio',name='Client A',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        expect(page.get_by_role('radio',name='Project A',exact=True)).to_be_visible()
                        page.get_by_role('radio',name='Project A',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        expect(page.get_by_role('button',name='Auto-generate values',exact=True)).to_be_visible()
                        session=next(iter(app.sessions.values()));browser_id=session.runner.report_session.id
                        page.get_by_role('button',name='Auto-generate values',exact=True).click()
                        page.get_by_role('button',name='Choose another report',exact=True).click()
                        for kind in ('Technical','Financial','Annual'):
                            expect(page.get_by_role('button',name=kind+' report',exact=True)).to_be_visible()
                        expect(page.get_by_role('button',name='Baseline report',exact=True)).to_have_count(0)
                        expect(page.get_by_role('radio',name='Client A',exact=True)).to_have_count(0)
                        self.assertEqual(executions.count('client.list.selectable'),1)
                        self.assertEqual(session.client_action['project'],'Project A')
                        self.assertEqual(session.runner.report_session.id,browser_id)
                        page.get_by_role('button',name='Technical report',exact=True).click()
                        expect(page.get_by_role('radio',name='Technical — Apr 2027',exact=True)).to_be_visible()
                        page.get_by_role('radio',name='Technical — Apr 2027',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        page.get_by_role('button',name='Auto-generate values',exact=True).click()
                        page.get_by_role('button',name='Choose another report',exact=True).click()
                        expect(page.get_by_role('button',name='Technical report',exact=True)).to_have_count(0)
                        for kind in ('Financial','Annual'):
                            expect(page.get_by_role('button',name=kind+' report',exact=True)).to_be_visible()
                        self.assertEqual(executions.count('client.list.selectable'),1)
                        baseline.click()
                        expect(page.get_by_role('radio',name='Client A',exact=True)).to_be_visible()
                        expect(page.get_by_role('radio',name='Client B',exact=True)).to_be_visible()
                        expect(page.get_by_role('radio',name='Project A',exact=True)).to_have_count(0)
                        self.assertNotIn('project',session.client_action)
                        self.assertEqual(session.runner.report_session.id,browser_id)
                        page.get_by_role('radio',name='Client B',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        expect(page.get_by_role('radio',name='Project B',exact=True)).to_be_visible()
                        expect(page.get_by_role('radio',name='Project A',exact=True)).to_have_count(0)
                        page.get_by_role('radio',name='Project B',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        expect(page.get_by_role('button',name='Auto-generate values',exact=True)).to_be_visible()
                        page.evaluate('''() => showClientForm(appendMessage('agent','Old editor'),'stale',{name:'Old client'},true)''')
                        expect(page.locator('.client-create-form')).to_have_count(1)
                        statuses['Project B']['baseline_submitted']=True
                        page.get_by_role('button',name='Complete semiannual financial report',exact=True).click()
                        expect(page.get_by_role('radio',name='Client A',exact=True)).to_be_visible()
                        expect(page.get_by_role('radio',name='Client B',exact=True)).to_be_visible()
                        expect(page.locator('.client-create-form')).to_have_count(0)
                        self.assertNotIn('client',session.client_action)
                        self.assertNotIn('project',session.client_action)
                        self.assertEqual(session.runner.report_session.id,browser_id)
                        page.get_by_role('radio',name='Client B',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        page.get_by_role('radio',name='Project B',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        expect(page.get_by_role('radio',name='Financial — Apr 2027',exact=True)).to_be_visible()
                        expect(page.get_by_role('radio',name='Technical — Apr 2027',exact=True)).to_have_count(0)
                        page.get_by_role('button',name='Complete semiannual technical report',exact=True).click()
                        expect(page.get_by_role('radio',name='Client B',exact=True)).to_be_visible()
                        self.assertNotIn('project',session.client_action)
                        page.get_by_role('radio',name='Client B',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        page.get_by_role('radio',name='Project B',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        expect(page.get_by_role('radio',name='Technical — Apr 2027',exact=True)).to_be_visible()
                        expect(page.get_by_role('radio',name='Financial — Apr 2027',exact=True)).to_have_count(0)
                        page.get_by_role('button',name='Cancel',exact=True).last.click()
                        expect(page.get_by_text('Report action canceled.',exact=True)).to_be_visible()
                        self.assertIsNone(session.runner.report_session)
                        self.assertEqual(executions.count('client.list.selectable'),4)
                        self.assertEqual(errors,[])
                        browser.close()
                finally:
                    for session in app.sessions.values():session.runner.end_report_session()
                    server.shutdown();server.server_close()


if __name__=='__main__':unittest.main()
