package tests;
import java.util.Locale;
import java.util.UUID;
import org.testng.annotations.Test;
import base.AuthenticatedBaseTest;
//import base.BaseTest;
public class GrantsEndToEndTest extends AuthenticatedBaseTest{
	@Test
	public void Grants() {
	String runId = UUID.randomUUID().toString().replace("-", "").substring(0, 12);
	String clientname = "test-client-" + runId;
	String projname = "test-project-" + runId;
	String awardId = "QA-" + runId.toUpperCase(Locale.ROOT);
	System.out.println("Grants run " + runId + " uses client " + clientname + ", project " + projname + ", and award ID " + awardId);
	/*LoginTest login=new LoginTest(page);
	login.validLogin();*/
	ClientsTest client=new ClientsTest(page);
	client.clientCreation(clientname);
	System.out.println("created client");
	ProjectTest project=new ProjectTest(page);
	project.createProject(projname, clientname, awardId);
	String startyear=project.startyear;
	String startmonth=project.startmonth;
	System.out.println(startyear+" "+startmonth);
	String endyear=project.endyear;
	String endmonth=project.endmonth;
	System.out.println(endyear+" "+endmonth);
	ManageReportsTest report=new ManageReportsTest(page);
	report.Baseline_Report(projname);
	System.out.println("project semi-annual method");
	report.Semi_annual_report();
	report.annualReportDraft();
	}
	//@Test
	public void test() {		
	}
}
