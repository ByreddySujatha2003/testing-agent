package tests;

import java.util.Scanner;
import java.util.regex.Pattern;
import org.testng.Assert;
import org.testng.annotations.Test;
import com.microsoft.playwright.assertions.PlaywrightAssertions;
import base.BaseTest;
import pages.ForgotPage;
public class ForgotTest extends BaseTest{
    @Test
    public void resetPasswordEndtoEnd() {
    	page.navigate("https://qa.example.test/forgot-password/");
        ForgotPage forgotpage = new ForgotPage(page);
        forgotpage.enterEmail("qa-user1@example.test");
        forgotpage.clickSubmit();
        boolean waitMessage=forgotpage.waitBeforeRequestingOTP();
        while(waitMessage) {
        	page.waitForTimeout(60000);
        	forgotpage.clickSubmit();
        }
        page.waitForTimeout(3000);
        boolean oTPPageVisible=forgotpage.oTPPage();
        if(oTPPageVisible) {
        Assert.assertTrue(page.getByText("Enter OTP").isVisible());
        System.out.println("Check your email and enter the OTP:");
        Scanner scanner = new Scanner(System.in);
        String otp = scanner.nextLine().trim();
        forgotpage.enterOTP(otp);
        forgotpage.clickVerifyOTPButton();
        PlaywrightAssertions.assertThat(page).hasURL(Pattern.compile(".*forgot-password/reset/.*"));
        String newPassword="Gzgvnyel@72";
        forgotpage.newPassswordField(newPassword);
    	forgotpage.confirmPassswordField(newPassword);
    	forgotpage.resetPasswordButton();
    	forgotpage.passwordResetMessage();
        }
    }
    @Test
    public void invalidEmail() {
    	page.navigate("https://qa.example.test/forgot-password/");
        ForgotPage forgotpage = new ForgotPage(page);
        forgotpage.enterEmail("qa-user3@example.test");
        forgotpage.clickSubmit();
        page.waitForTimeout(3000);
        String error=forgotpage.emailDoesntExistError();
    	System.out.println("Actual message: " + error);
    	Assert.assertEquals(error, "Email doesn't exist.");
        page.waitForTimeout(5000);
    }
    @Test
    public void withoutEmail() {
    	page.navigate("https://qa.example.test/forgot-password/");
        ForgotPage forgotpage = new ForgotPage(page);
        //forgotpage.enterEmail("qa-user1@example.test");
        forgotpage.clickSubmit();
        String error=forgotpage.emailRequired();
    	System.out.println("Actual message: " + error);
    	Assert.assertEquals(error, "Email is required");
        page.waitForTimeout(5000);
    }
    @Test
    public void resendOTP() {
    	page.navigate("https://qa.example.test/forgot-password/");
        ForgotPage forgotpage = new ForgotPage(page);
        forgotpage.enterEmail("qa-user1@example.test");
        forgotpage.clickSubmit();
        forgotpage.waitForResendOTPEnabled();
        System.out.println("Resend OTP button became enabled and was clicked");
    }
    @Test
    public void verifyValidOTP() {
    	page.navigate("https://qa.example.test/forgot-password/");
        ForgotPage forgotpage = new ForgotPage(page);
        forgotpage.enterEmail("qa-user1@example.test");
        forgotpage.clickSubmit();
        page.waitForTimeout(2000);
        Assert.assertTrue(page.getByText("Enter OTP").isVisible());
        System.out.println("Check your email and enter the OTP:");
        Scanner scanner = new Scanner(System.in);
        String otp = scanner.nextLine().trim();
        forgotpage.enterOTP(otp);
        forgotpage.clickVerifyOTPButton();
        PlaywrightAssertions.assertThat(page)
        .hasURL(Pattern.compile(".*forgot-password/reset/.*"));
        page.waitForTimeout(20000);
    }
	@Test
    public void verifyInvalidOTP() {
    	page.navigate("https://qa.example.test/forgot-password/");
        ForgotPage forgotpage = new ForgotPage(page);
        forgotpage.enterEmail("qa-user1@example.test");
        forgotpage.clickSubmit();
        forgotpage.enterOTP("313868");
        forgotpage.clickVerifyOTPButton();
        String error=forgotpage.invalidOTPvalidation();
    	System.out.println("Actual message: " + error);
    	Assert.assertEquals(error,"Invalid or expired OTP.");
    }
    @Test
    public void emptyOTPField() {
    	page.navigate("https://qa.example.test/forgot-password/");
        ForgotPage forgotpage = new ForgotPage(page);
        forgotpage.enterEmail("qa-user1@example.test");
        forgotpage.clickSubmit();
        forgotpage.enterOTP("");
        forgotpage.clickVerifyOTPButton();
        String error=forgotpage.emptyEmailField();
    	System.out.println("Actual message: " + error);
    	Assert.assertEquals(error,"OTP is required");
        page.waitForTimeout(10000);
    }
    @Test
    public void OTPValidation(){
    	page.navigate("https://qa.example.test/forgot-password/");
    	ForgotPage forgotpage=new ForgotPage(page);
    	forgotpage.enterEmail("qa-user1@example.test");
    	forgotpage.clickSubmit();
    	forgotpage.enterOTP("681");
    	forgotpage.clickVerifyOTPButton();
    	boolean error=forgotpage.oTPFormat();
    	Assert.assertTrue(error,"OTP must be 6 digits");
    }
    @Test
    public void changeEmail() {
    	page.navigate("https://qa.example.test/forgot-password/verify-otp/?email=qa-user1%40example.test");
    	ForgotPage forgotpage = new ForgotPage(page);
        forgotpage.changeEmail();
        Assert.assertTrue(page.getByText("Forgot Password?").isVisible());
        page.waitForTimeout(10000);
    }
    @Test
    public void passwordMismatch() {
    	page.navigate("https://qa.example.test/forgot-password/reset/?email=qa-user1%40example.test&token=REDACTED_RESET_TOKEN");
    	ForgotPage forgotpage=new ForgotPage(page);
    	forgotpage.newPassswordField("JTjgzh@95");
    	forgotpage.confirmPassswordField("RJqbild@18");
    	forgotpage.resetPasswordButton();
    	String error=forgotpage.passwordMismatchValidation();
    	Assert.assertEquals(error, "Passwords do not match");
    	page.waitForTimeout(10000);
    }
    @Test
    public void passwordFormatValidations() {
    	page.navigate("https://qa.example.test/forgot-password/reset/?email=qa-user1%40example.test&token=REDACTED_RESET_TOKEN");
    	ForgotPage forgotpage=new ForgotPage(page);
    	forgotpage.newPassswordField("baiml");
    	forgotpage.confirmPassswordField("baiml");
    	page.waitForTimeout(3000);
    	System.out.println(forgotpage.passLengthValidation());
    	Assert.assertTrue(forgotpage.passLengthValidation());
    	forgotpage.newPassswordField("ndtxaebs");
    	forgotpage.confirmPassswordField("ndtxaebs");
    	page.waitForTimeout(3000);
    	Assert.assertTrue(forgotpage.passUppercaseValidation());
    	forgotpage.newPassswordField("OLEBEFRK");
    	forgotpage.confirmPassswordField("OLEBEFRK");
    	page.waitForTimeout(3000);
    	Assert.assertTrue(forgotpage.passLowercaseValidation());
    	forgotpage.newPassswordField("Sejhgela");
    	forgotpage.confirmPassswordField("Sejhgela");
    	Assert.assertTrue(forgotpage.passNumericValidation());
    }
    @Test
    public void emptyPassword() {
    	page.navigate("https://qa.example.test/forgot-password/reset/?email=qa-user1%40example.test&token=REDACTED_RESET_TOKEN");
    	ForgotPage forgotpage=new ForgotPage(page);
    	forgotpage.newPassswordField("");
    	forgotpage.confirmPassswordField("");
    	forgotpage.resetPasswordButton();
    	Assert.assertTrue(forgotpage.nPassRequiredValidation());
    	Assert.assertTrue(forgotpage.cPassRequiredValidation());
    	page.waitForTimeout(10000);
    }
    @Test
    public void backtoLoginButton() {
    	page.navigate("https://qa.example.test/forgot-password/reset/?email=qa-user1%40example.test&token=REDACTED_RESET_TOKEN");
    	ForgotPage forgotpage=new ForgotPage(page);
    	forgotpage.backtoLoginButton();
    	PlaywrightAssertions.assertThat(page)
        .hasURL("https://qa.example.test/login/");
    	
    }
    @Test
    public void backtoOtpButton() {
    	page.navigate("https://qa.example.test/forgot-password/reset/?email=qa-user1%40example.test&token=REDACTED_RESET_TOKEN");
    	ForgotPage forgotpage=new ForgotPage(page);
    	forgotpage.backtoOtpButton();
    	PlaywrightAssertions.assertThat(page)
        .hasURL("https://qa.example.test/forgot-password/verify-otp/?email=qa-user1%40example.test");    	
    }
}