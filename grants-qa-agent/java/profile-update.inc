
    @Test
    public void updateGeneratedProfileDetails() throws java.io.IOException {
        ProfilePage profile = new ProfilePage(page);
        openPhoneEditor(profile);
        com.microsoft.playwright.Locator phoneInput = page.getByRole(com.microsoft.playwright.options.AriaRole.TEXTBOX,
                new com.microsoft.playwright.Page.GetByRoleOptions().setName("(123) 456-7890"));
        com.microsoft.playwright.Locator lastNameInput = page.locator("#lastName");
        String existingLastName = readExistingLastName(lastNameInput);
        String phone = reserveTestPhone(phoneInput.inputValue());
        String lastName = reserveTestLastName(existingLastName);
        recordStep("Generated test phone number " + phone + ".");
        recordStep("Added last-name suffix " + lastName.substring(lastName.length() - 2) + ".");
        profile.mobNumber(phone);
        profile.lastName(lastName);
        PlaywrightAssertions.assertThat(lastNameInput).hasValue(lastName);
        profile.updateProfile();
        Assert.assertEquals(profile.updatedMessage(), "Profile updated successfully!");

        openPhoneEditor(profile);
        String digits = phone.replaceAll("\\D", "");
        java.util.regex.Pattern value = java.util.regex.Pattern.compile(
                "^\\D*(?:1\\D*)?" + String.join("\\D*", digits.split("")) + "\\D*$");
        PlaywrightAssertions.assertThat(phoneInput).hasValue(value);
        PlaywrightAssertions.assertThat(lastNameInput).hasValue(lastName);
        recordStep("Verified the updated last name and phone number after reopening Profile.");
    }

    private String readExistingLastName(com.microsoft.playwright.Locator input) {
        try {
            PlaywrightAssertions.assertThat(input).hasValue(java.util.regex.Pattern.compile("[^0-9\\s]"),
                    new com.microsoft.playwright.assertions.LocatorAssertions.HasValueOptions().setTimeout(10_000));
        } catch (AssertionError missingName) {
            throw new IllegalStateException("QA_PROFILE_LAST_NAME_REQUIRED", missingName);
        }
        String existingLastName = input.inputValue();
        if (existingLastName.codePoints().noneMatch(Character::isLetter)) {
            throw new IllegalStateException("QA_PROFILE_LAST_NAME_REQUIRED");
        }
        return existingLastName;
    }

    private void openPhoneEditor(ProfilePage profile) {
        profile.openDashboard();
        profile.clickProfile();
        profile.editProfile();
    }

    private String reserveTestLastName(String currentLastName) throws java.io.IOException {
        java.nio.file.Path reservations = java.nio.file.Path.of(System.getProperty("qa.profile.last.name.dir"));
        java.nio.file.Files.createDirectories(reservations);
        String baseName = currentLastName;
        if (currentLastName.matches(".*[0-9]{2}$")) {
            int suffixStart = currentLastName.length() - 2;
            java.nio.file.Path previous = reservations.resolve(currentLastName.substring(suffixStart));
            if (java.nio.file.Files.isRegularFile(previous)
                    && java.nio.file.Files.readString(previous).equals(lastNameFingerprint(currentLastName))) {
                baseName = currentLastName.substring(0, suffixStart);
            }
        }

        int start = Math.floorMod(java.util.UUID.randomUUID().hashCode(), 90);
        for (int offset = 0; offset < 90; offset++) {
            String suffix = Integer.toString(10 + (start + offset) % 90);
            String candidate = baseName + suffix;
            if (candidate.equals(currentLastName)) {
                continue;
            }
            try {
                java.nio.file.Files.writeString(reservations.resolve(suffix), lastNameFingerprint(candidate),
                        java.nio.file.StandardOpenOption.CREATE_NEW);
                return candidate;
            } catch (java.nio.file.FileAlreadyExistsException used) {
                // Try the next suffix when another run already reserved this one.
            }
        }
        throw new IllegalStateException("QA_PROFILE_LAST_NAME_POOL_EXHAUSTED");
    }

    private String lastNameFingerprint(String lastName) {
        return java.util.UUID.nameUUIDFromBytes(
                lastName.getBytes(java.nio.charset.StandardCharsets.UTF_8)).toString();
    }

    private String reserveTestPhone(String currentPhone) throws java.io.IOException {
        // NANPA reserves 555-0100 through 555-0199 as fictional, non-working numbers.
        int[] areaCodes = {202, 206, 212, 213, 214, 215, 216, 305, 312, 313, 404, 408,
                415, 512, 602, 617, 702, 713, 718, 818, 919, 949, 971, 980};
        int poolSize = areaCodes.length * 100;
        int start = Math.floorMod(java.util.UUID.randomUUID().hashCode(), poolSize);
        String currentDigits = currentPhone.replaceAll("\\D", "");
        java.nio.file.Path reservations = java.nio.file.Path.of(System.getProperty("qa.profile.phone.dir"));
        java.nio.file.Files.createDirectories(reservations);

        for (int offset = 0; offset < poolSize; offset++) {
            int slot = (start + offset) % poolSize;
            int area = areaCodes[slot / 100];
            int line = 100 + slot % 100;
            String phone = String.format(java.util.Locale.ROOT, "(%d) 555-%04d", area, line);
            String digits = phone.replaceAll("\\D", "");
            if (currentDigits.endsWith(digits)) {
                continue;
            }
            try {
                java.nio.file.Files.createFile(reservations.resolve(digits));
                return phone;
            } catch (java.nio.file.FileAlreadyExistsException used) {
                // Try the next number when another run already reserved this one.
            }
        }
        throw new IllegalStateException("QA_PROFILE_PHONE_POOL_EXHAUSTED");
    }

    @Test
    public void opensProfileEditor() {
        ProfilePage profile = new ProfilePage(page);
        profile.clickProfile();
        profile.editProfile();
        PlaywrightAssertions.assertThat(page.locator("#lastName")).isVisible();
        recordStep("Opened the Profile editor in Grants.");
    }
