"""Browser checks for live milestone messages consolidating into one final reply."""
import json
import os
from pathlib import Path
import queue
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LABELS = [
    'Baseline report completed and downloaded.',
    'Semiannual technical report for Apr 2027 completed and downloaded.',
    'Semiannual financial report for Apr 2027 completed and downloaded.',
    'Annual report for Final Annual Report completed, submitted, and downloaded.',
]
SUMMARY = 'Grants reporting workflow completed for Client 207 → Project 2022.\n' + '\n'.join([
    'Baseline completed.', 'Semiannual technical completed.',
    'Semiannual financial completed.', 'Annual completed.',
])
STATIC = Path(__file__).resolve().parents[1] / 'qa_agent/static'


@unittest.skipUnless(os.getenv('QA_WEB_INTEGRATION') == '1', 'optional Chrome UI integration')
class WorkflowMessageTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        owner = self
        self.commands = queue.Queue()
        self.events = []
        self.workflow_id = 'workflow-under-test'
        self.hold_next_poll = False
        self.poll_held = threading.Event()
        self.release_poll = threading.Event()
        self.post_finished = threading.Event()
        self.closed = threading.Event()
        self.state = dict(provider='Gemma', model_configured=True, qa_configured=True,
            agent_logged_in=True, configured_account=True, account_type='configured',
            account_role='Configured account', account_email='', application_status='',
            suites=[], runs=[], kept_clients=[])

        class Fixture(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def reply(self, data):
                body=json.dumps(data).encode()
                self.send_response(200);self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            def do_GET(self):
                if self.path=='/api/state':return self.reply(owner.state)
                if self.path.startswith('/api/progress'):
                    if owner.hold_next_poll:
                        owner.hold_next_poll=False;owner.poll_held.set();owner.release_poll.wait(15)
                    return self.reply(dict(events=list(owner.events),done=False,report_workflow_id=owner.workflow_id))
                filename='index.html' if self.path=='/' else self.path.lstrip('/')
                path=STATIC/filename
                if not path.is_file():self.send_error(404);return
                data=path.read_bytes();self.send_response(200)
                self.send_header('Content-Type', 'text/javascript' if filename.endswith('.js') else 'text/css' if filename.endswith('.css') else 'text/html')
                self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length',0)))
                owner.events=[]
                while not owner.closed.is_set():
                    kind,value=owner.commands.get()
                    if kind=='milestone':
                        owner.events.append(dict(id=len(owner.events)+1,kind='milestone',message=value))
                    else:
                        payload=dict(state=owner.state,report_workflow_id=owner.workflow_id)
                        if kind=='complete':payload.update(reply=SUMMARY,report_workflow_completed=True)
                        elif kind=='individual':payload.update(reply='Individual report result.')
                        else:payload.update(reply='Download not ready. Retry failed step.')
                        self.reply(payload);owner.post_finished.set();return

        self.server=ThreadingHTTPServer(('127.0.0.1',0),Fixture)
        self.server.daemon_threads=True
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.playwright=sync_playwright().start()
        self.browser=self.playwright.chromium.launch(channel='chrome',headless=True)
        self.page=self.browser.new_page()
        self.errors=[];self.page.on('pageerror',lambda error:self.errors.append(str(error)))
        self.page.goto(f'http://127.0.0.1:{self.server.server_port}/')
        self.page.wait_for_function('document.getElementById("provider").textContent.includes("Configured")')

    def tearDown(self):
        self.closed.set();self.commands.put(('fail',None));self.release_poll.set()
        self.browser.close();self.playwright.stop();self.server.shutdown();self.server.server_close()
        self.assertEqual(self.errors,[])

    def send(self):
        self.page.locator('#message').fill('Auto-generate values')
        self.page.locator('#send').click()

    def milestone(self, message):
        from playwright.sync_api import expect
        self.commands.put(('milestone',message))
        expect(self.page.locator('.message.agent .message-text').filter(has_text=message)).to_be_visible(timeout=10000)

    def final_is_single_message(self):
        from playwright.sync_api import expect
        result=self.page.locator('.message.agent .message-text').filter(has_text='Grants reporting workflow completed for')
        expect(result).to_have_count(1);expect(result).to_have_text(SUMMARY)
        for message in LABELS:
            expect(self.page.get_by_text(message,exact=True)).to_have_count(0)
        expect(self.page.locator('.message[data-report-workflow="workflow-under-test"]')).to_have_count(0)

    def test_stages_show_in_order_then_one_summary_survives_a_delayed_poll(self):
        from playwright.sync_api import expect
        self.page.evaluate('''() => {
            const other=appendMessage('agent','Earlier independent workflow completion.');
            other.dataset.reportWorkflow='other-workflow';
        }''')
        self.send()
        for label in LABELS:self.milestone(label)
        self.hold_next_poll=True
        self.assertTrue(self.poll_held.wait(5))
        self.commands.put(('complete',None));self.assertTrue(self.post_finished.wait(5))
        self.release_poll.set()
        self.final_is_single_message()
        expect(self.page.get_by_text('Earlier independent workflow completion.',exact=True)).to_be_visible()
        self.page.wait_for_timeout(1200)
        self.final_is_single_message()

    def test_retry_keeps_progress_until_success_then_removes_earlier_attempt_messages(self):
        from playwright.sync_api import expect
        self.send();self.milestone(LABELS[0]);self.commands.put(('fail',None))
        expect(self.page.get_by_text('Download not ready. Retry failed step.',exact=True)).to_be_visible()
        expect(self.page.get_by_text(LABELS[0],exact=True)).to_be_visible()
        self.send()
        for label in LABELS[1:]:self.milestone(label)
        self.commands.put(('complete',None));self.final_is_single_message()

    def test_individual_report_milestones_remain_when_no_workflow_summary_is_returned(self):
        from playwright.sync_api import expect
        self.workflow_id=None
        self.send();self.milestone(LABELS[0]);self.commands.put(('individual',None))
        expect(self.page.get_by_text('Individual report result.',exact=True)).to_be_visible()
        expect(self.page.get_by_text(LABELS[0],exact=True)).to_be_visible()


if __name__=='__main__':unittest.main()
