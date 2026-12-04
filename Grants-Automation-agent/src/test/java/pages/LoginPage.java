package pages;
import com.microsoft.playwright.Page;

public class LoginPage {
	private Page page;
	public LoginPage(Page page) {
		this.page=page;
	}
	public void login(String email, String password) {
	    page.navigate("https://qa.example.test/login");
	    enterEmail(email);
	    enterPassword(password);
	    clickSignIn();
	}
    public void enterEmail(String email) {
        page.locator("#email").fill(email);
    }

    public void enterPassword(String password) {
        page.locator("#password").fill(password);
    }
    public void clickSignIn() {
    	page.locator("button[type='submit']").click();
    }

	public String getLoginError() {
		return page.getByText("Invalid user email or password").innerText();
	}
	public String getEmailRequiredError() {
		return page.locator("//p[contains(.,'Email is required')]").innerText();
	}
	public String getPasswordRequiredError() {
		return page.locator("//p[contains(.,'Password is required')]").innerText();
	}
	public String getInvalidEmailFormatError() {
		return page.locator("//p[contains(.,'Please enter a valid email address')]").innerText();
	}
    public void clickForgotPassword() {
        page.getByText("Forgot Password?").click();
    }
    public void clickForgotButton() {
		page.getByText("Forgot Password?").click();
	}
}