package tests;

import base.QaEnvironment;
import com.google.gson.*;
import com.microsoft.playwright.Locator;
import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.Map;
import org.testng.annotations.BeforeMethod;
import org.testng.annotations.Test;
import pages.ClientsPage;
import pages.LoginPage;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

/** A private stdin worker: TestNG owns one setup and teardown for the whole flow. */
public class ReportSessionTest extends ReportActionsTest {
    private final Gson gson = new Gson();

    private void send(Object value) {
        System.out.println("QA_REPORT_SESSION:" + gson.toJson(value));
        System.out.flush();
    }

    @Override
    @BeforeMethod
    public void signInForThisCheck() {
        try {
            new LoginPage(page).login(QaEnvironment.credential("GRANTS_EMAIL"), QaEnvironment.credential("GRANTS_PASSWORD"));
            QaEnvironment.assertDashboard(page);
            recordStep("Signed in to Grants once for this reporting flow.");
        } catch (Throwable error) {
            send(Map.of("type", "authentication_failed"));
            throw new IllegalStateException("QA_REPORT_SESSION_AUTH_FAILED");
        }
    }

    @Test
    public void serve() throws Exception {
        send(Map.of("type", "ready"));
        BufferedReader input = new BufferedReader(new InputStreamReader(System.in, java.nio.charset.StandardCharsets.UTF_8));
        String line;
        while ((line = Boolean.getBoolean("qa.agent.session") ? base.AgentInput.nextLine() : input.readLine()) != null) {
            JsonObject command = JsonParser.parseString(line).getAsJsonObject();
            String method = command.get("method").getAsString();
            if (method.equals("close")) return;
            String id = command.get("id").getAsString();
            System.getProperties().stringPropertyNames().stream().filter(k -> k.startsWith("qa.report."))
                    .filter(k -> !k.equals("qa.report.session")).toList().forEach(System::clearProperty);
            prepareCommand(command);
            for (var entry : command.getAsJsonObject("properties").entrySet())
                System.setProperty(entry.getKey(), entry.getValue().getAsString());
            for (var entry : command.getAsJsonObject("fields").entrySet())
                System.setProperty("qa.report." + entry.getKey(), entry.getValue().getAsString());
            resetReportAction();
            try {
                recordStep("Continuing in the same Grants browser.");
                dispatchCommand(command);
                recordStep(commandPassed() ? "The automated action passed." : "The automated action stopped.");
                send(Map.of("type", "result", "id", id, "invocations", commandResults()));
            } catch (Throwable error) {
                captureDemoScreenshot("report-stopped.jpg", java.util.List.of(page.locator("input, textarea")));
                String message = error.getMessage() == null ? "The report check stopped." : error.getMessage();
                for (String key : java.util.List.of("GRANTS_EMAIL", "GRANTS_PASSWORD"))
                    message = message.replace(QaEnvironment.credential(key), "[redacted]");
                send(Map.of("type", "result", "id", id, "error", Map.of(
                        "class", error.getClass().getName(), "message", message)));
            }
        }
    }

    protected boolean commandPassed() { return true; }

    protected Object commandResults() { return java.util.List.of(Map.of("status", "PASS")); }

    protected void prepareCommand(JsonObject command) {}

    protected void dispatchCommand(JsonObject command) throws Exception {
        String method = command.get("method").getAsString();
                switch (method) {
                    case "listSelectableClients" -> listClients();
                    case "listProjectsForSelectedClient" -> listProjects();
                    case "describeReports" -> describeReports();
                    case "verifyProjectDetails" -> verifyProjectDetails();
                    case "completeBaseline" -> completeBaseline();
                    case "completeSemiannual" -> completeSemiannual();
                    case "draftAnnual" -> draftAnnual();
                    case "completeAnnual" -> completeAnnual();
                    case "checkAttachment" -> checkAttachment();
                    default -> throw new IllegalArgumentException("Unknown report command.");
                }
    }

    private void listClients() throws Exception {
        resetReportSelection();
        ClientsPage clients = new ClientsPage(page);
        clients.clientspagePath();
        assertThat(page.getByRole(AriaRole.HEADING, new Page.GetByRoleOptions().setName("Manage Clients").setExact(true))).isVisible();
        writeRunData(clients.getAllClientCards().evaluateAll("""
            cards => cards.filter(card => card.querySelector("h3")?.getClientRects().length).map(card => {
                const projects = [...card.querySelectorAll("p, span")].map(text => text.innerText.trim())
                    .find(text => /^\\d+ projects?$/.test(text));
                return { name: card.querySelector("h3").innerText.trim().replace(/\\s+/g, " "),
                    project_count: projects ? parseInt(projects, 10) : null,
                    can_delete: !!card.querySelector("button[title='Delete client']:enabled"),
                    can_rename: !!card.querySelector("button[title='Edit client']:enabled") };
            })
            """));
    }

    private void listProjects() throws Exception {
        ClientsPage clients = new ClientsPage(page);
        clients.clientspagePath();
        Locator card = clients.clientCard(input("CLIENT"));
        assertThat(card).hasCount(1);
        card.getByRole(AriaRole.HEADING).click();
        Locator rows = page.locator("tbody tr");
        Locator empty = page.getByText("No Projects V2 found for this client.", new Page.GetByTextOptions().setExact(true));
        assertThat(rows.first().or(empty).first()).isVisible();
        writeRunData(rows.evaluateAll("""
            rows => rows.map(row => {
                const cell = row.cells[0];
                const name = cell?.querySelector("[title]")?.getAttribute("title") || cell?.getAttribute("title");
                const baselineSubmitted = !!row.querySelector("button[title='Cannot edit project - baseline has been submitted']");
                return { name, baseline_submitted: baselineSubmitted,
                    can_edit: !baselineSubmitted && !!row.querySelector("button[title='Edit Project']:enabled"),
                    can_delete: !!row.querySelector("button[title='Delete Project']:enabled:not([aria-disabled='true'])") };
            }).filter(project => project.name)
            """));
    }
}
