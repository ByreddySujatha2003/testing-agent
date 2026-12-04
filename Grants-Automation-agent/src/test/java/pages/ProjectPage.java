package pages;
//import java.time.LocalDate;
//import java.time.format.DateTimeFormatter;
import java.util.regex.Pattern;
import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;
import com.microsoft.playwright.options.SelectOption;
//import java.time.LocalDate;
//import java.time.format.DateTimeFormatter;
public class ProjectPage {
	private Page page;
	public ProjectPage(Page page) {
		this.page=page;
	}
	public void ProjectPagePath(String clientname) {
		DashboardPage dashboard = new DashboardPage(page);
        dashboard.openDashboard();
        page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Clients").setExact(true)).click();
        page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName(clientname).setExact(true)).click();
	}
	public void createProjectButton() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Create Project")).click();
	}
	public void projectName(String projname) {
		page.locator("#projectName").fill(projname);
	}
	public void description(String desc) {
		page.locator("#description").fill(desc);
	}
	public void awardIdNumber(String id) {
		page.locator("#awardIdentificationNumber").fill(id);
	}
	public void ueiNumber(String uei) {
		page.locator("#ueiNumber").fill(uei);
	}
	public void selectCalendarDate(String mm, String dd, String yy) {
	    page.getByLabel("Choose the year").selectOption(yy);
	    page.getByLabel("Choose the month").selectOption(mm);
	    page.getByRole(AriaRole.GRIDCELL).filter(new Locator.FilterOptions().setHas(page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName(dd)))).click();
	}
	public void selectStartDate() {
		page.locator("div").filter(new Locator.FilterOptions().setHasText(Pattern.compile("^Period of Performance Start Date \\*Select date$"))).getByRole(AriaRole.BUTTON).click();
	}
	public void selectEndDate() {
		page.locator("div").filter(new Locator.FilterOptions().setHasText(Pattern.compile("^Period of Performance End Date \\*Select date$"))).getByRole(AriaRole.BUTTON).click();
	}
	public void selectAwardReceivedDate() {
		page.locator("div").filter(new Locator.FilterOptions().setHasText(Pattern.compile("^Award Received Date \\*Select date$"))).getByRole(AriaRole.BUTTON).click();
	}
	public void selectAwardStatus(String status) {
		page.locator("#awardStatus").selectOption(new SelectOption().setLabel(status));
	}
	public void selectClearanceDate() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Select date")).nth(0).click();
	}
	public void goToNextMonth() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Go to the Next Month")).click();
	}
	public void goToPreviousMonth() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Go to the Next Month")).click();
	}
	public void saveproject() {
		page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Save").setExact(true)).click();
	}
	public void deleteProject(String projname) 	
	{
		page.locator("tr").filter(new Locator.FilterOptions().setHas(page.getByTitle(projname))).locator("button[title='Delete Project']").click();
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Delete").setExact(true)).click();
	}
	public void editProject(String projname,String editedData) {
		page.locator("tr").filter(new Locator.FilterOptions().setHas(page.getByTitle(projname))).locator("button[title='Edit Project']").click();
		page.locator("#projectName").fill(editedData);
	}
	public void updateButton() {
		page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Update").setExact(true)).click();
	}
	public void cancelButton() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Cancel")).click();
	}
	public void switchClient() {
		page.locator("#client-select").selectOption(new SelectOption().setLabel("Client-A"));		
	}
	public void manageReports(String projname) {
	    Locator projectRow = page.getByRole(AriaRole.ROW)
	        .filter(new Locator.FilterOptions().setHasText(projname));
	    projectRow.locator("button[title='Manage Reports']").click();
	}
}
