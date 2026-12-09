package tests;

import base.AuthenticatedBaseTest;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.microsoft.playwright.FileChooser;
import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.Response;
import com.microsoft.playwright.options.AriaRole;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;
import org.testng.Assert;
import org.testng.annotations.Test;
import pages.ManageReportsPage;
import pages.ProjectPage;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

public class ReportActionsTest extends AuthenticatedBaseTest {
    private final List<String> completed = new ArrayList<>();
    private String active = "opening reports";

    private String reportScope = "";
    private String reportUrl = "";

    protected void resetReportSelection() {
        reportScope = "";
        reportUrl = "";
    }

    protected void resetReportAction() {
        completed.clear();
        active = "opening reports";
    }

    protected String input(String key) {
        return base.QaEnvironment.reportValue(key, null);
    }

    private ManageReportsPage openReports() {
        ManageReportsPage reports = new ManageReportsPage(page);
        String scope = input("CLIENT") + "\n" + input("PROJECT");
        if (Boolean.getBoolean("qa.report.session") && scope.equals(reportScope) && !reportUrl.isBlank()) {
            page.navigate(reportUrl);
        } else {
            reports.ManageReportsPath(input("PROJECT"), input("CLIENT"));
        }
        assertThat(page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions()
                .setName("Baseline Report").setExact(true))).isVisible();
        page.waitForLoadState(com.microsoft.playwright.options.LoadState.NETWORKIDLE,
                new Page.WaitForLoadStateOptions().setTimeout(20000));
        reportScope = scope;
        reportUrl = page.url();
        return reports;
    }

    private Locator section(String type) {
        String title = switch (type) {
            case "Technical" -> "Semi-Annual Technical Performance Reports";
            case "Financial" -> "Semi-Annual Financial Reports";
            default -> "Annual Report";
        };
        return page.getByText(title, new Page.GetByTextOptions().setExact(true))
                .locator("xpath=ancestor::div[contains(@class,'rounded-2xl')][1]");
    }

    private boolean baselineSubmitted() {
        return page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions()
                .setName("View Baseline Report").setExact(true)).count() == 1;
    }

    private List<Map<String, Object>> periods(String type) {
        Locator section = section(type);
        List<Map<String, Object>> result = new ArrayList<>();
        List<String> years = section.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions()
                .setName(Pattern.compile("^\\d{4}$"))).allTextContents();
        if (years.isEmpty()) years = List.of("");
        for (String year : years) {
            if (!year.isBlank()) section.getByRole(AriaRole.BUTTON,
                    new Locator.GetByRoleOptions().setName(year).setExact(true)).click();
            for (Locator row : section.locator("tbody tr").all()) {
                if (row.getByRole(AriaRole.CELL).count() < 2) continue;
                String label = row.getByRole(AriaRole.CELL).first().innerText().strip();
                String status = row.getByRole(AriaRole.CELL).nth(1).innerText().strip();
                Map<String, Object> entry = new LinkedHashMap<>();
                entry.put("type", type);
                entry.put("period", label);
                entry.put("year", year);
                entry.put("status", status);
                entry.put("submitted", status.toLowerCase().contains("submitted"));
                entry.put("key", type + "|" + year + "|" + label);
                result.add(entry);
            }
        }
        return result;
    }

    @Test
    public void describeReports() throws IOException {
        openReports();
        writeRunData(Map.of("baseline_submitted", baselineSubmitted(),
                "technical", periods("Technical"), "financial", periods("Financial"),
                "annual", periods("Annual"),
                "has_attachment", page.getByRole(AriaRole.BUTTON,
                        new Page.GetByRoleOptions().setName("Replace").setExact(true)).count() > 0));
        recordStep("Read report status and reporting periods for the selected project.");
    }

    private void checkpoint(String stage) throws IOException {
        active = stage;
        writeRunData(Map.of("active_step", active, "completed_steps", completed));
    }

    private void fillSection(ManageReportsPage reports, String name, Runnable fill) throws IOException {
        checkpoint(name);
        fill.run();
        reports.saveButton();
        reports.assertSectionComplete(name);
        if (!completed.contains(name)) completed.add(name);
        checkpoint(name + " saved");
        recordStep("Saved and verified " + name + ".");
    }

    @Test
    public void completeBaseline() throws IOException {
        ManageReportsPage reports = openReports();
        if (baselineSubmitted()) {
            if (!"true".equals(input("ALLOW_SUBMITTED"))) throw new IllegalStateException("QA_REPORT_ALREADY_SUBMITTED");
            recordStep("The selected project's baseline is already submitted.");
            completed.add("Baseline submitted");
            checkpoint("Downloading baseline");
            reports.downBaselineReport();
            completed.add("Baseline downloaded");
            checkpoint("Baseline downloaded");
            recordStep("Verified the existing baseline report download without changing the submitted report.");
            captureDemoScreenshot("report-completed.jpg", List.of());
            return;
        }
        String saved = input("COMPLETED_SECTIONS");
        if (saved != null && !saved.isBlank()) {
            String[] steps = new com.google.gson.Gson().fromJson(saved, String[].class);
            completed.addAll(List.of(steps));
        }
        reports.countColumns();
        reports.createBaselineReport();
        fillSection(reports, "Milestones", reports::BRmilestones);
        fillSection(reports, "Network", reports::BRnetwork);
        fillSection(reports, "Infrastructure", reports::BRinfrastructure);
        fillSection(reports, "Workforce", reports::BRworkforce);
        fillSection(reports, "Collaborators", () -> {
            reports.BRcollaborators("Sample Organization", "Report Contact", "report@example.com", "Funded Collaboration");
        });
        fillSection(reports, "Certification", () -> reports.BRcertification(
                "Report Contact", "2025550140", "report@example.com", LocalDate.now().format(java.time.format.DateTimeFormatter.ofPattern("MM/dd/uuuu")), "Report Contact"));
        reports.verifySavedReport(() -> { page.reload(); reports.createBaselineReport(); });
        reports.closeReport();
        checkpoint("Submitting baseline");
        reports.CompleteReport();
        Locator clearance = page.getByRole(AriaRole.HEADING,
                new Page.GetByRoleOptions().setName("Environmental Clearance Date Required"));
        if (clearance.isVisible()) {
            page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Edit Project").setExact(true)).click();
            recordStep("Selecting environmental clearance and saving the project with Update.");
            LocalDate selected = new ProjectPage(page).updateEnvironmentalClearanceDate();
            reports.openProjectReports(input("PROJECT"));
            try { reports.assertEnvironmentalClearanceDate(selected); }
            catch (AssertionError error) { throw new IllegalStateException("QA_PROJECT_CLEARANCE_UPDATE_FAILED", error); }
            recordStep("Verified the saved environmental clearance date after reopening Reports.");
            reports.CompleteReport();
        }
        page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions()
                .setName("Complete Report").setExact(true)).last().click();
        assertThat(page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions()
                .setName("View Baseline Report").setExact(true))).isVisible();
        completed.add("Baseline submitted");
        checkpoint("Baseline submitted");
        recordStep("Submitted baseline and verified that it reopened as a submitted report.");
        reports.downBaselineReport();
        completed.add("Baseline downloaded");
        checkpoint("Baseline downloaded");
        recordStep("Verified the baseline report download.");
        captureDemoScreenshot("report-completed.jpg", List.of());
    }

    @Test
    public void downloadBaseline() throws IOException {
        ManageReportsPage reports = openReports();
        Assert.assertTrue(baselineSubmitted(), "QA_REPORT_BASELINE_REQUIRED");
        completed.add("Baseline submitted");
        checkpoint("Downloading baseline");
        reports.downBaselineReport();
        completed.add("Baseline downloaded");
        checkpoint("Baseline downloaded");
        captureDemoScreenshot("report-completed.jpg", List.of());
    }

    private Locator selectedRow(String type) {
        Locator section = section(type);
        String year = input("YEAR");
        if (year != null && !year.isBlank()) section.getByRole(AriaRole.BUTTON,
                new Locator.GetByRoleOptions().setName(year).setExact(true)).click();
        return section.locator("tbody tr").filter(new Locator.FilterOptions()
                .setHas(page.getByText(input("PERIOD"), new Page.GetByTextOptions().setExact(true))));
    }

    @Test
    public void completeSemiannual() throws IOException {
        ManageReportsPage reports = openReports();
        if (!baselineSubmitted()) throw new IllegalStateException("QA_REPORT_BASELINE_REQUIRED");
        String type = input("TYPE");
        Locator row = selectedRow(type);
        assertThat(row).hasCount(1);
        if (row.getByRole(AriaRole.CELL).nth(1).innerText().contains("Submitted")) {
            if (!"true".equals(input("ALLOW_SUBMITTED"))) throw new IllegalStateException("QA_REPORT_ALREADY_SUBMITTED");
            checkpoint("Downloading " + type + " report");
            reports.downloadSubmittedReport(row, type + " report for " + input("PERIOD"));
            checkpoint(type + " report downloaded");
            recordStep("Verified the existing submitted " + type.toLowerCase() + " report download.");
            captureDemoScreenshot("report-completed.jpg", List.of());
            return;
        }
        checkpoint(type + " " + input("PERIOD"));
        reports.countColumns();
        reports.createSemiAnnualReport(Integer.parseInt(input("YEAR")), input("PERIOD").split(" ")[0], type);
        assertThat(selectedRow(type).getByRole(AriaRole.CELL).nth(1)).hasText("Submitted");
        completed.add(type + " " + input("PERIOD"));
        checkpoint(type + " report submitted");
        recordStep("Submitted and downloaded the selected " + type.toLowerCase() + " report for " + input("PERIOD") + ".");
        captureDemoScreenshot("report-completed.jpg", List.of());
    }

    @Test
    public void draftAnnual() throws IOException {
        ManageReportsPage reports = openReports();
        if (!baselineSubmitted()) throw new IllegalStateException("QA_REPORT_BASELINE_REQUIRED");
        Locator row = selectedRow("Annual");
        assertThat(row).hasCount(1);
        if (row.getByRole(AriaRole.CELL).nth(1).innerText().contains("Submitted")) {
            if (!"true".equals(input("ALLOW_SUBMITTED"))) throw new IllegalStateException("QA_REPORT_ALREADY_SUBMITTED");
            checkpoint("Annual report already submitted");
            return;
        }
        checkpoint("Annual " + input("PERIOD"));
        reports.fillSelectedAnnualDraft(input("PERIOD"));
        completed.add("Annual " + input("PERIOD"));
        checkpoint("Annual draft saved");
        recordStep("Filled and saved the selected annual report draft for " + input("PERIOD") + ".");
        captureDemoScreenshot("report-completed.jpg", List.of());
    }

    @Test
    public void completeAnnual() throws IOException {
        ManageReportsPage reports = openReports();
        if (!baselineSubmitted()) throw new IllegalStateException("QA_REPORT_BASELINE_REQUIRED");
        Locator row = selectedRow("Annual");
        assertThat(row).hasCount(1);
        boolean submitted = row.getByRole(AriaRole.CELL).nth(1).innerText().contains("Submitted");
        if (submitted && !"true".equals(input("ALLOW_SUBMITTED")))
            throw new IllegalStateException("QA_REPORT_ALREADY_SUBMITTED");
        if (!submitted) {
            reports.fillSelectedAnnualDraft(input("PERIOD"));
            checkpoint("Submitting annual report");
            row.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Complete").setExact(true)).click();
            Locator confirm = page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Complete Report").setExact(true));
            assertThat(confirm).isEnabled();
            confirm.click();
        }
        assertThat(selectedRow("Annual").getByRole(AriaRole.CELL).nth(1)).hasText("Submitted",
                new com.microsoft.playwright.assertions.LocatorAssertions.HasTextOptions().setTimeout(20000));
        completed.add("Annual report submitted");
        checkpoint("Downloading annual report");
        reports.downloadSubmittedReport(selectedRow("Annual"), "Annual report for " + input("PERIOD"));
        checkpoint("Annual report submitted and downloaded");
        recordStep("Submitted the existing final annual report and verified its Submitted status.");
        captureDemoScreenshot("report-completed.jpg", List.of());
    }

    @Test
    public void verifySubmittedReportingWorkflow() throws IOException {
        ManageReportsPage reports = openReports();
        Assert.assertTrue(baselineSubmitted(), "The existing baseline has not been submitted.");
        checkpoint("Downloading submitted baseline");
        reports.downBaselineReport();
        completed.add("Baseline downloaded");
        checkpoint("Baseline completed and downloaded");
        for (String type : List.of("Technical", "Financial", "Annual")) {
            List<Map<String, Object>> available = periods(type);
            Assert.assertFalse(available.isEmpty(), "No " + type + " reporting periods are available on this project.");
            for (Map<String, Object> period : available) {
                String label = period.get("period").toString();
                String year = period.get("year").toString();
                Locator group = section(type);
                if (!year.isBlank()) group.getByRole(AriaRole.BUTTON,
                        new Locator.GetByRoleOptions().setName(year).setExact(true)).click();
                Locator row = group.locator("tbody tr").filter(new Locator.FilterOptions()
                        .setHas(page.getByText(label, new Page.GetByTextOptions().setExact(true))));
                checkpoint("Downloading " + type + " " + label);
                assertThat(row.getByRole(AriaRole.CELL).nth(1)).hasText("Submitted");
                reports.downloadSubmittedReport(row, type + " report for " + label);
                completed.add(type + " " + label + " downloaded");
                checkpoint(type + " " + label + " completed and downloaded");
                recordStep(type + " report for " + label + " is submitted; its downloaded file was verified.");
            }
        }
        checkpoint("All submitted reports and downloads verified");
        captureDemoScreenshot("report-completed.jpg", List.of());
    }

    @Test
    public void verifyProjectDetails() {
        new ProjectPage(page).ProjectPagePath(input("CLIENT"));
        Locator title = page.getByTitle(input("PROJECT"), new Page.GetByTitleOptions().setExact(true));
        Locator row = page.getByRole(AriaRole.ROW).filter(new Locator.FilterOptions().setHas(title));
        assertThat(row).hasCount(1);
        Locator cells = row.getByRole(AriaRole.CELL);
        String awardDate = cells.nth(2).innerText().strip();
        String startDate = cells.nth(5).innerText().strip();
        String endDate = cells.nth(6).innerText().strip();
        ManageReportsPage reports = new ManageReportsPage(page);
        reports.openProjectReports(input("PROJECT"));
        assertThat(page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName(input("PROJECT")).setExact(true))).isVisible();
        Assert.assertEquals(reports.projDetails("Award Received (MM/DD/YYYY)"), awardDate);
        Assert.assertEquals(reports.projDetails("Start Date (MM/DD/YYYY)"), startDate);
        Assert.assertEquals(reports.projDetails("End Date (MM/DD/YYYY)"), endDate);
        Assert.assertFalse(reports.projDetails("UEI Number").isBlank());
        Assert.assertFalse(reports.projDetails("Award Identification Number").isBlank());
        recordStep("Verified the selected project's report dates and displayed award identifiers.");
    }

    @Test
    public void checkAttachment() throws IOException {
        ManageReportsPage reports = openReports();
        Path upload = Path.of(base.QaEnvironment.reportValue("UPLOAD_PATH",
                "src/test/resources/fixtures/sf424c-budget.xlsx"));
        Assert.assertTrue(Files.isRegularFile(upload), "The SF424C workbook is missing.");
        boolean replacing = page.getByRole(AriaRole.BUTTON,
                new Page.GetByRoleOptions().setName("Replace").setExact(true)).count() > 0;
        String operation = replacing ? "replaced" : "uploaded";
        checkpoint(replacing ? "Replacing SF424C file" : "Uploading SF424C file");
        FileChooser chooser = page.waitForFileChooser(() -> {
            if (replacing) reports.replaceUplaodedFile();
            else reports.uploadButton();
        });
        Response response;
        try {
            response = page.waitForResponse(r -> r.request().method().equals("POST")
                            && r.url().contains("/reports/v2/upload-sf424c/"),
                    new Page.WaitForResponseOptions().setTimeout(60000), () -> chooser.setFiles(upload));
        } catch (com.microsoft.playwright.TimeoutError error) {
            throw new IllegalStateException("QA_REPORT_ATTACHMENT_NO_RESPONSE");
        }
        JsonObject body = new JsonObject();
        try { body = JsonParser.parseString(response.text()).getAsJsonObject(); }
        catch (RuntimeException ignored) {}
        if (!response.ok() || (body.has("success") && body.get("success").isJsonPrimitive()
                && !body.get("success").getAsBoolean())) {
            String reason = "Grants returned HTTP " + response.status() + ".";
            for (String key : List.of("message", "detail")) {
                if (body.has(key) && body.get(key).isJsonPrimitive()) {
                    reason = body.get(key).getAsString().replaceAll("[\\r\\n]+", " ");
                    break;
                }
            }
            throw new IllegalStateException("QA_REPORT_ATTACHMENT_REJECTED: "
                    + reason.substring(0, Math.min(reason.length(), 400)));
        }
        String filename = upload.getFileName().toString();
        try {
            assertThat(page.getByText(filename, new Page.GetByTextOptions().setExact(true))).isVisible(
                    new com.microsoft.playwright.assertions.LocatorAssertions.IsVisibleOptions().setTimeout(30000));
            page.reload();
            assertThat(page.getByText(filename, new Page.GetByTextOptions().setExact(true))).isVisible(
                    new com.microsoft.playwright.assertions.LocatorAssertions.IsVisibleOptions().setTimeout(30000));
            assertThat(page.getByRole(AriaRole.BUTTON,
                    new Page.GetByRoleOptions().setName("Replace").setExact(true))).isVisible();
        } catch (AssertionError error) {
            throw new IllegalStateException("QA_REPORT_ATTACHMENT_NOT_PERSISTED");
        }
        active = "SF424C file " + operation;
        writeRunData(Map.of("active_step", active, "completed_steps", completed,
                "attachment_operation", operation, "attachment_filename", filename));
        recordStep("SF424C file " + operation + "; verified it remains attached after reloading the project.");
        captureDemoScreenshot("report-completed.jpg", List.of());
    }
}
