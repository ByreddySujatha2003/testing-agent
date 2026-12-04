
    private String demoClientName;
    private String renamedDemoClient;
    private boolean demoClientCreated;

    @Test
    public void createClientPersistsAfterReload() {
        createSampleClient();
    }

    @Test
    public void createClientAndKeep() {
        createSampleClient();
    }

    @Test
    public void createNamedClient() {
        String name = System.getenv("QA_NEW_CLIENT_NAME");
        if (name == null || name.isBlank()) {
            throw new IllegalStateException("QA_CLIENT_FORM_REQUIRED");
        }
        ClientsPage clients = new ClientsPage(page);
        openNamedClientList(clients);
        if (clients.clientCard(name).count() != 0) {
            throw new IllegalStateException("QA_CLIENT_ALREADY_EXISTS");
        }

        clients.createClientButton();
        clients.clientNameField(name);
        clients.recipientOrganizationField(System.getenv("QA_NEW_CLIENT_ORGANIZATION"));
        clients.recipientAddressField(System.getenv("QA_NEW_CLIENT_ADDRESS"));
        clients.cityField(System.getenv("QA_NEW_CLIENT_CITY"));
        clients.stateField(System.getenv("QA_NEW_CLIENT_STATE"));
        clients.zipcodeField(System.getenv("QA_NEW_CLIENT_ZIP"));
        String description = System.getenv("QA_NEW_CLIENT_DESCRIPTION");
        if (description != null && !description.isBlank()) {
            clients.clientdescriptionField(description);
        }
        recordStep("Filled in the client form.");
        clients.confirmClientCreation();
        recordStep("Submitted Create Client in Grants.");
        assertThat(clients.clientNameInput()).isHidden();
        openNamedClientList(clients);
        assertThat(clients.clientCard(name)).hasCount(1);
        recordStep("Found the exact new client after reopening Manage Clients.");
        captureClientPage(name, "client-created.jpg");
    }

    @Test
    public void inspectNamedClient() {
        String name = System.getenv("QA_NEW_CLIENT_NAME");
        ClientsPage clients = new ClientsPage(page);
        findEmptyNamedClient(clients, name);
        captureClientPage(name, "client-before-delete.jpg");
    }

    @Test
    public void deleteNamedClient() {
        String name = System.getenv("QA_NEW_CLIENT_NAME");
        ClientsPage clients = new ClientsPage(page);
        findEmptyNamedClient(clients, name);
        clients.deleteClient(name);
        clients.confirmDeletion();
        recordStep("Confirmed Delete in Grants.");
        assertThat(clients.clientCard(name)).hasCount(0);
        openNamedClientList(clients);
        assertThat(clients.clientCard(name)).hasCount(0);
        recordStep("Verified that the exact client was absent after reopening Manage Clients.");
        captureClientPage(name, "client-after-delete.jpg");
    }

    private void openNamedClientList(ClientsPage clients) {
        clients.clientspagePath();
        assertThat(page.getByRole(AriaRole.HEADING,
                new Page.GetByRoleOptions().setName("Manage Clients").setExact(true))).isVisible();
        recordStep("Opened Manage Clients.");
    }

    private void findEmptyNamedClient(ClientsPage clients, String name) {
        if (name == null || name.isBlank()) {
            throw new IllegalStateException("QA_CLIENT_FORM_REQUIRED");
        }
        openNamedClientList(clients);
        com.microsoft.playwright.Locator card = clients.clientCard(name);
        try {
            assertThat(card.first()).isVisible(new com.microsoft.playwright.assertions.LocatorAssertions.IsVisibleOptions()
                    .setTimeout(8000));
        } catch (AssertionError error) {
            throw new IllegalStateException("QA_CLIENT_NOT_FOUND", error);
        }
        if (card.count() != 1) {
            throw new IllegalStateException("QA_CLIENT_AMBIGUOUS");
        }
        try {
            assertThat(card.getByText("0 projects", new com.microsoft.playwright.Locator.GetByTextOptions()
                    .setExact(true))).isVisible();
        } catch (AssertionError error) {
            throw new IllegalStateException("QA_CLIENT_HAS_PROJECTS", error);
        }
        recordStep("Matched one exact client name and verified that it had zero projects.");
    }

    private void createSampleClient() {
        demoClientName = "QA Demo Client " + System.getProperty("qa.run.id");
        clientCreation(demoClientName);
        demoClientCreated = true;
        com.microsoft.playwright.Locator card = new ClientsPage(page).clientCard(demoClientName);
        assertThat(card).hasCount(1);
        captureClientPage(demoClientName, "client-created.jpg");
    }

    private void captureClientPage(String name, String file) {
        com.microsoft.playwright.Locator heading = page.getByRole(AriaRole.HEADING,
                new Page.GetByRoleOptions().setName(name).setExact(true));
        captureDemoScreenshot(file, java.util.List.of(
                new ClientsPage(page).getAllClientCards()
                    .filter(new com.microsoft.playwright.Locator.FilterOptions().setHasNot(heading))));
    }

    @Test
    public void deleteKeptClient() throws java.io.IOException {
        String name = "QA Demo Client " + System.getProperty("qa.delete.client.suffix");
        ClientsPage clients = new ClientsPage(page);
        clients.clientspagePath();
        com.microsoft.playwright.Locator card = clients.clientCard(name);
        assertThat(card).hasCount(1);
        assertThat(card.getByText("0 projects", new com.microsoft.playwright.Locator.GetByTextOptions()
                .setExact(true))).isVisible();
        clients.deleteClient(name);
        clients.confirmDeletion();
        assertThat(card).hasCount(0);
        java.nio.file.Files.delete(java.nio.file.Path.of(System.getProperty("qa.delete.client.receipt")));
    }

    @Test
    public void renameClientPersistsAfterReload() {
        String suffix = System.getProperty("qa.run.id");
        demoClientName = "QA Demo Client " + suffix;
        renamedDemoClient = "QA Renamed Client " + suffix;
        create_Edit_Client_10_23_26(demoClientName, renamedDemoClient);
        demoClientCreated = true;
        captureClientPage(renamedDemoClient, "client-renamed.jpg");
    }

    @org.testng.annotations.AfterMethod(alwaysRun = true)
    public void removeCreatedClient(org.testng.ITestResult result) throws java.io.IOException {
        if (demoClientName == null || page == null || page.isClosed()) {
            return;
        }
        String receipt = System.getProperty("qa.keep.client.receipt");
        java.io.IOException receiptFailure = null;
        try {
            if (receipt != null && demoClientCreated && result.isSuccess()) {
                try {
                    java.nio.file.Files.createFile(java.nio.file.Path.of(receipt));
                    return;
                } catch (java.io.IOException error) {
                    receiptFailure = error;
                }
            }
            ClientsPage clients = new ClientsPage(page);
            clients.clientspagePath();
            assertThat(page.getByRole(AriaRole.HEADING,
                    new Page.GetByRoleOptions().setName("Manage Clients").setExact(true))).isVisible();
            com.microsoft.playwright.Locator card = clients.clientCard(demoClientName);
            if (renamedDemoClient != null) {
                card = card.or(clients.clientCard(renamedDemoClient));
            }
            if (demoClientCreated) {
                assertThat(card).isVisible();
            }
            int count = card.count();
            if (count > 1) {
                throw new IllegalStateException("Multiple client fixtures matched the exact run name.");
            }
            if (count == 1) {
                String existingName = renamedDemoClient != null && clients.clientCard(renamedDemoClient).count() == 1
                        ? renamedDemoClient : demoClientName;
                clients.deleteClient(existingName);
                clients.confirmDeletion();
                assertThat(card).hasCount(0);
            }
            if (receiptFailure != null) {
                throw receiptFailure;
            }
        } finally {
            demoClientName = null;
            renamedDemoClient = null;
            demoClientCreated = false;
        }
    }
