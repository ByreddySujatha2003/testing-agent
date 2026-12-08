package tests;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

import org.testng.annotations.DataProvider;
import org.testng.annotations.Test;
import com.microsoft.playwright.Locator;
import com.microsoft.playwright.assertions.PlaywrightAssertions;
import com.microsoft.playwright.options.AriaRole;
import com.microsoft.playwright.options.SelectOption;

import base.AuthenticatedBaseTest;
import pages.ClientsPage;
import pages.ProjectPage;
import com.microsoft.playwright.Page;
public class ProjectTest extends AuthenticatedBaseTest{
	public ProjectTest() {
	}

	public ProjectTest(Page page) {
		this.page=page;
	}
	String clientname="Test-Client";
	private java.time.LocalDate preferredStart=java.time.LocalDate.now().minusDays(30);
    private java.time.LocalDate preferredEnd=preferredStart.plusDays(120);
    public String startyear=Integer.toString(preferredStart.getYear()),startmonth=Integer.toString(preferredStart.getMonthValue()-1),
            endyear=Integer.toString(preferredEnd.getYear()),endmonth=Integer.toString(preferredEnd.getMonthValue()-1);
	// Called by GrantsEndToEndTest after client creation.
	public void createProject(String projname, String clientname, String awardId) {
		ProjectPage project=new ProjectPage(page);
		page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName(clientname).setExact(true)).click();
		project.createProjectButton();
		project.projectName(projname);
		project.description("afdfadf");
		project.awardIdNumber(awardId);
		project.ueiNumber("ASR08HGHJ44S");
        java.util.List<java.time.LocalDate> dates=project.selectProjectDates(preferredStart, preferredEnd, preferredStart.plusDays(14));
        startyear=Integer.toString(dates.get(0).getYear());startmonth=Integer.toString(dates.get(0).getMonthValue()-1);
        endyear=Integer.toString(dates.get(1).getYear());endmonth=Integer.toString(dates.get(1).getMonthValue()-1);
	    project.selectAwardStatus("Applied");
		project.saveproject();
		PlaywrightAssertions.assertThat(page.getByTitle(projname)).isVisible();	
	}
	@Test
	public void switchClient() {
		ProjectPage project=new ProjectPage(page);
		project.ProjectPagePath(clientname);
		Locator dropdown = page.locator("#client-select");
		int count = dropdown.locator("option").count();
		for (int i = 0; i < count; i++) {
		    String clientName = dropdown.locator("option").nth(i).innerText();
		    System.out.println("Switching to: " + clientName);
		    dropdown.selectOption(
		        new SelectOption().setLabel(clientName)
		    );
		}	
	}
	@Test
	public void emptyFieldValidations() {
		ProjectPage project = openCreateProjectForm();
		project.saveproject();

		assertThat(page.getByText("Project Name is required")).isVisible();
		assertThat(page.getByText("Description is required")).isVisible();
		assertThat(page.getByText("Award Identification Number is required")).isVisible();
		assertThat(page.getByText("UEI Number is required")).isVisible();
		assertThat(page.getByText("Start Date is required")).isVisible();
		assertThat(page.getByText("End Date is required")).isVisible();
		assertThat(page.getByText("Award Received Date is")).isVisible();
		assertThat(page.getByText("Award Status is required")).isVisible();
	}

	@DataProvider
	public Object[][] malformedUeiNumbers() {
		return new Object[][] {
			{ "ABCD1234567" },
			{ "ABCD1234567!" }
		};
	}

	@Test(dataProvider = "malformedUeiNumbers")
	public void rejectsMalformedUei(String uei) {
		ProjectPage project = openCreateProjectForm();
		project.ueiNumber(uei);
		project.saveproject();

		assertThat(page.getByText("UEI must be 12 uppercase alphanumeric characters")).isVisible();
	}

	@Test
	public void cancelDiscardsUnsavedProjectName() {
		ProjectPage project = openCreateProjectForm();
		Locator projectName = page.locator("#projectName");
		String draftName = "Unsaved test project";
		project.projectName(draftName);
		assertThat(projectName).hasValue(draftName);

		project.cancelButton();
		assertThat(projectName).isHidden();
		project.createProjectButton();
		assertThat(projectName).hasValue("");
	}

	private ProjectPage openCreateProjectForm() {
		ProjectPage project = new ProjectPage(page);
		String configuredClient = System.getProperty("grants.test.client");
		if (configuredClient == null) {
			ClientsPage clients = new ClientsPage(page);
			clients.clientspagePath();
			Locator firstClient = clients.getAllClientCards().first().getByRole(AriaRole.HEADING);
			assertThat(firstClient).isVisible();
			firstClient.click();
		} else {
			project.ProjectPagePath(configuredClient);
		}
		project.createProjectButton();
		return project;
	}
	@Test
	public void ManageReports() {
		ProjectPage project=new ProjectPage(page);
		project.ProjectPagePath(clientname);
		String projname = "project-1";
		project.manageReports(projname);
	}
}
