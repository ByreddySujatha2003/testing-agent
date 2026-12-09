package base;

import com.aventstack.extentreports.ExtentTest;
import com.microsoft.playwright.*;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.List;
import org.testng.ITestResult;
import org.testng.annotations.AfterMethod;
import org.testng.annotations.BeforeMethod;
import utils.ExtentManager;
import utils.ScreenshotUtil;

public class BaseTest {
    protected Playwright playwright;
    protected Browser browser;
    protected BrowserContext context;
    protected Page page;
    private ExtentTest report;

    public static BrowserType.LaunchOptions browserOptions() {
        boolean watchCancel = Boolean.getBoolean("qa.client.cancel.visible");
        boolean watchWorkflow = Boolean.getBoolean("qa.workflow.visible");
        boolean visible = !Boolean.getBoolean("qa.browser.headless") && (watchCancel || watchWorkflow || Boolean.getBoolean("qa.browser.visible"));
        BrowserType.LaunchOptions options = new BrowserType.LaunchOptions()
                .setHeadless(!visible).setSlowMo(0);
        if (visible) {
            options.setChannel("chrome");
        }
        return options;
    }

    /** Attach an action to the owning worker without launching or closing Chrome. */
    public final void useSession(BaseTest owner, BrowserContext actionContext, Page actionPage, String name) {
        playwright = owner.playwright;
        browser = owner.browser;
        context = actionContext;
        page = actionPage;
        report = ExtentManager.getInstance().createTest(name);
    }

    public final void finishSessionAction(String name, Throwable error) {
        if (error == null) {
            recordStep("The automated check passed.");
            String proof = System.getProperty("qa.standard.proof", "");
            if (proof.equals("client-list")) captureDemoScreenshot("client-list.jpg", List.of(page.locator("div.group.relative")));
            if (proof.equals("login-form")) captureDemoScreenshot("login-form.jpg", List.of(page.locator("input, textarea")));
            report.pass("Test passed");
        } else {
            report.fail(error.getClass().getSimpleName());
            if (!page.isClosed()) captureDemoScreenshot("action-stopped.jpg", List.of(page.locator("input, textarea")));
        }
        ExtentManager.getInstance().flush();
    }

    @BeforeMethod
    public void setUp(Method method) {
        String reportPath = System.getProperty("qa.extent.report");
        if (reportPath != null && Path.of(reportPath).getParent() != null) {
            try {
                Files.createDirectories(Path.of(reportPath).getParent());
            } catch (java.io.IOException error) {
                throw new IllegalStateException("Artifact directory setup failed.", error);
            }
        }
        report = ExtentManager.getInstance().createTest(method.getName());
        playwright = Playwright.create();
        browser = playwright.chromium().launch(browserOptions());
        Browser.NewContextOptions contextOptions = new Browser.NewContextOptions();
        if (Boolean.getBoolean("qa.report.session")) contextOptions.setTimezoneId("UTC");
        context = browser.newContext(contextOptions);
        page = context.newPage();
        recordStep("Opened the browser.");
    }

    protected void recordStep(String description) {
        String target = System.getProperty("qa.steps.file");
        if (target != null) {
            try {
                Files.writeString(Path.of(target), description + "\n",
                        StandardOpenOption.CREATE, StandardOpenOption.APPEND);
            } catch (java.io.IOException error) {
                report.warning("Could not save a run step.");
            }
        }
    }

    protected void writeRunData(Object data) throws java.io.IOException {
        String target = System.getProperty("qa.run.data.file", System.getProperty("qa.client.data.file"));
        if (target != null) {
            Path path = Path.of(target);
            Path pending = path.resolveSibling("run-data.tmp");
            Files.writeString(pending, new com.google.gson.Gson().toJson(data));
            Files.move(pending, path, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
        }
    }

    protected void captureDemoScreenshot(String filename, List<Locator> masks) {
        Path path = Path.of(System.getProperty("qa.proof.dir"), filename);
        List<Locator> screenshotMasks = new ArrayList<>(masks);
        screenshotMasks.add(page.locator("aside, nav, div:has(> nav)"));
        try {
            page.screenshot(new Page.ScreenshotOptions().setPath(path).setFullPage(true)
                    .setMask(screenshotMasks).setMaskColor("#e5e7ef").setTimeout(5000));
            recordStep("Captured a full-page screenshot.");
        } catch (PlaywrightException error) {
            report.warning("The checked record could not be captured for the demo.");
        }
    }

    @AfterMethod(alwaysRun = true)
    public void tearDown(ITestResult result) {
        try {
            if (report != null) {
                switch (result.getStatus()) {
                    case ITestResult.FAILURE -> {
                        report.fail(result.getThrowable());
                        if (page != null && !page.isClosed()) {
                            String path = ScreenshotUtil.takeScreenshot(page, result.getName());
                            report.addScreenCaptureFromPath(Path.of(path).toAbsolutePath().toString());
                        }
                    }
                    case ITestResult.SUCCESS -> {
                        recordStep("The automated check passed.");
                        String standardProof = System.getProperty("qa.standard.proof", "");
                        if (standardProof.equals("client-list")) {
                            captureDemoScreenshot("client-list.jpg", List.of(page.locator("div.group.relative")));
                        } else if (standardProof.equals("login-form")) {
                            captureDemoScreenshot("login-form.jpg", List.of(page.locator("input, textarea")));
                        }
                        report.pass("Test passed");
                    }
                    default -> report.skip("Test skipped");
                }
                ExtentManager.getInstance().flush();
            }
        } catch (Exception error) {
            throw new IllegalStateException("QA evidence capture failed.", error);
        } finally {
            try {
                if (browser != null) {
                    browser.close();
                }
            } finally {
                if (playwright != null) {
                    playwright.close();
                }
            }
        }
    }
}
