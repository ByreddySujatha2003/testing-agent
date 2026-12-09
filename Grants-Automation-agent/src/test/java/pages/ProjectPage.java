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
        Locator calendar = page.locator("[role='dialog'][data-state='open']:visible").last();
        new base.DatePicker(page).select(calendar, java.time.LocalDate.of(Integer.parseInt(yy),
                Integer.parseInt(mm) + 1, Integer.parseInt(dd)), null, null);
    }
    private Locator dateButton(String label) {
        return page.locator("#projectName").locator("xpath=ancestor::form[1]").locator("label")
                .filter(new Locator.FilterOptions().setHasText(label)).locator("xpath=..")
                .getByRole(AriaRole.BUTTON).first();
    }
    public java.util.List<java.time.LocalDate> selectProjectDates(java.time.LocalDate start,
            java.time.LocalDate end, java.time.LocalDate award) {
        base.DatePicker dates = new base.DatePicker(page);
        java.time.LocalDate selectedStart = dates.set(dateButton("Period of Performance Start Date"), start, null, null);
        java.time.LocalDate selectedEnd = dates.set(dateButton("Period of Performance End Date"), end, selectedStart.plusDays(1), null);
        java.time.LocalDate selectedAward = dates.set(dateButton("Award Received Date"), award, selectedStart, selectedEnd);
        return java.util.List.of(selectedStart, selectedEnd, selectedAward);
    }
    public java.time.LocalDate updateEnvironmentalClearanceDate() {
        return updateEnvironmentalClearanceDate(null);
    }
    public java.time.LocalDate updateEnvironmentalClearanceDate(java.time.LocalDate preferred) {
        Locator form = page.locator("#projectName").locator("xpath=ancestor::form[1]");
        var format = java.time.format.DateTimeFormatter.ofPattern("M/d/uuuu");
        var start = java.time.LocalDate.parse(dateButton("Period of Performance Start Date").innerText().strip(), format);
        var end = java.time.LocalDate.parse(dateButton("Period of Performance End Date").innerText().strip(), format);
        var earliest = start.plusDays(1);
        var latest = end.minusDays(1);
        if (earliest.isAfter(latest)) throw new IllegalStateException("QA_DATE_UNAVAILABLE");
        if (preferred == null) preferred = start.plusDays(java.time.temporal.ChronoUnit.DAYS.between(start, end) / 2);
        java.time.LocalDate selected = new base.DatePicker(page).set(
                dateButton("Environmental Clearance Date"), preferred, earliest, latest);
        try {
            Locator update = form.getByRole(AriaRole.BUTTON,
                    new Locator.GetByRoleOptions().setName("Update").setExact(true));
            com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat(update).isEnabled();
            update.click();
            com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat(page.locator("#projectName"))
                    .isHidden(new com.microsoft.playwright.assertions.LocatorAssertions.IsHiddenOptions().setTimeout(15000));
        } catch (com.microsoft.playwright.PlaywrightException | AssertionError error) {
            throw new IllegalStateException("QA_PROJECT_CLEARANCE_UPDATE_FAILED", error);
        }
        return selected;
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
