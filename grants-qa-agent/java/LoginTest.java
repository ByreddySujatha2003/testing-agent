package tests;

import base.BaseTest;
import base.QaEnvironment;
import org.testng.annotations.Test;
import pages.LoginPage;

public class LoginTest extends BaseTest {
    @Test
    public void validLogin() {
        new LoginPage(page).login(
                QaEnvironment.credential("GRANTS_EMAIL"),
                QaEnvironment.credential("GRANTS_PASSWORD"));
        QaEnvironment.assertDashboard(page);
    }
}
