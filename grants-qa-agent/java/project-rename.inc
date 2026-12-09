
    private String renameFixtureClient;
    private String renameFixtureOriginal;
    private String renameFixtureUpdated;
    private boolean renameFixtureCreated;

    @Test
    public void renameProjectPersistsAfterReload() {
        createDemoProject();
        ProjectPage project = new ProjectPage(page);
        project.editProject(renameFixtureOriginal, renameFixtureUpdated);
        project.updateButton();
        assertThat(page.locator("#projectName")).isHidden();
        assertThat(projectTitle(renameFixtureUpdated)).isVisible();

        project.ProjectPagePath(renameFixtureClient);
        assertThat(projectTitle(renameFixtureUpdated)).hasCount(1);
        assertThat(projectTitle(renameFixtureOriginal)).hasCount(0);
        captureProjectRow(renameFixtureUpdated, "project-renamed.jpg");
    }

    @Test
    public void createProjectPersistsAfterReload() {
        createDemoProject();
        new ProjectPage(page).ProjectPagePath(renameFixtureClient);
        assertThat(projectTitle(renameFixtureOriginal)).hasCount(1);
        captureProjectRow(renameFixtureOriginal, "project-created.jpg");
    }

    @Test
    public void describeCreateProjectForm() throws java.io.IOException {
        ProjectPage project = openProjectForClient(System.getenv("QA_PROJECT_CLIENT"));
        project.createProjectButton();
        project.selectStartDate();
        writeRunData(readProjectOptions());
    }

    private java.util.Map<String, Object> readProjectOptions() {
        Object options = projectStatusOptions().evaluateAll("""
            options => options.map(option => ({ value: option.value, label: option.label }))
            """);
        Locator years = projectCalendar().getByLabel("Choose the Year").locator("option");
        return new java.util.HashMap<>(java.util.Map.of(
                "statuses", options,
                "first_year", Integer.parseInt(years.first().getAttribute("value")),
                "last_year", Integer.parseInt(years.last().getAttribute("value"))));
    }

    private Locator projectStatusOptions() {
        Locator statuses = projectForm().locator("#awardStatus option:not([value='']):enabled");
        statuses.first().waitFor(new Locator.WaitForOptions().setState(
                com.microsoft.playwright.options.WaitForSelectorState.ATTACHED).setTimeout(10000));
        return statuses;
    }

    @Test
    public void listProjectsForSelectedClient() throws java.io.IOException {
        openProjectForClient(System.getenv("QA_PROJECT_CLIENT"));
        Locator rows = page.locator("tbody tr");
        Locator empty = page.getByText("No Projects V2 found for this client.", new Page.GetByTextOptions().setExact(true));
        assertThat(rows.first().or(empty).first()).isVisible(new com.microsoft.playwright.assertions.LocatorAssertions
                .IsVisibleOptions().setTimeout(10000));
        Object projects = rows.evaluateAll("""
            rows => rows.map(row => {
                const cell = row.cells[0];
                const name = cell?.querySelector("[title]")?.getAttribute("title") || cell?.getAttribute("title");
                const baselineSubmitted = !!row.querySelector("button[title='Cannot edit project - baseline has been submitted']");
                return { name, baseline_submitted: baselineSubmitted,
                    can_edit: !baselineSubmitted && !!row.querySelector("button[title='Edit Project']:enabled"),
                    can_delete: !!row.querySelector("button[title='Delete Project']:enabled:not([aria-disabled='true'])") };
            }).filter(project => project.name)
            """);
        writeRunData(projects);
    }

    @Test
    public void readSelectedProjectDetails() throws java.io.IOException {
        ProjectPage project = openProjectEditor(System.getenv("QA_PROJECT_CLIENT"), System.getenv("QA_PROJECT_ORIGINAL_NAME"));
        java.util.Map<String, String> values = readProjectValues();
        projectDateButton("Period of Performance Start Date").click();
        java.util.Map<String, Object> details = readProjectOptions();
        page.keyboard().press("Escape");
        details.put("values", values);
        writeRunData(details);
        project.cancelButton();
        assertThat(page.locator("#projectName")).isHidden();
    }

    @Test
    public void deleteSelectedProject() {
        String client = System.getenv("QA_PROJECT_CLIENT");
        String name = System.getenv("QA_PROJECT_NAME");
        if (!"true".equals(System.getenv("QA_PROJECT_DELETE_CONFIRMED"))
                || client == null || client.isBlank() || name == null || name.isBlank()) {
            throw new IllegalStateException("QA_PROJECT_SELECTION_REQUIRED");
        }
        openProjectForClient(client);
        waitForProjectList();
        Locator rows = projectRows(name);
        if (rows.count() == 0) throw new IllegalStateException("QA_PROJECT_NOT_FOUND");
        if (rows.count() != 1) throw new IllegalStateException("QA_PROJECT_AMBIGUOUS");
        Locator delete = rows.locator("button[title='Delete Project']");
        if (delete.count() != 1 || !delete.isVisible() || !delete.isEnabled())
            throw new IllegalStateException("QA_PROJECT_DELETE_UNAVAILABLE");
        @SuppressWarnings("unchecked")
        java.util.List<String> others = (java.util.List<String>) page.locator("tbody tr").evaluateAll("""
            rows => rows.map(row => row.cells[0]?.querySelector('[title]')?.getAttribute('title')
                || row.cells[0]?.getAttribute('title')).filter(Boolean)
            """);
        delete.click();
        Locator confirm = page.getByRole(AriaRole.BUTTON,
                new Page.GetByRoleOptions().setName("Delete").setExact(true))
                .and(page.locator(":not([title='Delete Project'])"));
        assertThat(confirm).isVisible();
        assertThat(confirm).isEnabled();
        confirm.click();
        assertThat(rows).hasCount(0, new com.microsoft.playwright.assertions.LocatorAssertions.HasCountOptions().setTimeout(15000));
        recordStep("Deleted the confirmed project in Grants.");
        openProjectForClient(client);
        waitForProjectList();
        assertThat(projectRows(name)).hasCount(0);
        for (String other : others) {
            if (!other.equals(name)) assertThat(projectRows(other).first()).isVisible();
        }
        recordStep("Reopened the selected client's Projects page and verified the project stayed deleted.");
        captureProjectRow(name, client, "project-deleted.jpg");
    }

    private void waitForProjectList() {
        page.waitForLoadState(com.microsoft.playwright.options.LoadState.NETWORKIDLE,
                new Page.WaitForLoadStateOptions().setTimeout(20000));
        Locator empty = page.getByText("No Projects V2 found for this client.", new Page.GetByTextOptions().setExact(true));
        assertThat(page.locator("tbody tr").first().or(empty).first()).isVisible();
    }

    @Test
    public void updateSelectedProject() throws java.io.IOException {
        String client = System.getenv("QA_PROJECT_CLIENT");
        String original = System.getenv("QA_PROJECT_ORIGINAL_NAME");
        String updated = System.getenv("QA_PROJECT_NAME");
        ProjectPage project = openProjectEditor(client, original);
        java.util.Map<String, String> current = readProjectValues();
        com.google.gson.JsonElement baseline = com.google.gson.JsonParser.parseString(System.getenv("QA_PROJECT_BASELINE"));
        if (!baseline.equals(new com.google.gson.Gson().toJsonTree(current))) {
            throw new IllegalStateException("QA_PROJECT_EDIT_STALE");
        }
        if (!original.equals(updated) && projectRows(updated).count() != 0) {
            throw new IllegalStateException("QA_PROJECT_ALREADY_EXISTS");
        }
        fillProjectText(project);
        fillEditedProjectDates(current);
        fillProjectStatus();
        java.util.Map<String, String> entered = readProjectValues();
        if (entered.equals(current)) {
            recordStep("The project already had the submitted details.");
        } else {
            project.updateButton();
            recordStep("Submitted the updated project details in Grants.");
            try {
                assertThat(page.locator("#projectName")).isHidden();
            } catch (AssertionError error) {
                writeRunData(projectFormMessages());
                throw error;
            }
            project = openProjectEditor(client, updated);
            org.testng.Assert.assertTrue(entered.equals(readProjectValues()),
                    "Saved project details differed after reopening the editor.");
            recordStep("Verified all submitted fields after reopening the project editor.");
        }
        project.cancelButton();
        assertThat(page.locator("#projectName")).isHidden();
        if (!original.equals(updated)) {
            assertThat(projectRows(original)).hasCount(0);
        }
        captureProjectRow(updated, client, "project-edited.jpg");
    }

    @Test
    public void saveProjectForSelectedClient() throws java.io.IOException {
        String client = System.getenv("QA_PROJECT_CLIENT");
        String name = System.getenv("QA_PROJECT_NAME");
        ProjectPage project = openProjectForClient(client);
        if (projectTitle(name).count() != 0) {
            throw new IllegalStateException("QA_PROJECT_ALREADY_EXISTS");
        }
        project.createProjectButton();
        fillProjectText(project);
        if ("true".equals(System.getenv("QA_PROJECT_AUTO_DATES"))) {
            selectGeneratedProjectDates(java.time.LocalDate.parse(System.getenv("QA_PROJECT_START")),
                    java.time.LocalDate.parse(System.getenv("QA_PROJECT_END")),
                    java.time.LocalDate.parse(System.getenv("QA_PROJECT_AWARD_RECEIVED")));
        } else {
            project.selectStartDate();
            pickProjectDate(System.getenv("QA_PROJECT_START"));
            project.selectEndDate();
            pickProjectDate(System.getenv("QA_PROJECT_END"));
            project.selectAwardReceivedDate();
            pickProjectDate(System.getenv("QA_PROJECT_AWARD_RECEIVED"));
        }
        String clearance = System.getenv("QA_PROJECT_CLEARANCE");
        Locator form = projectForm();
        if (!clearance.isBlank()) {
            form.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions().setName("Select date").setExact(true)).click();
            pickProjectDate(clearance);
        }
        fillProjectStatus();
        recordStep("Filled in the project form for the selected client.");
        project.saveproject();
        recordStep("Submitted the project in Grants.");
        try {
            assertThat(projectTitle(name)).isVisible(new com.microsoft.playwright.assertions.LocatorAssertions
                    .IsVisibleOptions().setTimeout(12000));
        } catch (AssertionError error) {
            writeRunData(projectFormMessages());
            throw error;
        }
        openProjectForClient(client);
        assertThat(projectTitle(name)).hasCount(1);
        recordStep("Found the saved project after reopening the selected client's project list.");
        captureProjectRow(name, client, "project-created.jpg");
    }

    private void selectGeneratedProjectDates(java.time.LocalDate start, java.time.LocalDate end,
            java.time.LocalDate award) {
        try {
            base.DatePicker dates = new base.DatePicker(page);
            java.time.LocalDate selectedStart = dates.set(projectDateButton("Period of Performance Start Date"), start, null, null);
            java.time.LocalDate first = java.time.LocalDate.of(selectedStart.getYear(), 4, 1);
            while (!first.isAfter(selectedStart)) first = first.plusMonths(6);
            java.time.LocalDate minimumEnd = first.plusDays(90);
            java.time.LocalDate selectedEnd = dates.set(projectDateButton("Period of Performance End Date"),
                    end, minimumEnd, first.plusMonths(12).minusDays(1));
            dates.set(projectDateButton("Award Received Date"), award, selectedStart, selectedEnd);
            recordStep("Selected project dates covering two or three April/October reporting periods.");
        } catch (IllegalStateException error) {
            if ("QA_DATE_UNAVAILABLE".equals(error.getMessage()))
                throw new IllegalStateException("QA_PROJECT_REPORT_RANGE_UNAVAILABLE", error);
            throw error;
        }
    }

    private void fillProjectText(ProjectPage project) {
        project.projectName(System.getenv("QA_PROJECT_NAME"));
        project.description(System.getenv("QA_PROJECT_DESCRIPTION"));
        project.awardIdNumber(System.getenv("QA_PROJECT_AWARD_ID"));
        project.ueiNumber(System.getenv("QA_PROJECT_UEI"));
    }

    private void fillProjectStatus() {
        String status = System.getenv("QA_PROJECT_STATUS");
        try {
            projectForm().locator("#awardStatus").selectOption(
                    new com.microsoft.playwright.options.SelectOption().setValue(status),
                    new Locator.SelectOptionOptions().setTimeout(10000));
        } catch (com.microsoft.playwright.TimeoutError error) {
            throw new IllegalStateException("QA_PROJECT_STATUS_UNAVAILABLE", error);
        }
    }

    private Locator projectRows(String name) {
        return page.locator("tbody tr").filter(new Locator.FilterOptions().setHas(projectTitle(name)));
    }

    private ProjectPage openProjectEditor(String client, String name) {
        ProjectPage project = openProjectForClient(client);
        Locator rows = projectRows(name);
        try {
            assertThat(rows.first()).isVisible(new com.microsoft.playwright.assertions.LocatorAssertions
                    .IsVisibleOptions().setTimeout(8000));
        } catch (AssertionError error) {
            throw new IllegalStateException("QA_PROJECT_NOT_FOUND", error);
        }
        if (rows.count() != 1) {
            throw new IllegalStateException("QA_PROJECT_AMBIGUOUS");
        }
        if (rows.locator("button[title='Cannot edit project - baseline has been submitted']").count() > 0) {
            throw new IllegalStateException("QA_PROJECT_BASELINE_SUBMITTED");
        }
        Locator edit = rows.locator("button[title='Edit Project']");
        if (!edit.isVisible() || !edit.isEnabled()) {
            throw new IllegalStateException("QA_PROJECT_EDIT_UNAVAILABLE");
        }
        edit.click();
        assertThat(page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Update").setExact(true))).isVisible();
        recordStep("Opened the selected project's editor in Grants.");
        return project;
    }

    private java.util.Map<String, String> readProjectValues() {
        projectStatusOptions();
        Locator form = projectForm();
        return java.util.Map.of(
                "name", form.locator("#projectName").inputValue(),
                "description", form.locator("#description").inputValue(),
                "award_id", form.locator("#awardIdentificationNumber").inputValue(),
                "uei", form.locator("#ueiNumber").inputValue(),
                "status", form.locator("#awardStatus").inputValue(),
                "start", readProjectDate("Period of Performance Start Date"),
                "end", readProjectDate("Period of Performance End Date"),
                "award_received", readProjectDate("Award Received Date"),
                "clearance", readProjectDate("Environmental Clearance Date"));
    }

    private Locator projectDateButton(String label) {
        return projectForm().locator("label").filter(new Locator.FilterOptions().setHasText(label))
                .locator("xpath=..").getByRole(AriaRole.BUTTON).first();
    }

    private String readProjectDate(String label) {
        String value = projectDateButton(label).innerText().strip();
        if (value.equals("Select date")) {
            return "";
        }
        return java.time.LocalDate.parse(value, java.time.format.DateTimeFormatter.ofPattern("M/d/uuuu")).toString();
    }

    private void fillEditedProjectDates(java.util.Map<String, String> current) {
        String startLabel = "Period of Performance Start Date";
        String endLabel = "Period of Performance End Date";
        String start = System.getenv("QA_PROJECT_START");
        String end = System.getenv("QA_PROJECT_END");
        if (!current.get("end").isEmpty() && start.compareTo(current.get("end")) >= 0) {
            setProjectDate(endLabel, end);
            setProjectDate(startLabel, start);
        } else {
            setProjectDate(startLabel, start);
            setProjectDate(endLabel, end);
        }
        setProjectDate("Award Received Date", System.getenv("QA_PROJECT_AWARD_RECEIVED"));
        setProjectDate("Environmental Clearance Date", System.getenv("QA_PROJECT_CLEARANCE"));
    }

    private void setProjectDate(String label, String desired) {
        String current = readProjectDate(label);
        if (current.equals(desired)) {
            return;
        }
        if (desired.isEmpty()) {
            throw new IllegalStateException("QA_PROJECT_CLEARANCE_CANNOT_CLEAR");
        }
        projectDateButton(label).click();
        pickProjectDate(desired);
        org.testng.Assert.assertEquals(readProjectDate(label), desired);
    }

    @Test
    public void collectBlankProjectValidations() throws java.io.IOException {
        ProjectPage project = openProjectForClient(null);
        project.createProjectButton();
        Locator form = projectForm();
        for (Locator field : form.locator("input, textarea, select").all()) {
            assertThat(field).hasValue("");
        }
        assertThat(form.getByRole(AriaRole.BUTTON, new Locator.GetByRoleOptions()
                .setName("Select date").setExact(true))).hasCount(4);
        project.saveproject();
        recordStep("Clicked Save with all project fields blank.");
        assertThat(form.locator(".text-red-600:visible").first()).isVisible();
        java.util.List<String> messages = projectFormMessages();
        writeRunData(messages);
        java.util.Set<String> expected = java.util.Set.of("Project Name is required", "Description is required",
                "Award Identification Number is required", "UEI Number is required", "Start Date is required",
                "End Date is required", "Award Received Date is required", "Award Status is required");
        org.testng.Assert.assertEquals(new java.util.HashSet<>(messages), expected);
    }

    private ProjectPage openProjectForClient(String client) {
        ClientsPage clients = new ClientsPage(page);
        clients.clientspagePath();
        Locator card = client == null ? clients.getAllClientCards().filter(new Locator.FilterOptions()
                .setHas(page.getByRole(AriaRole.HEADING))).first() : clients.clientCard(client);
        try {
            assertThat(card.first()).isVisible(new com.microsoft.playwright.assertions.LocatorAssertions
                    .IsVisibleOptions().setTimeout(8000));
        } catch (AssertionError error) {
            throw new IllegalStateException(client == null ? "QA_PROJECT_CLIENT_REQUIRED" : "QA_CLIENT_NOT_FOUND", error);
        }
        if (card.count() != 1) {
            throw new IllegalStateException("QA_CLIENT_AMBIGUOUS");
        }
        card.getByRole(AriaRole.HEADING).click();
        recordStep("Opened the client's Projects page in Grants.");
        return new ProjectPage(page);
    }

    private Locator projectForm() {
        return page.locator("#projectName").locator("xpath=ancestor::form[1]");
    }

    private java.util.List<String> projectFormMessages() {
        return projectForm().locator(".text-red-600:visible").allInnerTexts().stream()
                .map(String::strip).filter(message -> !message.isEmpty()).distinct().toList();
    }

    private Locator projectCalendar() {
        return page.locator("[role='dialog'][data-state='open']");
    }

    private void pickProjectDate(String isoDate) {
        java.time.LocalDate date = java.time.LocalDate.parse(isoDate);
        // Explicit project inputs must stay exact and must be enabled in Grants.
        new base.DatePicker(page).select(projectCalendar(), date, date, date);
    }

    @Test
    public void verifyProjectDetails() {
        createDemoProject();
        new ManageReportsTest(page).ProjectDetails(renameFixtureOriginal, renameFixtureClient);
    }

    private void createDemoProject() {
        renameFixtureClient = System.getProperty("grants.test.client");
        String suffix = System.getProperty("qa.run.id");
        renameFixtureOriginal = "QA Original " + suffix;
        renameFixtureUpdated = "QA Renamed " + suffix;

        new ClientsPage(page).clientspagePath();
        createProject(renameFixtureOriginal, renameFixtureClient,
                "QA-" + suffix.toUpperCase(java.util.Locale.ROOT));
        renameFixtureCreated = true;
    }

    private void captureProjectRow(String projectName, String filename) {
        captureProjectRow(projectName, renameFixtureClient, filename);
    }

    private void captureProjectRow(String projectName, String client, String filename) {
        Locator otherRows = page.locator("tbody tr")
                .filter(new Locator.FilterOptions().setHasNot(projectTitle(projectName)));
        captureDemoScreenshot(filename, java.util.List.of(otherRows,
                page.getByText(client, new Page.GetByTextOptions().setExact(true))));
    }

    @org.testng.annotations.AfterMethod(alwaysRun = true)
    public void removeProjectFixture(org.testng.ITestResult result) {
        if (renameFixtureOriginal == null || page == null || page.isClosed()) {
            return;
        }
        if (result.getStatus() == org.testng.ITestResult.FAILURE) {
            try {
                utils.ScreenshotUtil.takeScreenshot(page, "project-before-cleanup");
            } catch (RuntimeException error) {
                result.getThrowable().addSuppressed(error);
            }
        }
        try {
            new ProjectPage(page).ProjectPagePath(renameFixtureClient);
            Locator original = projectTitle(renameFixtureOriginal);
            Locator updated = projectTitle(renameFixtureUpdated);
            if (renameFixtureCreated) {
                assertThat(original.or(updated).first()).isVisible();
            }
            int originalCount = original.count();
            int updatedCount = updated.count();
            if (originalCount + updatedCount > 1) {
                throw new IllegalStateException("Multiple fixture rows matched.");
            }
            if (originalCount + updatedCount == 1) {
                String name = updatedCount == 1 ? renameFixtureUpdated : renameFixtureOriginal;
                new ProjectPage(page).deleteProject(name);
                assertThat(projectTitle(name)).hasCount(0);
            }
        } catch (RuntimeException | AssertionError error) {
            throw new IllegalStateException("QA_FIXTURE_CLEANUP_FAILED", error);
        } finally {
            renameFixtureOriginal = null;
            renameFixtureUpdated = null;
            renameFixtureClient = null;
            renameFixtureCreated = false;
        }
    }

    private Locator projectTitle(String name) {
        return page.getByTitle(name, new Page.GetByTitleOptions().setExact(true));
    }

    @Test
    public void cancelFilledProjectForm() {
        String client = System.getProperty("grants.test.client");
        ProjectPage project = openProjectForClient(client);
        waitForProjectList();
        String draftName = "Unsaved Project " + System.getProperty("qa.run.id");
        assertThat(projectRows(draftName)).hasCount(0);
        project.createProjectButton();
        java.util.Map<String, String> original = readProjectValues();
        project.projectName(draftName);
        project.description("Unsaved project cancellation test");
        project.awardIdNumber("DRAFT-" + System.getProperty("qa.run.id").toUpperCase(java.util.Locale.ROOT));
        project.ueiNumber(java.util.UUID.randomUUID().toString().replace("-", "").substring(0, 12).toUpperCase(java.util.Locale.ROOT));
        projectForm().locator("#awardStatus").selectOption(projectStatusOptions().first().getAttribute("value"));
        assertThat(page.locator("#projectName")).hasValue(draftName);
        assertThat(page.locator("#description")).hasValue("Unsaved project cancellation test");
        recordStep("Filled project name, description, award ID, UEI and status without saving.");
        project.cancelButton();
        assertThat(page.locator("#projectName")).isHidden();
        openProjectForClient(client);
        waitForProjectList();
        assertThat(projectRows(draftName)).hasCount(0);
        project.createProjectButton();
        org.testng.Assert.assertEquals(readProjectValues(), original);
        project.cancelButton();
        recordStep("Reopened the client and verified no project was created; all draft form values were discarded.");
    }
