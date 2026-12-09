package tests;

import base.BaseTest;
import base.QaEnvironment;
import com.microsoft.playwright.assertions.PlaywrightAssertions;
import java.util.regex.Pattern;
import org.testng.annotations.Test;
import pages.DashboardPage;
import pages.LoginPage;

public class SignOutTest extends BaseTest {
    @Test
    public void logOut() {
        if (Boolean.getBoolean("qa.agent.session")) {
            new DashboardPage(page).openDashboard();
        } else {
            new LoginPage(page).login(QaEnvironment.credential("GRANTS_EMAIL"), QaEnvironment.credential("GRANTS_PASSWORD"));
        }
        QaEnvironment.assertDashboard(page);
        new DashboardPage(page).logOut();
        assertSignedOut();
        new DashboardPage(page).openDashboard();
        assertSignedOut();
    }

    private void assertSignedOut() {
        PlaywrightAssertions.assertThat(page).hasURL(Pattern.compile("/login/?(?:[?#].*)?$"));
        PlaywrightAssertions.assertThat(page.locator("#email")).isVisible();
    }
}
