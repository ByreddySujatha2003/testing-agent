package pages;

import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;

public class ClientsPage {

    private final Page page;

    public ClientsPage(Page page) {
        this.page = page;
    }

    public void clientspagePath() {
        DashboardPage dashboard = new DashboardPage(page);
        dashboard.openDashboard();
        page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Clients").setExact(true)).click();
    }
    public Locator getAllClientCards() {
    	return page.locator("div.group.relative");
    }

    public Locator clientCard(String clientName) {
        Locator name = page.getByRole(
                AriaRole.HEADING, new Page.GetByRoleOptions().setName(clientName).setExact(true));
        return getAllClientCards().filter(new Locator.FilterOptions().setHas(name));
    }

    public void createClientButton() {
    	page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Create Client").setExact(true)).click();
    }
    public Locator clientNameInput() {
        return page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Client Name *"));
    }
    public void clientNameField(String name) {
    	clientNameInput().fill(name);
    }
    public void recipientOrganizationField(String organization) {
    	page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Recipient Organization *")).fill(organization);
    }
    public void clientdescriptionField(String description) {
    	page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Client Description")).fill(description);
    }
    public void recipientAddressField(String address) {
    	 page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Recipient Address *")).fill(address);
    }
    public void cityField(String city) {
    	page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("City *")).fill(city);
    }
    public void stateField(String state) {
    	page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("State *")).fill(state);
    }
    public void zipcodeField(String zipcode) {
    	page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Zipcode *")).fill(zipcode);
    }
    public void cancelButton() {
    	page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Cancel")).click();
    }
    public void XButton() {
    	page.locator(".p-2.text-gray-400").click();
    }
	public void confirmClientCreation() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Create Client").setExact(true)).last().click();
	}
	public void updateClient() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Update Client")).click();
	}
	public void deleteClient(String clientName) {
		clientCard(clientName).locator("button[title='Delete client']").click();
	}
	public void confirmDeletion() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Delete").setExact(true)).click();
	}
	public void editClient(String clientName) {
		clientCard(clientName).locator("button[title='Edit client']").click();
	}
}
