"""One private Java/Playwright worker for a selected account's reporting flow."""

import atexit
import hashlib
import json
import math
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import uuid
import weakref
import xml.etree.ElementTree as ET

from .results import read_report
from .workspace import stage_checkout

_SESSIONS = weakref.WeakSet()
_PREFIX = 'QA_REPORT_SESSION:'


def _close_sessions():
    for session in list(_SESSIONS):
        session.close()


atexit.register(_close_sessions)


class ReportBrowserSession:
    """Commands share a browser, page, and login; failures never reopen one implicitly."""
    def __init__(self, runner, browser_id):
        self.runner = runner
        self.browser_id = browser_id
        self.id = uuid.uuid4().hex
        self.process = None
        self.workspace = None
        self.closed = False
        self._events = queue.Queue()
        self._lock = threading.RLock()
        self._timer = None
        self._fingerprint = None
        _SESSIONS.add(self)

    @staticmethod
    def _credential_key(settings):
        return hashlib.sha256(json.dumps([settings.get(k, '') for k in
            ('GRANTS_URL', 'GRANTS_EMAIL', 'GRANTS_PASSWORD')]).encode()).hexdigest()

    def can_reuse(self, browser_id, settings):
        with self._lock:
            return (not self.closed and self.browser_id == browser_id and
                    (self.process is None or (self.process.poll() is None and
                     self._fingerprint == self._credential_key(settings))))

    def _start(self, settings):
        origin = self.runner._origin(settings)
        if not all(settings.get(k, '').strip() for k in ('GRANTS_EMAIL', 'GRANTS_PASSWORD')):
            raise ValueError('Choose an account with Grants email and password before opening Reports.')
        self._fingerprint = self._credential_key(settings)
        self.workspace = tempfile.TemporaryDirectory(prefix='report-browser-', dir=self.runner.storage)
        workspace = Path(self.workspace.name)
        stage_checkout(self.runner.repo, workspace)
        artifacts = self.runner.storage / 'report-browsers' / self.id
        artifacts.mkdir(parents=True, mode=0o700)
        command = ['mvn', '-B', '-q', '-Dstyle.color=never', '-DforkCount=0']
        if settings.get('GRANTS_MAVEN_OFFLINE', '').lower() == 'true':
            command.append('-o')
        command += ['-Dtest=tests.ReportSessionTest#serve', '-Dqa.report.session=true',
                    f'-Dqa.extent.report={artifacts / "ExtentReport.html"}',
                    f'-Dqa.steps.file={artifacts / "steps.txt"}',
                    f'-Dqa.screenshot.dir={artifacts / "screenshots"}',
                    f'-Dsurefire.reportsDirectory={artifacts / "surefire"}',
                    '-Dsurefire.failIfNoSpecifiedTests=true']
        if settings.get('QA_REPORT_HEADLESS', '').lower() != 'true':
            command.append('-Dqa.workflow.visible=true')
        command.append('test')
        exclusions = {'OPENAI_API_KEY', 'OPENAI_MODEL', 'GEMMA_CHAT_URL', 'QA_MODEL_PROVIDER'}
        env = {k: v for k, v in settings.items() if k not in exclusions and not k.startswith('QA_REPORT_')}
        env['GRANTS_URL'] = origin
        self.process = subprocess.Popen(command, cwd=workspace, env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True)
        threading.Thread(target=self._read_output, args=(artifacts / 'maven.log',), daemon=True).start()
        event = self._next_event(180)
        if event.get('type') != 'ready':
            raise ValueError('Grants report sign-in did not complete with the selected account. Start Reports again after checking the credentials.')

    def _read_output(self, logfile):
        try:
            with logfile.open('w') as log:
                logfile.chmod(0o600)
                for line in self.process.stdout:
                    marker = line.find(_PREFIX)
                    if marker >= 0:
                        try:
                            self._events.put(json.loads(line[marker + len(_PREFIX):]))
                        except ValueError:
                            pass
                    else:
                        log.write(line)
                        log.flush()
        finally:
            self._events.put({'type': 'closed'})

    def _next_event(self, timeout):
        try:
            return self._events.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError from None

    def execute(self, suite, folder, fields=None):
        with self._lock:
            if self._timer:
                self._timer.cancel()
            if self.closed:
                return self.runner._blocked('browser', 'The report browser has closed. Start Reports again to open a new flow.')
            try:
                settings = self.runner.environment()
                if self.process is None:
                    self._start(settings)
                elif self._fingerprint != self._credential_key(settings):
                    self.close()
                    return self.runner._blocked('account', 'The selected credentials changed. Start Reports again for this account.')
                timeout = float(settings.get('GRANTS_RUN_TIMEOUT', str(suite.get('timeout_seconds', 240))))
                if not math.isfinite(timeout) or timeout <= 0:
                    raise ValueError('Set GRANTS_RUN_TIMEOUT to a positive number of seconds.')
                if self.process.poll() is not None:
                    self.close()
                    return self.runner._blocked('browser', 'The report browser has closed. Start Reports again to open a new flow.')
                properties = {
                    'qa.proof.dir': str(folder / 'proof'), 'qa.download.dir': str(folder / 'downloads'),
                    'qa.steps.file': str(folder / 'steps.txt'), 'qa.run.data.file': str(folder / 'run-data.json'),
                    'qa.screenshot.dir': str(folder / 'screenshots'),
                }
                for directory in ('proof', 'downloads', 'screenshots', 'surefire'):
                    (folder / directory).mkdir(mode=0o700)
                values = {str(k).upper(): str(v) for k, v in (fields or {}).items() if k != 'upload_bytes'}
                command = {'id': folder.name, 'method': suite['method'], 'properties': properties, 'fields': values}
                self.process.stdin.write(json.dumps(command) + '\n')
                self.process.stdin.flush()
                event = self._next_event(timeout)
                if event.get('type') != 'result' or event.get('id') != folder.name:
                    self.close()
                    return self.runner._blocked('browser', 'The report browser stopped. Start Reports again; completed reports are preserved.')
                error = event.get('error')
                # Each entry records the actual method invocation in the shared worker.
                root = ET.Element('testng-results')
                test = ET.SubElement(ET.SubElement(root, 'suite'), 'test')
                node = ET.SubElement(ET.SubElement(test, 'class', name=suite['class']),
                    'test-method', name=suite['method'], status='FAIL' if error else 'PASS')
                if error:
                    ET.SubElement(ET.SubElement(node, 'exception', {'class': error['class']}), 'message').text = error['message']
                report = folder / 'surefire' / 'testng-results.xml'
                ET.ElementTree(root).write(report, encoding='utf-8', xml_declaration=True)
                (folder / 'maven.log').write_text(f"Executed {suite['method']} in shared report browser {self.id}.\n")
                return read_report(report, suite, 1 if error else 0) | {'report_browser_id': self.id}
            except TimeoutError:
                self.close()
                return self.runner._blocked('timeout', 'The report browser exceeded its deadline. Start Reports again; completed reports are preserved.')
            except (OSError, ValueError):
                self.close()
                raise
            finally:
                if not self.closed:
                    self._timer = threading.Timer(1800, self.close)
                    self._timer.daemon = True
                    self._timer.start()

    def close(self):
        with self._lock:
            if self.closed:
                return
            self.closed = True
            if self._timer:
                self._timer.cancel()
            if self.process is not None:
                try:
                    if self.process.poll() is None:
                        self.process.stdin.write('{"method":"close"}\n')
                        self.process.stdin.flush()
                        self.process.wait(timeout=5)
                except (OSError, subprocess.TimeoutExpired):
                    self.runner._stop(self.process)
                finally:
                    self.process.stdin.close()
                    if self.process.poll() is None:
                        self.runner._stop(self.process)
            if self.workspace:
                self.workspace.cleanup()
