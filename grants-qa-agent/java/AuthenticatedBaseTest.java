package base;

import org.testng.annotations.BeforeMethod;
import pages.LoginPage;

public class AuthenticatedBaseTest extends BaseTest {
    @BeforeMethod
    public void signInForThisCheck() {
        new LoginPage(page).login(
                QaEnvironment.credential("GRANTS_EMAIL"),
                QaEnvironment.credential("GRANTS_PASSWORD"));
        QaEnvironment.assertDashboard(page);
        QaEnvironment.saveAuthentication(context);
        recordStep("Signed in to Grants in this check's isolated browser.");
    }
}
