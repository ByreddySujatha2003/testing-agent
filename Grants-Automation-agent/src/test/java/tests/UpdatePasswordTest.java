package tests;
//import org.testng.Assert;
import org.testng.annotations.Test;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;
//import com.microsoft.playwright.Page;
import base.AuthenticatedBaseTest;
//import pages.DashboardPage;
//import pages.ProfilePage;
import pages.UpdatePasswordPage;
public class UpdatePasswordTest extends AuthenticatedBaseTest{
	String currentpass="Induzfq@41";
	String newPass="Dykwgtze@27";
	@Test
	public void PasswordVisibilityToggle() {
	UpdatePasswordPage updatepass=new UpdatePasswordPage(page);
	updatepass.openUpdatePasswordPaath();
	String examplePassword = "VisibilityExample123!";
	updatepass.currPassField(examplePassword);
	updatepass.newPassField(examplePassword);
	updatepass.confPass(examplePassword);
	updatepass.verifyPasswordToggle("current",page.locator("#currentPassword"));
    updatepass.verifyPasswordToggle("new",page.locator("#newPassword"));
    updatepass.verifyPasswordToggle("confirmed",page.locator("#confirmPassword"));
	}
	@Test
	public void updatePasswithValidDetails() {
		UpdatePasswordPage updatepass=new UpdatePasswordPage(page);
		updatepass.openUpdatePasswordPaath();
		updatepass.currPassField(currentpass);
		updatepass.newPassField("Jvfyqsk@26");
		updatepass.confPass("Jvfyqsk@26");
		updatepass.updatePassButton();
		currentpass="Jvfyqsk@26";
		assertThat(page.getByText("Password changed successfully")).isVisible();
	}
	@Test
	public void emptyPasswordValidations() {
		UpdatePasswordPage updatepass=new UpdatePasswordPage(page);
		updatepass.openUpdatePasswordPaath();
		updatepass.updatePassButton();
		assertThat(page.getByText("Current password is required")).isVisible();
		assertThat(page.getByText("New password is required")).isVisible();
		assertThat(page.getByText("Please confirm your password")).isVisible();
	}
	@Test
	public void incorrectCurrentPass() {
		UpdatePasswordPage updatepass=new UpdatePasswordPage(page);
		updatepass.openUpdatePasswordPaath();
		updatepass.currPassField("Bonefyd@76");
		updatepass.newPassField("Jvfyqsk@26");
		updatepass.confPass("Jvfyqsk@26");
		updatepass.updatePassButton();
		assertThat(page.getByText("Invalid current password")).isVisible();
	}
	@Test
	public void passwordMismatch() {
		UpdatePasswordPage updatepass=new UpdatePasswordPage(page);
		updatepass.openUpdatePasswordPaath();
		updatepass.currPassField("Jvfyqsk@26");
		updatepass.newPassField("utupo@27");
		updatepass.confPass("przps@37");
		assertThat(page.getByText("Passwords do not match")).isVisible();
	}
	@Test
	public void samePassword() {
		UpdatePasswordPage updatepass=new UpdatePasswordPage(page);
		updatepass.openUpdatePasswordPaath();
		updatepass.currPassField("Induzfq@41");
		updatepass.newPassField("Induzfq@41");
		updatepass.confPass("Induzfq@41");
		assertThat(page.getByText("New password must be different from current password")).isVisible();
	}
	@Test
	public void passwordFormatValidations() {
		UpdatePasswordPage updatepass=new UpdatePasswordPage(page);
		updatepass.openUpdatePasswordPaath();
		updatepass.currPassField("Jvfyqsk@26");
		updatepass.newPassField("vhdwovw");
		assertThat(page.getByText("Password must be at least 8 characters")).isVisible();
		updatepass.newPassField("TCYIQONH");
		assertThat(page.getByText("Password must contain at least one lowercase letter")).isVisible();
		updatepass.newPassField("jyzyhppf");
		assertThat(page.getByText("Password must contain at least one uppercase letter")).isVisible();
		updatepass.newPassField("VTegqvdkl");
		assertThat(page.getByText("Password must contain at least one number")).isVisible();
	}
	@Test
	public void cancelButton() {
		UpdatePasswordPage updatepass=new UpdatePasswordPage(page);
		updatepass.openUpdatePasswordPaath();
		updatepass.currPassField("bqdwrgjnoyo");
		updatepass.newPassField("Induzfq@41");
		updatepass.confPass("Induzfq@41");
		updatepass.cancelButtonPass();
		assertThat(page).hasURL("https://qa.example.test/dashboard/");
	}
}
