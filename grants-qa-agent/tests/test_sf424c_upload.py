"""Exercise real upload/replacement, server errors, and persistence in one browser.

QA_SESSION_INTEGRATION=1 python -m unittest discover -s tests -p test_sf424c_upload.py -v
"""
import base64
from email.parser import BytesParser
from email.policy import default
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zipfile import ZipFile

from qa_agent.catalog import Catalog
from qa_agent.report_runs import run_report
from qa_agent.runner import Runner


@unittest.skipUnless(os.getenv('QA_SESSION_INTEGRATION') == '1', 'optional persistent Chrome integration')
class SF424CIntegration(unittest.TestCase):
    def test_upload_replace_errors_and_reload_use_same_browser_without_download_or_delete(self):
        state = {'filename': None, 'content': None, 'mode': 'save', 'uploads': [], 'other_mutations': [], 'logins': 0}

        class Fixture(BaseHTTPRequestHandler):
            def log_message(self, *_): pass

            def json(self, status, value):
                self.send_response(status); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps(value).encode())

            def do_POST(self):
                data = self.rfile.read(int(self.headers.get('Content-Length', 0)))
                if self.path == '/auth/login':
                    state['logins'] += 1
                    self.send_response(200); self.send_header('Set-Cookie', 'fixture_auth=true; Path=/'); self.end_headers(); return
                if self.path != '/api/reports/v2/upload-sf424c/selected-project':
                    state['other_mutations'].append(self.path); self.json(404, {}); return
                message = BytesParser(policy=default).parsebytes(
                    ('Content-Type: ' + self.headers['Content-Type'] + '\r\n\r\n').encode() + data)
                files = list(message.iter_attachments())
                file = files[0]
                content = file.get_payload(decode=True)
                with ZipFile(io.BytesIO(content)) as workbook:
                    valid = b'Broadband Deployment' in workbook.read('xl/workbook.xml')
                state['uploads'].append((file.get_filename(), content, file.get_param('name', header='content-disposition')))
                if not valid or state['mode'] == 'reject':
                    self.json(400, {'success': False, 'message': "Sheet name should be 'Broadband Deployment'."}); return
                if state['mode'] == 'false-success':
                    self.json(200, {'success': False, 'detail': 'Storage rejected the file.'}); return
                if state['mode'] == 'save':
                    # A realistic upload takes longer than the previous five-second assertion.
                    if len(state['uploads']) == 1: time.sleep(6)
                    state.update(filename=file.get_filename(), content=content)
                self.json(201, {'success': True, 'data': {'file_name': file.get_filename()}})

            def do_DELETE(self):
                state['other_mutations'].append('DELETE ' + self.path); self.json(405, {})

            def do_GET(self):
                route = self.path.split('?')[0].rstrip('/')
                if route != '/login' and 'fixture_auth=true' not in self.headers.get('Cookie', ''):
                    self.send_response(302); self.send_header('Location', '/login'); self.end_headers(); return
                if route == '/login':
                    html = '''<form onsubmit="event.preventDefault();fetch('/auth/login',{method:'POST'}).then(()=>location.href='/dashboard/')">
                        <input id=email><input id=password type=password><button type=submit>Sign in</button></form>'''
                elif route == '/dashboard':
                    html = '<button onclick="location.href=\'/clients/\'">Clients</button>'
                elif route == '/clients':
                    html = '<h3 onclick="location.href=\'/projects/\'">Client 207</h3>'
                elif route == '/projects':
                    html = '''<table><tbody><tr><td><span title="Project 1022">Project 1022</span></td>
                        <td><button title="Manage Reports" onclick="location.href='/reports/'">Reports</button></td></tr></tbody></table>'''
                elif route == '/reports':
                    html = '''<h1>Baseline Report</h1><div id=attachment></div><input id=file type=file hidden>
                        <script>
                        function render(name) {
                            document.getElementById('attachment').replaceChildren();
                            if (name) {
                                const span=document.createElement('span'); span.textContent=name;
                                document.getElementById('attachment').append(span);
                            }
                            const button=document.createElement('button');button.textContent=name?'Replace':'Upload';
                            button.onclick=()=>document.getElementById('file').click();
                            document.getElementById('attachment').append(button);
                        }
                        document.getElementById('file').onchange=async e=>{
                            const form=new FormData();form.append('file',e.target.files[0]);
                            const response=await fetch('/api/reports/v2/upload-sf424c/selected-project',{method:'POST',body:form});
                            const data=await response.json();if(response.ok&&data.success)render(data.data.file_name);
                            e.target.value='';
                        };
                        render(INITIAL_FILENAME);
                        </script>'''.replace('INITIAL_FILENAME', json.dumps(state['filename']))
                else:
                    state['other_mutations'].append('GET ' + self.path); self.json(404, {}); return
                self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(html.encode())

        server = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        env = dict(os.environ, GRANTS_URL=f'http://127.0.0.1:{server.server_port}',
                   GRANTS_EMAIL='fixture@example.test', GRANTS_PASSWORD='SyntheticPassword123!',
                   GRANTS_REPO=str(Path(__file__).resolve().parents[2] / 'Grants-Automation-agent'),
                   GRANTS_MAVEN_OFFLINE='true')
        env.pop('QA_RUNNER_ENV_FILE', None)
        runner = Runner(Catalog(), env, Path(directory.name), headless=True, browser_id='window', persistent_browser=True)
        self.addCleanup(runner.close_browser_session)
        self.assertEqual(runner.get_run_result(runner.refresh_auth())['outcome'], 'passed')
        runner.begin_report_session('window')
        worker = runner.browser_session.process

        def run(fields=None):
            return runner.get_run_result(run_report(runner, 'report.upload.attachment', 'Client 207', 'Project 1022',
                                                    fields or {}, None, 'window'))

        uploaded = run()
        self.assertEqual(uploaded['outcome'], 'passed', uploaded)
        self.assertEqual(uploaded['report_data']['attachment_operation'], 'uploaded')
        self.assertEqual(state['filename'], 'sf424c-budget.xlsx')
        original = state['content']
        # Supplied bytes must reach the persistent worker, rather than being silently discarded.
        replaced = run({'upload_base64': base64.b64encode(original).decode()})
        self.assertEqual(replaced['outcome'], 'passed', replaced)
        self.assertEqual(replaced['report_data']['attachment_operation'], 'replaced')
        self.assertEqual(state['filename'], 'sf424c-upload.xlsx')
        self.assertEqual(state['content'], original)
        for mode, reason in (('reject', 'Broadband Deployment'), ('false-success', 'Storage rejected')):
            state['mode'] = mode
            rejected = run()
            self.assertEqual(rejected['outcome'], 'failed', rejected)
            self.assertEqual(rejected['stage'], 'upload', rejected)
            self.assertIn(reason, rejected['detail'])
            self.assertEqual(state['filename'], 'sf424c-upload.xlsx')
        state['mode'] = 'lost-after-save'
        lost = run()
        self.assertNotEqual(lost['outcome'], 'passed', lost)
        self.assertEqual(lost['stage'], 'upload', lost)
        self.assertIn('reloading', lost['detail'])
        state['mode'] = 'save'
        retry = run()
        self.assertEqual(retry['outcome'], 'passed', retry)
        self.assertEqual(state['filename'], 'sf424c-budget.xlsx')
        self.assertIs(runner.browser_session.process, worker)
        self.assertIsNone(worker.poll())
        self.assertEqual(state['logins'], 1)
        self.assertEqual(len(state['uploads']), 6)
        self.assertTrue(all(upload[2] == 'file' for upload in state['uploads']))
        self.assertEqual(state['other_mutations'], [])


if __name__ == '__main__': unittest.main()
