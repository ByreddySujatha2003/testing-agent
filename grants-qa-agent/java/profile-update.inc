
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
        String phone = generatedProfilePhone(existingPhone);
        recordStep("Read the existing first and last names from the Profile form.");
        profile.lastName(lastName);
        recordStep("Changed only the last-name suffix to " + lastName.substring(lastName.length() - 2) + ".");
        profile.mobNumber(phone);
        recordStep("Entered a generated valid-format USA test phone number.");
        profile.updateProfile();
        Assert.assertEquals(profile.updatedMessage(), "Profile updated successfully!");

        openProfileEditor(profile);
        PlaywrightAssertions.assertThat(firstNameInput).hasValue(existingFirstName);
        PlaywrightAssertions.assertThat(lastNameInput).hasValue(lastName);
        PlaywrightAssertions.assertThat(emailInput).hasValue(existingEmail);
        Assert.assertEquals(profilePhoneDigits(phoneInput.inputValue()), profilePhoneDigits(phone));
        recordStep("Reopened Profile and verified the saved last-name suffix and phone number; first name and email stayed unchanged.");
    }

    private String profilePhoneDigits(String value) {
        String digits = value.replaceAll("\\D", "");
        return digits.length() == 11 && digits.startsWith("1") ? digits.substring(1) : digits;
    }

    private String generatedProfilePhone(String current) {
        int suffix = java.util.concurrent.ThreadLocalRandom.current().nextInt(100);
        String candidate = String.format("(202) 555-01%02d", suffix);
        if (profilePhoneDigits(candidate).equals(profilePhoneDigits(current)))
            candidate = String.format("(202) 555-01%02d", (suffix + 1) % 100);
        return candidate;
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

    @Test
    public void cancelFilledProfileForm() {
        ProfilePage profile = new ProfilePage(page);
        openProfileEditor(profile);
        var first = page.locator("#firstName");
        var last = page.locator("#lastName");
        var email = page.locator("#email");
        var phone = page.getByRole(com.microsoft.playwright.options.AriaRole.TEXTBOX,
                new com.microsoft.playwright.Page.GetByRoleOptions().setName("(123) 456-7890"));
        PlaywrightAssertions.assertThat(email).hasValue(java.util.regex.Pattern.compile(".+"));
        String originalFirst = first.inputValue(), originalLast = last.inputValue();
        String originalEmail = email.inputValue(), originalPhone = phone.inputValue();
        String draftFirst = originalFirst + " Draft", draftLast = originalLast + " Draft";
        String draftPhone = generatedProfilePhone(originalPhone);
        profile.firstName(draftFirst);
        profile.lastName(draftLast);
        profile.mobNumber(draftPhone);
        PlaywrightAssertions.assertThat(first).hasValue(draftFirst);
        PlaywrightAssertions.assertThat(last).hasValue(draftLast);
        Assert.assertEquals(profilePhoneDigits(phone.inputValue()), profilePhoneDigits(draftPhone));
        recordStep("Changed first name, last name and phone in the unsaved Profile form.");
        profile.cancelButton();
        PlaywrightAssertions.assertThat(first).isHidden();
        openProfileEditor(profile);
        PlaywrightAssertions.assertThat(first).hasValue(originalFirst);
        PlaywrightAssertions.assertThat(last).hasValue(originalLast);
        PlaywrightAssertions.assertThat(email).hasValue(originalEmail);
        PlaywrightAssertions.assertThat(phone).hasValue(originalPhone);
        recordStep("Reopened Profile and verified all original values remained; canceled edits were not saved.");
        profile.cancelButton();
    }
