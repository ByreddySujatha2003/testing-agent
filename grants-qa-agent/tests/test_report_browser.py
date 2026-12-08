"""Optional real Java/browser integration against a local, non-mutating Grants fixture.

QA_REPORT_INTEGRATION=1 python -m unittest discover -s tests -p test_report_browser.py -v
"""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from qa_agent.catalog import Catalog
from qa_agent.report_browser import ReportBrowserSession
from qa_agent.report_runs import generated_report_fields
from qa_agent.report_workflow import run_workflow
from qa_agent.runner import Runner
from qa_agent.web import BrowserSession
from unittest.mock import MagicMock


class BrowserLifetimeTests(unittest.TestCase):
    def test_account_expiry_closes_its_reporting_browser(self):
        session = MagicMock()
        session.recovery = None
        BrowserSession.expire_auth(session)
        session.runner.end_report_session.assert_called_once()

    def test_a_closed_browser_never_opens_a_replacement_on_retry(self):
        runner = MagicMock()
        browser = ReportBrowserSession(runner, 'browser')
        browser.close()
        browser.execute({}, Path('/unused'))
        runner._blocked.assert_called_once()
        self.assertIsNone(browser.process)


@unittest.skipUnless(os.getenv('QA_REPORT_INTEGRATION') == '1', 'optional Maven/browser integration')
class ReportingBrowserIntegration(unittest.TestCase):
    def test_selections_all_reports_failure_and_retry_share_one_login_and_browser(self):
        state = {'logins': 0, 'tokens': set(), 'timezones': set(), 'downloads': 0, 'fail': False}
        common = """<script>
        if (!sessionStorage.flow) sessionStorage.flow = crypto.randomUUID();
        fetch('/seen?token=' + sessionStorage.flow + '&timezone=' + Intl.DateTimeFormat().resolvedOptions().timeZone);
        </script>"""
        class Fixture(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def html(self, body):
                self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers()
                self.wfile.write((body + common).encode())

            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length', 0)))
                state['logins'] += 1
                self.send_response(303); self.send_header('Location', '/dashboard/'); self.send_header('Set-Cookie', 'session=fixture; Path=/'); self.end_headers()

            def do_GET(self):
                route = urlsplit(self.path)
                if route.path == '/seen':
                    state['tokens'].add(parse_qs(route.query)['token'][0]); state['timezones'].add(parse_qs(route.query)['timezone'][0]); self.send_response(204); self.end_headers(); return
                if route.path.startswith('/login'):
                    return self.html('<form method="post"><input id="email"><input id="password" type="password"><button type="submit">Sign in</button></form>')
                if 'session=fixture' not in self.headers.get('Cookie', ''):
                    self.send_response(303); self.send_header('Location', '/login'); self.end_headers(); return
                if route.path.startswith('/dashboard'):
                    return self.html('<button onclick="location.href=\'/clients\'">Clients</button>')
                if route.path == '/clients':
                    return self.html('<h1>Manage Clients</h1><div class="group relative"><h3 onclick="location.href=\'/projects\'">Client 207</h3><p>1 project</p></div>')
                if route.path == '/projects':
                    return self.html('<table><tbody><tr><td><span title="Project 1022">Project 1022</span></td><td><button title="Cannot edit project - baseline has been submitted" disabled>Edit</button><button title="Manage Reports" onclick="location.href=\'/reports\'">Reports</button></td></tr></tbody></table>')
                if route.path == '/download':
                    state['downloads'] += 1
                    self.send_response(200); self.send_header('Content-Disposition', 'attachment; filename="report.pdf"'); self.end_headers(); self.wfile.write(b'%PDF-1.4 fixture report'); return
                if route.path == '/reports':
                    if state['fail']:
                        return self.html('<h1>Report page unavailable</h1>')
                    body = '<h1>Baseline Report</h1><button>View Baseline Report</button><button onclick="location.href=\'/download\'">Download Baseline Report</button>'
                    for title, label in [('Semi-Annual Technical Performance Reports', 'Apr 2027'), ('Semi-Annual Financial Reports', 'Apr 2027'), ('Annual Report', 'Final Annual Report')]:
                        body += f'<div class="rounded-2xl"><span>{title}</span><button>2027</button><table><tbody><tr><td>{label}</td><td>Submitted</td><td><button onclick="location.href=\'/download\'">Download</button></td></tr></tbody></table></div>'
                    return self.html(body)
                self.send_response(404); self.end_headers()

        server = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        runner = None
        try:
            with tempfile.TemporaryDirectory() as folder:
                env = dict(os.environ, GRANTS_URL=f'http://127.0.0.1:{server.server_port}',
                    GRANTS_EMAIL='fixture@example.com', GRANTS_PASSWORD='Fixture123!',
                    GRANTS_REPO=str(Path(__file__).resolve().parents[2] / 'Grants-Automation-agent'),
                    GRANTS_MAVEN_OFFLINE='true', QA_REPORT_HEADLESS='true')
                env.pop('QA_RUNNER_ENV_FILE', None)
                runner = Runner(Catalog(), env, Path(folder))
                runner.begin_report_session('test-browser')
                first = runner.list_selectable_clients('test-browser')
                self.assertEqual(first['outcome'], 'passed', first)
                worker = runner.report_session.process
                projects = runner.list_projects('Client 207', 'test-browser')
                self.assertTrue(projects['project_candidates'][0]['baseline_submitted'])
                options = runner.report_options('Client 207', 'Project 1022', 'test-browser')
                self.assertEqual(options['outcome'], 'passed', options)
                result = run_workflow(runner, 'Client 207', 'Project 1022', generated_report_fields(), 'test-browser', options=options['report_data'])
                self.assertIsNone(result['failure'], result['failure'])
                ids = {first['report_browser_id'], projects['report_browser_id'], options['report_browser_id']}
                for run in result['runs']:
                    outcome = runner.get_run_result(run)
                    ids.add(outcome['report_browser_id'])
                    self.assertEqual(outcome['outcome'], 'passed', outcome)
                    self.assertTrue(list((Path(folder) / 'runs' / run / 'downloads').glob('*')))
                self.assertEqual(len(ids), 1)
                self.assertEqual(state['downloads'], 4)
                # A new action refreshes choices in the same browser and login.
                runner.begin_report_session('test-browser')
                refreshed = runner.list_selectable_clients('test-browser')
                self.assertEqual(refreshed['outcome'], 'passed', refreshed)
                self.assertIn(refreshed['report_browser_id'], ids)
                self.assertIs(runner.report_session.process, worker)
                # A real failed selection command leaves the same browser available for retry.
                state['fail'] = True
                failed = runner.report_options('Client 207', 'Project 1022', 'test-browser')
                self.assertNotEqual(failed['outcome'], 'passed')
                state['fail'] = False
                retried = runner.report_options('Client 207', 'Project 1022', 'test-browser')
                self.assertEqual(retried['outcome'], 'passed', retried)
                self.assertIs(runner.report_session.process, worker)
                self.assertEqual(state['logins'], 1)
                self.assertEqual(len(state['tokens']), 1)
                self.assertEqual(state['timezones'], {'UTC'})
                runner.end_report_session()
                self.assertIsNotNone(worker.poll())
        finally:
            if runner: runner.end_report_session()
            server.shutdown(); server.server_close()


if __name__ == '__main__':
    unittest.main()
