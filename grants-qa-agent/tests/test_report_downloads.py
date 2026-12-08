import tempfile
from pathlib import Path
import unittest
from qa_agent.results import read_report

class ReportDownloadResultTests(unittest.TestCase):
    def test_download_readiness_is_a_resumable_condition_not_a_feature_verdict(self):
        suite={'class':'tests.ReportActionsTest','method':'completeBaseline','invocations':1,
               'assertion':'Baseline check failed','verifies':'Verified baseline download'}
        for marker in ('QA_REPORT_DOWNLOAD_NOT_READY','QA_REPORT_DOWNLOAD_NO_RESPONSE'):
            with self.subTest(marker=marker), tempfile.TemporaryDirectory() as folder:
                report=Path(folder)/'testng-results.xml'
                report.write_text('<testng-results><suite><test><class name="tests.ReportActionsTest">'
                    '<test-method name="completeBaseline" status="FAIL"><exception class="java.lang.IllegalStateException">'
                    '<message>'+marker+'</message></exception></test-method></class></test></suite></testng-results>')
                result=read_report(report,suite,1)
                self.assertEqual(result['outcome'],'blocked')
                self.assertEqual(result['stage'],'download')
                self.assertIn('download',result['detail'])

if __name__=='__main__':unittest.main()
