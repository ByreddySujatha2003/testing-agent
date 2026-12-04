package pages;
//import org.testng.Assert;
import com.microsoft.playwright.Locator;
//import com.microsoft.playwright.Locator.FilterOptions;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.assertions.LocatorAssertions;
import com.microsoft.playwright.assertions.PlaywrightAssertions;
import com.microsoft.playwright.options.AriaRole;
public class ForgotPage {
    Page page;
    public ForgotPage(Page page) {
        this.page = page;
    }
    public Locator emailInput() {
        return page.locator("#email");
    }
    public void enterEmail(String email) {
        emailInput().fill(email);
    }
    public String emailDoesntExistError() {
    	return page.getByRole(AriaRole.PARAGRAPH)
                .filter(new Locator.FilterOptions()
                .setHasText("Email doesn't exist."))
                .innerText();
    }
    public String emailRequired() {
    	return page.getByText("Email is required").innerText();
    }
    public void clickSubmit() {
        page.getByText("Submit").click();
    }
	public void clickForgotButton() {
		page.getByText("Forgot Password?").click();
	}
	public void clickVerifyOTPButton() {
		page.getByText("Verify OTP").click();
	}
	/*public String validOTPValidation() {
		return page.getByText("OTP verified successfully").innerText();
	}*/
	public String invalidOTPvalidation() {
		return page.getByText("Invalid or expired OTP.").innerText();
	}
	public String emailFormatError() {
		return page.locator("#email").evaluate("element => element.validationMessage").toString();
	}
	public String emptyEmailField() {
		return page.getByText("OTP is required").innerText();
	}
	public void enterOTP(String otp) {
		page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("-digit OTP *")).fill(otp);
	}
	public void resendOTP() {
		page.getByText("Resend OTP").click();
	}
	public void changeEmail() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Change email")).click();
		
	}
	public boolean oTPFormat() {
		return page.getByText("OTP must be 6 digits").isVisible();
	}
	public void newPassswordField(String password) {
		page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("New Password *")).fill(password);		
	}
	public void confirmPassswordField(String password) {
		page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Confirm Password *")).fill(password);		
	} 
	public void resetPasswordButton() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Reset Password")).click();
	}
	public boolean newPasswordValidation() {
		return page.getByText("New password is required").isVisible();
	}
	public boolean confirmPasswordValidation() {
		return page.getByText("Please confirm your password").isVisible();
	}
	public boolean samePasswordValidation() {
		return page.getByText("New password must be different from current password.Forgot PasswordSet New").isVisible();
	}
	public boolean passLengthValidation() {
		return page.getByText("Password must be at least 8 characters").isVisible();
	}
	public boolean passUppercaseValidation() {
		return page.getByText("Password must contain at least one uppercase letter").isVisible();
	}
	public boolean passLowercaseValidation() {
		return page.getByText("Password must contain at least one lowercase letter").isVisible();
	}
	public boolean passNumericValidation() {
		return page.getByText("Password must contain at least one number").isVisible();
	}
	public String passwordMismatchValidation() {
		return page.getByText("Passwords do not match").innerText();
	}
	public boolean nPassRequiredValidation() {
		return page.getByText("New password is required").isVisible();
	}
	public boolean cPassRequiredValidation() {
		return page.getByText("Please confirm your password").isVisible();
	}
	public void backtoOtpButton() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Back to OTP")).click();
	}
	public void backtoLoginButton() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Back to Login")).click();
	}
	public void waitForResendOTPEnabled() {
	    Locator resendButton = page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Resend OTP"));
	    PlaywrightAssertions.assertThat(resendButton).isEnabled(new LocatorAssertions.IsEnabledOptions().setTimeout(65000));
	    resendButton.click();
	}
	public boolean  waitBeforeRequestingOTP() {
		return page.getByRole(AriaRole.PARAGRAPH).filter(new Locator.FilterOptions().setHasText("Please wait before requesting")).isVisible();
	}
	public boolean oTPPage() {
		return page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName("Enter OTP")).isVisible();
	}
	public void passwordResetMessage() {
		page.getByText("Password reset successful").isVisible();
	}
}
