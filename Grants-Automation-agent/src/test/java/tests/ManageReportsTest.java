package tests;
import java.nio.file.Paths;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.regex.Pattern;

import org.testng.Assert;
import org.testng.annotations.Test;
import com.microsoft.playwright.FileChooser;
import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;
import base.AuthenticatedBaseTest;
import pages.ManageReportsPage;
import pages.ProjectPage;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;
public class ManageReportsTest extends AuthenticatedBaseTest{
	public int actualreportcount=0;
	public ManageReportsTest(Page page) {
		this.page=page;
	}
	ManageReportsPage report;
	/*ProjectTest proj=new ProjectTest(page);
	String startyear=proj.startmonth;
	String startmonth=proj.startyear;
	String endyear=proj.endyear;
	String endmonth=proj.endmonth;
	String projname="project-3";
	String clientname="Test-Client";*/
	@Test(priority=2)
	public void uploadSF_424C(String projname,String clientname) {
		report=new ManageReportsPage(page);
		report.ManageReportsPath(projname,clientname);
		FileChooser filechooser=page.waitForFileChooser(()->{report.uploadButton();
		});
		filechooser.setFiles(Paths.get("$HOME/Downloads/Example SF 424C.xlsx"));
		System.out.println("file uploaded successfully");
		FileChooser filechooser1=page.waitForFileChooser(()->{report.replaceUplaodedFile();
		});
		filechooser1.setFiles(Paths.get("$HOME/Downloads/Example SF 424C.xlsx"));
		System.out.println("file replaced successfully");
		report.downloadUploadedFile();
		report.deleteUploadedFile();
		report.cancelFileDeletion();
		report.deleteUploadedFile();
		report.confirmfileDeletion();
	}
	@Test(priority=1)
	public void ProjectDetails(String projname,String clientname) {
		page.locator("tr").filter(new Locator.FilterOptions().setHas(page.getByTitle(projname))).locator("button[title='Edit Project']").click();
		String uei=page.locator("#ueiNumber").inputValue();
		String awardId=page.locator("#awardIdentificationNumber").inputValue();
		String startdate=page.getByText("Period of Performance Start Date").locator("xpath=..").locator("button").innerText();
		String awarddate=page.getByText("Award Received Date ").locator("xpath=..").locator("button").innerText();
		String enddate=page.getByText("Period of Performance End Date").locator("xpath=..").locator("button").innerText();
		page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Cancel")).click();
		Locator projectRow = page.getByRole(AriaRole.ROW).filter(new Locator.FilterOptions().setHasText(projname));
		projectRow.locator("button[title='Manage Reports']").click();
		Assert.assertEquals(page.locator("h3:has-text('UEI Number') + p").innerText(), uei);
		Assert.assertEquals(page.locator("h3:has-text('Award Identification Number') + p").innerText(), awardId);
		Assert.assertEquals(page.locator("h3:has-text('Award Received (MM/DD/YYYY)') + p").innerText(), awarddate);
		Assert.assertEquals(page.locator("h3:has-text('Start Date (MM/DD/YYYY)') + p").innerText(), startdate);
		Assert.assertEquals(page.locator("h3:has-text('End Date (MM/DD/YYYY)') + p").innerText(), enddate);
		System.out.println("all project details are matched");
	}
	@Test(priority=3)
	public void Baseline_Report(String projname) {
		report=new ManageReportsPage(page);
		report.openProjectReports(projname);
		System.out.println("Baseline report columns: " + report.countColumns());
		report.createBaselineReport();
		report.BRmilestones();
		report.saveButton();
		report.assertSectionComplete("Milestones");
		System.out.println("Milestones section completed successfully");
		report.BRnetwork();
		report.saveButton();
		report.assertSectionComplete("Network");
		System.out.println("network section completed successfully");
		report.BRinfrastructure();
		report.saveButton();
		report.assertSectionComplete("Infrastructure");
		System.out.println("infra section completed successfully");
		report.BRworkforce();
		report.saveButton();
		report.assertSectionComplete("Workforce");
		System.out.println("workforce section completed successfully");
		String orgname="TCS";
		report.BRcollaborators("asfdsd",orgname,"qa-user5@example.test","Funded Collaboration");
		report.BRcollaborators("fghsd","isowhiz","qa-user6@example.test","Funded Collaboration");
		report.collabscount();
		report.saveButton();
		report.assertSectionComplete("Collaborators");
		System.out.println("collab section completed successfully");
		report.BRcertification("sdfsa", "4872742347","qa-user7@example.test","11/25/2026","sdfasdf");
		report.saveButton();
		report.assertSectionComplete("Certification");
		System.out.println("certification section completed successfully");
		page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Close report")).click();
		report.CompleteReport();
		boolean envclearancedate=page.getByRole(AriaRole.HEADING,new Page.GetByRoleOptions().setName("Environmental Clearance Date Required")).isVisible();
		if(envclearancedate) {
			System.out.println("environmental clearance date is required");
			page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Edit Project")).click();
			page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Select date")).click();
			ProjectPage project=new ProjectPage(page);
			project.selectCalendarDate("11","21","2026");
		    page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Update")).click();
		    System.out.println("environmental clearance date is updated");
			report.openProjectReports(projname);
		    page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Complete Report")).click();
		    page.waitForTimeout(3000);
		}
		page.locator("button:has-text('Complete Report')").nth(1).click();
		Locator baselineStatus=page.locator("div:has(>h3:text-is('Baseline Report'))>span");
		assertThat(baselineStatus).hasText(Pattern.compile("^(?:Not Yet Due|(?:✓\\s*)?Submitted)$"));
		report.downBaselineReport();
	}
	@Test(priority=4)
	public void Semi_annual_report() {
		int expectedReports = report.columncount;
		Assert.assertTrue(expectedReports > 0, "The project must have at least one semiannual reporting period");
		actualreportcount = 0;
		execute_Semi_Annual_Report("Technical");
		Assert.assertEquals(actualreportcount, expectedReports, "Technical report periods processed");
		Assert.assertEquals(report.Tcmpltdreportcount, expectedReports, "Technical reports completed and downloaded");
		actualreportcount = 0;
		execute_Semi_Annual_Report("Financial");
		Assert.assertEquals(actualreportcount, expectedReports, "Financial report periods processed");
		Assert.assertEquals(report.Fcmpltdreportcount, expectedReports, "Financial reports completed and downloaded");
	}

	public void annualReportDraft() {
		int startYear = report.startyear;
		int startMonth = report.startmonth;
		int endYear = report.endyear;
		int endMonth = report.endmonth;
		for (int year = startYear; year <= endYear; year++) {
			if (year == startYear && year == endYear) {
				if (startMonth <= 4 && endMonth >= 4) {
					report.createAnnualReportDraft(year, "Apr");
				}
			} else if (year == startYear) {
				if (startMonth <= 4) {
					report.createAnnualReportDraft(year, "Apr");
				}
			} else if (year < endYear || endMonth >= 4) {
				report.createAnnualReportDraft(year, "Apr");
			}
		}

		if (endMonth != 4) {
			LocalDate endDate = LocalDate.parse(report.projDetails("End Date (MM/DD/YYYY)").trim(),
					DateTimeFormatter.ofPattern("M/d/uuuu"));
			report.createFinalAnnualReportDraft(endDate.plusDays(1));
		}
	}

	private void execute_Semi_Annual_Report(String reportType){
		int startYear = report.startyear;
		int startMonth = report.startmonth;
		int endYear = report.endyear;
		int endMonth = report.endmonth;
		for(int year=startYear;year<=endYear;year++) {
			if (year == startYear && year == endYear) {
				if(startMonth<=3) {
					System.out.println("april report");
					report.createSemiAnnualReport(year,"Apr",reportType);
					actualreportcount++;
				}
				if(startMonth<=9&&endMonth>=4) {
					System.out.println("opened "+year+"file of month "+startMonth);
					report.createSemiAnnualReport(year,"Oct",reportType);
					actualreportcount++;
				}
				if(endMonth>=10) {
					System.out.println("october report");
					report.createSemiAnnualReport(year+1,"Apr",reportType);
					actualreportcount++;
				}
			}
			else if (year == startYear) {
				if(startMonth<=3) {
					System.out.println("april report");
					report.createSemiAnnualReport(year, "Apr",reportType);
					actualreportcount++;
				}
				if(startMonth<=9) {
					System.out.println("october report");
					report.createSemiAnnualReport(year,"Oct",reportType);
					actualreportcount++;
				}
			}
			else if(year!=endYear && year!=startYear) {
				System.out.println("april report");
				report.createSemiAnnualReport(year,"Apr",reportType);
				actualreportcount++;
				System.out.println("october report");
				report.createSemiAnnualReport(year, "Oct",reportType);
				actualreportcount++;
			}
			else if (year == endYear) {
			    if (endMonth >= 1) {
			    	System.out.println("april report");
			    	report.createSemiAnnualReport(year, "Apr",reportType);  // March report
			    	actualreportcount++;
			    }
			    if (endMonth >= 4) {
			    	System.out.println("october report");
			    	report.createSemiAnnualReport(year,"Oct",reportType); // October report
			    	actualreportcount++;
			    }
			    if(endMonth>9) {
			    	System.out.println("april report");
			    	report.createSemiAnnualReport(year+1,"Apr",reportType);
			    	actualreportcount++;
			    }
			}
		}
	}
}
