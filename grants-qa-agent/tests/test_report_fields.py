import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from qa_agent.workspace import stage_checkout, JAVA_OVERLAY
from qa_agent.results import read_report

class FieldFailureTests(unittest.TestCase):
    def test_failed_field_and_save_checks_cannot_produce_a_pass(self):
        suite={'class':'tests.ReportActionsTest','method':'completeBaseline','invocations':1,'assertion':'Failed','verifies':'Saved'}
        for marker,stage in [('QA_REPORT_FIELDS_INCOMPLETE','fields'),('QA_DATE_UNAVAILABLE','fields'),('QA_PROJECT_REPORT_RANGE_UNAVAILABLE','fields'),('QA_BASELINE_PERIOD_RANGE_UNAVAILABLE','fields'),('QA_REPORT_SAVE_REJECTED','save'),('QA_REPORT_SAVE_UNAVAILABLE','save'),('QA_PROJECT_CLEARANCE_UPDATE_FAILED','save'),('QA_REPORT_ALREADY_SUBMITTED','submitted')]:
            with self.subTest(marker=marker),tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/'results.xml'
                path.write_text('<testng-results><class name="tests.ReportActionsTest"><test-method name="completeBaseline" status="FAIL"><exception class="java.lang.IllegalStateException"><message>'+marker+'</message></exception></test-method></class></testng-results>')
                result=read_report(path,suite,1)
                self.assertEqual(result['outcome'],'blocked');self.assertEqual(result['stage'],stage)

@unittest.skipUnless(os.getenv('QA_REPORT_INTEGRATION')=='1','optional Java/browser integration')
class FieldBrowserTests(unittest.TestCase):
    def test_real_controls_and_backend_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)
            stage_checkout(Path(__file__).resolve().parents[2]/'Grants-Automation-agent',target)
            (target/'src/test/java/tests/ReportFieldGuardTest.java').write_bytes((JAVA_OVERLAY/'ReportFieldGuardTest.java').read_bytes())
            run=subprocess.run(['mvn','-o','-q','-Dtest=tests.ReportFieldGuardTest','test'],cwd=target,capture_output=True,text=True)
            self.assertEqual(run.returncode,0,(run.stdout+run.stderr)[-12000:])
