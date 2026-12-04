package pages;
import java.util.regex.Pattern;

import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;
public class ProfilePage {
	Page page;
	public ProfilePage(Page page) {
		this.page=page;
	}
	public void openDashboard() {
		page.navigate("https://qa.example.test/dashboard");
	}
	public void clickProfile() {
		page.getByRole(AriaRole.BUTTON).filter(new Locator.FilterOptions().setHasText(Pattern.compile("^$"))).nth(2).click();
	}
	public void editProfile() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Profile")).click();
	}
	public void firstName(String firstname) {
		page.locator("#firstName").fill(firstname);
	}
	public void lastName(String lastname) {
		page.locator("#lastName").fill(lastname);
	}
	public boolean emailAddress() {
		return page.locator("#email").isVisible();
	}
	public String firstNameValidation() {
		return page.getByText("First Name is required").innerText();
	}
	public String lastNameValidation() {
		return page.getByText("Last Name is required").innerText();
	}
	public void mobNumber(String mobnumber) {
		page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("(123) 456-7890")).fill(mobnumber);
	}
	public String mobNumberValidation(String mobNumber) {
		return page.getByText("Please enter a valid USA phone number (XXX) XXX-XXXX").innerText();
	}
	public void cancelButton() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Cancel")).click();
	}
	public void updateProfile() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Update Profile")).click();
	}
	public String updatedMessage() {
		return page.getByText("Profile updated successfully!").innerText();
	}
}
