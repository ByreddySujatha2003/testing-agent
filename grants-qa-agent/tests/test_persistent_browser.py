"""Real Java/Chrome integration against a local Grants-shaped fixture."""
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from qa_agent.catalog import Catalog
from qa_agent.recovery import RecoveryRun
from qa_agent.runner import Runner, LIST_CLIENTS


@unittest.skipUnless(os.getenv('QA_SESSION_INTEGRATION') == '1', 'optional persistent Chrome integration')
class PersistentBrowserTests(unittest.TestCase):
    def test_modules_reuse_one_login_browser_and_preserve_window_isolation(self):
        logins = []
        class Fixture(BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                if self.path != '/auth/login':
                    self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers()
                    self.wfile.write(b'{"success":true,"message":"OTP sent"}');return
                logins.append(self.client_address)
                self.send_response(200)
                self.send_header('Set-Cookie', f'fixture_auth={len(logins)}; Path=/; SameSite=Lax')
                self.end_headers()
            def do_GET(self):
                route = self.path.split('?')[0].rstrip('/')
                auth = 'fixture_auth=' in self.headers.get('Cookie', '')
                if not route.startswith(('/login', '/forgot-password')) and not auth:
                    self.send_response(302);self.send_header('Location', '/login/');self.end_headers();return
                if route == '/login':
                    html = '''<form onsubmit="event.preventDefault();fetch('/auth/login',{method:'POST'}).then(()=>location.href='/dashboard/')">
                        <input id=email><input id=password type=password><button type=submit>Sign in</button></form><a href='/forgot-password/'>Forgot Password?</a>'''
                elif route == '/forgot-password':
                    html = """<form onsubmit="event.preventDefault();fetch('/auth/forgot-password/send-otp',{method:'POST'}).then(()=>location.href='/forgot-password/verify-otp/?email=fixture@example.test')">
                        <input id=email><button>Submit</button></form>"""
                elif route == '/forgot-password/verify-otp':
                    html = '<input id=password-reset-otp><button>Resend OTP</button>'
                elif route == '/dashboard':
                    html = '''<header id="main-header"><button title="Other control"></button><button title="Another control"></button><button onclick="document.getElementById('profile').hidden=false"></button></header>
                        <div id=profile hidden><button onclick="location.href='/password/'">Change Password</button><button onclick="document.cookie='fixture_auth=; Max-Age=0; Path=/';location.href='/login/'">Logout</button></div>
                        <button onclick="location.href='/clients/'">Clients</button>
                        <div><button id="fullscreen" title="Enter Full Screen" onclick="toggleFullscreen()">Full screen</button></div>
                        <script>async function toggleFullscreen(){try{document.fullscreenElement?await document.exitFullscreen():await document.documentElement.requestFullscreen()}catch(e){console.error(e)}}
                        document.addEventListener('fullscreenchange',()=>{document.getElementById('fullscreen').title=document.fullscreenElement?'Exit Full Screen':'Enter Full Screen'});
                        document.getElementById('main-header').append(document.getElementById('fullscreen'));</script>'''
                elif route == '/password':
                    html = '<input id=currentPassword><input id=newPassword><input id=confirmPassword><button>Update Password</button>'
                elif route == '/clients':
                    html = '<h1>Manage Clients</h1>' + ''.join(f'''<div class="group relative"><h3 onclick="location.href='/projects/?client={name}'">{name}</h3><p>1 project</p></div>''' for name in ('Alpha', 'Beta'))
                elif route == '/projects':
                    name = 'Beta Project' if 'Beta' in self.path else 'Alpha Project'
                    html = f'''<h1>Projects</h1><button onclick="document.getElementById('project-form').hidden=false">Create Project</button>
                        <form id="project-form" hidden onsubmit="event.preventDefault();document.getElementById('uei-error').hidden=false">
                        <input id="projectName"><input id="ueiNumber"><button>Save</button>
                        <p id="uei-error" hidden>UEI must be 12 uppercase alphanumeric characters</p></form><table><tbody><tr><td><span title="{name}">{name}</span></td><td>
                        <button title="Edit Project"></button><button title="Delete Project"></button>
                        <button title="Manage Reports" onclick="location.href='/reports/'">Reports</button></td></tr></tbody></table>'''
                elif route == '/reports':
                    html = '<h1>Baseline Report</h1>' + ''.join(f'''<div class=rounded-2xl><h2>{title}</h2><button>2026</button>
                        <table><tbody><tr><td>{period}</td><td>Pending</td></tr></tbody></table></div>''' for title, period in (
                        ('Semi-Annual Technical Performance Reports', 'April'), ('Semi-Annual Financial Reports', 'October'), ('Annual Report', 'Annual')))
                else: html = '<p>Unknown fixture route</p>'
                self.send_response(200);self.send_header('Content-Type', 'text/html');self.end_headers();self.wfile.write(html.encode())
        server = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        thread = threading.Thread(target=server.serve_forever, daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        directory = tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        env = dict(os.environ, GRANTS_URL=f'http://127.0.0.1:{server.server_port}', GRANTS_EMAIL='fixture@example.test',
                   GRANTS_PASSWORD='SyntheticPassword123!', GRANTS_TEST_CLIENT='test-client1', GRANTS_MAVEN_OFFLINE='true')
        runner = Runner(Catalog(), env, root / 'first', headless=True, browser_id='first', persistent_browser=True)
        second = Runner(Catalog(), env, root / 'second', headless=True, browser_id='second', persistent_browser=True)
        self.addCleanup(second.close_browser_session);self.addCleanup(runner.close_browser_session)
        def result(run_id):
            value = run_id if isinstance(run_id, dict) else runner.get_run_result(run_id)
            self.assertEqual(value['outcome'], 'passed', value)
            return value
        from qa_agent.workspace import stage_checkout
        def stage_with_probe(repo, workspace):
            stage_checkout(repo, workspace)
            (workspace / 'src/test/java/tests/SessionProbeTest.java').write_text(PROBE)
        patcher = patch('qa_agent.report_browser.stage_checkout', side_effect=stage_with_probe)
        patcher.start();self.addCleanup(patcher.stop)
        before = runner.get_run_result(runner._run(LIST_CLIENTS))
        self.assertEqual(before['stage'], 'authentication', before)
        result(runner.refresh_auth())
        worker = runner.browser_session
        pid, identity = worker.process.pid, worker.id
        # Full-screen works after a different tab has taken focus, then returns to normal.
        background_suite = {'id': 'session.background', 'class': 'tests.SessionProbeTest', 'method': 'background',
                            'invocations': 1, 'verifies': 'Background tab ready.', 'assertion': 'Tab setup failed.'}
        folder = root / 'background';folder.mkdir()
        self.assertEqual(worker.execute(background_suite, folder, action_env={})['outcome'], 'passed')
        result(runner.run_suite('dashboard.screen.full'))
        malformed = result(runner.run_suite('project.create.uei'))
        self.assertEqual(malformed['counts'], {'passed': 2, 'failed': 0, 'skipped': 0})
        first = result(runner.list_selectable_clients('first'))
        self.assertEqual([c['name'] for c in first['client_candidates']], ['Alpha', 'Beta'])
        result(runner.list_projects('Alpha', 'first'))
        runner.begin_report_session('first')
        reports = runner.report_options('Alpha', 'Alpha Project', 'first')
        self.assertEqual(reports['outcome'], 'passed', reports)
        self.assertEqual(reports['report_data']['technical'][0]['period'], 'April')
        runner.end_report_session()
        self.assertFalse(worker.closed)
        result(runner.list_selectable_clients('first'))
        other = result(runner.list_projects('Beta', 'first'))
        self.assertEqual(other['project_candidates'][0]['name'], 'Beta Project')
        # Password interaction borrows the worker, then cancellation releases it for the next action.
        job = RecoveryRun(runner, 'fixture@example.test', operation='change')
        deadline = time.monotonic() + 25
        while job.phase == 'opening' and time.monotonic() < deadline: time.sleep(.05)
        self.assertEqual(job.phase, 'password', job.snapshot())
        busy = runner.list_selectable_clients('first')
        self.assertEqual(busy['stage'], 'browser')
        job.close()
        result(runner.list_selectable_clients('first'))
        recovery = RecoveryRun(runner, 'fixture@example.test')
        deadline = time.monotonic() + 25
        while recovery.phase == 'opening' and time.monotonic() < deadline: time.sleep(.05)
        self.assertEqual(recovery.phase, 'otp', recovery.snapshot())
        recovery.close()
        result(runner.list_selectable_clients('first'))
        # Real data-provider invocations, action inputs, cleanup and the main page persist correctly.
        probe_suite = {'id': 'session.probe', 'class': 'tests.SessionProbeTest', 'method': 'probe',
                       'invocations': 4, 'verifies': 'Probe passed.', 'assertion': 'Probe failed.'}
        probes = []
        for name, inputs, props in (('probe-first', {'QA_PROJECT_CLIENT': 'Alpha'}, {'qa.probe.marker': 'one'}),
                                    ('probe-second', {'QA_PROJECT_CLIENT': 'Beta'}, {})):
            folder = root / name;folder.mkdir()
            checked = worker.execute(probe_suite, folder, properties=props, action_env=inputs)
            self.assertEqual(checked['counts'], {'passed': 4, 'failed': 0, 'skipped': 0}, checked)
            probes.append(json.loads((folder / 'run-data.json').read_text()))
        self.assertEqual(probes[0]['page'], probes[1]['page'])
        self.assertEqual(probes[0]['context'], probes[1]['context'])
        self.assertEqual([item['cleanups'] for item in probes], [4, 8])
        self.assertEqual([item['client'] for item in probes], ['Alpha', 'Beta'])
        self.assertEqual(worker.process.pid, pid)
        self.assertEqual(worker.id, identity)
        self.assertEqual(len(logins), 1, 'Normal actions must never sign in again')
        # Same credentials in a different agent window still own another private Chrome/context.
        self.assertEqual(second.get_run_result(second.refresh_auth())['outcome'], 'passed')
        self.assertNotEqual(second.browser_session.process.pid, pid)
        self.assertNotEqual(second.browser_session.id, identity)
        self.assertEqual(len(logins), 2)
        result(runner.run_suite('dashboard.session.logout'))
        signed_out = runner.list_selectable_clients('first')
        self.assertEqual(signed_out['stage'], 'authentication', signed_out)
        self.assertIsNone(worker.process.poll())
        self.assertFalse(second.browser_session.closed)
        # The Sign-in module restores Grants access in the same Chrome after logout.
        result(runner.run_suite('auth.login.valid'))
        self.assertTrue(runner.has_saved_auth())
        result(runner.list_selectable_clients('first'))
        self.assertEqual(worker.process.pid, pid)
        self.assertEqual(len(logins), 3)


PROBE = r"""
package tests;
import base.*;
import java.util.Map;
import org.testng.Assert;
import org.testng.ITestResult;
import org.testng.annotations.*;
public class SessionProbeTest extends BaseTest {
    private static int cleanups;
    @Test public void background() { context.newPage().setContent("<h1>Other agent tab</h1>"); }
    @DataProvider(name="cases") public Object[][] cases() {return new Object[][]{{1},{2}};}
    @Test(dataProvider="cases",invocationCount=2) public void probe(int item) {
        String client = QaEnvironment.actionValue("QA_PROJECT_CLIENT", "");
        Assert.assertEquals(System.getProperty("qa.probe.marker"), client.equals("Alpha") ? "one" : null);
        Assert.assertTrue(item==1 || item==2);
        new pages.DashboardPage(page).openDashboard();
        QaEnvironment.assertDashboard(page);
    }
    @AfterMethod public void cleanup(ITestResult result) throws Exception {
        Assert.assertEquals(result.getStatus(), ITestResult.SUCCESS);
        if (!result.getName().equals("probe")) return;
        cleanups++;
        writeRunData(Map.of("cleanups",cleanups,"client",QaEnvironment.actionValue("QA_PROJECT_CLIENT",""),
            "page",System.identityHashCode(page),"context",System.identityHashCode(context)));
    }
}
"""
