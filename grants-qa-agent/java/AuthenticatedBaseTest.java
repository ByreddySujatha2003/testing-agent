package base;

import com.microsoft.playwright.Browser;
import java.nio.file.Path;
import org.testng.annotations.BeforeMethod;
import pages.DashboardPage;

public class AuthenticatedBaseTest extends BaseTest {
    @BeforeMethod
    public void loadAuthenticatedState() {
        Path state = Path.of(System.getProperty("qa.auth.file"));
        context.close();
        context = browser.newContext(new Browser.NewContextOptions().setStorageStatePath(state));
        page = context.newPage();
        new DashboardPage(page).openDashboard();
        try {
            QaEnvironment.assertDashboard(page);
        } catch (AssertionError error) {
            throw new IllegalStateException("QA_AUTH_INVALID", error);
        }
        recordStep("Opened the Grants dashboard with the selected account.");
    }
}
