package experiments;
import org.testng.annotations.Test;

import com.microsoft.playwright.Browser;
import com.microsoft.playwright.BrowserType;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.Playwright;
//import com.microsoft.playwright.options.AriaRole;
public class SignInLocatorTest {
	@Test
	public void checkSignInButton() {
		Playwright playwright = Playwright.create();

        Browser browser = playwright.chromium().launch(
                new BrowserType.LaunchOptions().setHeadless(false));
        Page page = browser.newPage();
        page.navigate("https://qa.example.test/login/");
        page.locator("#email").fill("qa-user1@example.test");
        page.locator("#password").fill("Jvfyqsk@26");
        page.locator("button[type='submit']").click();
    	page.getByText("Total Clients").click();
    	boolean totalclients=page.getByText("Manage Clients").isVisible();
    	System.out.println("total clients working "+totalclients);
    	page.waitForTimeout(5000);
    	}
	}
