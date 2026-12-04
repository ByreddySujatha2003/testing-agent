package tests;
import org.testng.annotations.Test;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;
import base.AuthenticatedBaseTest;
import pages.ClientsPage;
public class ClientsTest extends AuthenticatedBaseTest{
	public ClientsTest() {
	}

	public ClientsTest(Page page) {
		this.page=page;
	}
	@Test
	public void opensManageClients() {
	    ClientsPage client = new ClientsPage(page);
	    client.clientspagePath();
	    assertThat(page.getByRole(AriaRole.HEADING,
	            new Page.GetByRoleOptions().setName("Manage Clients").setExact(true))).isVisible();
	}
	// Leave the saved client on the list for the end-to-end project step.
	public void clientCreation(String clientName) {
		ClientsPage client = new ClientsPage(page);
		client.clientspagePath();
		client.createClientButton();
		client.clientNameField(clientName);
		client.recipientOrganizationField("Grants QA Organization");
		client.clientdescriptionField("Client created by the Grants automation workflow.");
		client.recipientAddressField("100 Main Street");
		client.cityField("Springfield");
		client.stateField("IL");
		client.zipcodeField("62701");
		client.confirmClientCreation();
		assertThat(client.clientNameInput()).isHidden();

		client.clientspagePath();
		assertThat(client.clientCard(clientName)).isVisible();
	}
	@Test
	public void emptyFieldValidations() {
		ClientsPage client=new ClientsPage(page);
		client.clientspagePath();
		client.createClientButton();
		client.confirmClientCreation();
		assertThat(page.getByText("Client name is required", new Page.GetByTextOptions().setExact(true))).isVisible();
		assertThat(page.getByText("Recipient organization is required", new Page.GetByTextOptions().setExact(true))).isVisible();
		assertThat(page.getByText("Recipient address is required", new Page.GetByTextOptions().setExact(true))).isVisible();
		assertThat(page.getByText("City is required", new Page.GetByTextOptions().setExact(true))).isVisible();
		assertThat(page.getByText("State is required", new Page.GetByTextOptions().setExact(true))).isVisible();
		assertThat(page.getByText("Zipcode is required", new Page.GetByTextOptions().setExact(true))).isVisible();
	}
	@Test
	public void cancelButton() {
		ClientsPage client=new ClientsPage(page);
		client.clientspagePath();
		client.createClientButton();
		assertThat(client.clientNameInput()).isVisible();
		client.cancelButton();
		assertThat(client.clientNameInput()).isHidden();
	}	
	@Test
	public void XButton() {
		ClientsPage client=new ClientsPage(page);
		client.clientspagePath();
		client.createClientButton();
		assertThat(client.clientNameInput()).isVisible();
		client.XButton();
		assertThat(client.clientNameInput()).isHidden();
	}
	@Test
	public void cancelDiscardsUnsavedClientName() {
		ClientsPage client = new ClientsPage(page);
		client.clientspagePath();
		client.createClientButton();
		String draftName = "Unsaved test client";
		client.clientNameField(draftName);
		assertThat(client.clientNameInput()).hasValue(draftName);
		client.cancelButton();
		assertThat(client.clientNameInput()).isHidden();
		client.createClientButton();
		assertThat(client.clientNameInput()).hasValue("");
	}
	public void create_Edit_Client_10_23_26(String clientName, String updatedClientName) {
		clientCreation(clientName);

		ClientsPage client = new ClientsPage(page);
		client.editClient(clientName);
		assertThat(client.clientNameInput()).hasValue(clientName);
		client.clientNameField(updatedClientName);
		client.updateClient();
		assertThat(client.clientNameInput()).isHidden();

		client.clientspagePath();
		assertThat(client.clientCard(updatedClientName)).isVisible();
		assertThat(client.clientCard(clientName)).hasCount(0);
	}
}
