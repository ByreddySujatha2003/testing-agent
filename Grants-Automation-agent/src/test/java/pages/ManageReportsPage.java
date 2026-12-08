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
    private final java.util.List<String> reportCompleted = new java.util.ArrayList<>();
	public int collabscount,Tcmpltdreportcount=0,Fcmpltdreportcount=0;
	String value[] = { "10", "20", "30", "40", "50", "60", "70", "80", "85", "90", "95", "100" };
	public ManageReportsPage(Page page) {
		this.page = page;
        String resume = System.getenv("QA_REPORT_COMPLETED_SECTIONS");
        if (resume != null && !resume.isBlank()) reportCompleted.addAll(java.util.List.of(
                new com.google.gson.Gson().fromJson(resume, String[].class)));
	}
	public void ManageReportsPath(String projname, String clientname) {
		DashboardPage dashboard = new DashboardPage(page);
		dashboard.openDashboard();
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Clients").setExact(true)).click();
		page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName(clientname).setExact(true)).click();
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
    public void assertEnvironmentalClearanceDate(LocalDate date) {
        assertThat(page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions()
                .setName("Environmental Clearance Date (MM/DD/YYYY)").setExact(true))
                .locator("xpath=following-sibling::p[1]"))
                .hasText(date.format(DateTimeFormatter.ofPattern("MM/dd/uuuu")), new HasTextOptions().setTimeout(15000));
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
		downloadReport(downloadButton, "Baseline report", true);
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
        openSection("Milestones");
        fillAllEditableFields();
    }
	public void BRnetwork() {
        openSection("Network");
        fillAllEditableFields();
    }
	public void BRmileOption(int i, String option) {
		page.locator("#baseline-network-" + i + "-mile-type").selectOption(option);
	}
	public void BRinfrastructure() {
        openSection("Infrastructure");
        fillAllEditableFields();
    }
	public void BRworkforce() {
        openSection("Workforce");
        fillAllEditableFields();
    }
	public void BRcollaborators(String orgname, String pocname, String pocemail, String status) {
		openSection("Collaborators");
        Locator existing = collaboratorRows();
        for (String value : java.util.List.of(orgname, pocname, pocemail, status))
            existing = existing.filter(new Locator.FilterOptions().setHas(
                    page.getByRole(AriaRole.CELL, new Page.GetByRoleOptions().setName(value).setExact(true))));
        if (existing.count() > 0) return;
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
        name = System.getenv().getOrDefault("QA_REPORT_NAME_TITLE", name);
        num = System.getenv().getOrDefault("QA_REPORT_TELEPHONE", num);
        email = System.getenv().getOrDefault("QA_REPORT_EMAIL", email);
        signature = System.getenv().getOrDefault("QA_REPORT_SIGNATURE", signature);
		openSection("Certification");
        page.waitForLoadState(com.microsoft.playwright.options.LoadState.NETWORKIDLE);
		page.locator("#certification-name-title").fill(name);
		page.locator("#certification-telephone").fill(num);
		page.locator("#certification-email").fill(email);
        LocalDate certificationDate = LocalDate.parse(System.getenv().getOrDefault("QA_REPORT_CERT_DATE", LocalDate.now().toString()));
        guard().setDate(page.locator("button[aria-haspopup='dialog']:visible").first(), certificationDate);
		page.locator("#certification-signature").fill(signature);
	}
    private final java.util.Map<String, java.util.List<base.ReportFieldGuard.Field>> savedFields = new java.util.LinkedHashMap<>();
    private final java.util.Map<String, java.util.List<String>> savedFiles = new java.util.LinkedHashMap<>();
    private final java.util.Map<String, String> savedCollaborators = new java.util.LinkedHashMap<>();
    private String activeSection = "";

    private base.ReportFieldGuard guard() { return new base.ReportFieldGuard(page); }

    private void openSection(String name) {
        activeSection = name;
        page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName(name)).click();
        guard().ready(name);
    }

    private void fillAllEditableFields() { fillAllEditableFields(false); }
    private void fillAllEditableFields(boolean overwrite) { guard().fill(activeSection, overwrite); }

    public void saveButton() {
        fillAllEditableFields();
        java.util.List<base.ReportFieldGuard.Field> expected = guard().snapshot();
        String collaborators = activeSection.equals("Collaborators") ? collaboratorRows().allInnerTexts().toString() : "";
        java.util.List<String> files = new java.util.ArrayList<>();
        for (Locator input : page.locator("input[type=file]").all()) {
            @SuppressWarnings("unchecked")
            java.util.List<String> names = (java.util.List<String>) input.evaluate("e=>[...e.files].map(f=>f.name)");
            files.addAll(names);
        }
        Locator save = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Save").setExact(true));
        if (save.count() > 0) {
            com.microsoft.playwright.Response response = page.waitForResponse(r ->
                    java.util.List.of("POST", "PUT", "PATCH").contains(r.request().method())
                    && r.url().startsWith(java.net.URI.create(page.url()).resolve("/").toString()),
                    new Page.WaitForResponseOptions().setTimeout(20000), save::click);
            if (!response.ok()) {
                System.out.println("Report section save rejected: " + activeSection + " (HTTP " + response.status() + ")");
                throw new IllegalStateException("QA_REPORT_SAVE_REJECTED");
            }
            page.waitForCondition(() -> Boolean.TRUE.equals(save.evaluateAll("els=>els.length===0 || els.every(e=>!e.disabled)"))
                    && page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName(Pattern.compile("^Saving"))).count() == 0,
                    new Page.WaitForConditionOptions().setTimeout(20000));
        } else if (!activeSection.equals("Collaborators")) {
            throw new IllegalStateException("QA_REPORT_SAVE_UNAVAILABLE");
        }
        guard().ready(activeSection);
        guard().verify(expected);
        savedFields.put(activeSection, expected);
        if (!files.isEmpty()) savedFiles.merge(activeSection, files, (previous, current) -> previous.size() > current.size() ? previous : current);
        if (activeSection.equals("Collaborators")) {
            Locator rows = collaboratorRows();
            assertThat(rows.first()).isVisible(new com.microsoft.playwright.assertions.LocatorAssertions.IsVisibleOptions().setTimeout(15000));
            Assert.assertEquals(rows.allInnerTexts().toString(), collaborators, "Collaborators changed during Save.");
            savedCollaborators.put(activeSection, collaborators);
        }
    }
    private Locator collaboratorRows() {
        return page.locator("table").filter(new Locator.FilterOptions().setHasText("Organization Name"))
                .locator("tbody tr:has(td:nth-child(4))");
    }
    private void fillTechnicalSection(String name) {
        openSection(name);
        fillAllEditableFields();
    }
    public void verifySavedReport(Runnable reopen) {
        reopen.run();
        if (!savedFields.isEmpty()) guard().ready("");
        for (var entry : savedFields.entrySet()) {
            openSection(entry.getKey());
            guard().verify(entry.getValue());
            java.util.Map<String, Long> counts = savedFiles.getOrDefault(entry.getKey(), java.util.List.of()).stream()
                    .collect(java.util.stream.Collectors.groupingBy(f -> f, java.util.stream.Collectors.counting()));
            for (var file : counts.entrySet())
                Assert.assertTrue(page.getByText(file.getKey(), new Page.GetByTextOptions().setExact(false)).count() >= file.getValue(),
                        "A saved report attachment is missing after reopening: " + file.getKey());
            if (savedCollaborators.containsKey(entry.getKey()))
                Assert.assertEquals(collaboratorRows().allInnerTexts().toString(), savedCollaborators.get(entry.getKey()),
                        "Saved collaborators changed after reopening the report.");
            downloadStepUnchecked("Reopened report and verified all " + entry.getValue().size() + " saved controls in " + entry.getKey() + ".");
        }
    }
    private void downloadStepUnchecked(String message) {
        try { downloadStep(message); } catch (java.io.IOException error) { throw new IllegalStateException(error); }
    }

    private void reportProgress(String step) {
        String target = System.getProperty("qa.run.data.file");
        if (target == null) return;
        try {
            Files.writeString(Path.of(target), new com.google.gson.Gson().toJson(
                    java.util.Map.of("active_step", step, "completed_steps", reportCompleted)));
        } catch (java.io.IOException error) {
            throw new IllegalStateException("Could not save report progress.", error);
        }
    }

    private void reportStep(String name, Runnable fill) {
        reportProgress(name);
        fill.run();
        saveButton();
        assertSectionComplete(name);
        if (!reportCompleted.contains(name)) reportCompleted.add(name);
        reportProgress(name + " saved");
        System.out.println("Saved all fields in " + name);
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
    public void createSemiAnnualReport(int year, String month, String reportType) {
        fillSemiAnnualReportDraft(year, month, reportType);
        String heading = reportType.equals("Technical") ? "Semi-Annual Technical Performance Reports" : "Semi-Annual Financial Reports";
        Locator section = page.getByText(heading, new Page.GetByTextOptions().setExact(true))
                .locator("xpath=ancestor::div[contains(@class,'rounded-2xl')][1]");
        Locator row = reportRowForPeriod(section, month, year);
        completeAndDownloadSemiAnnualReport(row, reportType, month, year);
        if (reportType.equals("Technical")) Tcmpltdreportcount++; else Fcmpltdreportcount++;
    }

    public void fillSemiAnnualReportDraft(int year, String month, String reportType) {
        String heading = reportType.equals("Technical") ? "Semi-Annual Technical Performance Reports" : "Semi-Annual Financial Reports";
        Locator section = page.getByText(heading, new Page.GetByTextOptions().setExact(true))
                .locator("xpath=ancestor::div[contains(@class,'rounded-2xl')][1]");
        section.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName(Integer.toString(year)).setExact(true)).click();
        Locator row = reportRowForPeriod(section, month, year);
        row.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Create").setExact(true)).click();
        if (reportType.equals("Technical")) {
            reportStep("Milestones", this::SAmilestone);
            reportStep("Network", this::SAnetwork);
            reportStep("Infrastructure", this::SAinfrastructure);
            reportStep("Workforce", this::SAworkforce);
            reportStep("Collaborators", this::SAcollaborators);
            reportStep("Budget", this::SAbudget);
            reportStep("Certification", () -> SAcertifications("Report Contact", "(202) 555-0140", "report@example.com", "Report Contact"));
            reportStep("BABA Addendum", () -> SABABAaddendum("Sample Manufacturer", "Radio", "3234444243", "Product 10", "Sample product", "India", "10"));
            verifySavedReport(() -> {
                page.reload();
                section.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName(Integer.toString(year)).setExact(true)).click();
                row.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Create").setExact(true)).click();
            });

        } else if (reportType.equals("Financial")) {
            reportStep("Report Details", this::SAReportDetails);
            reportStep("Financial Transactions", this::SAFinancialTransactions);
            reportStep("Indirect Expense", this::SAIndirectExpense);
            reportStep("Remarks & Attachments", this::SARemarks);
            reportStep("Certification", () -> SAcertifications("Report Contact", "(202) 555-0140", "report@example.com", "Report Contact"));
            verifySavedReport(() -> {
                page.reload();
                section.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName(Integer.toString(year)).setExact(true)).click();
                row.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Create").setExact(true)).click();
            });

        } else throw new IllegalArgumentException("Choose Technical or Financial.");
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
    public void downloadSubmittedReport(Locator row, String reportName) {
        downloadReport(row.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Download").setExact(true)), reportName);
    }

    private void downloadReport(Locator downloadButton, String reportName) {
        downloadReport(downloadButton, reportName, false);
    }

    private void downloadReport(Locator downloadButton, String reportName, boolean refreshSubmittedBaseline) {
        long timeout = Long.getLong("qa.report.download.timeout.ms", 120000L);
        long delay = Long.getLong("qa.report.download.retry.ms", 2000L);
        if (timeout <= 0 || delay <= 0) throw new IllegalArgumentException("Report download waits must be positive.");
        long deadline = System.nanoTime() + java.util.concurrent.TimeUnit.MILLISECONDS.toNanos(timeout);
        java.util.concurrent.atomic.AtomicReference<Download> received = new java.util.concurrent.atomic.AtomicReference<>();
        java.util.function.Consumer<Download> listener = received::set;
        Locator notice = page.getByText(Pattern.compile("^Report (?:is )?not ready for download[.!]?$", Pattern.CASE_INSENSITIVE)).first();
        Locator close = notice.locator("xpath=ancestor::*[.//button[normalize-space(.)='Close']][1]")
                .getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Close").setExact(true));
        boolean sawNotReady = false;
        boolean refreshed = false;
        int attempts = 0;
        page.onDownload(listener);
        try {
            if (notice.isVisible()) close.click();
            while (remainingDownloadTime(deadline) > 0) {
                attempts++;
                downloadButton.click(new Locator.ClickOptions().setTimeout(Math.max(1, Math.min(30000, remainingDownloadTime(deadline)))));
                try {
                    page.waitForCondition(() -> received.get() != null || notice.isVisible(),
                            new Page.WaitForConditionOptions().setTimeout(Math.max(1, Math.min(30000, remainingDownloadTime(deadline)))));
                } catch (com.microsoft.playwright.TimeoutError error) {
                    throw new IllegalStateException(sawNotReady ? "QA_REPORT_DOWNLOAD_NOT_READY" : "QA_REPORT_DOWNLOAD_NO_RESPONSE");
                }
                if (received.get() != null) {
                    Download file = received.get();
                    Assert.assertNull(file.failure(), reportName + " download failed");
                    Path downloaded = file.path();
                    Assert.assertTrue(Files.size(downloaded) > 0, reportName + " download was empty");
                    String destination = System.getProperty("qa.download.dir");
                    if (destination != null) {
                        Path directory = Path.of(destination);
                        Files.createDirectories(directory);
                        String filename = reportName.toLowerCase(java.util.Locale.ROOT).replaceAll("[^a-z0-9]+", "-");
                        String suggested = file.suggestedFilename();
                        java.util.regex.Matcher extension = Pattern.compile("(\\.[A-Za-z0-9]{1,8})$").matcher(suggested);
                        String suffix = extension.find() ? extension.group(1).toLowerCase(java.util.Locale.ROOT) : ".bin";
                        Files.copy(downloaded, directory.resolve(filename + suffix), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                    }
                    downloadStep(reportName + " downloaded and verified after " + attempts + " attempt(s).");
                    return;
                }
                sawNotReady = true;
                close.click(new Locator.ClickOptions().setTimeout(Math.max(1, Math.min(10000, remainingDownloadTime(deadline)))));
                if (refreshSubmittedBaseline && !refreshed) {
                    // Grants can render Submitted while the parent's download-permission flag is stale.
                    // Reload only this saved project; never fill or submit the report again here.
                    page.reload(new Page.ReloadOptions().setTimeout(Math.max(1, Math.min(30000, remainingDownloadTime(deadline)))));
                    refreshed = true;
                    page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("View Baseline Report").setExact(true))
                            .waitFor(new Locator.WaitForOptions().setTimeout(Math.max(1, Math.min(30000, remainingDownloadTime(deadline)))));
                }
                downloadStep(reportName + " is not ready. Waiting before retrying this same report download.");
                long pause = Math.min(delay, remainingDownloadTime(deadline));
                if (pause > 0) page.waitForTimeout(pause);
                delay = Math.min(delay * 2, 10000L);
            }
            throw new IllegalStateException(sawNotReady ? "QA_REPORT_DOWNLOAD_NOT_READY" : "QA_REPORT_DOWNLOAD_NO_RESPONSE");
        } catch (com.microsoft.playwright.TimeoutError error) {
            throw new IllegalStateException(sawNotReady ? "QA_REPORT_DOWNLOAD_NOT_READY" : "QA_REPORT_DOWNLOAD_NO_RESPONSE");
        } catch (java.io.IOException error) {
            throw new IllegalStateException("The downloaded report could not be saved locally.", error);
        } finally {
            page.offDownload(listener);
        }
    }

    private long remainingDownloadTime(long deadline) {
        return Math.max(0, java.util.concurrent.TimeUnit.NANOSECONDS.toMillis(deadline - System.nanoTime()));
    }

    private void downloadStep(String message) throws java.io.IOException {
        System.out.println(message);
        String target = System.getProperty("qa.steps.file");
        if (target != null) Files.writeString(Path.of(target), message + "\n",
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
    }
    public void SAmilestone() { fillTechnicalSection("Milestones"); }
    public void SAnetwork() { fillTechnicalSection("Network"); }
    public void SAinfrastructure() { fillTechnicalSection("Infrastructure"); }
    public void SAworkforce() { fillTechnicalSection("Workforce"); }
	public void SAcollaborators() {
		openSection("Collaborators");
        Locator existing = collaboratorRows();
        if (existing.count() > 0) return;
		page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("+ Load from Baseline")).click();
		Locator checkboxes = page.locator("input[id^='baseline-collaborator-']:visible");
		assertThat(checkboxes.first()).isVisible();
        collabscount = checkboxes.count();
		Locator addSelected = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Add Selected"));
		assertThat(addSelected).isDisabled();
		for (Locator checkbox : checkboxes.all()) {
			checkbox.check();
		}
		assertThat(addSelected).isEnabled();
		addSelected.click();
	}
	public void SAbudget() {
        openSection("Budget");
        fillAllEditableFields();
    }
	public void SAcertifications(String name, String num, String email, String signature) {
        name = System.getenv().getOrDefault("QA_REPORT_NAME_TITLE", name);
        num = System.getenv().getOrDefault("QA_REPORT_TELEPHONE", num);
        email = System.getenv().getOrDefault("QA_REPORT_EMAIL", email);
        signature = System.getenv().getOrDefault("QA_REPORT_SIGNATURE", signature);
		openSection("Certification");
        page.waitForLoadState(com.microsoft.playwright.options.LoadState.NETWORKIDLE);
		page.locator("#certification-name-title").fill(name);
		page.locator("#certification-telephone").fill(num);
		page.locator("#certification-email").fill(email);
        LocalDate certificationDate = LocalDate.parse(System.getenv().getOrDefault("QA_REPORT_CERT_DATE", LocalDate.now().toString()));
        guard().setDate(page.locator("button[aria-haspopup='dialog']:visible").first(), certificationDate);
		page.locator("#certification-signature").fill(signature);
	}
	public void SABABAaddendum(String manufacturer, String category, String HSCode, String identifier, String lang,String country, String quantity) {
		openSection("BABA Addendum");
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
        openSection("Report Details");
		page.getByPlaceholder("e.g. U.S. Department of Commerce / NTIA").fill("U.S");
		page.getByPlaceholder("12-3456789").fill("12-3456789");
		Locator accounting=page.locator("input[name='basisOfAccounting'][value='Cash']");
		accounting.check();
	}
	public void SAFinancialTransactions() {
		openSection("Financial Transactions");
		Locator amounts = page.locator("input[inputmode='decimal']:not([readonly]):visible");
		assertThat(amounts.first()).isVisible();
		for (Locator amount : amounts.all()) {
			amount.fill("12");
		}
	}
	public void SAIndirectExpense() {
        openSection("Indirect Expense");
        fillAllEditableFields();
    }
	public void SARemarks() {
		Path attachment = Path.of("src", "test", "resources", "fixtures", "financial-remarks.xlsx");
		Assert.assertTrue(Files.isReadable(attachment), "Financial remarks fixture is missing or unreadable: " + attachment);
		openSection("Remarks & Attachments");
		page.locator("#remarks-attachments-upload").setInputFiles(attachment);
        savedFiles.put(activeSection, java.util.List.of(attachment.getFileName().toString()));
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
    public void fillSelectedAnnualDraft(String period) {
        Locator row = annualReportSection().locator("tbody tr")
                .filter(new Locator.FilterOptions().setHas(page.getByText(period, new Page.GetByTextOptions().setExact(true))));
        fillAnnualReportDraft(row);
    }
	private void fillAnnualReportDraft(Locator reportRow) {
		assertThat(reportRow).hasCount(1);
		System.out.println("Opening Annual Report draft for " + reportRow.getByRole(AriaRole.CELL).first().innerText());
		reportRow.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Create").setExact(true)).click();
        guard().ready("Annual Report");
		//all addendum sections logic
		for (String addendum : List.of("Addendum A", "Addendum B", "Addendum C")) {
            reportStep(addendum, () -> {
	            openSection(addendum);
			Locator cardView = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Card View").setExact(true));
            if (cardView.count() > 0) cardView.click();
            fillAllEditableFields();

			});
		}
		reportStep("Certification", () -> SAcertifications("Report Contact", "(202) 555-0140", "report@example.com", "Report Contact"));
        reportStep("Annual Report", () -> {
		openSection("Annual Report");
		Locator answers = page.getByPlaceholder("Enter your answer here (600 words or less)...", new Page.GetByPlaceholderOptions().setExact(true));
		assertThat(answers.first()).isVisible();
		for (Locator answer : answers.all()) {
			answer.fill("Synthetic QA response for annual report testing.");
		}

        Path evidence = Path.of(System.getenv().getOrDefault("QA_REPORT_EVIDENCE_PATH",
                "src/test/resources/fixtures/annual-test-evidence.shp"));
        Assert.assertTrue(Files.isReadable(evidence), "The selected annual report shapefile is not readable.");
        java.util.List<String> evidenceNames = new java.util.ArrayList<>();
        for (Locator answer : answers.all()) {
            Locator question = answer.locator("xpath=ancestor::div[contains(@class,'rounded-lg')][1]");
            Locator upload = question.locator("input[type='file']");
            if (upload.count() > 0) evidenceNames.add(evidence.getFileName().toString());
            if (upload.count() > 0 && question.getByText(evidence.getFileName().toString(), new Locator.GetByTextOptions().setExact(true)).count() == 0) {
                upload.setInputFiles(evidence);
            }
        }
        savedFiles.put(activeSection, evidenceNames);
        });
        verifySavedReport(() -> {
            page.reload();
            reportRow.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Create").setExact(true)).click();
        });
		closeReport();
	}
}
