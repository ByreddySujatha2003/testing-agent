
    private String demoClientName;
    private String renamedDemoClient;
    private boolean demoClientCreated;

    @Test
    public void createClientPersistsAfterReload() {
        createSampleClient();
    }

    @Test
    public void createClientAndKeep() {
        demoClientName = saveClientWithInputs();
        demoClientCreated = true;
        captureClientPage(demoClientName, "client-created.jpg");
    }

    @Test
    public void createNamedClient() {
        String name = saveClientWithInputs();
        captureClientPage(name, "client-created.jpg");
    }

    private String saveClientWithInputs() {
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
        fillClientDetails(clients);
        recordStep("Filled in the client form.");
        clients.confirmClientCreation();
        recordStep("Submitted Create Client in Grants.");
        assertThat(clients.clientNameInput()).isHidden();
        openNamedClientList(clients);
        assertThat(clients.clientCard(name)).hasCount(1);
        recordStep("Found the exact new client after reopening Manage Clients.");
        return name;
    }

    private void fillClientDetails(ClientsPage clients) {
        clients.clientNameField(System.getenv("QA_NEW_CLIENT_NAME"));
        clients.recipientOrganizationField(System.getenv("QA_NEW_CLIENT_ORGANIZATION"));
        clients.recipientAddressField(System.getenv("QA_NEW_CLIENT_ADDRESS"));
        clients.cityField(System.getenv("QA_NEW_CLIENT_CITY"));
        clients.stateField(System.getenv("QA_NEW_CLIENT_STATE"));
        clients.zipcodeField(System.getenv("QA_NEW_CLIENT_ZIP"));
        clients.clientdescriptionField(System.getenv().getOrDefault("QA_NEW_CLIENT_DESCRIPTION", ""));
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
        deleteOneClient(clients, name, true);
        captureClientPage(name, "client-after-delete.jpg");
    }

    @Test
    public void listSelectableClients() throws java.io.IOException {
        ClientsPage clients = new ClientsPage(page);
        openNamedClientList(clients);
        Object cards = clients.getAllClientCards().evaluateAll("""
            cards => cards.filter(card => card.querySelector("h3")?.getClientRects().length).map(card => {
                const projects = [...card.querySelectorAll("p, span")].map(text => text.innerText.trim())
                    .find(text => /^\\d+ projects?$/.test(text));
                return {
                    name: card.querySelector("h3").innerText.trim().replace(/\\s+/g, " "),
                    project_count: projects ? parseInt(projects, 10) : null,
                    can_delete: !!card.querySelector("button[title='Delete client']:enabled"),
                    can_rename: !!card.querySelector("button[title='Edit client']:enabled")
                };
            })
            """);
        writeRunData(cards);
    }

    @Test
    public void deleteSelectedClients() throws java.io.IOException {
        String[] names = new com.google.gson.Gson().fromJson(System.getenv("QA_NEW_CLIENT_NAMES"), String[].class);
        ClientsPage clients = new ClientsPage(page);
        java.util.Map<String, String> outcomes = new java.util.LinkedHashMap<>();
        for (String name : names) {
            String status;
            try {
                deleteOneClient(clients, name, false);
                status = "deleted";
            } catch (IllegalStateException error) {
                status = switch (error.getMessage()) {
                    case "QA_CLIENT_NOT_FOUND" -> "missing";
                    case "QA_CLIENT_AMBIGUOUS" -> "ambiguous";
                    case "QA_CLIENT_DELETE_UNAVAILABLE" -> "unavailable";
                    default -> "unverified";
                };
            } catch (AssertionError | com.microsoft.playwright.PlaywrightException error) {
                status = "unverified";
            }
            outcomes.put(name, status);
            writeRunData(outcomes);
        }
        captureDemoScreenshot("client-after-delete.jpg", java.util.List.of(clients.getAllClientCards()));
        org.testng.Assert.assertTrue(outcomes.values().stream().allMatch("deleted"::equals));
    }

    private void deleteOneClient(ClientsPage clients, String name, boolean requireEmpty) {
        com.microsoft.playwright.Locator card = requireEmpty
                ? findEmptyNamedClient(clients, name) : findNamedClient(clients, name);
        com.microsoft.playwright.Locator delete = card.locator("button[title='Delete client']");
        if (!delete.isVisible() || !delete.isEnabled()) {
            throw new IllegalStateException("QA_CLIENT_DELETE_UNAVAILABLE");
        }
        clients.deleteClient(name);
        clients.confirmDeletion();
        recordStep("Confirmed Delete in Grants.");
        assertThat(clients.clientCard(name)).hasCount(0);
        openNamedClientList(clients);
        assertThat(clients.clientCard(name)).hasCount(0);
        recordStep("Verified that the exact client was absent after reopening Manage Clients.");
    }

    @Test
    public void collectBlankClientValidations() throws java.io.IOException {
        ClientsPage clients = new ClientsPage(page);
        openNamedClientList(clients);
        clients.createClientButton();
        com.microsoft.playwright.Locator form = clients.clientNameInput().locator("xpath=ancestor::form[1]");
        for (com.microsoft.playwright.Locator field : form.locator("input, textarea").all()) {
            assertThat(field).hasValue("");
        }
        clients.confirmClientCreation();
        recordStep("Submitted the client form with all fields blank.");
        com.microsoft.playwright.Locator errors = form.locator(".text-red-600:visible");
        errors.first().waitFor(new com.microsoft.playwright.Locator.WaitForOptions().setTimeout(5000));
        java.util.List<String> observed = errors.allInnerTexts().stream().map(String::strip)
                .filter(message -> !message.isEmpty()).distinct().toList();
        writeRunData(observed);
        java.util.List<String> expected = java.util.List.of("Client name is required",
                "Recipient organization is required", "Recipient address is required",
                "City is required", "State is required", "Zipcode is required");
        org.testng.Assert.assertEquals(new java.util.HashSet<>(observed), new java.util.HashSet<>(expected));
    }

    @Test
    public void readNamedClientDetails() throws java.io.IOException {
        String name = System.getenv("QA_NEW_CLIENT_NAME");
        ClientsPage clients = new ClientsPage(page);
        openClientEditor(clients, name);
        writeRunData(readClientDetails(clients));
        clients.cancelButton();
        assertThat(clients.clientNameInput()).isHidden();
    }

    @Test
    public void updateNamedClient() throws java.io.IOException {
        String name = System.getenv("QA_NEW_CLIENT_ORIGINAL_NAME");
        String newName = System.getenv("QA_NEW_CLIENT_NAME");
        String newCardName = newName.strip().replaceAll("(?U)\\s+", " ");
        boolean nameChanged = !name.equals(newCardName);
        ClientsPage clients = new ClientsPage(page);
        openClientEditor(clients, name);
        java.util.Map<String, String> current = readClientDetails(clients);
        com.google.gson.JsonElement baseline = com.google.gson.JsonParser.parseString(System.getenv("QA_NEW_CLIENT_BASELINE"));
        if (!baseline.equals(new com.google.gson.Gson().toJsonTree(current))) {
            throw new IllegalStateException("QA_CLIENT_EDIT_STALE");
        }
        if (nameChanged && clients.clientCard(newCardName).count() != 0) {
            throw new IllegalStateException("QA_CLIENT_ALREADY_EXISTS");
        }

        fillClientDetails(clients);
        java.util.Map<String, String> entered = readClientDetails(clients);
        if (entered.equals(current)) {
            recordStep("The client already had the submitted details.");
        } else {
            clients.updateClient();
            recordStep("Submitted the updated client details in Grants.");
            try {
                assertThat(clients.clientNameInput()).isHidden();
            } catch (AssertionError error) {
                writeRunData(page.locator(".text-red-600:visible").allInnerTexts().stream()
                        .map(String::strip).filter(message -> !message.isEmpty()).distinct().toList());
                throw error;
            }
            openClientEditor(clients, newCardName);
            org.testng.Assert.assertTrue(entered.equals(readClientDetails(clients)),
                    "Saved client details differed after reopening the editor.");
            recordStep("Verified all submitted fields after reopening the client editor.");
        }
        clients.cancelButton();
        assertThat(clients.clientNameInput()).isHidden();
        if (nameChanged) {
            assertThat(clients.clientCard(name)).hasCount(0);
        }
        captureClientPage(newCardName, "client-edited.jpg");
    }

    private void openClientEditor(ClientsPage clients, String name) {
        com.microsoft.playwright.Locator card = findNamedClient(clients, name);
        com.microsoft.playwright.Locator edit = card.locator("button[title='Edit client']");
        if (!edit.isVisible() || !edit.isEnabled()) {
            throw new IllegalStateException("QA_CLIENT_EDIT_UNAVAILABLE");
        }
        clients.editClient(name);
        assertThat(clients.clientNameInput()).isVisible();
        recordStep("Opened the selected client's editor in Grants.");
    }

    private java.util.Map<String, String> readClientDetails(ClientsPage clients) {
        return java.util.Map.of(
                "name", clients.clientNameInput().inputValue(),
                "organization", clientDetail("Recipient Organization *"),
                "address", clientDetail("Recipient Address *"),
                "city", clientDetail("City *"),
                "state", clientDetail("State *"),
                "zip", clientDetail("Zipcode *"),
                "description", clientDetail("Client Description"));
    }

    private String clientDetail(String label) {
        return page.getByRole(AriaRole.TEXTBOX, new Page.GetByRoleOptions().setName(label).setExact(true)).inputValue();
    }

    @Test
    public void cancelFilledClientForm() {
        String draftName = "QA Unsaved Client " + System.getProperty("qa.run.id");
        ClientsPage clients = new ClientsPage(page);
        openNamedClientList(clients);
        assertThat(clients.clientCard(draftName)).hasCount(0);
        clients.createClientButton();
        java.util.Map<String, String> original = readClientDetails(clients);
        clients.clientNameField(draftName);
        clients.recipientOrganizationField("QA Draft Organization");
        clients.recipientAddressField("100 Main Street");
        clients.cityField("Springfield");
        clients.stateField("IL");
        clients.zipcodeField("62701");
        clients.clientdescriptionField("Unsaved QA draft");
        org.testng.Assert.assertEquals(readClientDetails(clients), java.util.Map.of(
                "name", draftName, "organization", "QA Draft Organization", "address", "100 Main Street",
                "city", "Springfield", "state", "IL", "zip", "62701", "description", "Unsaved QA draft"));
        if (Boolean.getBoolean("qa.client.cancel.visible")) {
            page.waitForTimeout(1400);
        }
        clients.cancelButton();
        assertThat(clients.clientNameInput()).isHidden();
        recordStep("Filled and canceled the draft in Grants.");
        openNamedClientList(clients);
        assertThat(clients.clientCard(draftName)).hasCount(0);
        captureClientPage(draftName, "client-canceled.jpg");
        clients.createClientButton();
        org.testng.Assert.assertEquals(readClientDetails(clients), original);
        clients.cancelButton();
        recordStep("Verified no client was created and every field reset to its original value in a new form.");
        if (Boolean.getBoolean("qa.client.cancel.visible")) {
            page.waitForTimeout(800);
        }
    }

    private void openNamedClientList(ClientsPage clients) {
        clients.clientspagePath();
        assertThat(page.getByRole(AriaRole.HEADING,
                new Page.GetByRoleOptions().setName("Manage Clients").setExact(true))).isVisible();
        recordStep("Opened Manage Clients.");
    }

    private com.microsoft.playwright.Locator findNamedClient(ClientsPage clients, String name) {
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
        return card;
    }

    private com.microsoft.playwright.Locator findEmptyNamedClient(ClientsPage clients, String name) {
        com.microsoft.playwright.Locator card = findNamedClient(clients, name);
        try {
            assertThat(card.getByText("0 projects", new com.microsoft.playwright.Locator.GetByTextOptions()
                    .setExact(true))).isVisible();
        } catch (AssertionError error) {
            throw new IllegalStateException("QA_CLIENT_HAS_PROJECTS", error);
        }
        recordStep("Matched one exact client name and verified that it had zero projects.");
        return card;
    }

    private void createSampleClient() {
        demoClientName = System.getProperty("qa.sample.client.name",
                "Client " + (100 + Long.parseLong(System.getProperty("qa.run.id", "0"), 16) % 900));
        recordStep("Creating " + demoClientName + " with the script’s predefined values.");
        clientCreation(demoClientName);
        demoClientCreated = true;
        com.microsoft.playwright.Locator card = new ClientsPage(page).clientCard(demoClientName);
        assertThat(card).hasCount(1);
        recordStep("Verified the saved client after reopening Manage Clients.");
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
        String name = System.getenv().getOrDefault("QA_NEW_CLIENT_NAME",
                "QA Demo Client " + System.getProperty("qa.delete.client.suffix"));
        deleteOneClient(new ClientsPage(page), name, false);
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
    public void removeCreatedClient() throws java.io.IOException {
        if (demoClientName == null || page == null || page.isClosed()) {
            return;
        }
        String receipt = System.getProperty("qa.keep.client.receipt");
        try {
            if (receipt != null) {
                if (demoClientCreated) {
                    java.nio.file.Files.writeString(java.nio.file.Path.of(receipt), demoClientName,
                            java.nio.file.StandardOpenOption.CREATE_NEW, java.nio.file.StandardOpenOption.WRITE);
                }
                return;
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
        } finally {
            demoClientName = null;
            renamedDemoClient = null;
            demoClientCreated = false;
        }
    }
