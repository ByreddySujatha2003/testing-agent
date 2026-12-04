package tests;
import org.testng.Assert;
import org.testng.annotations.Test;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.assertions.PlaywrightAssertions;
import com.microsoft.playwright.options.AriaRole;
import base.AuthenticatedBaseTest;
//import base.BaseTest;
import pages.DashboardPage;
//import pages.LoginPage;
class DashboardTest extends AuthenticatedBaseTest{
	public DashboardTest(Page page) {
		this.page=page;
	}
	@Test
    public void dashboardDisplay() {
        DashboardPage dashboard=new DashboardPage(page);
        dashboard.openDashboard();
        System.out.println(page.url());
        System.out.println(page.isClosed());
        Assert.assertTrue(dashboard.isLogoVisible());
        Assert.assertTrue(dashboard.welcomeMessage());
        dashboard.totalClients();
        dashboard.openDashboard();
        dashboard.totalProjects();
        dashboard.openDashboard();
        Assert.assertTrue(dashboard.baselinesSubmitted());
        Assert.assertTrue(dashboard.reportsOverdue());
        Assert.assertTrue(dashboard.dueWithin30days());
        Assert.assertTrue(dashboard.activeAwards());
        Assert.assertTrue(dashboard.envClearanceSet());
        Assert.assertTrue(dashboard.expiring());
        Assert.assertTrue(dashboard.newThisMonth());
        Assert.assertTrue(dashboard.portfolioHealthScore());
        Assert.assertTrue(dashboard.reportDeadlines());
        Assert.assertTrue(dashboard.projectStatus());
        Assert.assertTrue(dashboard.quickActions());       
        //page.waitForTimeout(10000);
    }
	@Test
	public void darkorLightMode() {
		DashboardPage dashboard=new DashboardPage(page);
		dashboard.openDashboard();
		String before=dashboard.getCurrentMode();
		System.out.println(before);
		if(before.equals("Light")) {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Switch to Dark Mode")).click();
		String after=dashboard.getCurrentMode();
		Assert.assertEquals(after,"Dark");
		System.out.println("after "+after);
		}		
		if(before.equals("Dark")) {
			page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Switch to Light Mode")).click();
			String after=dashboard.getCurrentMode();
			Assert.assertEquals(after,"Light");
			System.out.println("after "+after);
		}
	}
	
	@Test
	public void menuBar() {
		DashboardPage dashboard=new DashboardPage(page);
		dashboard.openDashboard();
		page.waitForTimeout(3000);
		dashboard.toggleSidebar();
		Assert.assertTrue(dashboard.isDashboardVisible(),"Dashboard menu item is not visible");
		Assert.assertTrue(dashboard.isClientsVisible(),"Clients menu item is not visible");
		Assert.assertTrue(dashboard.isSubscriberCountVisible(),"Subscriber Count menu item is not visible");
		//dashboard.menuClose();
		page.waitForTimeout(3000);
	}
	@Test
	public void fullScreenButton() {
		DashboardPage dashboard=new DashboardPage(page);
		dashboard.openDashboard();
		page.waitForTimeout(3000);
		dashboard.toggleFullScreen();
	}
	@Test
	public void logOut() {
		DashboardPage dashboard=new DashboardPage(page);
		dashboard.openDashboard();
		dashboard.logOut();
		PlaywrightAssertions.assertThat(page).hasURL("https://qa.example.test/login/");
	}
}