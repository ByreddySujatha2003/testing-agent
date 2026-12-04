package tests;
import org.testng.Assert;
import org.testng.annotations.Test;
//import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;
//import com.microsoft.playwright.Page;
import com.microsoft.playwright.assertions.PlaywrightAssertions;
import base.AuthenticatedBaseTest;
import pages.ProfilePage;
public class ProfileTest extends AuthenticatedBaseTest{
	@Test
	public void validProfile() {
		ProfilePage profile=new ProfilePage(page);
		profile.openDashboard();
		profile.clickProfile();
		profile.editProfile();
		profile.firstName("Sujatha");
		profile.lastName("Byreddy");
		profile.mobNumber("(423) 434-23422");
		System.out.println("1");
		boolean email=profile.emailAddress();
		Assert.assertTrue(email,"qa-user1@example.test");
		profile.updateProfile();
		Assert.assertEquals(profile.updatedMessage(),"Profile updated successfully!");
	}
	@Test
	public void invalidMobNumber() {
		ProfilePage profile=new ProfilePage(page);
		profile.openDashboard();
		profile.clickProfile();
		profile.editProfile();
		profile.mobNumber("(423) 43");
		profile.updateProfile();
		String actualMessage = page.getByText("Please enter a valid USA phone number (XXX) XXX-XXXX").innerText();
		Assert.assertEquals(actualMessage,"Please enter a valid USA phone number (XXX) XXX-XXXX");
	}
	@Test
	public void emptyFieldValidation() {
		ProfilePage profile=new ProfilePage(page);
		profile.openDashboard();
		profile.clickProfile();
		profile.editProfile();
		profile.firstName("");
		profile.lastName("");
		profile.updateProfile();
		System.out.println("3");
		Assert.assertEquals(profile.firstNameValidation(), "First Name is required");
		Assert.assertEquals(profile.lastNameValidation(), "Last Name is required");
	}
	@Test
	public void updateButton() {
		ProfilePage profile=new ProfilePage(page);
		profile.openDashboard();
		profile.clickProfile();
		profile.editProfile();
		profile.updateProfile();
		System.out.println("4");
		Assert.assertEquals(profile.updatedMessage(),"Profile updated successfully!");
	}
	@Test
	public void cancelButton() {
		ProfilePage profile=new ProfilePage(page);
		profile.openDashboard();
		profile.clickProfile();
		profile.editProfile();
		profile.cancelButton();
		System.out.println("5");
		PlaywrightAssertions.assertThat(page).hasURL("https://qa.example.test/dashboard/");
	}
}
