package base;
import java.lang.reflect.Method;
//import java.nio.file.Files;
//import java.nio.file.Path;
//import java.nio.file.Paths;
import org.testng.ITestResult;
import org.testng.annotations.AfterMethod;
import org.testng.annotations.BeforeMethod;
import com.aventstack.extentreports.ExtentReports;
import com.aventstack.extentreports.ExtentTest;
import com.microsoft.playwright.Browser;
//import com.microsoft.playwright.Browser;
import com.microsoft.playwright.BrowserContext;
import com.microsoft.playwright.BrowserType;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.Playwright;
//import pages.LoginPage ;
import utils.ExtentManager;
import utils.ScreenshotUtil;
public class BaseTest {	
	protected Playwright playwright;
	protected BrowserContext context;
	protected Page page;
	protected Browser browser;
	protected ExtentReports extent;
	protected ExtentTest test;	
	protected void launchBrowser() {
	    playwright = Playwright.create();
	    browser = playwright.chromium().launch(new BrowserType.LaunchOptions().setHeadless(false).setSlowMo(1000)
	    );
	}
	@BeforeMethod
	public void setUp(Method method) {
	    extent = ExtentManager.getInstance();
	    test = extent.createTest(method.getName());
	    launchBrowser();
	    context = browser.newContext();
	    page = context.newPage();
	}

	protected void recordStep(String description) {
	    test.info(description);
	}

@AfterMethod
public void tearDown(ITestResult result) {
	page.waitForTimeout(10000);
    System.out.println("TEARDOWN: Started");
    try {
        if (result.getStatus() == ITestResult.FAILURE) {
            test.fail(result.getThrowable());
            if (page != null && !page.isClosed()) {
                String screenshotPath =
                    ScreenshotUtil.takeScreenshot(page, result.getName());
                if (screenshotPath != null) {
                    String absoluteScreenshotPath =
                        System.getProperty("user.dir") + "/" + screenshotPath;
                    test.addScreenCaptureFromPath(
                        absoluteScreenshotPath, "screenshot"
                    );
                }
            }
        } else if (result.getStatus() == ITestResult.SUCCESS) {
            test.pass("Test Passed");
        } else {
            test.skip("Test Skipped");
        }
    } catch (Exception e) {
        System.out.println("TEARDOWN ERROR: " + e.getMessage());

    } finally {
        if (extent != null) {
            extent.flush();
        }
        if (browser != null) {
            browser.close();
            System.out.println("TEARDOWN: Browser closed");
        }
        if (playwright != null) {
            playwright.close();
            System.out.println("TEARDOWN: Playwright closed");
        }
    }
}


}
