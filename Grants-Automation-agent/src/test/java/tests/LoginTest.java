package tests;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

import java.util.regex.Pattern;

import org.testng.Assert;
import org.testng.annotations.Test;
//import com.microsoft.playwright.Page;
import base.BaseTest;
import pages.ForgotPage;
import pages.LoginPage;
public class LoginTest extends BaseTest{
	String email="qa-user1@example.test";
	String pass="Gzgvnyel@72";
	/*public LoginTest(page) {
		this.page=page;
	}*/
    @Test
    public void validLogin() {
        page.navigate("https://qa.example.test/login/");
        LoginPage loginPage = new LoginPage(page);        
        loginPage.enterEmail(email);
        loginPage.enterPassword(pass);
        loginPage.clickSignIn();
        System.out.println("Valid login test executed signed in successfully");
    }
    @Test
    public void emptyPasswordTest() {
    	page.navigate("https://qa.example.test/login");
    	LoginPage loginpage=new LoginPage(page);
        loginpage.enterEmail("qa-user@example.test");
    	loginpage.clickSignIn();
    	page.waitForTimeout(2000);
    	String error=loginpage.getPasswordRequiredError();
    	System.out.println("2.Actual message: " + error);
    	Assert.assertEquals(error, "Password is required");
    	//page.waitForTimeout(10000);
    }
    @Test
    public void  emptyEmailTest() {
    	page.navigate("https://qa.example.test/login");
    	LoginPage loginpage=new LoginPage(page);
        loginpage.enterPassword("ExamplePassword123!");
    	loginpage.clickSignIn();
    	page.waitForTimeout(2000);
    	String error=loginpage.getEmailRequiredError();
    	System.out.println("3.Actual message: " + error);
    	Assert.assertEquals(error, "Email is required");   	
    }
    @Test
    public void invalidEmailFormat() {
    	page.navigate("https://qa.example.test/login");
    	LoginPage loginpage=new LoginPage(page);
    	loginpage.enterEmail("YOUR_EMAIL");
    	String error=loginpage.getInvalidEmailFormatError();
    	System.out.println("4.Actual message: " + error);
    	Assert.assertEquals(error, "Please enter a valid email address");
    }
    @Test
    public void invalidPasswordTest() {
    	page.navigate("https://qa.example.test/login");
    	LoginPage loginpage=new LoginPage(page);
    	loginpage.enterEmail(email);
    	loginpage.enterPassword("MXMU_MZTHJKEF");
    	loginpage.clickSignIn();
    	page.waitForTimeout(2000);
    	String error=loginpage.getLoginError();
    	System.out.println("5.Actual message: " + error);
    	Assert.assertEquals(error,"Invalid user email or password");
    }
    @Test
    public void invalidEmailandPassword() {
    	page.navigate("https://qa.example.test/login");
    	LoginPage loginpage=new LoginPage(page);
    	loginpage.enterEmail("qa-user4@example.test");
    	loginpage.enterPassword("Xdknshruqm");
    	loginpage.clickSignIn();
    	page.waitForTimeout(2000);
    	String error=loginpage.getLoginError();
    	System.out.println("6.Actual message: " + error);
    	Assert.assertEquals(error,"Invalid user email or password");
    }
    @Test
    public void emptyEmailandPassword() {
    	page.navigate("https://qa.example.test/login");
    	LoginPage loginpage=new LoginPage(page); 	
    	loginpage.clickSignIn();
    	page.waitForTimeout(2000);
    	String emailerror=loginpage.getEmailRequiredError();
    	String passworderror=loginpage.getPasswordRequiredError();
    	System.out.println("7.Actual message: " + emailerror);
    	Assert.assertEquals(emailerror,"Email is required");
    	Assert.assertEquals(passworderror, "Password is required");
    }
    @Test
    public void openforgotPassword() {
        page.navigate("https://qa.example.test/login");
        new LoginPage(page).clickForgotButton();
        assertThat(page).hasURL(Pattern.compile("/forgot-password/?$"));
        assertThat(new ForgotPage(page).emailInput()).isVisible();
    }
}
