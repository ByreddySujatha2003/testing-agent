
    @Test
    public void updateGeneratedProfileDetails() throws java.io.IOException {
        ProfilePage profile = new ProfilePage(page);
        openProfileEditor(profile);
        com.microsoft.playwright.Locator firstNameInput = page.locator("#firstName");
        com.microsoft.playwright.Locator lastNameInput = page.locator("#lastName");
        com.microsoft.playwright.Locator emailInput = page.locator("#email");
        com.microsoft.playwright.Locator phoneInput = page.getByRole(com.microsoft.playwright.options.AriaRole.TEXTBOX,
                new com.microsoft.playwright.Page.GetByRoleOptions().setName("(123) 456-7890"));
        PlaywrightAssertions.assertThat(firstNameInput).isVisible();
        PlaywrightAssertions.assertThat(lastNameInput).isVisible();
        // Profile fetches its saved values after the form becomes visible.
        PlaywrightAssertions.assertThat(emailInput).hasValue(java.util.regex.Pattern.compile(".+"),
                new com.microsoft.playwright.assertions.LocatorAssertions.HasValueOptions().setTimeout(15000));
        String existingFirstName = firstNameInput.inputValue();
        String existingLastName = lastNameInput.inputValue();
        String existingEmail = emailInput.inputValue();
        String existingPhone = phoneInput.inputValue();
        String lastName = reserveTestLastName(existingLastName);
        recordStep("Read the existing first and last names from the Profile form.");
        profile.lastName(lastName);
        recordStep("Changed only the last-name suffix to " + lastName.substring(lastName.length() - 2) + ".");
        profile.updateProfile();
        Assert.assertEquals(profile.updatedMessage(), "Profile updated successfully!");

        openProfileEditor(profile);
        PlaywrightAssertions.assertThat(firstNameInput).hasValue(existingFirstName);
        PlaywrightAssertions.assertThat(lastNameInput).hasValue(lastName);
        PlaywrightAssertions.assertThat(emailInput).hasValue(existingEmail);
        PlaywrightAssertions.assertThat(phoneInput).hasValue(existingPhone);
        recordStep("Reopened Profile and verified the new suffix; first name, email, and phone stayed unchanged.");
    }

    private void openProfileEditor(ProfilePage profile) {
        profile.openDashboard();
        profile.clickProfile();
        profile.editProfile();
    }

    private String reserveTestLastName(String currentLastName) throws java.io.IOException {
        if (currentLastName.isBlank()) {
            throw new IllegalStateException("QA_PROFILE_LAST_NAME_REQUIRED");
        }
        String baseName = currentLastName.replaceFirst("[0-9]{2}$", "");
        java.nio.file.Path reservations = java.nio.file.Path.of(System.getProperty("qa.profile.last.name.dir"));
        java.nio.file.Files.createDirectories(reservations);
        int start = Math.floorMod(java.util.UUID.randomUUID().hashCode(), 90);
        for (int offset = 0; offset < 90; offset++) {
            String suffix = Integer.toString(10 + (start + offset) % 90);
            String candidate = baseName + suffix;
            if (candidate.equals(currentLastName)) {
                continue;
            }
            try {
                java.nio.file.Files.createFile(reservations.resolve(suffix));
                return candidate;
            } catch (java.nio.file.FileAlreadyExistsException used) {
                // Each account uses a suffix only once across runs.
            }
        }
        throw new IllegalStateException("QA_PROFILE_LAST_NAME_POOL_EXHAUSTED");
    }

    @Test
    public void opensProfileEditor() {
        ProfilePage profile = new ProfilePage(page);
        profile.clickProfile();
        profile.editProfile();
        PlaywrightAssertions.assertThat(page.locator("#lastName")).isVisible();
        recordStep("Opened the Profile editor in Grants.");
    }
