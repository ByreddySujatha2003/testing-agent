package tests;

import base.BaseTest;
import base.QaEnvironment;
import com.microsoft.playwright.BrowserContext;
import java.nio.file.Path;
import org.testng.annotations.Test;
import pages.LoginPage;

public class AuthSetup extends BaseTest {
    @Test
    public void saveLoginState() {
        new LoginPage(page).login(
                QaEnvironment.credential("GRANTS_EMAIL"),
                QaEnvironment.credential("GRANTS_PASSWORD"));
        try {
            QaEnvironment.assertDashboard(page);
        } catch (AssertionError error) {
            if (page.getByText("Invalid user email or password", new com.microsoft.playwright.Page.GetByTextOptions()
                    .setExact(true)).isVisible()) {
                throw new IllegalStateException("QA_LOGIN_REJECTED");
            }
            throw error;
        }
        context.storageState(new BrowserContext.StorageStateOptions()
                .setPath(Path.of(System.getProperty("qa.auth.file"))));
    }
}
