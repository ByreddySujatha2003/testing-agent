package tests;
import java.util.regex.Pattern;

import org.testng.Assert;
import org.testng.annotations.Test;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.assertions.PlaywrightAssertions;
import base.AuthenticatedBaseTest;
//import base.BaseTest;
import pages.DashboardPage;
//import pages.LoginPage;
public class DashboardTest extends AuthenticatedBaseTest{
	public DashboardTest() {
	}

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
		DashboardPage dashboard = new DashboardPage(page);
		dashboard.openDashboard();
		dashboard.switchTheme();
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
		DashboardPage dashboard = new DashboardPage(page);
		dashboard.openDashboard();
		dashboard.enterFullScreen();
		recordStep("Entered full screen.");
		dashboard.exitFullScreen();
		recordStep("Exited full screen and returned to the normal browser view.");
	}
	@Test
	public void logOut() {
		DashboardPage dashboard=new DashboardPage(page);
		dashboard.logOut();
		assertSignedOut();
		dashboard.openDashboard();
		assertSignedOut();
	}

	private void assertSignedOut() {
		PlaywrightAssertions.assertThat(page).hasURL(Pattern.compile("/login/?(?:[?#].*)?$"));
		PlaywrightAssertions.assertThat(page.locator("#email")).isVisible();
	}
}
