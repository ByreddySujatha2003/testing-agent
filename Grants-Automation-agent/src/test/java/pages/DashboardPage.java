package pages;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;

import java.util.regex.Pattern;

import org.testng.Assert;
public class DashboardPage {
	Page page;
	public DashboardPage(Page page) {
		this.page=page;
    }
	public void openDashboard() {
	    page.navigate("https://qa.example.test/dashboard/");
	}
	public boolean dashboardLoading() {
		return page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName("Welcome back, Sujatha Byreddy!")).isVisible();
	}
	public boolean isLogoVisible() {  
		return page.getByAltText("AI Planet").isVisible();
	}
	public boolean welcomeMessage() {
		return page.getByText("Welcome back, ").isVisible();
	}
	public void menuOpen() {
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Expand sidebar")).click();
	}
	public void toggleSidebar() {
	    Locator expandButton = page.getByRole(
	        AriaRole.BUTTON,
	        new Page.GetByRoleOptions().setName("Expand sidebar")
	    );
	    Locator collapseButton = page.getByRole(
	        AriaRole.BUTTON,
	        new Page.GetByRoleOptions().setName("Collapse sidebar")
	    );
	    if (collapseButton.isVisible()) {
	        // Sidebar is already open
	        Assert.assertTrue(isDashboardVisible(),"Dashboard menu is not visible");
	        Assert.assertTrue(isClientsVisible(),"Clients menu is not visible");
	        menuClose();
	        System.out.println("Sidebar was open, now closed");
	    } else if (expandButton.isVisible()) {
	        // Sidebar is closed
	        menuOpen();
	        System.out.println("Sidebar was closed, now open");
	        Assert.assertTrue(isDashboardVisible(),"Dashboard menu is not visible after opening sidebar");
	        Assert.assertTrue(isClientsVisible(),"Clients menu is not visible after opening sidebar");
	        Assert.assertTrue(isSubscriberCountVisible(),"Subsciber count menu is not visible after opening sidebar");
	    } else {
	        throw new RuntimeException("Sidebar toggle button not found");
	    }
	}

	public void enterFullScreen() {
        // Chrome rejects Fullscreen API requests from a background automation window.
        page.bringToFront();
		Locator header = page.getByRole(AriaRole.BANNER);
		Locator enter = header.getByTitle("Enter Full Screen", new Locator.GetByTitleOptions().setExact(true));
		assertThat(enter).isVisible();
		enter.click();
		assertThat(page.locator(":fullscreen")).hasCount(1);
	}

	public void exitFullScreen() {
        page.bringToFront();
		Locator header = page.getByRole(AriaRole.BANNER);
		Locator exit = header.getByTitle("Exit Full Screen", new Locator.GetByTitleOptions().setExact(true));
		assertThat(exit).isVisible();
		exit.click();
		assertThat(page.locator(":fullscreen")).hasCount(0);
		assertThat(header.getByTitle("Enter Full Screen", new Locator.GetByTitleOptions().setExact(true))).isVisible();
	}

	public boolean isDashboardVisible() {
		return page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Dashboard")).isVisible();
	}
	public boolean isClientsVisible() {
	    return page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName("Clients").setExact(true)).isVisible();
	}
	public boolean isSubscriberCountVisible() {
		return page.getByRole(AriaRole.NAVIGATION).getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Subscriber Count")).isVisible();		
	}
	public void menuClose() {
	    page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Collapse sidebar")).click();
	}
	public boolean totalClients() {
	    page.getByText("Total Clients").click();

	    return page.url().contains("/clients/");
	}
	public void totalProjects() {
		page.getByText("Total Projects").click();
		//page.waitForTimeout(4000);
		
		boolean totalProjects = page.url()
		        .equals("https://qa.example.test/projects/");
		System.out.println("total projects working " + totalProjects);
	}
	public boolean baselinesSubmitted() {
		return page.getByText("Baselines Submitted").isVisible();
	}
	public boolean reportsOverdue() {
		return page.getByText("Reports Overdue").isVisible();	
	}
	public boolean dueWithin30days() {
		return page.getByText("Due Within 30 Days").isVisible();
	}
	public boolean activeAwards() {
		return page.getByText("Active Awards").isVisible();
	}
	public boolean envClearanceSet() {
		return page.getByText("Env. Clearances Set").isVisible();
	}
	public boolean expiring() {
		return page.getByText("Expiring ≤ 60 Days").isVisible();
	}
	public boolean newThisMonth() {
		return page.getByText("New This Month").isVisible();
	}
	public boolean portfolioHealthScore() {
		return page.getByText("Portfolio Health Score").isVisible();
	}
	public boolean reportDeadlines() {
		return page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName("Report Deadlines")).isVisible();
	}
	public boolean projectStatus() {
		return page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName("Project Status")).isVisible();
	}
	public boolean quickActions() {
		return page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName("Quick Actions")).isVisible();
	}

	public void switchTheme() {
		Locator theme = page.getByRole(AriaRole.BANNER)
				.getByTitle(Pattern.compile("^Switch to (Dark|Light) Mode$"));
		assertThat(theme).isVisible();
		String before = theme.getAttribute("title");
		theme.click();
		String expected = "Switch to Dark Mode".equals(before) ? "Switch to Light Mode" : "Switch to Dark Mode";
		assertThat(theme).hasAttribute("title", expected);
	}

	public void logOut() {
		page.locator("header button:not([title]):not([aria-label])").click();
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Logout").setExact(true)).click();
	}
}
