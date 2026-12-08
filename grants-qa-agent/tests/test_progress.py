import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from qa_agent.progress import Progress,snapshot

class ProgressTests(unittest.TestCase):
    def test_progress_is_bound_to_operation_and_selected_account(self):
        runner=SimpleNamespace(environment=lambda:{'GRANTS_EMAIL':'owner@example.com'},_origin=lambda env:'https://qa.example.test')
        s=SimpleNamespace(runner=runner,progress=Progress('operation-123',('https://qa.example.test','owner@example.com')))
        s.progress.emit('Baseline report completed.','milestone','baseline')
        s.progress.emit('Baseline report completed.','milestone','baseline')
        self.assertEqual(snapshot(s,'other')['events'],[])
        self.assertEqual(len(snapshot(s,'operation-123')['events']),1)
        runner.environment=lambda:{'GRANTS_EMAIL':'other@example.com'}
        self.assertEqual(snapshot(s,'operation-123')['events'],[])

    def test_workflow_scope_is_returned_with_its_progress_events(self):
        progress = Progress('operation-123', ())
        progress.set_workflow('workflow-one')
        progress.emit('Baseline report completed.', 'milestone', 'baseline')
        data = progress.snapshot()
        self.assertEqual(data['report_workflow_id'], 'workflow-one')
        self.assertEqual(data['events'][0]['message'], 'Baseline report completed.')

    def test_download_wait_is_not_published_after_run_completion(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);(folder/'steps.txt').write_text('Baseline report is not ready. Waiting before retrying this same report download.\n')
            p=Progress('operation-123',());p.register(folder)
            self.assertEqual(len(p.snapshot()['events']),1)
            (folder/'result.json').write_text('{}');p.events=[]
            self.assertEqual(p.snapshot()['events'],[])

if __name__=='__main__':unittest.main()
