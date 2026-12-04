package tests;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import org.testng.Assert;
import org.testng.annotations.Test;
import com.microsoft.playwright.Browser;
import com.microsoft.playwright.BrowserContext;
import com.microsoft.playwright.BrowserType;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.Playwright;
import pages.LoginPage;
public class AuthSetup {
    @Test
    public void saveLoginState() throws Exception {
        try (Playwright playwright = Playwright.create()) {
            Browser browser = playwright.chromium().launch(new BrowserType.LaunchOptions().setHeadless(false)
            );
            try {
                BrowserContext context = browser.newContext();
                Page page = context.newPage();
                LoginPage loginPage = new LoginPage(page);
                String email = System.getenv("GRANTS_EMAIL");
                String password = System.getenv("GRANTS_PASSWORD");
                System.out.println("Email available: " + (email != null));
                System.out.println("Password available: " + (password != null));
                if (email == null || email.isBlank()|| password == null || password.isBlank()) {
                	throw new RuntimeException("Credentials missing. Check Run Configurations > Environment.");
                }
                loginPage.login(email, password);
                page.waitForURL("**/dashboard/**");
                Path authFile = Paths.get("playwright/.auth/grants-state.json");
                Files.createDirectories(authFile.getParent());
                context.storageState(new BrowserContext.StorageStateOptions().setPath(authFile));
                Assert.assertTrue(Files.exists(authFile),"Authentication state file was not created");
                System.out.println("Authentication state saved.");
            } finally {
                browser.close();
            }
        }
    }
}
