package tests;

import base.UnauthenticatedBaseTest;
import base.QaEnvironment;
import org.testng.annotations.Test;
import pages.LoginPage;

public class LoginTest extends UnauthenticatedBaseTest {
    @Test
    public void validLogin() {
        new LoginPage(page).login(
                QaEnvironment.credential("GRANTS_EMAIL"),
                QaEnvironment.credential("GRANTS_PASSWORD"));
        QaEnvironment.assertDashboard(page);
    }
}
