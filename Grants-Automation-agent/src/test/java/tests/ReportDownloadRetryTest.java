package tests;

import com.microsoft.playwright.*;
import java.nio.file.*;
import java.util.Comparator;
import org.testng.Assert;
import org.testng.annotations.*;
import pages.ManageReportsPage;

public class ReportDownloadRetryTest {
    private Playwright playwright;
    private Browser browser;
    private Page page;
    private Path artifacts;

    @BeforeMethod
    public void setUp() throws Exception {
        playwright = Playwright.create();
        browser = playwright.chromium().launch(new BrowserType.LaunchOptions().setHeadless(true));
        page = browser.newPage();
        artifacts = Files.createTempDirectory("report-download-check-");
        System.setProperty("qa.download.dir", artifacts.toString());
        System.setProperty("qa.report.download.timeout.ms", "5000");
        System.setProperty("qa.report.download.retry.ms", "20");
    }

    private void fixture(int notReadyAttempts, String outcome, boolean staleUntilReload) {
        String html = """
          <button>View Baseline Report</button>
          <button id="download">Download Baseline Report</button>
          <div id="notice" hidden><h3>Report is not ready for download</h3>
            <button onclick="document.querySelector('#notice').hidden=true">Close</button>
          </div>
          <script>
            sessionStorage.setItem('loads', String(Number(sessionStorage.getItem('loads') || 0)+1));
            document.querySelector('#download').onclick=()=>{
              const count=Number(sessionStorage.getItem('attempts') || 0)+1;
              sessionStorage.setItem('attempts',String(count));
              setTimeout(()=>{
                const stale=STALE && Number(sessionStorage.getItem('loads'))===1;
                if(stale || count<=FAILURES){document.querySelector('#notice').hidden=false;return;}
                if('OUTCOME'==='quiet')return;
                const data='OUTCOME'==='empty'?'':'%PDF-1.4\\nSaved baseline report';
                const link=document.createElement('a');
                link.href=URL.createObjectURL(new Blob([data],{type:'application/pdf'}));
                link.download='baseline.pdf';document.body.append(link);link.click();link.remove();
              },100);
            };
          </script>
          """.replace("FAILURES", Integer.toString(notReadyAttempts))
                .replace("OUTCOME", outcome).replace("STALE", Boolean.toString(staleUntilReload));
        page.route("http://127.0.0.1/qa-download/", route -> route.fulfill(
                new Route.FulfillOptions().setContentType("text/html").setBody(html)));
        page.navigate("http://127.0.0.1/qa-download/");
    }

    @Test
    public void immediateDownloadSavesARealNonemptyFile() throws Exception {
        fixture(0,"ready",false);
        new ManageReportsPage(page).downBaselineReport();
        Assert.assertTrue(Files.size(artifacts.resolve("baseline-report.pdf"))>0);
        Assert.assertEquals(page.evaluate("sessionStorage.getItem('attempts')"),"1");
        Assert.assertEquals(page.evaluate("sessionStorage.getItem('loads')"),"1");
    }

    @Test
    public void delayedRepeatedWarningsRetryUntilTheFileArrives() throws Exception {
        fixture(3,"ready",false);
        new ManageReportsPage(page).downBaselineReport();
        Assert.assertEquals(page.evaluate("sessionStorage.getItem('attempts')"),"4");
        Assert.assertEquals(page.evaluate("sessionStorage.getItem('loads')"),"2");
        Assert.assertTrue(Files.size(artifacts.resolve("baseline-report.pdf"))>0);
    }

    @Test
    public void staleSubmissionFlagIsRefreshedWithoutResubmitting() {
        fixture(0,"ready",true);
        new ManageReportsPage(page).downBaselineReport();
        Assert.assertEquals(page.evaluate("sessionStorage.getItem('attempts')"),"2");
        Assert.assertEquals(page.evaluate("sessionStorage.getItem('loads')"),"2");
    }

    @Test
    public void neverReadyStopsWithAResumableDownloadError() {
        fixture(1000,"ready",false);
        System.setProperty("qa.report.download.timeout.ms","900");
        IllegalStateException error=Assert.expectThrows(IllegalStateException.class,()->new ManageReportsPage(page).downBaselineReport());
        Assert.assertEquals(error.getMessage(),"QA_REPORT_DOWNLOAD_NOT_READY");
    }

    @Test
    public void unrelatedMissingDownloadDoesNotTriggerRepeatedClicks() {
        fixture(0,"quiet",false);
        System.setProperty("qa.report.download.timeout.ms","600");
        IllegalStateException error=Assert.expectThrows(IllegalStateException.class,()->new ManageReportsPage(page).downBaselineReport());
        Assert.assertEquals(error.getMessage(),"QA_REPORT_DOWNLOAD_NO_RESPONSE");
        Assert.assertEquals(page.evaluate("sessionStorage.getItem('attempts')"),"1");
    }

    @Test
    public void emptyDownloadsAreNotReportedAsSuccess() {
        fixture(0,"empty",false);
        Assert.expectThrows(AssertionError.class,()->new ManageReportsPage(page).downBaselineReport());
    }

    @AfterMethod(alwaysRun=true)
    public void tearDown() throws Exception {
        if(browser!=null)browser.close();
        if(playwright!=null)playwright.close();
        for(String key:new String[]{"qa.download.dir","qa.report.download.timeout.ms","qa.report.download.retry.ms"})System.clearProperty(key);
        if(artifacts!=null)try(var paths=Files.walk(artifacts)){
            for(Path path:paths.sorted(Comparator.reverseOrder()).toList())Files.deleteIfExists(path);
        }
    }
}
