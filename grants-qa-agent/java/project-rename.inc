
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
        Locator otherRows = page.locator("tbody tr")
                .filter(new Locator.FilterOptions().setHasNot(projectTitle(projectName)));
        captureDemoScreenshot(filename, java.util.List.of(otherRows,
                page.getByText(renameFixtureClient, new Page.GetByTextOptions().setExact(true))));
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
