package pages;
import com.microsoft.playwright.Download;
import com.microsoft.playwright.Locator;
//import com.microsoft.playwright.Locator.SelectTextOptions;
import com.microsoft.playwright.assertions.LocatorAssertions.HasTextOptions;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
//import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;
import org.testng.Assert;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;
import com.microsoft.playwright.options.SelectOption;
public class ManageReportsPage {
	private Page page;
	public int collabscount,Tcmpltdreportcount=0,Fcmpltdreportcount=0;
	String value[] = { "10", "20", "30", "40", "50", "60", "70", "80", "85", "90", "95", "100" };
	public ManageReportsPage(Page page) {
		this.page = page;
	}
	public void ManageReportsPath(String projname, String clientname) {
		DashboardPage dashboard = new DashboardPage(page);
		dashboard.openDashboard();
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Clients").setExact(true)).click();
		page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName(clientname)).click();
		openProjectReports(projname);
	}
	public void openProjectReports(String projectName) {
		Locator projectTitle = page.getByTitle(projectName, new Page.GetByTitleOptions().setExact(true));
		Locator projectRow = page.getByRole(AriaRole.ROW).filter(new Locator.FilterOptions().setHas(projectTitle));
		projectRow.locator("button[title='Manage Reports']").click();
	}
	public void uploadButton() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Upload").setExact(true)).click();
	}
	public void replaceUplaodedFile() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Replace").setExact(true)).click();
	}
	public void downloadUploadedFile() {
		page.getByTitle("Download file").click();
	}
	public void deleteUploadedFile() {
		page.getByTitle("Delete file").click();
	}
	public void confirmfileDeletion() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Delete").setExact(true)).click();
	}
	public void cancelFileDeletion() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Cancel")).click();
	}
	public String projDetails(String fieldName) {
		return page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName(fieldName).setExact(true))
				.locator("xpath=following-sibling::p[1]").innerText();
	}
	public void createBaselineReport() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Create Baseline Report")).click();
	}
	public void closeReport() {
		page.getByLabel("Close report").click();
	}
	public void CompleteReport() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Complete Report")).click();
	}
	public void uploadExcel(String filePath) {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Upload Excel")).click();
		page.locator("input[type='file']").setInputFiles(Paths.get(filePath));
	}
	public void downBaselineReport() {
		Locator downloadButton = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Download Baseline Report"));
		downloadReport(downloadButton, "Baseline report");
	}
	public void viewBaselineReport() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("View Baseline Report")).click();
	}
	public int columncount, startyear, startmonth, endyear, endmonth;
	public int countColumns() {
		String startdate = projDetails("Start Date (MM/DD/YYYY)");
		startmonth = Integer.parseInt(startdate.split("/")[0]);
		startyear = Integer.parseInt(startdate.split("/")[2]);
		String enddate = projDetails("End Date (MM/DD/YYYY)");
		endmonth = Integer.parseInt(enddate.split("/")[0]);
		endyear = Integer.parseInt(enddate.split("/")[2]);
		columncount = 0;
		for (int year = startyear; year <= endyear; year++) {
			if (year == startyear && year == endyear) {
				if (startmonth <= 3) {
					columncount++;
				}
				if (startmonth <= 9 && endmonth >= 4) {
					columncount++;
				}
				if (endmonth >= 10) {
					columncount++;
				}
			} else if (year == startyear && year != endyear) {
				if (startmonth <= 3) {
					columncount++;
				}
				if (startmonth <= 9) {
					columncount++;
				}
			} else if (year != startyear && year != endyear) {
				columncount += 2;
			} else if (year == endyear) {
				if (endmonth >= 1) {
					columncount++;
				}
				if (endmonth >= 4) {
					columncount++;
				}
				if (endmonth > 9) {
					columncount++;
				}
			}
		}
		return columncount;
	}
	public void BRmilestones() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Milestones")).click();
		for (int i = 0; i <= 10; i++) {
			for (int j = 0; j < columncount; j++) {
				if (j == columncount - 1) {
					page.locator("#baseline-milestone-" + i + "-period-" + j).fill("100");
				} else {
					page.locator("#baseline-milestone-" + i + "-period-" + j).fill(value[j]);
				}
			}
		}
	}
	public void BRnetwork() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Network")).click();
		for (int i = 0; i <= 8; i++) {
			BRmileOption(i, "Last-Mile");
			for (int j = 0; j < columncount; j++) {
				if (j == columncount - 1) {
					page.locator("#baseline-network-" + i + "-period-" + j).fill("100");
				} else {
					page.locator("#baseline-network-" + i + "-period-" + j).fill(value[j]);
				}
			}
		}
	}
	public void BRmileOption(int i, String option) {
		page.locator("#baseline-network-" + i + "-mile-type").selectOption(option);
	}
	public void BRinfrastructure() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Infrastructure")).click();
		String value = "10";
		String id = page.locator("input[id^='baseline-indicator-']").first().getAttribute("id");
		int l3 = Integer.parseInt(id.substring(id.lastIndexOf("-") + 1));
		int temp = l3;
		int l2 = 25, l1 = 10;
		for (int i = 0; i <= 7; i++) {
			for (int j = 0; j < columncount; j++) {
				if (j == columncount) {
					page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Infrastructure")).click();
					page.locator("#baseline-indicator-" + l1 + "-" + l2 + "-" + temp).fill(value);
				} else {
					page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Infrastructure")).click();
					page.locator("#baseline-indicator-" + l1 + "-" + l2 + "-" + temp).fill(value);
				}
				temp = temp + 1;
			}
			if (i == 3 || i == 5) {
				l1 = l1 + 1;
			}
			l2++;
			temp = l3;
		}
	}
	public void BRworkforce() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Workforce")).click();
		for (int i = 1; i <= 3; i++) {
			for (int j = 0; j < columncount; j++) {
				String value[] = { "10", "20", "30", "40", "50", "60", "70", "80", "100" };
				if (j == columncount - 1) {

					page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Workforce")).click();
					page.locator("#baseline-workforce-" + i + "-period-" + j).fill("100");
				} else {
					page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Workforce")).click();
					page.locator("#baseline-workforce-" + i + "-period-" + j).fill(value[j]);
				}
			}
		}
	}
	public void BRcollaborators(String orgname, String pocname, String pocemail, String status) {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Collaborators")).click();
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Collaborators")).click();
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("+ Add Collaborator")).click();
		page.locator("#collaborator-organization-type").selectOption("Subrecipient");
		page.locator("#collaborator-organization-name").fill(orgname);
		page.locator("#collaborator-poc-name").fill(pocname);
		page.locator("#collaborator-poc-email").fill(pocemail);
		page.locator("#collaborator-funding-status").selectOption(status);
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Add Collaborator")).click();
	}
	//List<String> baselinecollaborators = new ArrayList<>();
	public void collabscount() {
		Locator collaboratorTable = page.locator("table.w-full.border-collapse.text-xs");
		Locator collaboratorRows = collaboratorTable.locator("tbody tr");
		collabscount = collaboratorRows.count();
		System.out.println("Total collaborators: " + collabscount);
	}
	public void BRcertification(String name, String num, String email, String dd, String signature) {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Certification")).click();
		page.locator("#certification-name-title").fill(name);
		page.locator("#certification-telephone").fill(num);
		page.locator("#certification-email").fill(email);
		page.locator("button[aria-haspopup='dialog']").first().click();
		new ProjectPage(page).selectCalendarDate("10", "November 1st, 2026", "2026");
		page.locator("#certification-signature").fill(signature);
	}
	public void saveButton() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Save")).click();
	}

	public void assertSectionComplete(String sectionName) {
		Locator checkmark = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName(sectionName))
				.locator("svg title");
		assertThat(checkmark).hasText("Section complete", new HasTextOptions().setTimeout(10000));
	}
	public void goToNextMonth() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Go to the Next Month")).click();
	}
	public void goToPreviousMonth() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Go to the Next Month")).click();
	}
	public void createSemiAnnualReport(int year, String month,String reportType) {
		String heading;
		if(reportType.equals("Technical")) {
			heading="Semi-Annual Technical Performance Reports";
			Locator reportHeading = page.getByText(heading,new Page.GetByTextOptions().setExact(true));
			Locator technicalReport = reportHeading.locator("xpath=ancestor::div[contains(@class,'rounded-2xl')][1]");
			technicalReport.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName(String.valueOf(year)).setExact(true)).click();
			Locator reportRow = reportRowForPeriod(technicalReport, month, year);
			Locator createButton = reportRow.getByRole(AriaRole.BUTTON,new Locator.GetByRoleOptions().setName("Create").setExact(true));
			createButton.click();
			SAmilestone();
			saveButton();
			assertSectionComplete("Milestones");
			SAnetwork();
			saveButton();
			assertSectionComplete("Network");
			SAinfrastructure();
			saveButton();
			assertSectionComplete("Infrastructure");
			SAworkforce();
			saveButton();
			assertSectionComplete("Workforce");
			SAcollaborators();
			saveButton();
			assertSectionComplete("Collaborators");
			SAbudget();
			saveButton();
			assertSectionComplete("Budget");
			SAcertifications("client-a", "(487) 274-2347", "qa-user2@example.test", "sdfasdf");
			saveButton();
			page.waitForTimeout(2000);
			assertSectionComplete("Certification");
			SABABAaddendum("dfas", "Radio", "3234444243", "fsdfadf", "dfa4fgrg", "china", "10");
			saveButton();
			assertSectionComplete("BABA Addendum");
			completeAndDownloadSemiAnnualReport(reportRow, reportType, month, year);
			Tcmpltdreportcount++;
			System.out.println("technical reports cmpltd: "+Tcmpltdreportcount);
		}
		else if(reportType.equals("Financial")) {
			heading="Semi-Annual Financial Reports";
			Locator reportHeading = page.getByText(heading,new Page.GetByTextOptions().setExact(true));
			Locator technicalReport = reportHeading.locator("xpath=ancestor::div[contains(@class,'rounded-2xl')][1]");
			technicalReport.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName(String.valueOf(year)).setExact(true)).click();
			Locator reportRow = reportRowForPeriod(technicalReport, month, year);
			Locator createButton = reportRow.getByRole(AriaRole.BUTTON,new Locator.GetByRoleOptions().setName("Create").setExact(true));
			createButton.click();
			SAReportDetails();
			saveButton();
			assertSectionComplete("Report Details");
			SAFinancialTransactions();
			saveButton();
			assertSectionComplete("Financial Transactions");
			SAIndirectExpense();
			saveButton();
			assertSectionComplete("Indirect Expense");
			SARemarks();
			saveButton();
			assertSectionComplete("Remarks & Attachments");
			SAcertifications("client-a", "(487) 274-2347", "qa-user2@example.test", "sdfasdf");
			saveButton();
			page.waitForTimeout(2000);
			assertSectionComplete("Certification");
			completeAndDownloadSemiAnnualReport(reportRow, reportType, month, year);
			Fcmpltdreportcount++;
		}
		else {
			throw new IllegalArgumentException("Invalid report type: "+reportType);
		}	
	}
	private Locator reportRowForPeriod(Locator reportSection, String month, int year) {
		Locator period = page.getByText(month + " " + year, new Page.GetByTextOptions().setExact(true));
		return reportSection.locator("tbody tr").filter(new Locator.FilterOptions().setHas(period));
	}
	private void completeAndDownloadSemiAnnualReport(Locator reportRow, String reportType, String month, int year) {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Close report")).click();
		assertThat(reportRow).hasCount(1);
		reportRow.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Complete")).click();
		Locator confirm = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Complete Report").setExact(true));
		confirm.click();
		assertThat(confirm).isHidden();
		assertThat(reportRow.getByRole(AriaRole.CELL).nth(1)).hasText("Submitted");
		Locator downloadButton = reportRow.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Download"));
		downloadReport(downloadButton, reportType + " report for " + month + " " + year);
	}
	private void downloadReport(Locator downloadButton, String reportName) {
		Locator popupTitle = page.getByText("Report is not ready for download", new Page.GetByTextOptions().setExact(true));
		Locator popup = popupTitle.locator("xpath=ancestor::*[.//button[normalize-space(.)='Close']][1]");
		Locator closeButton = popup.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Close").setExact(true));
		Download download = page.waitForDownload(() -> {
			downloadButton.click();
			if (popupTitle.isVisible()) {
				closeButton.click();
				downloadButton.click();
			}
		});
		Assert.assertNull(download.failure(), reportName + " download failed");
	}
	public void SAmilestone() {
		for (int i = 0; i <= 10; i++) {
			page.locator("#technical-milestone-" + i + "-percentage").fill(value[i]);
			page.locator("#technical-milestone-" + i + "-narrative").fill("narrative");
		}
		for (int i = 1; i <= 2; i++) {
			page.locator("#technical-milestone-summary-" + i).fill("narrative");
		}
	}
	public void SAnetwork() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Network")).click();
		for (int i = 0; i <= 8; i++) {
			page.locator("#technical-network-" + i + "-percentage").fill(value[i]);
			page.locator("#technical-network-" + i + "-narrative").fill("narrative");
		}
	}
	public void SAinfrastructure() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Infrastructure")).click();
		int j = 10;
		for (int i = 25; i <= 32; i++) {
			page.locator("#technical-indicator-" + j + "-" + i + "-percentage").fill("10");
			page.locator("#technical-indicator-" + j + "-" + i + "-narrative").fill("narrative");
			if (i == 28) {
				j++;
			}
			if (i == 30) {
				j++;
			}
		}
	}
	public void SAworkforce() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Workforce")).click();
		for (int i = 1; i <= 3; i++) {
			page.locator("#technical-workforce-" + i + "-percentage").fill(value[i]);
			page.locator("#technical-workforce-" + i + "-narrative").fill("narrative");
		}
	}
	public void SAcollaborators() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Collaborators")).click();
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("+ Load from Baseline")).click();
		Locator checkboxes = page.locator("input[id^='baseline-collaborator-']:visible");
		assertThat(checkboxes).hasCount(collabscount);
		Locator addSelected = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Add Selected"));
		assertThat(addSelected).isDisabled();
		for (Locator checkbox : checkboxes.all()) {
			checkbox.check();
		}
		assertThat(addSelected).isEnabled();
		addSelected.click();
	}
	public void SAbudget() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Budget")).click();
		page.waitForTimeout(2000);
		for(int i=1;i<=11;i++) {
			page.locator("#budget-"+i+"-funds-expended").fill("0");		
		}
		page.locator("#budget-13-funds-expended").fill("0");
	}
	public void SAcertifications(String name, String num, String email, String signature) {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Certification")).click();
		page.locator("#certification-name-title").fill(name);
		page.locator("#certification-telephone").fill(num);
		page.locator("#certification-email").fill(email);
		page.locator("button[aria-haspopup='dialog']").first().click();
		new ProjectPage(page).selectCalendarDate("11", "December 1st, 2026", "2026");
		page.locator("#certification-signature").fill(signature);
	}
	public void SABABAaddendum(String manufacturer, String category, String HSCode, String identifier, String lang,String country, String quantity) {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("BABA Addendum")).click();
		page.getByPlaceholder("e.g. Cisco").fill(manufacturer);
		Locator categoryDropdown = page.locator("select").filter(new Locator.FilterOptions().setHas(page.locator("option").filter(new Locator.FilterOptions().setHasText("Select category"))));
		categoryDropdown.selectOption(new SelectOption().setLabel(category));
		page.getByPlaceholder("10-digit code").fill(HSCode);
		page.getByPlaceholder("SKU / Product ID").fill(identifier);
		page.getByPlaceholder("Describe the product function…").fill(lang);
		//page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Select country")).click();
		Locator countryDropdown = page.locator("select").filter(new Locator.FilterOptions().setHasText("Select country"));
		countryDropdown.selectOption(new SelectOption().setLabel("India"));
		page.getByPlaceholder("0",new Page.GetByPlaceholderOptions().setExact(true)).fill(quantity);
	}
	public void SAReportDetails(){
		page.getByPlaceholder("e.g. U.S. Department of Commerce / NTIA").fill("U.S");
		page.getByPlaceholder("12-3456789").fill("12-3456789");
		Locator accounting=page.locator("input[name='basisOfAccounting'][value='Cash']");
		accounting.check();
	}
	public void SAFinancialTransactions() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Financial Transactions")).click();
		Locator amounts = page.locator("input[inputmode='decimal']:not([readonly]):visible");
		assertThat(amounts.first()).isVisible();
		for (Locator amount : amounts.all()) {
			amount.fill("12");
		}
	}
	public void SAIndirectExpense() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Indirect Expense")).click();
		Locator rates = page.getByPlaceholder("0–100", new Page.GetByPlaceholderOptions().setExact(true));
		Locator rateTypes = page.locator("select:visible:enabled");
		assertThat(rates).hasCount(2);
		assertThat(rateTypes).hasCount(2);
		for (int row = 0; row < 2; row++) {
			Locator rateType = rateTypes.nth(row);
			Locator availableOption = rateType.locator("option[value]:not([value='']):not([disabled]):not([hidden])").first();
			rateType.selectOption(availableOption.getAttribute("value"));
			rates.nth(row).fill("10");
		}
		Locator amounts = page.getByPlaceholder("0.00", new Page.GetByPlaceholderOptions().setExact(true));
		assertThat(amounts.first()).isVisible();
		for (Locator amount : amounts.all()) {
			amount.fill("4");
		}
		String[] days = {"12", "16"};
		Locator calendarButtons = page.locator("button[aria-haspopup='dialog']:visible");
		assertThat(calendarButtons).hasCount(4);
		int calendarIndex = 0;
		for (int row = 0; row < 2; row++) {
			for (String day : days) {
				calendarButtons.nth(calendarIndex++).click();
				page.getByLabel("Choose the year").selectOption("2027");
				page.getByLabel("Choose the month").selectOption("11");
				Locator dayButton = page.locator("button").getByText(day, new Locator.GetByTextOptions().setExact(true));
				page.getByRole(AriaRole.GRIDCELL).filter(new Locator.FilterOptions().setHas(dayButton)).click();
			}
		}
	}
	public void SARemarks() {
		Path attachment = Path.of("src", "test", "resources", "fixtures", "financial-remarks.xlsx");
		Assert.assertTrue(Files.isReadable(attachment), "Financial remarks fixture is missing or unreadable: " + attachment);
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Remarks & Attachments")).click();
		page.locator("#remarks-attachments-upload").setInputFiles(attachment);
	}
	private void selectAddendumDate(String fieldName, String expectedDate, String dayLabel) {
		Locator dateField = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName(fieldName));
		if (dateField.innerText().trim().equals(expectedDate)) {
			return;
		}
		dateField.click();
		String calendarId = dateField.getAttribute("aria-controls");
		Locator calendar = page.locator("[role='dialog'][id='" + calendarId + "']");
		calendar.getByLabel("Choose the Year").selectOption("2026");
		calendar.getByLabel("Choose the Month").selectOption("11");
		calendar.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName(dayLabel)).click();
		assertThat(dateField).hasText(expectedDate);
		assertThat(calendar).isHidden();
	}
	private Locator annualReportSection() {
		return page.getByText("Annual Report", new Page.GetByTextOptions().setExact(true))
				.locator("xpath=ancestor::div[.//tbody][1]");
	}
	public void createAnnualReportDraft(int year, String month) {
		Locator reportRow = reportRowForPeriod(annualReportSection(), month, year);
		fillAnnualReportDraft(reportRow);
	}
	public void createFinalAnnualReportDraft(LocalDate dueDate) {
		String displayDate = dueDate.format(DateTimeFormatter.ofPattern("MM-dd-uuuu"));
		Pattern dueDateText = Pattern.compile("^" + displayDate.replace("-", "[/-]") + "$");
		Locator dueDateCell = page.getByRole(AriaRole.CELL, new Page.GetByRoleOptions().setName(dueDateText));
		Locator reportRow = annualReportSection().locator("tbody tr")
				.filter(new Locator.FilterOptions().setHas(dueDateCell));
		fillAnnualReportDraft(reportRow);
	}
	private void fillAnnualReportDraft(Locator reportRow) {
		assertThat(reportRow).hasCount(1);
		System.out.println("Opening Annual Report draft for " + reportRow.getByRole(AriaRole.CELL).first().innerText());
		reportRow.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Create").setExact(true)).click();
		//all addendum sections logic
		for (String addendum : List.of("Addendum A", "Addendum B", "Addendum C")) {
			page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName(addendum)).click();
			assertThat(page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName(addendum).setExact(true))).isVisible();
			Locator cardView = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Card View").setExact(true));
			cardView.click();
			page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Location ID, row")).fill("ID123");
			page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Street Address, row")).fill("hyderabad");
			page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("City, row")).fill("hyderabad");
			page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("State, row")).fill("telangana");
			page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("ZIP, row")).fill("12345");
			page.getByRole(AriaRole.SPINBUTTON, new Page.GetByRoleOptions().setName("Latitude, row")).fill("28");
			page.getByRole(AriaRole.SPINBUTTON, new Page.GetByRoleOptions().setName("Longitude, row")).fill("32");
			page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Census Block Group, row")).fill("1232");
			page.getByRole(AriaRole.SPINBUTTON, new Page.GetByRoleOptions().setName("# of Units, row")).fill("34");
			page.getByRole(AriaRole.SPINBUTTON, new Page.GetByRoleOptions().setName("Fixed Technology Code, row")).fill("4");
			selectAddendumDate("Open For Sale (OFS) Date, row", "12/10/2026", "Thursday, December 10th, 2026");
			selectAddendumDate("Deployed Date, row", "12/17/2026", "Thursday, December 17th, 2026");
			page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Provider ID, row")).fill("afaf");
			page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("Brand Name, row")).fill("asdfsdf");
			page.getByRole(AriaRole.SPINBUTTON, new Page.GetByRoleOptions().setName("Max Down, row")).fill("34");
			page.getByRole(AriaRole.SPINBUTTON, new Page.GetByRoleOptions().setName("Max Up, row")).fill("34");
			if (addendum.equals("Addendum C")) {
				page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName("CAI Type")).fill("Library");
			}

			page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Table View").setExact(true)).click();
			assertThat(page.getByRole(AriaRole.COLUMNHEADER, new Page.GetByRoleOptions().setName("Location ID"))).isVisible();
			cardView.click();
			saveButton();
			assertSectionComplete(addendum);
			System.out.println(addendum + " saved and marked complete");
		}
		SAcertifications("client-a", "(487) 274-2347", "qa-user2@example.test", "sdfasdf");
		saveButton();
		assertSectionComplete("Certification");
		System.out.println("Annual Certification saved and marked complete");
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Annual Report")).click();
		Locator answers = page.getByPlaceholder("Enter your answer here (600 words or less)...", new Page.GetByPlaceholderOptions().setExact(true));
		assertThat(answers.first()).isVisible();
		for (Locator answer : answers.all()) {
			answer.fill("Synthetic QA response for annual report testing.");
		}

		Locator evidenceQuestion = answers.first().locator("xpath=ancestor::div[.//input[@type='file']][1]");
		evidenceQuestion.locator("input[type='file']")
				.setInputFiles(Path.of("$HOME/Downloads/SHPfiles/drops_CopyFeatures.shp"));
		saveButton();
		closeReport();
	}
}
