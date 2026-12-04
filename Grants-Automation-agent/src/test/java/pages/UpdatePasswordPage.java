package pages;

import java.util.regex.Pattern;

import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;

public class UpdatePasswordPage {
	private Page page;
	public UpdatePasswordPage(Page page) {
		this.page=page;
	}
	public void openUpdatePasswordPaath() {
	DashboardPage dashboard=new DashboardPage(page);
	dashboard.openDashboard();
	clickProfile();
	changePasswordTab();
	}
	public void clickProfile() {
		page.getByRole(AriaRole.BUTTON).filter(new Locator.FilterOptions().setHasText(Pattern.compile("^$"))).nth(2).click();
	}
	public void changePasswordTab() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Change Password")).click();
	}
	public void currPassField(String currpass) {
		page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Current Password *")).fill(currpass);
	}
	public void newPassField(String newpass) {
		page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("New Password *")).fill(newpass);
	}
	public void confPass(String confpass) {
	      page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Confirm Password *")).fill(confpass);
	}
	public void cancelButtonPass() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Cancel")).click();
	}
	public void updatePassButton() {
	    page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Update Password")).click();
	}
	public void verifyPasswordToggle(String passwordName,Locator passwordInput) {
        Locator showButton = page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Show " + passwordName + " password"));
        Locator hideButton = page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Hide " + passwordName + " password"));
        if (!showButton.isVisible()) {
            throw new AssertionError("Show button not visible for " + passwordName);
        }
        if (!passwordInput.getAttribute("type").equals("password")) {
            throw new AssertionError(passwordName + " password is not initially hidden");
        }
        showButton.click();
        if (!hideButton.isVisible()) {
            throw new AssertionError("Hide button not visible after showing "+ passwordName);
        }
        if(!passwordInput.getAttribute("type").equals("text")) {
        	throw new AssertionError(passwordName + "password is not visible after clicking show");        	
        }
        hideButton.click();
        if (!showButton.isVisible()) 
        	throw new AssertionError("Show button not visible after hiding "+ passwordName);
        if(!passwordInput.getAttribute("type").equals("password")) {
        	throw new AssertionError(passwordName + "password is not hidden after clicking Hide");
        }
	}
}
