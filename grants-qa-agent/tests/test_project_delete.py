import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from qa_agent.catalog import Catalog, PROJECT_DELETE_ID
from qa_agent.results import read_report
from qa_agent.runner import Runner
from qa_agent.web import Handler, WebApp, make_server


class ProjectDeletionTests(unittest.TestCase):
    def setUp(self):
        self.handler = Handler.__new__(Handler)
        self.session = MagicMock()
        self.session.browser_id = 'browser'
        self.session.client_action = None
        self.session.client_choice = None
        self.session.runner.environment.return_value = {'GRANTS_EMAIL': 'owner@example.com'}
        self.session.runner._origin.return_value = 'https://qa.example.test'
        self.session.runner.list_selectable_clients.return_value = {'outcome': 'passed', 'client_candidates': [
            {'name': 'Client A'}, {'name': 'Client B'}]}
        self.session.runner.list_projects.return_value = {'outcome': 'passed', 'project_candidates': [
            {'name': 'Target', 'can_edit': False, 'baseline_submitted': True, 'can_delete': True},
            {'name': 'Locked', 'can_edit': True, 'can_delete': False},
            {'name': 'Other', 'can_edit': True, 'can_delete': True}]}
        self.session.runner.delete_project.return_value = 'deleted-run'
        self.session.chat.command.return_value = 'Deleted the selected project.'

    def request(self, message='', **payload):
        if self.session.client_action and 'action_token' not in payload:
            payload['action_token'] = self.session.client_action['token']
        return self.handler._client_request(self.session, message, **payload)

    def start(self):
        return self.handler._client_request(self.session, '/run ' + PROJECT_DELETE_ID)

    def select_project(self):
        self.start()
        self.request(client_names=['Client A'])
        return self.request(project_names=['Target'])

    def test_action_selects_client_then_project_and_waits_for_confirmation(self):
        self.assertIn(PROJECT_DELETE_ID, {item['id'] for item in Catalog().list_checks()})
        response = self.start()
        self.assertIn('clients', response['client_action'])
        self.assertNotIn('projects', response['client_action'])
        self.assertFalse(response['client_action']['multiple'])
        response = self.request(client_names=['Client A'])
        self.session.runner.list_projects.assert_called_once_with('Client A', 'browser')
        self.assertEqual(self.session.client_action['phase'], 'project-select')
        self.assertEqual(next(p for p in response['client_action']['projects'] if p['name']=='Target')['reason'], '')
        response = self.request(project_names=['Target'])
        self.assertIn('Target', response['reply'])
        self.assertIn('Client A', response['reply'])
        self.assertEqual(response['client_action']['options'], ('Confirm deletion', 'Cancel'))
        self.session.runner.delete_project.assert_not_called()
        response = self.request('Confirm deletion', client_names=['Client B'], project_names=['Other'])
        self.session.runner.delete_project.assert_called_once_with('Client A', 'Target', 'browser')
        self.assertTrue(response['client_action_resolved'])
        self.assertIsNone(self.session.client_action)

    def test_cancel_at_any_step_never_deletes(self):
        for phase in ('select', 'project-select', 'project-delete-confirm'):
            with self.subTest(phase=phase):
                self.start()
                if phase != 'select': self.request(client_names=['Client A'])
                if phase == 'project-delete-confirm': self.request(project_names=['Target'])
                response = self.request('Cancel')
                self.assertEqual(response['reply'], 'Project deletion canceled.')
                self.assertIsNone(self.session.client_action)
        self.session.runner.delete_project.assert_not_called()

    def test_wrong_project_multiple_projects_and_disabled_delete_cannot_be_selected(self):
        for names in (['Missing'], ['Locked'], ['Target', 'Other'], [{}]):
            self.start(); self.request(client_names=['Client A'])
            self.request(project_names=names)
            self.assertEqual(self.session.client_action['phase'], 'project-select')
        self.session.runner.delete_project.assert_not_called()
        duplicates=Handler._project_options([{'name':'Same','can_delete':True},{'name':'Same','can_delete':True}], 'project-delete')
        self.assertTrue(duplicates[0]['reason'])

    def test_stale_confirmation_and_replay_cannot_delete(self):
        self.select_project()
        token = self.session.client_action['token']
        self.start()
        with self.assertRaises(ValueError): self.request('Confirm deletion', action_token=token)
        self.session.runner.delete_project.assert_not_called()
        self.request(client_names=['Client A']); self.request(project_names=['Target'])
        token = self.session.client_action['token']
        self.request('Confirm deletion')
        with self.assertRaises(ValueError): self.request('Confirm deletion', action_token=token)
        self.session.runner.delete_project.assert_called_once()

    def test_account_change_and_expired_confirmation_cannot_delete(self):
        self.select_project()
        self.session.client_action['account'] = ('https://qa.example.test', 'different@example.com')
        with self.assertRaises(ValueError): self.request('Confirm deletion')
        self.select_project()
        self.session.client_action['expires'] = time.monotonic()-1
        with self.assertRaises(ValueError): self.request('Confirm deletion')
        self.session.runner.delete_project.assert_not_called()

    def test_natural_requests_open_the_project_picker_without_running_a_test(self):
        for message in ('Delete a project', 'Delete project', 'Can you delete a project?', 'Remove a project'):
            self.session.client_action = None
            response = self.handler._client_request(self.session, message)
            self.assertIn('clients', response['client_action'])
            self.assertEqual(self.session.client_action['kind'], 'project-delete')
        self.session.client_action = None
        self.assertIsNone(self.handler._client_request(self.session, 'Do not delete a project'))
        self.session.runner.delete_project.assert_not_called()

    def test_runner_requires_picker_and_records_the_exact_confirmed_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            runner=Runner(Catalog(),{},Path(folder))
            with self.assertRaisesRegex(ValueError, 'confirm deletion'):
                runner.run_suite(PROJECT_DELETE_ID)
            with patch.object(runner, '_execute', return_value={'outcome':'passed','stage':'complete','detail':'Deleted.'}) as execute:
                run=runner.delete_project('Client A','Target','browser')
            self.assertEqual(execute.call_args.args[-1], {'client':'Client A','name':'Target','delete_confirmed':'true'})
            result=runner.get_run_result(run)
            self.assertEqual((result['client_name'],result['project_name'],result['browser_id']),('Client A','Target','browser'))
            self.assertTrue(result['private'])

    def test_unavailable_delete_is_a_clear_blocked_result(self):
        with tempfile.TemporaryDirectory() as folder:
            report=Path(folder)/'testng-results.xml'
            report.write_text('<testng-results><class name="tests.ProjectTest"><test-method name="deleteSelectedProject" status="FAIL">'
                              '<exception class="java.lang.IllegalStateException"><message>QA_PROJECT_DELETE_UNAVAILABLE</message></exception>'
                              '</test-method></class></testng-results>')
            result=read_report(report,Catalog().require(PROJECT_DELETE_ID),1)
            self.assertEqual(result['stage'],'project')
            self.assertEqual(result['outcome'],'blocked')
            self.assertIn('not deleted',result['detail'])


@unittest.skipUnless(os.getenv('QA_WEB_INTEGRATION')=='1', 'optional Chrome UI integration')
class ProjectDeletionBrowserTests(unittest.TestCase):
    def test_select_cancel_and_confirm_only_delete_the_last_selected_scope(self):
        import threading
        from playwright.sync_api import sync_playwright, expect
        with tempfile.TemporaryDirectory() as folder:
            app=WebApp(Catalog(),Runner(Catalog(),{'GRANTS_URL':'https://qa.example.test',
                'GRANTS_EMAIL':'fixture@example.com','GRANTS_PASSWORD':'fixture-password'},Path(folder)))
            deleted=[]
            def execute(runner,suite,selector,target,sample_target=None,client_fields=None,project_fields=None,report_fields=None):
                if suite['id']=='auth.setup': return {'outcome':'passed','stage':'complete','detail':'Signed in.'}
                if suite['id']=='client.list.selectable': data=[{'name':'Client A'},{'name':'Client B'}]
                elif suite['id']=='project.list.selectable':
                    data=([{'name':'Target','can_delete':True,'baseline_submitted':True,'can_edit':False},
                           {'name':'Locked','can_delete':False}] if project_fields['client']=='Client A'
                          else [{'name':'Project B','can_delete':True}])
                elif suite['id']==PROJECT_DELETE_ID:
                    deleted.append((project_fields['client'],project_fields['name']))
                    self.assertEqual(project_fields['delete_confirmed'],'true')
                    return {'outcome':'passed','stage':'complete','detail':'Deleted Project B from Client B.'}
                else: raise AssertionError('Unexpected action: '+suite['id'])
                (target/'run-data.json').write_text(json.dumps(data))
                return {'outcome':'passed','stage':'complete','detail':'Loaded choices.'}
            with patch.object(Runner,'_execute',autospec=True,side_effect=execute):
                server=make_server(0,app=app,env={})
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(channel='chrome',headless=True)
                        page=browser.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        origin=f'http://127.0.0.1:{server.server_port}'
                        page.goto(origin)
                        page.locator('#auth-button').click();page.locator('#use-default').click()
                        expect(page.locator('#auth-status')).to_have_text('Configured')
                        page.locator('details[data-area="Projects"] > summary').click()
                        action=page.get_by_role('button',name='Delete a project',exact=True)
                        action.click()
                        page.get_by_role('radio',name='Client A',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        expect(page.locator('input[type=radio][value="Locked"]')).to_be_disabled()
                        page.get_by_role('radio',name='Target',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        expect(page.get_by_text('Delete Target from Client A?',exact=False)).to_be_visible()
                        self.assertEqual(deleted,[])
                        session=next(iter(app.sessions.values()));stale=session.client_action['token']
                        page.get_by_role('button',name='Cancel',exact=True).last.click()
                        self.assertEqual(deleted,[])
                        action.click()
                        page.get_by_role('radio',name='Client B',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        page.get_by_role('radio',name='Project B',exact=True).check()
                        page.get_by_role('button',name='Continue',exact=True).last.click()
                        expect(page.get_by_text('Delete Project B from Client B?',exact=False)).to_be_visible()
                        response=page.request.post(origin+'/api/chat',headers={'Origin':origin,
                            'X-Grants-Session':page.evaluate('windowSession')},data={
                            'message':'Confirm deletion','client_action':stale})
                        self.assertEqual(response.status,400)
                        self.assertEqual(deleted,[])
                        page.get_by_role('button',name='Confirm deletion',exact=True).click()
                        expect(page.locator('.message.agent .message-text').filter(has_text='Deleted Project B from Client B.')).to_be_visible()
                        self.assertEqual(deleted,[('Client B','Project B')])
                        self.assertEqual(errors,[])
                        browser.close()
                finally:
                    for session in app.sessions.values():session.sign_out()
                    server.shutdown();server.server_close()


@unittest.skipUnless(os.getenv('QA_PROJECT_DELETE_INTEGRATION')=='1', 'optional Maven/browser deletion integration')
class ProjectDeletionJavaTests(unittest.TestCase):
    def test_exact_project_scope_rechecks_and_persistence(self):
        import html
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from urllib.parse import parse_qs, urlsplit
        state={}
        class GrantsFixture(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def html(self,body):
                self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(body.encode())
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length',0)))
                self.send_response(303);self.send_header('Location','/dashboard/');self.send_header('Set-Cookie','session=fixture; Path=/');self.end_headers()
            def do_GET(self):
                path=urlsplit(self.path).path
                if path.startswith('/login'):
                    return self.html('<form method="post"><input id="email"><input id="password" type="password"><button type="submit">Sign in</button></form>')
                if path.startswith('/dashboard'):
                    return self.html('<button onclick="location.href=\'/clients\'">Clients</button>')
                if path=='/clients':
                    return self.html('<h1>Manage Clients</h1>'+''.join(f'<div class="group relative"><h3 onclick="location.href=\'/projects/{key}\'">Client {key}</h3></div>' for key in ('A','B')))
                if path.startswith('/projects/'):
                    client=path.rsplit('/',1)[1]
                    rows=''
                    for name in state['projects'][client]:
                        click=html.escape('selected='+json.dumps(name)+';document.querySelector("#confirm").hidden=false',quote=True)
                        disabled='disabled' if state['disabled'] else ''
                        rows+=f'<tr data-name="{html.escape(name)}"><td><span title="{html.escape(name)}">{html.escape(name)}</span></td><td><button title="Delete Project" {disabled} onclick="{click}">Delete Project</button></td></tr>'
                    body='<table><tbody>'+rows+'</tbody></table>' if rows else '<p>No Projects V2 found for this client.</p>'
                    return self.html(body+'''<div role="dialog" id="confirm" hidden><p>Delete project?</p>
                        <button onclick="removeProject()">Delete</button></div><script>
                        let selected;
                        async function removeProject(){
                            const response=await fetch('/delete?client=CLIENT&name='+encodeURIComponent(selected),{method:'DELETE'});
                            if(response.ok){document.querySelectorAll('tbody tr').forEach(row=>{if(row.dataset.name===selected)row.remove();});document.querySelector('#confirm').hidden=true;}
                        }</script>'''.replace('CLIENT',client))
                self.send_error(404)
            def do_DELETE(self):
                query=parse_qs(urlsplit(self.path).query);client=query['client'][0];name=query['name'][0]
                state['deleted'].append((client,name))
                if state['persist']:state['projects'][client].remove(name)
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b'{}')
        server=ThreadingHTTPServer(('127.0.0.1',0),GrantsFixture)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as folder:
                env=dict(os.environ,GRANTS_URL=f'http://127.0.0.1:{server.server_port}',
                         GRANTS_EMAIL='fixture@example.com',GRANTS_PASSWORD='Fixture123!',GRANTS_MAVEN_OFFLINE='true',
                         GRANTS_REPO=str(Path(__file__).resolve().parents[2]/'Grants-Automation-agent'))
                env.pop('QA_RUNNER_ENV_FILE',None)
                for case in ('success','disabled','ambiguous','not-persisted','unconfirmed'):
                    with self.subTest(case=case):
                        state.clear();state.update(projects={'A':['Target','Target extra'],'B':['Target']},
                            disabled=case=='disabled',persist=case!='not-persisted',deleted=[])
                        if case=='ambiguous':state['projects']['A'].append('Target')
                        runner=Runner(Catalog(),env,Path(folder)/case)
                        if case=='unconfirmed':
                            run=runner._run(runner.catalog.require(PROJECT_DELETE_ID),browser_id='browser',
                                            project_fields={'client':'Client A','name':'Target'})
                        else:run=runner.delete_project('Client A','Target','browser')
                        result=runner.get_run_result(run)
                        if case=='success':
                            self.assertEqual(result['outcome'],'passed',result)
                            self.assertEqual(state['projects']['A'],['Target extra'])
                            self.assertEqual(state['deleted'],[('A','Target')])
                        elif case=='not-persisted':
                            self.assertNotEqual(result['outcome'],'passed',result)
                            self.assertIn('Target',state['projects']['A'])
                        else:
                            self.assertEqual(result['outcome'],'blocked',result)
                            self.assertEqual(state['deleted'],[])
                        self.assertEqual(state['projects']['B'],['Target'])
                        self.assertIn('Target extra',state['projects']['A'])
        finally:
            server.shutdown();server.server_close()
